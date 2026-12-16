"""Offline unit tests for BoardLLMClient structured parsing, retries, and fallbacks."""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from idea_board.llm.budget import BudgetExceededError, RunBudgetGuard
from idea_board.llm.client import BoardLLMClient, strip_thinking_and_fences


class SampleSchema(BaseModel):
    answer: str
    count: int


def test_strip_thinking_and_fences_removes_think_blocks_and_json_fences() -> None:
    raw = '<think>internal reasoning\nmore</think>\n```json\n{"answer": "ok", "count": 2}\n```'
    cleaned = strip_thinking_and_fences(raw)
    assert cleaned == '{"answer": "ok", "count": 2}'


def test_invoke_structured_parses_valid_output_on_primary_provider() -> None:
    guard = RunBudgetGuard()
    seen_calls: list[dict[str, object]] = []

    def fake_caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
    ) -> str:
        seen_calls.append(
            {
                "provider": provider,
                "temperature": temperature,
                "kwargs": chat_template_kwargs,
            }
        )
        return '<think>hmm</think>```json\n{"answer": "yes", "count": 3}\n```'

    client = BoardLLMClient(provider_caller=fake_caller)
    result = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
        temperature=0.0,
        chat_template_kwargs={"enable_thinking": True, "reasoning_budget": 1024},
    )
    assert result == SampleSchema(answer="yes", count=3)
    assert guard.llm_calls_used == 1
    assert seen_calls[0]["provider"] == "nim"
    assert seen_calls[0]["temperature"] == 0.0
    assert seen_calls[0]["kwargs"] == {"enable_thinking": True, "reasoning_budget": 1024}


def test_invoke_structured_uses_one_unreserved_repair_retry_on_malformed_json() -> None:
    guard = RunBudgetGuard()
    attempts = {"n": 0}

    def flaky_caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
    ) -> str:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return "not json at all"
        return '{"answer": "repaired", "count": 1}'

    client = BoardLLMClient(provider_caller=flaky_caller)
    result = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
    )
    assert result.answer == "repaired"
    assert guard.llm_calls_used == 2


def test_invoke_structured_does_not_spend_reserved_budget_on_repair_retry() -> None:
    guard = RunBudgetGuard()
    for _ in range(11):
        guard.record_llm_call(reserved=False)
    # 12th call (last unreserved call) returns malformed JSON -> remaining_calls == 2 (reserved!)
    # Repair retry MUST NOT consume reserved calls.
    client = BoardLLMClient(provider_caller=lambda *a, **kw: "bad json")
    with pytest.raises(ValueError):
        client.invoke_structured(
            SampleSchema,
            messages=[{"role": "user", "content": "hi"}],
            budget=guard,
            reserved=False,
        )
    assert guard.remaining_calls == 2


def test_invoke_structured_falls_back_nim_to_gemini_to_openrouter() -> None:
    guard = RunBudgetGuard()
    tried: list[str] = []

    def fallback_caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
    ) -> str:
        tried.append(provider)
        if provider in {"nim", "gemini"}:
            raise RuntimeError(f"{provider} failed")
        return '{"answer": "openrouter", "count": 7}'

    client = BoardLLMClient(provider_caller=fallback_caller)
    result = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
    )
    assert result.answer == "openrouter"
    assert tried == ["nim", "gemini", "openrouter"]
    # Provider fallback within one logical call counts as 1 logical LLM call if previous failed before response
    assert guard.llm_calls_used >= 1


def test_invoke_structured_respects_reserved_only_when_unreserved_exhausted() -> None:
    guard = RunBudgetGuard()
    for _ in range(12):
        guard.record_llm_call(reserved=False)
    client = BoardLLMClient(provider_caller=lambda *a, **kw: '{"answer": "ok", "count": 1}')

    with pytest.raises(BudgetExceededError):
        client.invoke_structured(
            SampleSchema,
            messages=[{"role": "user", "content": "hi"}],
            budget=guard,
            reserved=False,
        )

    res = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
        reserved=True,
    )
    assert res.answer == "ok"


def test_invoke_structured_start_on_fallback_skips_nim() -> None:
    guard = RunBudgetGuard()
    tried: list[str] = []

    def fallback_caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
    ) -> str:
        tried.append(provider)
        return '{"answer": "gemini_ok", "count": 2}'

    client = BoardLLMClient(provider_caller=fallback_caller)
    res = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
        start_on_fallback=True,
    )
    assert res.answer == "gemini_ok"
    assert tried == ["gemini"]


def test_invoke_structured_bounds_timeout_and_enforces_shared_stage_start() -> None:
    from idea_board.llm.budget import NodeTimeoutError

    clock_state = {"now": 0.0}
    seen_timeouts: list[float] = []

    def fake_clock() -> float:
        return clock_state["now"]

    def timeout_capturing_caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
        timeout_seconds: float = 35.0,
    ) -> str:
        seen_timeouts.append(timeout_seconds)
        return '{"answer": "ok", "count": 1}'

    guard = RunBudgetGuard(clock=fake_clock)
    stage_start = guard.start_node()
    clock_state["now"] = 30.0  # 10s left of 40s stage budget

    client = BoardLLMClient(provider_caller=timeout_capturing_caller)
    res = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
        node_start=stage_start,
    )
    assert res.answer == "ok"
    assert seen_timeouts == [10.0]

    clock_state["now"] = 41.0  # stage_start + 41s > 40s cap
    with pytest.raises(NodeTimeoutError):
        client.invoke_structured(
            SampleSchema,
            messages=[{"role": "user", "content": "hi"}],
            budget=guard,
            node_start=stage_start,
        )


def test_default_provider_caller_disables_hidden_retries_and_skips_gemini3_temperature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import types
    import sys
    from idea_board.config import Settings

    recorded_openai: list[dict[str, object]] = []
    recorded_gemini: list[dict[str, object]] = []

    class FakeResponse:
        def __init__(self, content: str) -> None:
            self.content = content

    class FakeChatOpenAI:
        def __init__(self, **kwargs: object) -> None:
            recorded_openai.append(kwargs)

        def invoke(self, messages: object) -> FakeResponse:
            return FakeResponse("ok-openai")

    class FakeChatGoogleGenerativeAI:
        def __init__(self, **kwargs: object) -> None:
            recorded_gemini.append(kwargs)

        def invoke(self, messages: object) -> FakeResponse:
            return FakeResponse("ok-gemini")

    monkeypatch.setitem(
        sys.modules,
        "langchain_openai",
        types.SimpleNamespace(ChatOpenAI=FakeChatOpenAI),
    )
    monkeypatch.setitem(
        sys.modules,
        "langchain_google_genai",
        types.SimpleNamespace(ChatGoogleGenerativeAI=FakeChatGoogleGenerativeAI),
    )

    settings = Settings(
        nvidia_api_key="nim-key",
        gemini_api_key="gem-key",
        openrouter_api_key="or-key",
    )
    client = BoardLLMClient(settings=settings)
    msgs = [{"role": "user", "content": "ping"}]

    assert (
        client._default_provider_caller(
            "nim",
            msgs,
            temperature=0.0,
            chat_template_kwargs={"enable_thinking": False},
            timeout_seconds=15.0,
        )
        == "ok-openai"
    )
    assert (
        client._default_provider_caller(
            "openrouter",
            msgs,
            temperature=0.2,
            chat_template_kwargs=None,
            timeout_seconds=12.0,
        )
        == "ok-openai"
    )
    assert (
        client._default_provider_caller(
            "gemini",
            msgs,
            temperature=0.0,
            chat_template_kwargs=None,
            timeout_seconds=15.0,
        )
        == "ok-gemini"
    )

    assert len(recorded_openai) == 2
    assert recorded_openai[0]["max_retries"] == 0
    assert recorded_openai[0]["timeout"] == 15.0
    assert recorded_openai[0]["max_tokens"] == 1536
    assert recorded_openai[0]["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}
    assert recorded_openai[1]["max_retries"] == 0
    assert recorded_openai[1]["timeout"] == 12.0
    assert recorded_openai[1]["max_tokens"] == 1536
    assert recorded_openai[1]["extra_body"] == {"reasoning": {"enabled": False}}

    assert len(recorded_gemini) == 1
    assert recorded_gemini[0]["max_retries"] == 0
    assert recorded_gemini[0]["timeout"] == 15.0
    assert recorded_gemini[0]["reasoning_effort"] == "low"
    assert recorded_gemini[0]["max_output_tokens"] == 1536
    assert "temperature" not in recorded_gemini[0]

    # When enable_thinking=True on NIM, force_nonempty_content=True and max_tokens=1536
    client._default_provider_caller(
        "nim",
        msgs,
        temperature=0.2,
        chat_template_kwargs={"enable_thinking": True, "reasoning_budget": 1024},
        timeout_seconds=22.0,
    )
    assert recorded_openai[2]["max_tokens"] == 1536
    assert recorded_openai[2]["extra_body"] == {
        "chat_template_kwargs": {
            "enable_thinking": True,
            "reasoning_budget": 1024,
            "force_nonempty_content": True,
        }
    }


def test_call_with_fallback_caps_nim_skips_short_gemini_and_raises_node_timeout() -> None:
    from idea_board.llm.budget import NodeTimeoutError

    clock_state = {"now": 0.0}
    seen_calls: list[tuple[str, float]] = []

    def fake_clock() -> float:
        return clock_state["now"]

    def timeout_caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
        timeout_seconds: float = 35.0,
    ) -> str:
        seen_calls.append((provider, timeout_seconds))
        if provider == "nim":
            # Simulate NIM spending 36s out of 40s node budget -> 4s remaining (<5s fallback minimum)
            clock_state["now"] += 36.0
            raise TimeoutError("Request timed out.")
        raise TimeoutError("Request timed out.")

    guard = RunBudgetGuard(clock=fake_clock)
    stage_start = guard.start_node()
    client = BoardLLMClient(provider_caller=timeout_caller)

    with pytest.raises(NodeTimeoutError):
        client._call_with_fallback(
            [{"role": "user", "content": "hi"}],
            temperature=0.2,
            chat_template_kwargs=None,
            budget=guard,
            node_start=stage_start,
            node_name="cmo_node",
            start_on_fallback=False,
        )

    # NIM receives 26.0s; Gemini and OpenRouter skipped on primary when remaining (4.0s) < 5.0s
    assert seen_calls == [("nim", 26.0)]


def test_invoke_structured_merges_schema_into_leading_system_message() -> None:
    guard = RunBudgetGuard()
    captured_messages: list[dict[str, str]] = []

    def fake_caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
    ) -> str:
        captured_messages.extend(messages)
        return '{"answer": "ok", "count": 1}'

    client = BoardLLMClient(provider_caller=fake_caller)
    client.invoke_structured(
        SampleSchema,
        messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "hi"},
        ],
        budget=guard,
    )

    assert [m["role"] for m in captured_messages] == ["system", "user"]
    assert "You are a helpful assistant." in captured_messages[0]["content"]
    assert "Return ONLY valid JSON matching this Pydantic schema" in captured_messages[0]["content"]


def test_invoke_structured_accepts_valid_response_finishing_after_40s_under_total_cap() -> None:
    clock_state = {"now": 0.0}

    def slow_valid_caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
    ) -> str:
        clock_state["now"] += 45.0  # >40s node cap, <180s total cap
        return '{"answer": "accepted", "count": 4}'

    guard = RunBudgetGuard(clock=lambda: clock_state["now"])
    stage_start = guard.start_node()
    client = BoardLLMClient(provider_caller=slow_valid_caller)

    res = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
        node_start=stage_start,
        node_name="critic_node",
    )
    assert res == SampleSchema(answer="accepted", count=4)


def test_invoke_structured_repair_retry_uses_fresh_node_timer() -> None:
    clock_state = {"now": 0.0}
    seen_timeouts: list[float] = []
    attempts = {"n": 0}

    def flaky_slow_caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
        timeout_seconds: float = 35.0,
    ) -> str:
        seen_timeouts.append(timeout_seconds)
        attempts["n"] += 1
        if attempts["n"] == 1:
            clock_state["now"] += 32.0
            return "not json"
        clock_state["now"] += 15.0
        return '{"answer": "repaired", "count": 2}'

    guard = RunBudgetGuard(clock=lambda: clock_state["now"])
    stage_start = guard.start_node()
    client = BoardLLMClient(provider_caller=flaky_slow_caller)

    res = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
        node_start=stage_start,
        node_name="critic_node",
    )
    assert res == SampleSchema(answer="repaired", count=2)
    # Repair call got a fresh 40s window (26s analytical NIM cap) instead of 8s remaining
    assert seen_timeouts == [26.0, 26.0]


def test_gemini3_content_blocks_parsed_cleanly_by_default_provider_caller(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import sys
    import types
    from idea_board.config import Settings

    class FakeBlockResponse:
        def __init__(self) -> None:
            self.content = [
                {"type": "thinking", "thinking": "internal thoughts"},
                {
                    "type": "text",
                    "text": '{"answer": "from-blocks", "count": 9}',
                    "extras": {"signature": "sig123"},
                },
            ]

    class FakeChatGoogleGenerativeAI:
        def __init__(self, **kwargs: object) -> None:
            pass

        def invoke(self, messages: object) -> FakeBlockResponse:
            return FakeBlockResponse()

    monkeypatch.setitem(
        sys.modules,
        "langchain_google_genai",
        types.SimpleNamespace(ChatGoogleGenerativeAI=FakeChatGoogleGenerativeAI),
    )

    settings = Settings(gemini_api_key="gem-key")
    client = BoardLLMClient(settings=settings)
    raw = client._default_provider_caller(
        "gemini",
        [{"role": "user", "content": "hi"}],
        temperature=0.0,
        chat_template_kwargs=None,
        timeout_seconds=15.0,
    )
    assert raw == '{"answer": "from-blocks", "count": 9}'

    guard = RunBudgetGuard()
    client2 = BoardLLMClient(
        settings=settings,
        provider_caller=lambda *a, **kw: raw,
    )
    res = client2.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
    )
    assert res == SampleSchema(answer="from-blocks", count=9)


def test_unwrap_schema_envelope_extracts_properties_dict() -> None:
    from idea_board.llm.client import _unwrap_schema_envelope

    guard = RunBudgetGuard()
    envelope = '{"properties": {"answer": "unwrapped", "count": 5}, "title": "SampleSchema"}'
    client = BoardLLMClient(provider_caller=lambda *a, **kw: envelope)
    res = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
    )
    assert res == SampleSchema(answer="unwrapped", count=5)

    schema_echo = {"properties": {"answer": {"type": "string", "title": "Answer"}}}
    assert _unwrap_schema_envelope(schema_echo, SampleSchema) == schema_echo


def test_full_five_slot_fallback_chain_and_start_on_fallback() -> None:
    guard = RunBudgetGuard()
    tried: list[str] = []

    def caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
    ) -> str:
        tried.append(provider)
        if provider != "openrouter":
            raise RuntimeError(f"{provider} down")
        return '{"answer": "or", "count": 1}'

    client = BoardLLMClient(provider_caller=caller, use_model_fallbacks=True)
    res = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
    )
    assert res.answer == "or"
    assert tried == ["nim", "nim_fallback", "gemini", "gemini_fallback", "openrouter"]

    tried.clear()
    client_fb = BoardLLMClient(
        provider_caller=lambda p, *a, **kw: (tried.append(p) or '{"answer": "fb", "count": 2}'),
        use_model_fallbacks=True,
    )
    res2 = client_fb.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
        start_on_fallback=True,
    )
    assert res2.answer == "fb"
    assert tried == ["nim_fallback"]


def test_fast_extract_stage_uses_15s_nim_cap_and_allows_fallback() -> None:
    clock_state = {"now": 0.0}
    seen_calls: list[tuple[str, float]] = []

    def caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
        timeout_seconds: float = 35.0,
    ) -> str:
        seen_calls.append((provider, timeout_seconds))
        if provider == "nim":
            clock_state["now"] += 15.0
            raise TimeoutError("NIM timed out")
        return '{"answer": "fast-fb", "count": 3}'

    guard = RunBudgetGuard(clock=lambda: clock_state["now"])
    client = BoardLLMClient(provider_caller=caller, use_model_fallbacks=True)
    res = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
        node_name="cmo_query_node",
    )
    assert res == SampleSchema(answer="fast-fb", count=3)
    assert seen_calls == [("nim", 15.0), ("nim_fallback", 15.0)]


def test_provider_cooldown_demotes_timed_out_or_503_provider_and_recovers() -> None:
    clock_state = {"now": 0.0}
    calls_per_run: list[list[str]] = []

    def caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
        timeout_seconds: float = 35.0,
    ) -> str:
        calls_per_run[-1].append(provider)
        if provider == "nim" and clock_state["now"] < 50.0:
            raise TimeoutError("NIM stalled")
        if provider == "gemini" and clock_state["now"] < 50.0:
            raise RuntimeError("503 UNAVAILABLE: high demand")
        return f'{{"answer": "{provider}", "count": 1}}'

    guard = RunBudgetGuard(clock=lambda: clock_state["now"])
    client = BoardLLMClient(
        provider_caller=caller,
        use_model_fallbacks=False,
        provider_cooldown_seconds=50.0,
    )

    calls_per_run.append([])
    res1 = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
    )
    assert res1.answer == "openrouter"
    assert calls_per_run[0] == ["nim", "gemini", "openrouter"]

    # Subsequent call while nim and gemini are cooling down should try openrouter first
    clock_state["now"] = 10.0
    calls_per_run.append([])
    res2 = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
    )
    assert res2.answer == "openrouter"
    assert calls_per_run[1] == ["openrouter"]

    # After cooldown expires (>50s), nim is tried first again
    clock_state["now"] = 60.0
    calls_per_run.append([])
    res3 = client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
    )
    assert res3.answer == "nim"
    assert calls_per_run[2] == ["nim"]


def test_env_model_overrides_used_in_default_provider_caller(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import sys
    import types
    from idea_board.config import Settings

    recorded_openai: list[dict[str, object]] = []
    recorded_gemini: list[dict[str, object]] = []

    class FakeResp:
        content = "ok"

    class FakeChatOpenAI:
        def __init__(self, **kwargs: object) -> None:
            recorded_openai.append(kwargs)

        def invoke(self, messages: object) -> FakeResp:
            return FakeResp()

    class FakeChatGoogleGenerativeAI:
        def __init__(self, **kwargs: object) -> None:
            recorded_gemini.append(kwargs)

        def invoke(self, messages: object) -> FakeResp:
            return FakeResp()

    monkeypatch.setitem(
        sys.modules,
        "langchain_openai",
        types.SimpleNamespace(ChatOpenAI=FakeChatOpenAI),
    )
    monkeypatch.setitem(
        sys.modules,
        "langchain_google_genai",
        types.SimpleNamespace(ChatGoogleGenerativeAI=FakeChatGoogleGenerativeAI),
    )

    settings = Settings(
        nvidia_api_key="nim-k",
        gemini_api_key="gem-k",
        openrouter_api_key="or-k",
        nim_model="custom/nim-primary",
        nim_fallback_model="custom/nim-fb",
        gemini_model="gemini-3.5-flash-custom",
        gemini_fallback_model="gemini-2.5-flash-custom",
        openrouter_model="custom/or-model",
    )
    client = BoardLLMClient(settings=settings)
    msgs = [{"role": "user", "content": "ping"}]
    for prov in ("nim", "nim_fallback", "openrouter"):
        client._default_provider_caller(
            prov, msgs, temperature=0.1, chat_template_kwargs=None, timeout_seconds=10.0
        )
    for prov in ("gemini", "gemini_fallback"):
        client._default_provider_caller(
            prov, msgs, temperature=0.1, chat_template_kwargs=None, timeout_seconds=10.0
        )

    assert [c["model"] for c in recorded_openai] == [
        "custom/nim-primary",
        "custom/nim-fb",
        "custom/or-model",
    ]
    assert [c["model"] for c in recorded_gemini] == [
        "gemini-3.5-flash-custom",
        "gemini-2.5-flash-custom",
    ]
    assert recorded_gemini[0]["reasoning_effort"] == "low"
    assert "temperature" not in recorded_gemini[0]
    assert recorded_gemini[1]["temperature"] == 0.1


def test_nim_fallback_uses_tiered_timeout_caps() -> None:
    seen_calls: list[tuple[str, float]] = []

    def caller(
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
        timeout_seconds: float = 35.0,
    ) -> str:
        seen_calls.append((provider, timeout_seconds))
        if provider == "nim":
            raise RuntimeError("nim down")
        return '{"answer": "fb", "count": 1}'

    guard = RunBudgetGuard()
    client = BoardLLMClient(provider_caller=caller, use_model_fallbacks=True)
    client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
        node_name="cmo_query_node",
    )
    client.invoke_structured(
        SampleSchema,
        messages=[{"role": "user", "content": "hi"}],
        budget=guard,
        node_name="cmo_node",
    )
    assert seen_calls == [
        ("nim", 15.0),
        ("nim_fallback", 15.0),
        ("nim", 26.0),
        ("nim_fallback", 24.0),
    ]

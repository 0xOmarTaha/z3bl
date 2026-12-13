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

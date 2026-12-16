"""Multi-provider LLM client with NIM reasoning presets, fallbacks, and JSON repair."""

from __future__ import annotations

import inspect
import json
import re
import threading
import time
from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from idea_board.config import (
    EMERGENCY_MODEL_ID,
    GEMINI_FALLBACK_MODEL_ID,
    NIM_BASE_URL,
    NIM_FALLBACK_MODEL_ID,
    OPENROUTER_BASE_URL,
    PRIMARY_MODEL_ID,
    SECONDARY_MODEL_ID,
    Settings,
    get_settings,
)
from idea_board.llm.budget import BudgetExceededError, NodeTimeoutError, RunBudgetGuard

T = TypeVar("T", bound=BaseModel)

ProviderCaller = Callable[..., str]

_THINK_RE = re.compile(r"<think>.*?</think>", flags=re.DOTALL | re.IGNORECASE)
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", flags=re.IGNORECASE)


def strip_thinking_and_fences(raw_text: str) -> str:
    """Remove <think>...</think> blocks and surrounding markdown code fences."""
    cleaned = _THINK_RE.sub("", raw_text).strip()
    cleaned = _FENCE_RE.sub("", cleaned).strip()
    return cleaned


def extract_json_payload(raw_text: str) -> Any:
    """Parse JSON from cleaned model output, falling back to first {...} slice."""
    cleaned = strip_thinking_and_fences(raw_text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            return json.loads(cleaned[start : end + 1])
        raise


_extract_json_payload = extract_json_payload


def _is_rate_limit_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "429" in msg or "rate limit" in msg or "rate_limit" in msg


def _is_timeout_error(exc: Exception) -> bool:
    if isinstance(exc, TimeoutError):
        return True
    msg = str(exc).lower()
    return (
        "timed out" in msg
        or "timeout" in msg
        or "deadline_exceeded" in msg
        or "deadline" in msg
    )


def _is_overload_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return (
        "503" in msg
        or "unavailable" in msg
        or "high demand" in msg
        or "overloaded" in msg
    )


def _extract_response_text(response: Any) -> str:
    """Extract plain text from string or structured content-block model responses."""
    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and (
                item.get("type") == "text"
                or ("text" in item and item.get("type") != "thinking")
            ):
                parts.append(str(item["text"]))
        joined = "\n".join(parts)
        if joined:
            return joined
    text_attr = getattr(response, "text", None)
    if isinstance(text_attr, str) and text_attr:
        return text_attr
    return str(content)


def _unwrap_schema_envelope(payload: Any, schema: type[BaseModel]) -> Any:
    """Unwrap models that return a JSON-schema-like {'properties': {...}} envelope."""
    if (
        isinstance(payload, dict)
        and "properties" not in schema.model_fields
        and isinstance(payload.get("properties"), dict)
        and payload["properties"]
        and set(payload.keys()).isdisjoint(schema.model_fields.keys())
    ):
        props = payload["properties"]
        looks_like_schema = any(
            isinstance(v, dict) and "type" in v and ("title" in v or "items" in v)
            for v in props.values()
        )
        if not looks_like_schema:
            return props
    return payload


class BoardLLMClient:
    """Structured LLM client with NIM -> Gemini -> OpenRouter fallback and JSON repair."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        provider_caller: ProviderCaller | None = None,
        use_model_fallbacks: bool | None = None,
        provider_cooldown_seconds: float = 120.0,
    ) -> None:
        self._settings = settings or get_settings()
        self._provider_caller = provider_caller or self._default_provider_caller
        self._use_model_fallbacks = (
            (provider_caller is None) if use_model_fallbacks is None else use_model_fallbacks
        )
        self._provider_cooldown_seconds = provider_cooldown_seconds
        self._cooldown_lock = threading.Lock()
        self._cooldown_until: dict[str, float] = {}

    def _resolve_model_id(self, provider: str) -> str:
        if provider == "nim":
            return self._settings.nim_model or PRIMARY_MODEL_ID
        if provider == "nim_fallback":
            return self._settings.nim_fallback_model or NIM_FALLBACK_MODEL_ID
        if provider == "gemini":
            return self._settings.gemini_model or SECONDARY_MODEL_ID
        if provider == "gemini_fallback":
            return self._settings.gemini_fallback_model or GEMINI_FALLBACK_MODEL_ID
        if provider == "openrouter":
            return self._settings.openrouter_model or EMERGENCY_MODEL_ID
        raise ValueError(f"Unknown LLM provider: {provider}")

    def _default_provider_caller(
        self,
        provider: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
        timeout_seconds: float = 35.0,
    ) -> str:
        lc_messages: list[tuple[str, str]] = [
            (m.get("role", "user"), m.get("content", "")) for m in messages
        ]

        if provider in {"nim", "nim_fallback"}:
            if not self._settings.nvidia_api_key:
                raise RuntimeError("NVIDIA_API_KEY is not configured.")
            from langchain_openai import ChatOpenAI

            model_id = self._resolve_model_id(provider)
            nim_template_kwargs = (
                dict(chat_template_kwargs) if chat_template_kwargs is not None else None
            )
            thinking_enabled = bool(
                nim_template_kwargs and nim_template_kwargs.get("enable_thinking")
            )
            if thinking_enabled and nim_template_kwargs is not None:
                nim_template_kwargs["force_nonempty_content"] = True
            extra_body = (
                {"chat_template_kwargs": nim_template_kwargs}
                if nim_template_kwargs is not None
                else None
            )
            llm = ChatOpenAI(
                model=model_id,
                base_url=NIM_BASE_URL,
                api_key=self._settings.nvidia_api_key,
                temperature=temperature,
                timeout=timeout_seconds,
                max_retries=0,
                max_tokens=1536,
                extra_body=extra_body,
            )
            response = llm.invoke(lc_messages)
            return _extract_response_text(response)

        if provider in {"gemini", "gemini_fallback"}:
            if not self._settings.gemini_api_key:
                raise RuntimeError("GEMINI_API_KEY is not configured.")
            from langchain_google_genai import ChatGoogleGenerativeAI

            model_id = self._resolve_model_id(provider)
            gemini_kwargs: dict[str, object] = {
                "model": model_id,
                "google_api_key": self._settings.gemini_api_key,
                "timeout": timeout_seconds,
                "max_retries": 0,
            }
            if model_id.startswith("gemini-3"):
                gemini_kwargs["reasoning_effort"] = "low"
                gemini_kwargs["max_output_tokens"] = 1536
            else:
                gemini_kwargs["temperature"] = temperature

            llm = ChatGoogleGenerativeAI(**gemini_kwargs)
            response = llm.invoke(lc_messages)
            return _extract_response_text(response)

        if provider == "openrouter":
            if not self._settings.openrouter_api_key:
                raise RuntimeError("OPENROUTER_API_KEY is not configured.")
            from langchain_openai import ChatOpenAI

            model_id = self._resolve_model_id(provider)
            llm = ChatOpenAI(
                model=model_id,
                base_url=OPENROUTER_BASE_URL,
                api_key=self._settings.openrouter_api_key,
                temperature=temperature,
                timeout=timeout_seconds,
                max_retries=0,
                max_tokens=1536,
                extra_body={"reasoning": {"enabled": False}},
            )
            response = llm.invoke(lc_messages)
            return _extract_response_text(response)

        raise ValueError(f"Unknown LLM provider: {provider}")

    def _caller_accepts_timeout(self) -> bool:
        try:
            sig = inspect.signature(self._provider_caller)
        except (TypeError, ValueError):
            return False
        return "timeout_seconds" in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )

    def _call_with_fallback(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        chat_template_kwargs: dict[str, object] | None,
        budget: RunBudgetGuard,
        node_start: float,
        node_name: str,
        start_on_fallback: bool = False,
    ) -> str:
        if self._use_model_fallbacks:
            raw_providers = (
                ("nim_fallback", "gemini", "gemini_fallback", "openrouter")
                if start_on_fallback
                else ("nim", "nim_fallback", "gemini", "gemini_fallback", "openrouter")
            )
            providers_list: list[str] = []
            for p in raw_providers:
                if (
                    p == "nim_fallback"
                    and "nim" in providers_list
                    and self._resolve_model_id("nim_fallback") == self._resolve_model_id("nim")
                ):
                    continue
                if (
                    p == "gemini_fallback"
                    and "gemini" in providers_list
                    and self._resolve_model_id("gemini_fallback") == self._resolve_model_id("gemini")
                ):
                    continue
                providers_list.append(p)
            providers: tuple[str, ...] = tuple(providers_list)
        else:
            providers = (
                ("gemini", "openrouter")
                if start_on_fallback
                else ("nim", "gemini", "openrouter")
            )

        clock_fn = getattr(budget, "_clock", time.monotonic)
        with self._cooldown_lock:
            now = clock_fn()
            expired = [k for k, until in self._cooldown_until.items() if until <= now]
            for k in expired:
                self._cooldown_until.pop(k, None)
            cooling_set = {k for k, until in self._cooldown_until.items() if until > now}
        providers = tuple(
            [p for p in providers if p not in cooling_set]
            + [p for p in providers if p in cooling_set]
        )

        is_fast_extract = node_name.endswith(("_query_node", "_extract_node"))
        accepts_timeout = self._caller_accepts_timeout()
        errors: list[str] = []
        saw_timeout = False
        for idx, provider in enumerate(providers):
            budget.check_node_timeout(node_start, node_name)
            remaining = min(budget.remaining_node_seconds(node_start), budget.remaining_seconds)
            if idx > 0 and remaining < 5.0:
                errors.append(f"{provider}: skipped (<5s remaining)")
                saw_timeout = True
                continue
            if provider == "nim":
                provider_cap = 15.0 if is_fast_extract else 26.0
            elif provider == "nim_fallback":
                provider_cap = 15.0 if is_fast_extract else 24.0
            elif provider in {"gemini", "gemini_fallback"}:
                provider_cap = 15.0
            else:
                provider_cap = 20.0
            effective_timeout = max(1.0, min(provider_cap, remaining))
            try:
                with budget.llm_slot():
                    if accepts_timeout:
                        return self._provider_caller(
                            provider,
                            messages,
                            temperature=temperature,
                            chat_template_kwargs=chat_template_kwargs,
                            timeout_seconds=effective_timeout,
                        )
                    return self._provider_caller(
                        provider,
                        messages,
                        temperature=temperature,
                        chat_template_kwargs=chat_template_kwargs,
                    )
            except Exception as exc:
                errors.append(f"{provider}: {exc}")
                is_to = _is_timeout_error(exc) or budget.remaining_node_seconds(node_start) <= 1.0
                if is_to:
                    saw_timeout = True
                if (is_to or _is_overload_error(exc)) and self._provider_cooldown_seconds > 0:
                    with self._cooldown_lock:
                        self._cooldown_until[provider] = clock_fn() + self._provider_cooldown_seconds
                if _is_rate_limit_error(exc) and idx < len(providers) - 1:
                    budget.sleep_backoff(idx)
        if saw_timeout:
            raise NodeTimeoutError(
                f"Stage '{node_name}' timed out across providers: {' | '.join(errors)}"
            )
        raise RuntimeError("All LLM providers failed: " + " | ".join(errors))

    def invoke_structured(
        self,
        schema: type[T],
        *,
        messages: list[dict[str, str]],
        budget: RunBudgetGuard,
        temperature: float = 0.2,
        chat_template_kwargs: dict[str, object] | None = None,
        reserved: bool = False,
        node_name: str = "llm_call",
        node_start: float | None = None,
        start_on_fallback: bool = False,
    ) -> T:
        """Invoke LLM with fallback chain, strip thinking/fences, and 1 unreserved JSON repair."""
        stage_start = node_start if node_start is not None else budget.start_node()
        budget.check_node_timeout(stage_start, node_name)
        budget.record_llm_call(reserved=reserved)

        schema_hint = json.dumps(schema.model_json_schema(), separators=(",", ":"))
        schema_instruction = (
            "Return ONLY valid JSON matching this Pydantic schema "
            "(no markdown prose; return a JSON object instance, not the schema definition or a 'properties' wrapper):\n"
            f"{schema_hint}"
        )
        enriched_messages = [dict(m) for m in messages]
        if enriched_messages and enriched_messages[0].get("role") == "system":
            enriched_messages[0]["content"] = (
                f"{enriched_messages[0].get('content', '').rstrip()}\n\n{schema_instruction}"
            )
        else:
            enriched_messages.insert(0, {"role": "system", "content": schema_instruction})

        raw_text = self._call_with_fallback(
            enriched_messages,
            temperature=temperature,
            chat_template_kwargs=chat_template_kwargs,
            budget=budget,
            node_start=stage_start,
            node_name=node_name,
            start_on_fallback=start_on_fallback,
        )
        budget.check_total_timeout()

        try:
            payload = _unwrap_schema_envelope(extract_json_payload(raw_text), schema)
            return schema.model_validate(payload)
        except (json.JSONDecodeError, ValidationError, ValueError) as first_exc:
            if not budget.can_spend_unreserved(calls=1):
                raise ValueError(
                    f"Structured output validation failed for {schema.__name__} and "
                    "no unreserved repair budget remains."
                ) from first_exc

            budget.record_llm_call(reserved=False)
            repair_start = budget.start_node()
            repair_messages = enriched_messages + [
                {"role": "assistant", "content": raw_text},
                {
                    "role": "user",
                    "content": (
                        f"Your previous output failed JSON/schema validation ({first_exc}). "
                        "Return ONLY valid JSON matching the exact schema."
                    ),
                },
            ]
            repaired_text = self._call_with_fallback(
                repair_messages,
                temperature=0.0,
                chat_template_kwargs=chat_template_kwargs,
                budget=budget,
                node_start=repair_start,
                node_name=f"{node_name}_repair",
                start_on_fallback=start_on_fallback,
            )
            budget.check_total_timeout()
            try:
                payload = _unwrap_schema_envelope(extract_json_payload(repaired_text), schema)
                return schema.model_validate(payload)
            except (json.JSONDecodeError, ValidationError, ValueError) as second_exc:
                detail = " ".join(str(second_exc).split())[:240]
                raise ValueError(
                    f"Structured output validation failed after JSON-repair retry for {schema.__name__}: {detail}"
                ) from second_exc

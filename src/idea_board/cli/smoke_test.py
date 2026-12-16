"""Day-1 and pre-demo live provider smoke test CLI."""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel

from idea_board.config import (
    FAST_EXTRACT_KWARGS,
    SMOKE_REASONING_KWARGS,
    Settings,
    get_settings,
)
from idea_board.llm.client import BoardLLMClient, extract_json_payload


class _SmokePong(BaseModel):
    status: str


def parse_smoke_pong(raw_text: str) -> _SmokePong:
    """Parse _SmokePong JSON after stripping <think> blocks and markdown fences."""
    return _SmokePong.model_validate(extract_json_payload(raw_text))


@dataclass(frozen=True)
class ProviderCheckResult:
    """Result of probing one configured provider."""

    provider: str
    ok: bool
    detail: str


def _default_llm_probe(provider: str, settings: Settings) -> ProviderCheckResult:
    client = BoardLLMClient(settings=settings)
    messages = [{"role": "user", "content": 'Return JSON {"status": "ok"}.'}]
    try:
        if provider == "nvidia_nim":
            raw_fast = client._default_provider_caller(
                "nim",
                messages,
                temperature=0.0,
                chat_template_kwargs=FAST_EXTRACT_KWARGS,
                timeout_seconds=15.0,
            )
            raw_reason = client._default_provider_caller(
                "nim",
                messages,
                temperature=0.0,
                chat_template_kwargs=SMOKE_REASONING_KWARGS,
                timeout_seconds=15.0,
            )
            parse_smoke_pong(raw_reason)
            return ProviderCheckResult(
                provider=provider,
                ok=bool(raw_fast and raw_reason),
                detail="NIM fast + reasoning_budget=256 + structured JSON OK",
            )

        if provider == "gemini":
            raw = client._default_provider_caller(
                "gemini",
                messages,
                temperature=0.0,
                chat_template_kwargs=None,
                timeout_seconds=15.0,
            )
            return ProviderCheckResult(provider=provider, ok=bool(raw), detail="Gemini OK")

        if provider == "openrouter":
            raw = client._default_provider_caller(
                "openrouter",
                messages,
                temperature=0.0,
                chat_template_kwargs=None,
                timeout_seconds=15.0,
            )
            return ProviderCheckResult(
                provider=provider, ok=bool(raw), detail="OpenRouter :free ping OK"
            )

        return ProviderCheckResult(provider=provider, ok=False, detail="Unknown provider")
    except Exception as exc:
        detail = str(exc)
        fallback_provider = (
            "nim_fallback"
            if provider == "nvidia_nim"
            else "gemini_fallback"
            if provider == "gemini"
            else None
        )
        if fallback_provider is not None:
            fb_model = client._resolve_model_id(fallback_provider)
            try:
                fb_raw = client._default_provider_caller(
                    fallback_provider,
                    messages,
                    temperature=0.0,
                    chat_template_kwargs=FAST_EXTRACT_KWARGS
                    if fallback_provider == "nim_fallback"
                    else None,
                    timeout_seconds=10.0,
                )
                if fb_raw:
                    detail = f"{detail}; fallback {fb_model} OK"
            except Exception as fb_exc:
                detail = f"{detail}; fallback {fb_model} failed: {fb_exc}"
        return ProviderCheckResult(provider=provider, ok=False, detail=detail)


def _default_search_probe(provider: str, settings: Settings) -> ProviderCheckResult:
    from idea_board.tools.search import SearchClient

    client = SearchClient(settings=settings)
    try:
        if provider == "tavily":
            if not settings.tavily_api_key:
                return ProviderCheckResult(
                    provider=provider, ok=False, detail="TAVILY_API_KEY not set"
                )
            res = client._default_tavily("B2B SaaS pricing benchmark", "cmo")
            return ProviderCheckResult(
                provider=provider, ok=len(res) > 0, detail=f"{len(res)} results"
            )
        if provider == "ddg":
            res = client._default_ddg("B2B SaaS pricing benchmark", "cmo")
            return ProviderCheckResult(
                provider=provider, ok=len(res) > 0, detail=f"{len(res)} results"
            )
        if provider == "serper":
            res = client._default_serper("B2B SaaS pricing benchmark", "cmo")
            return ProviderCheckResult(
                provider=provider, ok=len(res) > 0, detail=f"{len(res)} results"
            )
        return ProviderCheckResult(provider=provider, ok=False, detail="Unknown provider")
    except Exception as exc:
        return ProviderCheckResult(provider=provider, ok=False, detail=str(exc))


def run_smoke_checks(
    *,
    settings: Settings | None = None,
    llm_probe: Callable[[str], ProviderCheckResult] | None = None,
    search_probe: Callable[[str], ProviderCheckResult] | None = None,
    on_result: Callable[[ProviderCheckResult], None] | None = None,
) -> tuple[list[ProviderCheckResult], int]:
    """Run all required provider smoke checks and return (results, exit_code)."""
    cfg = settings or get_settings()
    probe_llm = llm_probe or (lambda p: _default_llm_probe(p, cfg))
    probe_search = search_probe or (lambda p: _default_search_probe(p, cfg))

    probes: list[tuple[Callable[[str], ProviderCheckResult], str]] = [
        (probe_llm, "nvidia_nim"),
        (probe_llm, "gemini"),
        (probe_llm, "openrouter"),
        (probe_search, "tavily"),
        (probe_search, "ddg"),
    ]
    if cfg.serper_api_key:
        probes.append((probe_search, "serper"))

    results: list[ProviderCheckResult] = []
    for probe_fn, provider in probes:
        res = probe_fn(provider)
        results.append(res)
        if on_result is not None:
            on_result(res)

    exit_code = 0 if all(r.ok for r in results) else 1
    return results, exit_code


def main() -> int:
    print("Running provider smoke checks...", flush=True)

    def _print_result(r: ProviderCheckResult) -> None:
        tag = "[PASS]" if r.ok else "[FAIL]"
        print(f"{tag} {r.provider}: {r.detail}", flush=True)

    _, exit_code = run_smoke_checks(on_result=_print_result)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())

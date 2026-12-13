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
            )
            raw_reason = client._default_provider_caller(
                "nim",
                messages,
                temperature=0.0,
                chat_template_kwargs=SMOKE_REASONING_KWARGS,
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
            )
            return ProviderCheckResult(provider=provider, ok=bool(raw), detail="Gemini OK")

        if provider == "openrouter":
            raw = client._default_provider_caller(
                "openrouter",
                messages,
                temperature=0.0,
                chat_template_kwargs=None,
            )
            return ProviderCheckResult(
                provider=provider, ok=bool(raw), detail="OpenRouter :free ping OK"
            )

        return ProviderCheckResult(provider=provider, ok=False, detail="Unknown provider")
    except Exception as exc:
        return ProviderCheckResult(provider=provider, ok=False, detail=str(exc))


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
) -> tuple[list[ProviderCheckResult], int]:
    """Run all required provider smoke checks and return (results, exit_code)."""
    cfg = settings or get_settings()
    probe_llm = llm_probe or (lambda p: _default_llm_probe(p, cfg))
    probe_search = search_probe or (lambda p: _default_search_probe(p, cfg))

    results: list[ProviderCheckResult] = [
        probe_llm("nvidia_nim"),
        probe_llm("gemini"),
        probe_llm("openrouter"),
        probe_search("tavily"),
        probe_search("ddg"),
    ]
    if cfg.serper_api_key:
        results.append(probe_search("serper"))

    exit_code = 0 if all(r.ok for r in results) else 1
    return results, exit_code


def main() -> int:
    results, exit_code = run_smoke_checks()
    for r in results:
        tag = "[PASS]" if r.ok else "[FAIL]"
        print(f"{tag} {r.provider}: {r.detail}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())

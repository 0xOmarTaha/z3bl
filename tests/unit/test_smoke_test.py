"""Offline unit tests for smoke_test provider aggregation and exit code rules."""

from __future__ import annotations

from idea_board.cli.smoke_test import ProviderCheckResult, run_smoke_checks
from idea_board.config import Settings


def test_smoke_checks_returns_zero_only_when_all_required_providers_pass() -> None:
    settings = Settings(
        nvidia_api_key="k1",
        gemini_api_key="k2",
        openrouter_api_key="k3",
        tavily_api_key="k4",
        serper_api_key="",
    )
    results, exit_code = run_smoke_checks(
        settings=settings,
        llm_probe=lambda provider: ProviderCheckResult(provider=provider, ok=True, detail="ok"),
        search_probe=lambda provider: ProviderCheckResult(provider=provider, ok=True, detail="ok"),
    )
    assert exit_code == 0
    assert {r.provider for r in results} == {
        "nvidia_nim",
        "gemini",
        "openrouter",
        "tavily",
        "ddg",
    }


def test_smoke_checks_includes_serper_when_api_key_configured() -> None:
    settings = Settings(
        nvidia_api_key="k1",
        gemini_api_key="k2",
        openrouter_api_key="k3",
        tavily_api_key="k4",
        serper_api_key="k5",
    )
    results, exit_code = run_smoke_checks(
        settings=settings,
        llm_probe=lambda provider: ProviderCheckResult(provider=provider, ok=True, detail="ok"),
        search_probe=lambda provider: ProviderCheckResult(provider=provider, ok=True, detail="ok"),
    )
    assert exit_code == 0
    assert any(r.provider == "serper" for r in results)


def test_smoke_checks_returns_nonzero_when_any_provider_fails() -> None:
    settings = Settings(
        nvidia_api_key="k1",
        gemini_api_key="k2",
        openrouter_api_key="k3",
        tavily_api_key="k4",
    )
    results, exit_code = run_smoke_checks(
        settings=settings,
        llm_probe=lambda provider: ProviderCheckResult(
            provider=provider, ok=(provider != "gemini"), detail="err"
        ),
        search_probe=lambda provider: ProviderCheckResult(provider=provider, ok=True, detail="ok"),
    )
    assert exit_code == 1
    assert any(r.provider == "gemini" and not r.ok for r in results)


def test_parse_smoke_pong_handles_braces_inside_think_block() -> None:
    from idea_board.cli.smoke_test import parse_smoke_pong

    raw = '<think>checking {brace} logic</think>\n```json\n{"status": "ok"}\n```'
    parsed = parse_smoke_pong(raw)
    assert parsed.status == "ok"


def test_run_smoke_checks_invokes_on_result_progressively() -> None:
    settings = Settings(
        nvidia_api_key="k1",
        gemini_api_key="k2",
        openrouter_api_key="k3",
        tavily_api_key="k4",
    )
    seen: list[str] = []

    results, exit_code = run_smoke_checks(
        settings=settings,
        llm_probe=lambda provider: ProviderCheckResult(provider=provider, ok=True, detail="ok"),
        search_probe=lambda provider: ProviderCheckResult(provider=provider, ok=True, detail="ok"),
        on_result=lambda res: seen.append(res.provider),
    )

    assert exit_code == 0
    assert seen == [r.provider for r in results]
    assert seen == ["nvidia_nim", "gemini", "openrouter", "tavily", "ddg"]


def test_smoke_test_main_prints_progressive_lines(monkeypatch, capsys) -> None:
    from idea_board.cli import smoke_test

    def fake_run_smoke_checks(*, on_result=None, **kwargs):
        items = [
            ProviderCheckResult(provider="nvidia_nim", ok=True, detail="nim ok"),
            ProviderCheckResult(provider="gemini", ok=False, detail="gem fail"),
        ]
        for item in items:
            if on_result is not None:
                on_result(item)
        return items, 1

    monkeypatch.setattr(smoke_test, "run_smoke_checks", fake_run_smoke_checks)
    code = smoke_test.main()
    out = capsys.readouterr().out
    assert code == 1
    assert "Running provider smoke checks..." in out
    assert "[PASS] nvidia_nim: nim ok" in out
    assert "[FAIL] gemini: gem fail" in out

"""Offline unit tests for SearchClient retry, fallback, quotas, and graceful degradation."""

from __future__ import annotations

from idea_board.domain.models import SearchResult
from idea_board.llm.budget import RunBudgetGuard
from idea_board.tools.search import SearchClient


def _sr(url: str, provider: str, role: str) -> SearchResult:
    return SearchResult(
        query="q",
        url=url,
        title="Title",
        snippet="Snippet",
        provider=provider,  # type: ignore[arg-type]
        role=role,  # type: ignore[arg-type]
    )


def test_search_client_returns_tavily_results_on_success() -> None:
    guard = RunBudgetGuard()
    client = SearchClient(
        tavily_fn=lambda q, r: [_sr("https://tavily.com/1", "tavily", r)],
        serper_fn=lambda q, r: [],
        ddg_fn=lambda q, r: [],
    )
    results, degraded = client.search_queries("cmo", ["q1"], budget=guard)
    assert len(results) == 1
    assert results[0].provider == "tavily"
    assert degraded == []
    assert guard.primary_search_calls == 1
    assert guard.search_retry_calls == 0
    assert guard.fallback_search_calls == 0


def test_search_client_retries_once_on_empty_tavily_without_consuming_primary_quota() -> None:
    guard = RunBudgetGuard()
    calls = {"n": 0}

    def flaky_tavily(q: str, r: str) -> list[SearchResult]:
        calls["n"] += 1
        if calls["n"] == 1:
            return []
        return [_sr("https://tavily.com/retry", "tavily", r)]

    client = SearchClient(
        tavily_fn=flaky_tavily,
        serper_fn=lambda q, r: [],
        ddg_fn=lambda q, r: [],
    )
    results, degraded = client.search_queries("cto", ["q1"], budget=guard)
    assert len(results) == 1
    assert degraded == []
    assert guard.primary_search_calls == 1
    assert guard.search_retry_calls == 1
    assert guard.fallback_search_calls == 0


def test_search_client_falls_back_to_serper_then_ddg() -> None:
    guard = RunBudgetGuard()
    client = SearchClient(
        tavily_fn=lambda q, r: [],
        serper_fn=lambda q, r: [_sr("https://serper.dev/1", "serper", r)],
        ddg_fn=lambda q, r: [],
        serper_enabled=True,
    )
    results, degraded = client.search_queries("cmo", ["q1"], budget=guard)
    assert len(results) == 1
    assert results[0].provider == "serper"
    assert degraded == []
    assert guard.primary_search_calls == 1
    assert guard.search_retry_calls == 1
    assert guard.fallback_search_calls == 1


def test_search_client_falls_back_to_ddg_when_serper_disabled_or_empty() -> None:
    guard = RunBudgetGuard()
    client = SearchClient(
        tavily_fn=lambda q, r: [],
        serper_fn=lambda q, r: [],
        ddg_fn=lambda q, r: [_sr("https://ddg.gg/1", "ddg", r)],
        serper_enabled=False,
    )
    results, degraded = client.search_queries("cto", ["q1"], budget=guard)
    assert len(results) == 1
    assert results[0].provider == "ddg"
    assert degraded == []
    assert guard.fallback_search_calls == 1


def test_search_client_degrades_gracefully_on_total_outage() -> None:
    guard = RunBudgetGuard()

    def boom(q: str, r: str) -> list[SearchResult]:
        raise RuntimeError("network down")

    client = SearchClient(
        tavily_fn=boom,
        serper_fn=boom,
        ddg_fn=boom,
        serper_enabled=True,
    )
    results, degraded = client.search_queries("cmo", ["q1"], budget=guard)
    assert results == []
    assert "tavily" in degraded


def test_search_client_simulated_degrade_flag_skips_external_search() -> None:
    guard = RunBudgetGuard()
    called = {"n": 0}

    def should_not_run(q: str, r: str) -> list[SearchResult]:
        called["n"] += 1
        return []

    client = SearchClient(tavily_fn=should_not_run, serper_fn=should_not_run, ddg_fn=should_not_run)
    results, degraded = client.search_queries("cmo", ["q1"], budget=guard, degrade_search=True)
    assert results == []
    assert degraded == ["tavily"]
    assert called["n"] == 0


def test_search_client_enforces_cto_1_and_cmo_3_query_caps() -> None:
    guard = RunBudgetGuard()
    client = SearchClient(
        tavily_fn=lambda q, r: [_sr(f"https://example.com/{q}", "tavily", r)],
        serper_fn=lambda q, r: [],
        ddg_fn=lambda q, r: [],
    )
    cto_res, _ = client.search_queries("cto", ["q1", "q2"], budget=guard)
    cmo_res, _ = client.search_queries("cmo", ["m1", "m2", "m3", "m4"], budget=guard)
    assert len(cto_res) == 1
    assert len(cmo_res) == 3
    assert guard.primary_search_calls == 4

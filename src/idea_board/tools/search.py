"""External search adapter with Tavily primary, 1 retry, Serper/DDG fallback, and graceful degradation."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

import httpx

from idea_board.config import SERPER_API_URL, Settings, get_settings
from idea_board.domain.models import SearchResult
from idea_board.llm.budget import BudgetExceededError, RunBudgetGuard

SearchFn = Callable[[str, Literal["cto", "cmo"]], list[SearchResult]]


class SearchClient:
    """Bounded external search adapter with retry, fallback, and zero-crash degradation."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        tavily_fn: SearchFn | None = None,
        serper_fn: SearchFn | None = None,
        ddg_fn: SearchFn | None = None,
        serper_enabled: bool | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._tavily_fn = tavily_fn or self._default_tavily
        self._serper_fn = serper_fn or self._default_serper
        self._ddg_fn = ddg_fn or self._default_ddg
        self._serper_enabled = (
            serper_enabled
            if serper_enabled is not None
            else bool(self._settings.serper_api_key)
        )

    def _default_tavily(
        self, query: str, role: Literal["cto", "cmo"]
    ) -> list[SearchResult]:
        if not self._settings.tavily_api_key:
            return []
        from tavily import TavilyClient

        client = TavilyClient(api_key=self._settings.tavily_api_key)
        response = client.search(query=query, search_depth="basic", max_results=4, timeout=15)
        items = response.get("results", []) if isinstance(response, dict) else []
        return [
            SearchResult(
                query=query,
                url=str(item.get("url", "")).strip(),
                title=str(item.get("title", "")).strip() or "Untitled",
                snippet=str(item.get("content", "")).strip() or "",
                provider="tavily",
                role=role,
            )
            for item in items
            if item.get("url")
        ]

    def _default_serper(
        self, query: str, role: Literal["cto", "cmo"]
    ) -> list[SearchResult]:
        if not self._settings.serper_api_key:
            return []
        resp = httpx.post(
            SERPER_API_URL,
            headers={
                "X-API-KEY": self._settings.serper_api_key,
                "Content-Type": "application/json",
            },
            json={"q": query, "num": 4},
            timeout=10.0,
        )
        resp.raise_for_status()
        data = resp.json()
        organic = data.get("organic", []) if isinstance(data, dict) else []
        return [
            SearchResult(
                query=query,
                url=str(item.get("link", "")).strip(),
                title=str(item.get("title", "")).strip() or "Untitled",
                snippet=str(item.get("snippet", "")).strip() or "",
                provider="serper",
                role=role,
            )
            for item in organic
            if item.get("link")
        ]

    def _default_ddg(self, query: str, role: Literal["cto", "cmo"]) -> list[SearchResult]:
        from ddgs import DDGS

        with DDGS() as ddgs:
            items = list(ddgs.text(query, max_results=4))
        return [
            SearchResult(
                query=query,
                url=str(item.get("href", "")).strip(),
                title=str(item.get("title", "")).strip() or "Untitled",
                snippet=str(item.get("body", "")).strip() or "",
                provider="ddg",
                role=role,
            )
            for item in items
            if item.get("href")
        ]

    @staticmethod
    def _safe_call(
        fn: SearchFn, query: str, role: Literal["cto", "cmo"]
    ) -> list[SearchResult]:
        try:
            return fn(query, role) or []
        except Exception:
            return []

    def search_queries(
        self,
        role: Literal["cto", "cmo"],
        queries: list[str],
        *,
        budget: RunBudgetGuard,
        degrade_search: bool = False,
    ) -> tuple[list[SearchResult], list[str]]:
        """Execute bounded queries with 1 retry, Serper/DDG fallback, and zero-crash degradation."""
        if degrade_search:
            return [], ["tavily"]

        all_results: list[SearchResult] = []
        degraded_tools: list[str] = []

        for raw_query in queries:
            query = raw_query.strip()
            if not query:
                continue
            try:
                budget.record_primary_search(role)
            except BudgetExceededError:
                break

            results = self._safe_call(self._tavily_fn, query, role)
            if results:
                all_results.extend(results)
                continue

            # Retry primary once without consuming primary quota
            try:
                budget.record_search_retry()
                results = self._safe_call(self._tavily_fn, query, role)
                if results:
                    all_results.extend(results)
                    continue
            except BudgetExceededError:
                pass

            # Fallback to Serper (if configured) then DuckDuckGo
            fallback_results: list[SearchResult] = []
            try:
                budget.record_fallback_search()
                if self._serper_enabled:
                    fallback_results = self._safe_call(self._serper_fn, query, role)
                if not fallback_results:
                    fallback_results = self._safe_call(self._ddg_fn, query, role)
            except BudgetExceededError:
                fallback_results = []

            if fallback_results:
                all_results.extend(fallback_results)
            elif "tavily" not in degraded_tools:
                degraded_tools.append("tavily")

        return all_results, degraded_tools

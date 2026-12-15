"""Thread-safe RunBudgetGuard enforcing hard per-run caps and Judge/CEO reservations."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Literal

from idea_board.config import (
    MAX_CMO_SEARCHES,
    MAX_CONCURRENT_LLM_CALLS,
    MAX_CTO_SEARCHES,
    MAX_FALLBACK_SEARCHES,
    MAX_LLM_CALLS,
    MAX_NODE_TIMEOUT_SECONDS,
    MAX_PRIMARY_SEARCHES,
    MAX_SEARCH_RETRIES,
    MAX_TOTAL_RUNTIME_SECONDS,
    MIN_DEBATE_TIME_HEADROOM_SECONDS,
    RESERVED_JUDGE_CEO_CALLS,
    RESERVED_JUDGE_CEO_SECONDS,
)


class BudgetExceededError(RuntimeError):
    """Raised when a run exceeds its LLM call, search, or runtime budget."""


class NodeTimeoutError(TimeoutError):
    """Raised when a single graph stage exceeds MAX_NODE_TIMEOUT_SECONDS."""


class RunBudgetGuard:
    """Thread-safe per-run budget, concurrency, and timeout guard."""

    def __init__(
        self,
        *,
        max_llm_calls: int = MAX_LLM_CALLS,
        max_primary_searches: int = MAX_PRIMARY_SEARCHES,
        max_cmo_searches: int = MAX_CMO_SEARCHES,
        max_cto_searches: int = MAX_CTO_SEARCHES,
        max_search_retries: int = MAX_SEARCH_RETRIES,
        max_fallback_searches: int = MAX_FALLBACK_SEARCHES,
        max_total_seconds: float = MAX_TOTAL_RUNTIME_SECONDS,
        max_node_seconds: float = MAX_NODE_TIMEOUT_SECONDS,
        reserved_calls: int = RESERVED_JUDGE_CEO_CALLS,
        reserved_seconds: float = RESERVED_JUDGE_CEO_SECONDS,
        min_debate_seconds: float = MIN_DEBATE_TIME_HEADROOM_SECONDS,
        max_concurrent_llm: int = MAX_CONCURRENT_LLM_CALLS,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._lock = threading.Lock()
        self._semaphore = threading.Semaphore(max_concurrent_llm)
        self._clock = clock
        self._sleeper = sleeper
        self._start_time = clock()

        self.max_llm_calls = max_llm_calls
        self.max_primary_searches = max_primary_searches
        self.max_cmo_searches = max_cmo_searches
        self.max_cto_searches = max_cto_searches
        self.max_search_retries = max_search_retries
        self.max_fallback_searches = max_fallback_searches
        self.max_total_seconds = max_total_seconds
        self.max_node_seconds = max_node_seconds
        self.reserved_calls = reserved_calls
        self.reserved_seconds = reserved_seconds
        self.min_debate_seconds = min_debate_seconds

        self._llm_calls_used = 0
        self._cmo_searches = 0
        self._cto_searches = 0
        self._search_retry_calls = 0
        self._fallback_search_calls = 0

    @property
    def elapsed_seconds(self) -> float:
        return max(0.0, self._clock() - self._start_time)

    @property
    def remaining_seconds(self) -> float:
        return max(0.0, self.max_total_seconds - self.elapsed_seconds)

    @property
    def llm_calls_used(self) -> int:
        with self._lock:
            return self._llm_calls_used

    @property
    def remaining_calls(self) -> int:
        with self._lock:
            return max(0, self.max_llm_calls - self._llm_calls_used)

    @property
    def primary_search_calls(self) -> int:
        with self._lock:
            return self._cmo_searches + self._cto_searches

    @property
    def search_retry_calls(self) -> int:
        with self._lock:
            return self._search_retry_calls

    @property
    def fallback_search_calls(self) -> int:
        with self._lock:
            return self._fallback_search_calls

    def start_node(self) -> float:
        """Return monotonic timestamp for node-level timeout tracking."""
        return self._clock()

    def remaining_node_seconds(self, node_start: float) -> float:
        """Return remaining seconds before the per-node timeout."""
        return max(0.0, self.max_node_seconds - max(0.0, self._clock() - node_start))

    def check_node_timeout(self, node_start: float, node_name: str) -> None:
        """Raise NodeTimeoutError if node elapsed time exceeds per-node cap."""
        elapsed = self._clock() - node_start
        if elapsed > self.max_node_seconds:
            raise NodeTimeoutError(
                f"Stage '{node_name}' exceeded {self.max_node_seconds:.1f}s timeout "
                f"({elapsed:.2f}s)."
            )

    def check_total_timeout(self) -> None:
        """Raise BudgetExceededError if total run elapsed time exceeds max_total_seconds."""
        if self.elapsed_seconds > self.max_total_seconds:
            raise BudgetExceededError(
                f"Run exceeded {self.max_total_seconds:.1f}s total runtime cap "
                f"({self.elapsed_seconds:.2f}s)."
            )

    def can_spend_unreserved(self, calls: int = 1) -> bool:
        """Return True iff unreserved call and wall-clock headroom remain."""
        with self._lock:
            calls_ok = (self.max_llm_calls - self._llm_calls_used - self.reserved_calls) >= calls
        time_ok = (self.remaining_seconds - self.reserved_seconds) > 0.0
        return calls_ok and time_ok

    def can_admit_debate(self, needed_debate_calls: int) -> bool:
        """Check upfront Wave 4 admission against reserved Judge/CEO budget."""
        with self._lock:
            unreserved_calls = self.max_llm_calls - self._llm_calls_used - self.reserved_calls
        unreserved_seconds = self.remaining_seconds - self.reserved_seconds
        return (
            unreserved_calls >= needed_debate_calls
            and unreserved_seconds >= self.min_debate_seconds
        )

    def record_llm_call(self, *, reserved: bool = False) -> None:
        """Consume one LLM call slot or raise BudgetExceededError."""
        with self._lock:
            rem_seconds = self.max_total_seconds - max(0.0, self._clock() - self._start_time)
            if rem_seconds <= 0.0:
                raise BudgetExceededError("Total 180s run timeout exceeded.")
            if not reserved and (rem_seconds - self.reserved_seconds) <= 0.0:
                raise BudgetExceededError(
                    "Reserved 60s Judge/CEO time headroom cannot be consumed by unreserved stage."
                )
            if self._llm_calls_used >= self.max_llm_calls:
                raise BudgetExceededError(
                    f"Hard LLM call cap ({self.max_llm_calls}) exceeded."
                )
            if not reserved and (self.max_llm_calls - self._llm_calls_used) <= self.reserved_calls:
                raise BudgetExceededError(
                    "Reserved Judge/CEO LLM call budget cannot be consumed by unreserved stage."
                )
            self._llm_calls_used += 1

    def record_primary_search(self, role: Literal["cto", "cmo"]) -> None:
        """Consume one primary Tavily search slot partitioned strictly by role."""
        with self._lock:
            total = self._cmo_searches + self._cto_searches
            if total >= self.max_primary_searches:
                raise BudgetExceededError(
                    f"Primary search cap ({self.max_primary_searches}) exceeded."
                )
            if role == "cto":
                if self._cto_searches >= self.max_cto_searches:
                    raise BudgetExceededError(
                        f"CTO primary search cap ({self.max_cto_searches}) exceeded."
                    )
                self._cto_searches += 1
            elif role == "cmo":
                if self._cmo_searches >= self.max_cmo_searches:
                    raise BudgetExceededError(
                        f"CMO primary search cap ({self.max_cmo_searches}) exceeded."
                    )
                self._cmo_searches += 1
            else:
                raise ValueError(f"Unsupported search role: {role}")

    def record_search_retry(self) -> None:
        """Record one search retry attempt (separate from primary search quota)."""
        with self._lock:
            if self._search_retry_calls >= self.max_search_retries:
                raise BudgetExceededError(
                    f"Search retry cap ({self.max_search_retries}) exceeded."
                )
            self._search_retry_calls += 1

    def record_fallback_search(self) -> None:
        """Record one fallback search attempt (separate from primary search quota)."""
        with self._lock:
            if self._fallback_search_calls >= self.max_fallback_searches:
                raise BudgetExceededError(
                    f"Fallback search cap ({self.max_fallback_searches}) exceeded."
                )
            self._fallback_search_calls += 1

    def sleep_backoff(self, attempt: int, base_seconds: float = 0.5) -> float:
        """Sleep exponential backoff delay on 429 rate limits and return delay."""
        delay = min(8.0, base_seconds * (2**attempt))
        self._sleeper(delay)
        return delay

    @contextmanager
    def llm_slot(self) -> Iterator[None]:
        """Acquire concurrency semaphore (max 2 concurrent LLM calls)."""
        self._semaphore.acquire()
        try:
            yield
        finally:
            self._semaphore.release()

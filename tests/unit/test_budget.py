"""Offline unit tests for RunBudgetGuard hard caps, reservations, and debate admission."""

from __future__ import annotations

import threading
import time

import pytest

from idea_board.llm.budget import BudgetExceededError, NodeTimeoutError, RunBudgetGuard


class FakeClock:
    def __init__(self, initial: float = 0.0) -> None:
        self.now = initial

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_budget_guard_allows_up_to_14_llm_calls_with_reserved_last_two() -> None:
    guard = RunBudgetGuard(clock=FakeClock())
    for _ in range(12):
        guard.record_llm_call(reserved=False)
    for _ in range(2):
        guard.record_llm_call(reserved=True)
    assert guard.llm_calls_used == 14
    assert guard.remaining_calls == 0


def test_budget_guard_rejects_15th_llm_call() -> None:
    guard = RunBudgetGuard(clock=FakeClock())
    for _ in range(12):
        guard.record_llm_call(reserved=False)
    for _ in range(2):
        guard.record_llm_call(reserved=True)
    with pytest.raises(BudgetExceededError):
        guard.record_llm_call(reserved=True)


def test_budget_guard_protects_reserved_calls_from_unreserved_nodes() -> None:
    guard = RunBudgetGuard(clock=FakeClock())
    for _ in range(12):
        guard.record_llm_call(reserved=False)
    with pytest.raises(BudgetExceededError):
        guard.record_llm_call(reserved=False)
    assert guard.remaining_calls == 2


def test_budget_guard_protects_reserved_60s_time_from_unreserved_nodes() -> None:
    clock = FakeClock(0.0)
    guard = RunBudgetGuard(clock=clock)
    clock.advance(120.0)  # remaining_seconds == 60.0
    assert not guard.can_spend_unreserved(calls=1)
    with pytest.raises(BudgetExceededError):
        guard.record_llm_call(reserved=False)
    # Reserved Judge/CEO call still succeeds
    guard.record_llm_call(reserved=True)
    assert guard.llm_calls_used == 1


def test_budget_guard_rejects_any_call_after_180s_total_runtime() -> None:
    clock = FakeClock(0.0)
    guard = RunBudgetGuard(clock=clock)
    clock.advance(180.1)
    with pytest.raises(BudgetExceededError):
        guard.record_llm_call(reserved=True)


def test_budget_guard_enforces_40s_node_timeout() -> None:
    clock = FakeClock(0.0)
    guard = RunBudgetGuard(clock=clock)
    node_start = guard.start_node()
    clock.advance(40.1)
    with pytest.raises(NodeTimeoutError):
        guard.check_node_timeout(node_start, "cto_node")


def test_budget_guard_enforces_strict_cmo_3_and_cto_1_primary_search_caps() -> None:
    guard = RunBudgetGuard(clock=FakeClock())
    guard.record_primary_search("cto")
    with pytest.raises(BudgetExceededError):
        guard.record_primary_search("cto")

    guard.record_primary_search("cmo")
    guard.record_primary_search("cmo")
    guard.record_primary_search("cmo")
    with pytest.raises(BudgetExceededError):
        guard.record_primary_search("cmo")
    assert guard.primary_search_calls == 4


def test_search_retries_and_fallbacks_do_not_consume_primary_quota() -> None:
    guard = RunBudgetGuard(clock=FakeClock())
    for _ in range(4):
        guard.record_search_retry()
        guard.record_fallback_search()
    assert guard.search_retry_calls == 4
    assert guard.fallback_search_calls == 4
    assert guard.primary_search_calls == 0

    with pytest.raises(BudgetExceededError):
        guard.record_search_retry()
    with pytest.raises(BudgetExceededError):
        guard.record_fallback_search()

    # Primary searches still have full quota
    guard.record_primary_search("cto")
    guard.record_primary_search("cmo")
    assert guard.primary_search_calls == 2


def test_upfront_debate_admission_boundary_passes() -> None:
    clock = FakeClock(0.0)
    guard = RunBudgetGuard(clock=clock)
    # Use 9 calls -> remaining_calls == 5 -> remaining_calls - 2 == 3 >= 3
    for _ in range(9):
        guard.record_llm_call(reserved=False)
    clock.advance(90.0)  # remaining_seconds == 90.0 -> 90 - 60 == 30 >= 30
    assert guard.can_admit_debate(needed_debate_calls=3) is True


def test_upfront_debate_admission_fails_when_calls_short() -> None:
    clock = FakeClock(0.0)
    guard = RunBudgetGuard(clock=clock)
    for _ in range(10):
        guard.record_llm_call(reserved=False)
    assert guard.can_admit_debate(needed_debate_calls=3) is False


def test_upfront_debate_admission_fails_when_time_short() -> None:
    clock = FakeClock(0.0)
    guard = RunBudgetGuard(clock=clock)
    clock.advance(90.1)  # remaining_seconds == 89.9 -> 89.9 - 60 == 29.9 < 30
    assert guard.can_admit_debate(needed_debate_calls=1) is False


def test_concurrency_semaphore_caps_at_2() -> None:
    guard = RunBudgetGuard(clock=FakeClock())
    active = 0
    max_seen = 0
    lock = threading.Lock()

    def worker() -> None:
        nonlocal active, max_seen
        with guard.llm_slot():
            with lock:
                active += 1
                max_seen = max(max_seen, active)
            time.sleep(0.01)
            with lock:
                active -= 1

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert max_seen <= 2


def test_exponential_backoff_uses_sleeper_on_429() -> None:
    sleeps: list[float] = []
    guard = RunBudgetGuard(clock=FakeClock(), sleeper=sleeps.append)
    delay_0 = guard.sleep_backoff(0)
    delay_1 = guard.sleep_backoff(1)
    assert delay_1 > delay_0
    assert sleeps == [delay_0, delay_1]

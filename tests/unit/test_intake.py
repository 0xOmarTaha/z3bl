"""Offline unit tests for IdeaBrief intake validation and RunMetrics."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from idea_board.domain.models import (
    BusinessType,
    NodeExecutionEvent,
    RunMetrics,
    validate_idea_brief,
)


def _valid_raw_brief(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "business_type": BusinessType.B2B_SAAS.value,
        "problem": "Small accounting firms spend 8 hours weekly reconciling receipts.",
        "target_customer": "Independent bookkeeping practices with 2 to 15 staff.",
        "monetization_model": "Tiered monthly SaaS subscription starting at $49 per seat.",
        "rough_budget_usd": 0,
        "rough_timeline_months": 6,
    }
    base.update(overrides)
    return base


def test_validate_idea_brief_accepts_zero_budget() -> None:
    brief, errors = validate_idea_brief(_valid_raw_brief(rough_budget_usd=0))
    assert errors == {}
    assert brief is not None
    assert brief.rough_budget_usd == 0.0


def test_validate_idea_brief_strips_prose_whitespace() -> None:
    brief, errors = validate_idea_brief(
        _valid_raw_brief(problem="   " + ("x" * 20) + "   ")
    )
    assert errors == {}
    assert brief is not None
    assert brief.problem == "x" * 20


@pytest.mark.parametrize(
    "business_type",
    [
        BusinessType.B2B_SAAS.value,
        BusinessType.CONSUMER_APP.value,
        BusinessType.MARKETPLACE.value,
        BusinessType.DEV_TOOL.value,
        BusinessType.OTHER_DIGITAL.value,
    ],
)
def test_validate_idea_brief_accepts_all_business_types(business_type: str) -> None:
    brief, errors = validate_idea_brief(_valid_raw_brief(business_type=business_type))
    assert errors == {}
    assert brief is not None
    assert brief.business_type.value == business_type


def test_validate_idea_brief_accepts_upper_boundaries() -> None:
    brief, errors = validate_idea_brief(
        _valid_raw_brief(rough_budget_usd=100_000_000.0, rough_timeline_months=120)
    )
    assert errors == {}
    assert brief is not None
    assert brief.rough_budget_usd == 100_000_000.0
    assert brief.rough_timeline_months == 120


def test_validate_idea_brief_accepts_min_timeline_boundary() -> None:
    brief, errors = validate_idea_brief(_valid_raw_brief(rough_timeline_months=1))
    assert errors == {}
    assert brief is not None
    assert brief.rough_timeline_months == 1


def test_idea_brief_is_immutable() -> None:
    brief, _ = validate_idea_brief(_valid_raw_brief())
    assert brief is not None
    with pytest.raises(ValidationError):
        brief.rough_budget_usd = 500.0  # type: ignore[misc]


@pytest.mark.parametrize("field", ["problem", "target_customer", "monetization_model"])
def test_validate_idea_brief_rejects_short_prose(field: str) -> None:
    brief, errors = validate_idea_brief(_valid_raw_brief(**{field: "x" * 19}))
    assert brief is None
    assert field in errors


@pytest.mark.parametrize("field", ["problem", "target_customer", "monetization_model"])
def test_validate_idea_brief_rejects_whitespace_only_prose(field: str) -> None:
    brief, errors = validate_idea_brief(_valid_raw_brief(**{field: " " * 30}))
    assert brief is None
    assert field in errors


def test_validate_idea_brief_rejects_negative_budget() -> None:
    brief, errors = validate_idea_brief(_valid_raw_brief(rough_budget_usd=-0.01))
    assert brief is None
    assert "rough_budget_usd" in errors


@pytest.mark.parametrize("bad_budget", [math.nan, math.inf, -math.inf])
def test_validate_idea_brief_rejects_non_finite_budget(bad_budget: float) -> None:
    brief, errors = validate_idea_brief(_valid_raw_brief(rough_budget_usd=bad_budget))
    assert brief is None
    assert "rough_budget_usd" in errors


def test_validate_idea_brief_rejects_budget_above_upper_bound() -> None:
    brief, errors = validate_idea_brief(_valid_raw_brief(rough_budget_usd=100_000_000.01))
    assert brief is None
    assert "rough_budget_usd" in errors


@pytest.mark.parametrize("bad_bool", [True, False])
def test_validate_idea_brief_rejects_boolean_budget(bad_bool: bool) -> None:
    brief, errors = validate_idea_brief(_valid_raw_brief(rough_budget_usd=bad_bool))
    assert brief is None
    assert "rough_budget_usd" in errors


@pytest.mark.parametrize("bad_bool", [True, False])
def test_validate_idea_brief_rejects_boolean_timeline(bad_bool: bool) -> None:
    brief, errors = validate_idea_brief(_valid_raw_brief(rough_timeline_months=bad_bool))
    assert brief is None
    assert "rough_timeline_months" in errors


@pytest.mark.parametrize("bad_timeline", [0, -1, 121, 2.5])
def test_validate_idea_brief_rejects_invalid_timeline(bad_timeline: object) -> None:
    brief, errors = validate_idea_brief(
        _valid_raw_brief(rough_timeline_months=bad_timeline)
    )
    assert brief is None
    assert "rough_timeline_months" in errors


def test_validate_idea_brief_rejects_unknown_business_type() -> None:
    brief, errors = validate_idea_brief(_valid_raw_brief(business_type="Crypto"))
    assert brief is None
    assert "business_type" in errors


def test_validate_idea_brief_reports_all_failing_fields_together() -> None:
    brief, errors = validate_idea_brief(
        {
            "business_type": "Invalid",
            "problem": "too short",
            "target_customer": "   ",
            "monetization_model": "",
            "rough_budget_usd": -5,
            "rough_timeline_months": 2.5,
        }
    )
    assert brief is None
    assert set(errors.keys()) == {
        "business_type",
        "problem",
        "target_customer",
        "monetization_model",
        "rough_budget_usd",
        "rough_timeline_months",
    }


def test_run_metrics_from_events_aggregates_deterministically() -> None:
    events = [
        NodeExecutionEvent(
            node_name="cto_node",
            wave="wave_1",
            llm_calls=2,
            search_calls=1,
            search_retry_calls=1,
            fallback_search_calls=0,
            latency_seconds=1.5,
            hallucinated_citations_caught=1,
            status="OK",
        ),
        NodeExecutionEvent(
            node_name="cmo_node",
            wave="wave_1",
            llm_calls=2,
            search_calls=3,
            search_retry_calls=0,
            fallback_search_calls=1,
            latency_seconds=2.25,
            hallucinated_citations_caught=2,
            status="DEGRADED",
        ),
    ]
    metrics = RunMetrics.from_events(
        node_events=events,
        degraded_tools=["tavily"],
        debate_round=1,
    )
    assert metrics.total_llm_calls == 4
    assert metrics.total_search_calls == 4
    assert metrics.search_retry_calls == 1
    assert metrics.fallback_search_calls == 1
    assert metrics.total_latency_seconds == pytest.approx(3.75)
    assert metrics.hallucinated_citations_caught == 3
    assert metrics.degraded_tools == ["tavily"]
    assert metrics.debate_rounds_executed == 1

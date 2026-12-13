"""Offline unit tests for Streamlit Founder UI view-model helpers."""

from __future__ import annotations

import json
from pathlib import Path

from idea_board.config import URL_CHECK_DISCLOSURE
from idea_board.domain.cfo_engine import compute_financial_model
from idea_board.domain.models import (
    Blocker,
    BlockerCategory,
    BusinessType,
    Claim,
    CriticReview,
    FinalDecision,
    IdeaBrief,
    InputProvenance,
    NodeExecutionEvent,
    Veto,
)
from idea_board.ui.app import build_decision_view_model, load_comparative_demo_summary


def _brief(budget: float = 0.0) -> IdeaBrief:
    return IdeaBrief(
        business_type=BusinessType.B2B_SAAS,
        problem="Automated invoice reconciliation for small accounting practices.",
        target_customer="Independent bookkeeping practices with 2 to 15 staff.",
        monetization_model="Tiered monthly SaaS subscription starting at $49 per seat.",
        rough_budget_usd=budget,
        rough_timeline_months=6,
    )


def test_view_model_shows_defaulted_badges_zero_budget_funding_and_disclosure() -> None:
    brief = _brief(budget=0.0)
    fm = compute_financial_model(brief, {})
    decision = FinalDecision(
        status="COMPLETED",
        score=72.0,
        base_verdict="GO",
        final_verdict="GO",
        defaulted_inputs_to_validate=fm.defaulted_input_names,
        executive_summary="Solid concept.",
        unblock_or_kill_criteria=["Close 5 pilots."],
    )
    vm = build_decision_view_model(
        {
            "brief": brief,
            "financial_model": fm,
            "final_decision": decision,
            "degraded_tools": [],
            "debate_not_completed": False,
            "critic_review": CriticReview(),
            "node_events": [],
            "run_status": "COMPLETED",
            "failed_stage": None,
        }
    )
    assert vm["is_incomplete"] is False
    assert vm["assumption_ratio_pct"] == 100
    assert all(row["badge"] == "[DEFAULTED]" for row in vm["financial_rows"])
    assert vm["show_required_funding_callout"] is True
    assert vm["required_funding_usd"] == fm.required_funding_usd
    assert vm["url_check_disclosure"] == URL_CHECK_DISCLOSURE


def test_view_model_surfaces_degraded_grounding_and_debate_not_completed_banners() -> None:
    brief = _brief(budget=5000.0)
    fm = compute_financial_model(brief, {})
    review = CriticReview(
        vetoes=[
            Veto(
                veto_id="v1",
                blocker=Blocker(
                    category=BlockerCategory.ENTRENCHED_FREE_INCUMBENT,
                    target_role="cmo",
                    description="Free incumbent exists",
                ),
                status="STANDING",
            )
        ]
    )
    decision = FinalDecision(
        status="COMPLETED",
        score=75.0,
        base_verdict="GO",
        final_verdict="PIVOT",
        veto_capped=True,
        veto_cap_reasons=["[Entrenched Free Incumbent] Free incumbent exists"],
        defaulted_inputs_to_validate=fm.defaulted_input_names,
    )
    vm = build_decision_view_model(
        {
            "brief": brief,
            "financial_model": fm,
            "final_decision": decision,
            "degraded_tools": ["tavily"],
            "debate_not_completed": True,
            "critic_review": review,
            "node_events": [],
            "run_status": "COMPLETED",
            "failed_stage": None,
        }
    )
    assert vm["degraded_banner"] is not None
    assert "tavily" in vm["degraded_banner"]
    assert vm["debate_not_completed_banner"] is not None
    assert vm["veto_cap_badge"] == "GO -> PIVOT (Veto-Capped)"
    assert len(vm["standing_vetoes"]) == 1


def test_view_model_includes_debate_round_trace_when_rebuttals_or_vetoes_exist() -> None:
    from idea_board.domain.models import SpecialistReport

    brief = _brief(budget=5000.0)
    fm = compute_financial_model(brief, {})
    review = CriticReview(
        vetoes=[
            Veto(
                veto_id="v1",
                blocker=Blocker(
                    category=BlockerCategory.UNJUSTIFIED_CRITICAL_ASSUMPTION,
                    target_role="cmo",
                    description="CAC proxy missing",
                ),
                status="RESOLVED",
                resolution_note="Proxy added.",
            )
        ]
    )
    vm = build_decision_view_model(
        {
            "brief": brief,
            "financial_model": fm,
            "final_decision": FinalDecision(status="COMPLETED", score=72.0, base_verdict="GO", final_verdict="GO"),
            "degraded_tools": [],
            "debate_not_completed": False,
            "debate_round": 1,
            "cto_report": SpecialistReport(role="cto", summary="s", rebuttal_note="Build verified."),
            "cmo_report": SpecialistReport(role="cmo", summary="s", rebuttal_note="CAC proxy cited."),
            "critic_review": review,
            "node_events": [],
            "run_status": "COMPLETED",
            "failed_stage": None,
        }
    )
    assert len(vm["debate_trace"]) == 3
    assert any("Build verified." in item for item in vm["debate_trace"])
    assert any("RESOLVED" in item for item in vm["debate_trace"])


def test_view_model_omits_score_and_verdict_on_incomplete_run() -> None:
    vm = build_decision_view_model(
        {
            "brief": _brief(),
            "run_status": "INCOMPLETE",
            "failed_stage": "cfo_node",
            "node_events": [
                NodeExecutionEvent(node_name="cto_node", wave="wave_1", status="OK"),
                NodeExecutionEvent(node_name="cmo_node", wave="wave_1", status="OK"),
                NodeExecutionEvent(
                    node_name="cfo_node",
                    wave="wave_2",
                    status="FAILED",
                    error_detail="Stage 'cfo_node' timed out across providers.",
                ),
            ],
            "final_decision": FinalDecision(status="INCOMPLETE", score=None, final_verdict=None),
            "degraded_tools": [],
            "debate_not_completed": False,
        }
    )
    assert vm["is_incomplete"] is True
    assert vm["score"] is None
    assert vm["final_verdict"] is None
    assert vm["completed_stages"] == ["cto_node", "cmo_node"]
    assert vm["failed_stage"] == "cfo_node"
    assert vm["failure_reason"] == "Stage 'cfo_node' timed out across providers."


def test_load_comparative_demo_summary_reads_reveal_key(tmp_path: Path) -> None:
    payload = {
        "framing": "Structured comparative demonstration, not statistical proof.",
        "assignments": [{"idea_id": "idea_01", "System A": "board", "System B": "baseline"}],
    }
    (tmp_path / "reveal_key.json").write_text(json.dumps(payload), encoding="utf-8")
    loaded = load_comparative_demo_summary(tmp_path)
    assert loaded is not None
    assert len(loaded["assignments"]) == 1
    assert load_comparative_demo_summary(tmp_path / "missing") is None


def test_view_model_includes_scenarios_rubric_and_defaulted_inputs_without_standing_veto() -> None:
    from idea_board.domain.models import DimensionScore, JudgeRubricOutput

    brief = _brief(budget=2500.0)
    fm = compute_financial_model(brief, {})
    judge = JudgeRubricOutput(
        market_demand=DimensionScore(score=75, band="Viable with Gaps (51-75)", rationale="Demand"),
        unit_economics=DimensionScore(score=70, band="Viable with Gaps (51-75)", rationale="Unit econ"),
        technical_feasibility=DimensionScore(score=85, band="Strong (76-100)", rationale="Feasible"),
        risk_defensibility=DimensionScore(score=72, band="Viable with Gaps (51-75)", rationale="Risk"),
    )
    decision = FinalDecision(
        status="COMPLETED",
        score=75.0,
        base_verdict="GO",
        final_verdict="GO",
        veto_capped=False,
        defaulted_inputs_to_validate=fm.defaulted_input_names,
    )
    vm = build_decision_view_model(
        {
            "brief": brief,
            "financial_model": fm,
            "judge_scores": judge,
            "final_decision": decision,
            "degraded_tools": [],
            "debate_not_completed": False,
            "critic_review": CriticReview(),
            "node_events": [],
            "run_status": "COMPLETED",
            "failed_stage": None,
        }
    )
    assert [r["scenario"] for r in vm["scenario_rows"]] == ["Worst", "Base", "Best"]
    assert vm["scenario_rows"][1]["ltv_usd"] == fm.base.ltv_usd
    assert len(vm["rubric_rows"]) == 4
    assert vm["rubric_rows"][0]["dimension"] == "Market & Demand"
    assert vm["rubric_rows"][0]["weight"] == "30%"
    assert vm["standing_vetoes"] == []
    assert vm["show_defaulted_inputs_validation"] is True

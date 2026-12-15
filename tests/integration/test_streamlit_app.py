"""In-process AppTest integration tests for the Streamlit Founder UI."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from idea_board.domain.cfo_engine import compute_financial_model
from idea_board.domain.models import (
    BusinessType,
    Claim,
    CriticReview,
    DimensionScore,
    FinalDecision,
    IdeaBrief,
    JudgeRubricOutput,
    NodeExecutionEvent,
    SpecialistReport,
)
from idea_board.graph.state import WaveUpdateEvent


APP_PATH = Path(__file__).resolve().parents[2] / "src" / "idea_board" / "ui" / "app.py"


def _sample_brief() -> IdeaBrief:
    return IdeaBrief(
        business_type=BusinessType.B2B_SAAS,
        problem="Automated invoice reconciliation for small accounting practices.",
        target_customer="Independent bookkeeping practices with 2 to 15 staff.",
        monetization_model="Tiered monthly SaaS subscription starting at $49 per seat.",
        rough_budget_usd=0.0,
        rough_timeline_months=6,
    )


def test_app_initial_render_has_no_exceptions() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=10).run()
    assert not at.exception
    assert at.title[0].value == "Idea Evaluation Board"
    assert at.sidebar.toggle(key="degrade_search_toggle") is not None
    assert at.segmented_control(key="brief_business_type") is not None


def test_invalid_brief_blocks_execution_and_shows_field_errors() -> None:
    def _should_not_run(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("run_board_evaluation must not be called on invalid brief")

    with patch("idea_board.graph.workflow.run_board_evaluation", side_effect=_should_not_run):
        at = AppTest.from_file(APP_PATH, default_timeout=10).run()
        at.text_area(key="brief_problem").set_value("Too short")
        at.form_submit_button(key="run_evaluation_submit").click().run()

    assert not at.exception
    assert len(at.error) == 1


def test_sample_brief_load_and_clear_callbacks() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=10).run()
    assert at.text_area(key="brief_problem").value == ""

    at.sidebar.button(key="load_sample_btn").click().run()
    assert not at.exception
    assert len(at.text_area(key="brief_problem").value) >= 20

    at.sidebar.button(key="clear_form_btn").click().run()
    assert not at.exception
    assert at.text_area(key="brief_problem").value == ""


def test_completed_evaluation_renders_dashboard_and_persists_across_rerun() -> None:
    brief = _sample_brief()
    fm = compute_financial_model(brief, {})
    judge = JudgeRubricOutput(
        market_demand=DimensionScore(
            score=76, band="Strong (76-100)", rationale="Clear demand."
        ),
        unit_economics=DimensionScore(
            score=68, band="Viable with Gaps (51-75)", rationale="Needs validation."
        ),
        technical_feasibility=DimensionScore(
            score=84, band="Strong (76-100)", rationale="Standard stack."
        ),
        risk_defensibility=DimensionScore(
            score=70, band="Viable with Gaps (51-75)", rationale="Moderate moat."
        ),
    )
    decision = FinalDecision(
        status="COMPLETED",
        score=74.0,
        base_verdict="GO",
        final_verdict="GO",
        defaulted_inputs_to_validate=fm.defaulted_input_names,
        executive_summary="Promising B2B workflow automation.",
        unblock_or_kill_criteria=["Close 5 bookkeeping pilots in 60 days."],
    )
    final_state = {
        "brief": brief,
        "financial_model": fm,
        "judge_scores": judge,
        "final_decision": decision,
        "cto_report": SpecialistReport(
            role="cto",
            summary="Buildable with standard OCR + ledger APIs.",
            claims=[
                Claim(
                    statement="REST API integrations fit a 6-month build.",
                    evidence_type="ASSUMPTION",
                    confidence="HIGH",
                    rationale="Mature accounting APIs",
                )
            ],
        ),
        "cmo_report": SpecialistReport(
            role="cmo",
            summary="Strong pain point for small firms.",
            claims=[
                Claim(
                    statement="Bookkeeping firms value automated reconciliation.",
                    evidence_type="SOURCED",
                    source_url="https://example.com/report",
                    confidence="MEDIUM",
                )
            ],
        ),
        "cfo_report": SpecialistReport(
            role="cfo",
            summary="Defaulted unit economics require pilot pricing validation.",
            claims=fm.computed_claims,
        ),
        "critic_review": CriticReview(),
        "degraded_tools": [],
        "debate_not_completed": False,
        "node_events": [
            NodeExecutionEvent(
                node_name="ceo_node",
                wave="wave_5_decision",
                status="OK",
                llm_calls=1,
                search_calls=0,
                latency_seconds=1.1,
            )
        ],
        "run_status": "COMPLETED",
        "failed_stage": None,
    }
    mock_event = WaveUpdateEvent(
        wave="wave_5_decision",
        node_name="ceo_node",
        status="OK",
        elapsed_seconds=1.1,
        llm_calls_used=1,
        search_calls_used=0,
        state_snapshot=final_state,
    )

    with patch(
        "idea_board.graph.workflow.run_board_evaluation",
        return_value=iter([mock_event]),
    ):
        at = AppTest.from_file(APP_PATH, default_timeout=10).run()
        at.text_area(key="brief_problem").set_value(brief.problem)
        at.text_area(key="brief_target_customer").set_value(brief.target_customer)
        at.text_area(key="brief_monetization_model").set_value(brief.monetization_model)
        at.form_submit_button(key="run_evaluation_submit").click().run()

    assert not at.exception
    assert len(at.metric) == 4
    assert at.metric[0].value == "74.0/100"
    assert at.metric[1].value == "GO"
    assert len(at.echarts_chart) == 2
    assert len(at.dataframe) >= 4
    assert any("Citation check" in info.proto.icon or "searched" in info.value or "retrieved search results" in info.value for info in at.info)

    # Unrelated rerun preserves the rendered evaluation dashboard
    at.sidebar.toggle(key="degrade_search_toggle").set_value(True).run()
    assert not at.exception
    assert len(at.metric) == 4
    assert at.metric[0].value == "74.0/100"


def test_incomplete_run_omits_score_and_verdict() -> None:
    brief = _sample_brief()
    incomplete_state = {
        "brief": brief,
        "run_status": "INCOMPLETE",
        "failed_stage": "cfo_node",
        "node_events": [
            NodeExecutionEvent(node_name="cto_node", wave="wave_1", status="OK"),
            NodeExecutionEvent(
                node_name="cfo_node",
                wave="wave_2",
                status="FAILED",
                error_detail="Timed out.",
            ),
        ],
        "final_decision": FinalDecision(status="INCOMPLETE", score=None, final_verdict=None),
        "degraded_tools": [],
        "debate_not_completed": False,
    }
    mock_event = WaveUpdateEvent(
        wave="incomplete",
        node_name="incomplete_node",
        status="FAILED",
        elapsed_seconds=40.0,
        llm_calls_used=2,
        search_calls_used=1,
        state_snapshot=incomplete_state,
        error_detail="Timed out.",
    )

    with patch(
        "idea_board.graph.workflow.run_board_evaluation",
        return_value=iter([mock_event]),
    ):
        at = AppTest.from_file(APP_PATH, default_timeout=10).run()
        at.text_area(key="brief_problem").set_value(brief.problem)
        at.text_area(key="brief_target_customer").set_value(brief.target_customer)
        at.text_area(key="brief_monetization_model").set_value(brief.monetization_model)
        at.form_submit_button(key="run_evaluation_submit").click().run()

    assert not at.exception
    assert len(at.error) == 1
    assert len(at.metric) == 0


def test_comparative_demo_tab_switch() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=10).run()
    at.session_state["main_tabs"] = ":material/compare: Comparative demo summary"
    at.run()
    assert not at.exception
    assert len(at.info) >= 1 or len(at.metric) >= 1

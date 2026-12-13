"""Streamlit Founder interface for the Idea Evaluation Board."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from idea_board.config import URL_CHECK_DISCLOSURE, get_settings
from idea_board.domain.models import (
    BusinessType,
    FinancialModelOutput,
    InputProvenance,
    validate_idea_brief,
)
from idea_board.graph.workflow import run_board_evaluation


def build_decision_view_model(state: dict[str, Any]) -> dict[str, Any]:
    """Build a pure view-model dict from SharedState for deterministic UI rendering."""
    run_status = state.get("run_status", "RUNNING")
    decision = state.get("final_decision")
    fm: FinancialModelOutput | None = state.get("financial_model")
    brief = state.get("brief")
    review = state.get("critic_review")
    degraded_tools = list(dict.fromkeys(state.get("degraded_tools") or []))
    debate_not_completed = bool(state.get("debate_not_completed", False))
    node_events = state.get("node_events") or []

    completed_stages = [
        ev.node_name for ev in node_events if getattr(ev, "status", None) != "FAILED"
    ]
    is_incomplete = run_status == "INCOMPLETE" or (
        decision is not None and decision.status == "INCOMPLETE"
    )

    degraded_banner = (
        f"Degraded Grounding: external search unavailable ({', '.join(degraded_tools)}). "
        "Affected Claims were forced to ASSUMPTION (LOW)."
        if degraded_tools
        else None
    )
    debate_banner = (
        "Debate Not Completed: Wave 4 Debate Round was skipped or timed out under budget limits. "
        "Open Vetoes remain STANDING and Neutral Judge + CEO proceeded using reserved budget."
        if debate_not_completed
        else None
    )

    if is_incomplete:
        failed_stage = state.get("failed_stage")
        failure_reason = next(
            (
                ev.error_detail
                for ev in reversed(node_events)
                if getattr(ev, "status", None) == "FAILED"
                and getattr(ev, "error_detail", None)
                and (failed_stage is None or ev.node_name == failed_stage)
            ),
            None,
        )
        return {
            "is_incomplete": True,
            "failed_stage": failed_stage,
            "failure_reason": failure_reason,
            "completed_stages": completed_stages,
            "score": None,
            "final_verdict": None,
            "degraded_banner": degraded_banner,
            "debate_not_completed_banner": debate_banner,
            "url_check_disclosure": URL_CHECK_DISCLOSURE,
        }

    financial_rows: list[dict[str, Any]] = []
    scenario_rows: list[dict[str, Any]] = []
    if fm is not None:
        for inp in fm.inputs:
            badge = (
                "[DEFAULTED]"
                if inp.provenance == InputProvenance.DEFAULTED_ASSUMPTION
                else f"[{inp.provenance.value}]"
            )
            financial_rows.append(
                {
                    "name": inp.name,
                    "value": inp.value,
                    "provenance": inp.provenance.value,
                    "badge": badge,
                    "detail": inp.source_url or inp.rationale or "-",
                }
            )
        for scenario_key, sc in (
            ("Worst", fm.worst),
            ("Base", fm.base),
            ("Best", fm.best),
        ):
            scenario_rows.append(
                {
                    "scenario": scenario_key,
                    "monthly_revenue_usd": sc.monthly_revenue_usd,
                    "monthly_burn_usd": sc.monthly_burn_usd,
                    "runway_months": sc.runway_months,
                    "ltv_usd": sc.ltv_usd,
                    "ltv_cac_ratio": sc.ltv_cac_ratio,
                    "break_even_months": sc.break_even_months,
                    "unit_economics_positive": sc.unit_economics_positive,
                }
            )

    judge_scores = state.get("judge_scores")
    rubric_rows: list[dict[str, Any]] = []
    if judge_scores is not None:
        for label, weight, dim_key in (
            ("Market & Demand", "30%", "market_demand"),
            ("Unit Economics", "25%", "unit_economics"),
            ("Technical Feasibility", "20%", "technical_feasibility"),
            ("Risk & Defensibility", "25%", "risk_defensibility"),
        ):
            dim = getattr(judge_scores, dim_key)
            rubric_rows.append(
                {
                    "dimension": label,
                    "weight": weight,
                    "score": dim.score,
                    "band": dim.band,
                    "rationale": dim.rationale,
                }
            )

    standing_vetoes = (
        [v for v in review.vetoes if v.status == "STANDING"]
        if review is not None
        else []
    )
    veto_cap_badge = (
        f"{decision.base_verdict} -> {decision.final_verdict} (Veto-Capped)"
        if decision is not None and decision.veto_capped
        else None
    )

    debate_trace: list[str] = []
    for role_key, label in (
        ("cto_report", "CTO"),
        ("cmo_report", "CMO"),
        ("cfo_report", "CFO"),
    ):
        rep = state.get(role_key)
        if rep is not None and getattr(rep, "rebuttal_note", None):
            debate_trace.append(f"{label} rebuttal: {rep.rebuttal_note}")
    if review is not None:
        for veto in review.vetoes:
            note = f" ({veto.resolution_note})" if veto.resolution_note else ""
            debate_trace.append(
                f"Veto {veto.veto_id} [{veto.blocker.category.value}] -> {veto.status}{note}"
            )

    return {
        "is_incomplete": False,
        "failed_stage": None,
        "completed_stages": completed_stages,
        "score": decision.score if decision else None,
        "base_verdict": decision.base_verdict if decision else None,
        "final_verdict": decision.final_verdict if decision else None,
        "veto_cap_badge": veto_cap_badge,
        "veto_cap_reasons": decision.veto_cap_reasons if decision else [],
        "standing_vetoes": standing_vetoes,
        "defaulted_inputs_to_validate": (
            decision.defaulted_inputs_to_validate if decision else []
        ),
        "show_defaulted_inputs_validation": bool(
            decision and decision.defaulted_inputs_to_validate
        ),
        "executive_summary": decision.executive_summary if decision else "",
        "unblock_or_kill_criteria": (
            decision.unblock_or_kill_criteria if decision else []
        ),
        "assumption_ratio_pct": round(fm.assumption_ratio * 100) if fm else 0,
        "financial_rows": financial_rows,
        "scenario_rows": scenario_rows,
        "rubric_rows": rubric_rows,
        "required_funding_usd": fm.required_funding_usd if fm else 0.0,
        "show_required_funding_callout": bool(
            brief is not None and brief.rough_budget_usd == 0.0
        ),
        "degraded_banner": degraded_banner,
        "debate_not_completed_banner": debate_banner,
        "debate_trace": debate_trace,
        "url_check_disclosure": (
            decision.url_check_disclosure if decision else URL_CHECK_DISCLOSURE
        ),
    }


def load_comparative_demo_summary(demo_dir: Path) -> dict[str, Any] | None:
    """Load reveal_key.json for the optional read-only comparative demo summary tab."""
    reveal_path = demo_dir / "reveal_key.json"
    if not reveal_path.exists():
        return None
    return json.loads(reveal_path.read_text(encoding="utf-8"))


def main() -> None:
    """Run the Streamlit Founder application."""
    import streamlit as st

    settings = get_settings()
    st.set_page_config(page_title="Idea Evaluation Board", layout="wide")
    st.title("Idea Evaluation Board")
    st.caption(
        "English-only Global MVP for pre-code Founders evaluating digital and SaaS concepts."
    )

    tab_eval, tab_demo = st.tabs(["Evaluate Idea Brief", "Comparative Demo Summary"])

    with tab_eval:
        degrade_toggle = st.checkbox(
            "Simulate Search Failure (DEGRADE_SEARCH_TEST)",
            value=settings.degrade_search_test,
        )
        with st.form("idea_brief_form"):
            business_type = st.selectbox(
                "Business Type",
                options=[bt.value for bt in BusinessType],
            )
            problem = st.text_area(
                "Problem (>= 20 characters)",
                placeholder="Describe the concrete customer pain point...",
            )
            target_customer = st.text_area(
                "Target Customer (>= 20 characters)",
                placeholder="Describe the specific early-adopter segment...",
            )
            monetization_model = st.text_area(
                "Monetization Model (>= 20 characters)",
                placeholder="Describe how the concept charges and retains revenue...",
            )
            col1, col2 = st.columns(2)
            with col1:
                rough_budget_usd = st.number_input(
                    "Rough Budget (USD, $0 allowed)",
                    min_value=0.0,
                    max_value=100_000_000.0,
                    value=0.0,
                    step=500.0,
                )
            with col2:
                rough_timeline_months = st.number_input(
                    "Rough Timeline (Months, integer 1-120)",
                    min_value=1,
                    max_value=120,
                    value=6,
                    step=1,
                )
            submitted = st.form_submit_button("Run Board Evaluation")

        if submitted:
            brief, errors = validate_idea_brief(
                {
                    "business_type": business_type,
                    "problem": problem,
                    "target_customer": target_customer,
                    "monetization_model": monetization_model,
                    "rough_budget_usd": float(rough_budget_usd),
                    "rough_timeline_months": int(rough_timeline_months),
                }
            )
            if brief is None:
                st.error("Please fix the following Idea Brief validation errors:")
                for field_name, msg in errors.items():
                    st.write(f"- **{field_name}**: {msg}")
                return

            progress_box = st.status("Running Board evaluation...", expanded=True)
            final_state: dict[str, Any] = {}
            for event in run_board_evaluation(brief, degrade_search=degrade_toggle):
                detail_suffix = f" — `{event.error_detail}`" if event.error_detail else ""
                progress_box.write(
                    f"[{event.wave}] `{event.node_name}` -> **{event.status}** "
                    f"({event.elapsed_seconds:.1f}s | LLM: {event.llm_calls_used} | "
                    f"Search: {event.search_calls_used}){detail_suffix}"
                )
                final_state = event.state_snapshot
            progress_box.update(label="Board evaluation finished", state="complete")

            vm = build_decision_view_model(final_state)
            if vm["degraded_banner"]:
                st.warning(vm["degraded_banner"])
            if vm["debate_not_completed_banner"]:
                st.warning(vm["debate_not_completed_banner"])

            if vm["is_incomplete"]:
                st.error(
                    f"Incomplete Run: halted at `{vm['failed_stage']}`. "
                    "Score and Verdict are omitted."
                )
                if vm.get("failure_reason"):
                    st.caption(f"Reason: {vm['failure_reason']}")
                st.write("Completed stages:", ", ".join(vm["completed_stages"]) or "None")
                return

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Score", f"{vm['score']:.1f}/100")
            m2.metric("Verdict", vm["final_verdict"])
            m3.metric("Assumption Ratio", f"{vm['assumption_ratio_pct']}%")
            m4.metric("Required Funding (Base)", f"${vm['required_funding_usd']:,.2f}")

            if vm["show_required_funding_callout"]:
                st.info(
                    f"Zero-budget Idea Brief: base-scenario required funding over the timeline "
                    f"is **${vm['required_funding_usd']:,.2f}**."
                )

            if vm["veto_cap_badge"]:
                st.warning(f"Veto-Capped Verdict: **{vm['veto_cap_badge']}**")

            if vm["standing_vetoes"]:
                st.subheader("Standing Critic Vetoes")
                for reason in vm["veto_cap_reasons"]:
                    st.write(f"- {reason}")

            if vm["show_defaulted_inputs_validation"]:
                st.info(
                    "**Defaulted Inputs to Validate**: "
                    + ", ".join(vm["defaulted_inputs_to_validate"])
                )

            if vm["rubric_rows"]:
                st.subheader("Neutral Judge Rubric Breakdown")
                st.table(vm["rubric_rows"])

            if vm["debate_trace"]:
                with st.expander("Debate Round Trace"):
                    for item in vm["debate_trace"]:
                        st.write(f"- {item}")

            st.subheader("Executive Summary & Unblock / Kill Criteria")
            st.write(vm["executive_summary"])
            for crit in vm["unblock_or_kill_criteria"]:
                st.write(f"- {crit}")

            st.subheader("CFO Financial Inputs")
            st.table(vm["financial_rows"])

            if vm["scenario_rows"]:
                st.subheader("CFO Sensitivity Scenarios (Worst / Base / Best)")
                st.table(vm["scenario_rows"])

            st.subheader("Claims & Provenance")
            for role_key in ("cto_report", "cmo_report", "cfo_report"):
                rep = final_state.get(role_key)
                if rep is not None:
                    with st.expander(f"{role_key.upper()} Claims ({len(rep.claims)})"):
                        for claim in rep.claims:
                            ref = claim.source_url or claim.formula_name or claim.rationale or "-"
                            st.write(
                                f"- **[{claim.evidence_type} | {claim.confidence}]** "
                                f"{claim.statement} *(ref: {ref})*"
                            )

            st.info(vm["url_check_disclosure"])

    with tab_demo:
        summary = load_comparative_demo_summary(Path("artifacts/demo/latest"))
        if summary is None:
            st.info(
                "No comparative demo artifacts found at `artifacts/demo/latest/reveal_key.json`. "
                "Run `uv run python -m idea_board.demo.runner --mode blind-demo --out artifacts/demo/latest`."
            )
        else:
            st.caption(summary.get("framing", "Structured comparative demonstration."))
            st.json(summary)


if __name__ == "__main__":
    main()

"""Streamlit Founder interface for the Idea Evaluation Board."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from idea_board.config import get_settings
from idea_board.domain.models import BusinessType, validate_idea_brief
from idea_board.graph import workflow
from idea_board.ui.view_model import (
    build_claims_dataframe,
    build_comparative_demo_frames,
    build_decision_view_model,
    build_financial_inputs_dataframe,
    build_rubric_chart_option,
    build_rubric_dataframe,
    build_scenarios_chart_option,
    build_scenarios_dataframe,
    build_telemetry_dataframe,
    load_comparative_demo_summary,
    load_sample_briefs,
)

__all__ = [
    "build_decision_view_model",
    "load_comparative_demo_summary",
    "main",
]

_VERDICT_BADGE_META: dict[str, tuple[str, str]] = {
    "GO": ("green", ":material/check_circle:"),
    "PIVOT": ("orange", ":material/alt_route:"),
    "KILL": ("red", ":material/cancel:"),
}


def main() -> None:
    """Run the Streamlit Founder application."""
    import streamlit as st

    settings = get_settings()
    st.set_page_config(
        page_title="Idea Evaluation Board",
        page_icon=":material/gavel:",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    @st.cache_data(max_entries=4)
    def _cached_sample_briefs() -> list[dict[str, Any]]:
        return load_sample_briefs()

    @st.cache_data(ttl="1m", max_entries=4)
    def _cached_comparative_demo(demo_dir_str: str) -> dict[str, Any] | None:
        return load_comparative_demo_summary(Path(demo_dir_str))

    def _init_session_state() -> None:
        st.session_state.setdefault("brief_business_type", BusinessType.B2B_SAAS.value)
        st.session_state.setdefault("brief_problem", "")
        st.session_state.setdefault("brief_target_customer", "")
        st.session_state.setdefault("brief_monetization_model", "")
        st.session_state.setdefault("brief_budget_usd", 0.0)
        st.session_state.setdefault("brief_timeline_months", 6)
        st.session_state.setdefault("degrade_search_toggle", settings.degrade_search_test)
        st.session_state.setdefault("last_eval_state", None)
        st.session_state.setdefault("last_eval_events", [])
        st.session_state.setdefault("last_validation_errors", {})

    def _apply_sample_brief(samples: list[dict[str, Any]]) -> None:
        idx = int(st.session_state.get("selected_sample_idx", 0) or 0)
        if not samples or idx < 0 or idx >= len(samples):
            return
        sample = samples[idx]
        st.session_state["brief_business_type"] = sample.get(
            "business_type", BusinessType.B2B_SAAS.value
        )
        st.session_state["brief_problem"] = sample.get("problem", "")
        st.session_state["brief_target_customer"] = sample.get("target_customer", "")
        st.session_state["brief_monetization_model"] = sample.get(
            "monetization_model", ""
        )
        st.session_state["brief_budget_usd"] = float(sample.get("rough_budget_usd", 0.0))
        st.session_state["brief_timeline_months"] = int(
            sample.get("rough_timeline_months", 6)
        )
        st.session_state["last_validation_errors"] = {}

    def _reset_brief_form() -> None:
        st.session_state["brief_business_type"] = BusinessType.B2B_SAAS.value
        st.session_state["brief_problem"] = ""
        st.session_state["brief_target_customer"] = ""
        st.session_state["brief_monetization_model"] = ""
        st.session_state["brief_budget_usd"] = 0.0
        st.session_state["brief_timeline_months"] = 6
        st.session_state["last_validation_errors"] = {}

    @st.fragment
    def _render_claims_explorer(
        role_summaries: list[dict[str, Any]],
        claims_rows: list[dict[str, Any]],
    ) -> None:
        with st.container(border=True):
            st.subheader("Claims & provenance", icon=":material/fact_check:")
            if role_summaries:
                with st.grid(len(role_summaries), gap="medium"):
                    for item in role_summaries:
                        with st.container(border=True, height="stretch"):
                            st.markdown(
                                f"{item['icon']} **{item['role_label']} — {item['title']}**"
                            )
                            st.caption(f"{item['claim_count']} claims")
                            if item["summary"]:
                                st.markdown(item["summary"])

            if not claims_rows:
                st.caption("No specialist claims recorded for this run.")
                return

            with st.container(horizontal=True, vertical_alignment="bottom"):
                selected_roles = st.pills(
                    "Role",
                    ["CTO", "CMO", "CFO"],
                    selection_mode="multi",
                    key="claims_role_filter",
                )
                selected_evidence = st.pills(
                    "Evidence",
                    ["SOURCED", "COMPUTED", "ASSUMPTION"],
                    selection_mode="multi",
                    key="claims_evidence_filter",
                )
                selected_confidence = st.pills(
                    "Confidence",
                    ["HIGH", "MEDIUM", "LOW"],
                    selection_mode="multi",
                    key="claims_confidence_filter",
                )
                search_term = st.text_input(
                    "Filter claims",
                    type="search",
                    placeholder="Search claim text or reference...",
                    key="claims_search",
                )

            claims_df = build_claims_dataframe(claims_rows)
            if selected_roles:
                claims_df = claims_df[claims_df["role"].isin(selected_roles)]
            if selected_evidence:
                claims_df = claims_df[claims_df["evidence_type"].isin(selected_evidence)]
            if selected_confidence:
                claims_df = claims_df[claims_df["confidence"].isin(selected_confidence)]
            if search_term.strip():
                needle = search_term.strip().lower()
                mask = claims_df["statement"].str.lower().str.contains(
                    needle, na=False, regex=False
                ) | claims_df["reference"].str.lower().str.contains(
                    needle, na=False, regex=False
                )
                claims_df = claims_df[mask]

            display_df = claims_df.drop(columns=["evidence_type", "confidence"])
            st.dataframe(
                display_df,
                hide_index=True,
                key="claims_table",
                column_config={
                    "role": st.column_config.TextColumn("Role", width="small"),
                    "evidence_tags": st.column_config.MultiselectColumn(
                        "Evidence",
                        options=["SOURCED", "COMPUTED", "ASSUMPTION"],
                        color=["#16A34A", "#2563EB", "#D97706"],
                    ),
                    "confidence_tags": st.column_config.MultiselectColumn(
                        "Confidence",
                        options=["HIGH", "MEDIUM", "LOW"],
                        color=["#16A34A", "#D97706", "#DC2626"],
                    ),
                    "statement": st.column_config.TextColumn("Claim", width="large"),
                    "reference": st.column_config.TextColumn(
                        "Reference / formula", width="medium"
                    ),
                    "downgraded": st.column_config.CheckboxColumn(
                        "Downgraded", width="small"
                    ),
                },
                alt="Specialist claims filtered by role, evidence provenance, confidence level, and reference",
            )

    def _render_telemetry_section(vm: dict[str, Any]) -> None:
        if not vm.get("telemetry_rows"):
            return
        telemetry_exp = st.expander(
            "Execution telemetry",
            icon=":material/timeline:",
            on_change="rerun",
        )
        if telemetry_exp.open:
            with telemetry_exp:
                totals = vm["run_totals"]
                st.caption(
                    f"LLM calls: {totals['total_llm_calls']} · "
                    f"Primary searches: {totals['total_search_calls']} · "
                    f"Cumulative node latency: {totals['total_latency_seconds']:.1f}s · "
                    f"Downgraded citations: {totals['hallucinated_citations_caught']}"
                )
                telemetry_df = build_telemetry_dataframe(vm["telemetry_rows"])
                st.dataframe(
                    telemetry_df,
                    hide_index=True,
                    key="telemetry_table",
                    column_config={
                        "wave": st.column_config.TextColumn("Wave"),
                        "node_name": st.column_config.TextColumn("Stage"),
                        "status": st.column_config.TextColumn("Status"),
                        "latency_seconds": st.column_config.NumberColumn(
                            "Latency (s)", format="%.2f"
                        ),
                        "llm_calls": st.column_config.NumberColumn("LLM", format="%d"),
                        "search_calls": st.column_config.NumberColumn(
                            "Search", format="%d"
                        ),
                        "hallucinated_citations_caught": st.column_config.NumberColumn(
                            "Downgraded URLs", format="%d"
                        ),
                        "error_detail": st.column_config.TextColumn("Error detail"),
                    },
                    alt="Wave-by-wave execution telemetry with latency, LLM calls, and search calls",
                )

    def _render_evaluation_results(final_state: dict[str, Any]) -> None:
        vm = build_decision_view_model(final_state)

        if vm["degraded_banner"]:
            st.warning(
                vm["degraded_banner"],
                title="Degraded grounding",
                icon=":material/wifi_off:",
            )
        if vm["debate_not_completed_banner"]:
            st.warning(
                vm["debate_not_completed_banner"],
                title="Debate round not completed",
                icon=":material/schedule:",
            )

        if vm["is_incomplete"]:
            st.error(
                f"Halted at `{vm['failed_stage']}`. Score and Verdict are omitted.",
                title="Incomplete run",
                icon=":material/report:",
            )
            with st.container(border=True):
                if vm.get("failure_reason"):
                    st.markdown(f"**Failure reason:** {vm['failure_reason']}")
                completed = ", ".join(vm["completed_stages"]) or "None"
                st.caption(f"Completed stages: {completed}")
            _render_telemetry_section(vm)
            return

        with st.container(horizontal=True, vertical_alignment="center"):
            st.header("Board decision", icon=":material/verified:", anchor=False)
            verdict = vm["final_verdict"] or "N/A"
            badge_color, badge_icon = _VERDICT_BADGE_META.get(
                verdict, ("gray", ":material/help:")
            )
            st.badge(verdict, icon=badge_icon, color=badge_color)
            if vm["veto_cap_badge"]:
                st.badge(
                    "Veto-capped",
                    icon=":material/gavel:",
                    color="orange",
                )
            if vm.get("markdown_report"):
                with st.container(
                    horizontal=True, horizontal_alignment="right", width="content"
                ):
                    st.download_button(
                        "Export report (.md)",
                        data=vm["markdown_report"],
                        file_name="board_evaluation_report.md",
                        mime="text/markdown",
                        icon=":material/download:",
                        key="download_report_md",
                    )

        with st.grid(4, gap="medium"):
            st.metric(
                "Score",
                f"{vm['score']:.1f}/100" if vm["score"] is not None else "N/A",
                border=True,
                height="stretch",
            )
            st.metric(
                "Verdict",
                vm["final_verdict"] or "N/A",
                delta=(
                    f"Capped from {vm['base_verdict']}" if vm["veto_cap_badge"] else None
                ),
                delta_color="orange" if vm["veto_cap_badge"] else "off",
                delta_arrow="off",
                border=True,
                height="stretch",
            )
            st.metric(
                "Assumption ratio",
                f"{vm['assumption_ratio_pct']}%",
                border=True,
                height="stretch",
            )
            st.metric(
                "Required funding (base)",
                f"${vm['required_funding_usd']:,.2f}",
                border=True,
                height="stretch",
            )

        if vm["show_required_funding_callout"]:
            st.info(
                f"Base-scenario required funding over the timeline is **${vm['required_funding_usd']:,.2f}**.",
                title="Zero-budget concept",
                icon=":material/account_balance_wallet:",
            )

        if vm["veto_cap_badge"]:
            st.warning(
                vm["veto_cap_badge"],
                title="Veto-capped verdict",
                icon=":material/gavel:",
            )

        if vm["standing_vetoes"]:
            with st.container(border=True):
                st.subheader("Standing critic vetoes", icon=":material/block:")
                for reason in vm["veto_cap_reasons"]:
                    st.markdown(f"- {reason}")

        if vm["show_defaulted_inputs_validation"]:
            st.info(
                ", ".join(vm["defaulted_inputs_to_validate"]),
                title="Defaulted inputs to validate",
                icon=":material/fact_check:",
            )

        with st.container(border=True):
            st.subheader("Executive summary", icon=":material/summarize:")
            st.markdown(vm["executive_summary"] or "No summary provided.")
            st.subheader("Unblock or kill criteria", icon=":material/checklist:")
            if vm["unblock_or_kill_criteria"]:
                for crit in vm["unblock_or_kill_criteria"]:
                    st.markdown(f"- {crit}")
            else:
                st.caption("No unblock or kill criteria specified.")

        if vm["rubric_rows"]:
            with st.container(border=True):
                st.subheader(
                    "Neutral judge rubric breakdown",
                    icon=":material/balance:",
                )
                col_chart, col_table = st.columns([1, 1.35])
                with col_chart:
                    rubric_option, rubric_alt = build_rubric_chart_option(
                        vm["rubric_rows"]
                    )
                    st.echarts_chart(
                        rubric_option,
                        height=260,
                        key="rubric_echarts",
                        alt=rubric_alt,
                    )
                with col_table:
                    rubric_df = build_rubric_dataframe(vm["rubric_rows"])
                    st.dataframe(
                        rubric_df,
                        hide_index=True,
                        height=260,
                        key="rubric_table",
                        column_config={
                            "dimension": st.column_config.TextColumn("Dimension"),
                            "weight": st.column_config.TextColumn(
                                "Weight", width="small"
                            ),
                            "score": st.column_config.ProgressColumn(
                                "Score",
                                min_value=0,
                                max_value=100,
                                format="%d / 100",
                            ),
                            "band": st.column_config.TextColumn("Band"),
                            "rationale": st.column_config.TextColumn(
                                "Rationale", width="large"
                            ),
                        },
                        alt="Neutral Judge four-dimension rubric scores, weights, bands, and rationales",
                    )

        if vm["financial_rows"] or vm["scenario_rows"]:
            with st.container(border=True):
                if vm["financial_rows"]:
                    st.subheader("CFO financial inputs", icon=":material/payments:")
                    inputs_df = build_financial_inputs_dataframe(vm["financial_rows"])
                    st.dataframe(
                        inputs_df,
                        hide_index=True,
                        key="financial_inputs_table",
                        column_config={
                            "input_label": st.column_config.TextColumn("Input"),
                            "display_value": st.column_config.TextColumn(
                                "Value", width="small"
                            ),
                            "badge_tags": st.column_config.MultiselectColumn(
                                "Provenance",
                                options=["[SOURCED]", "[ASSUMPTION]", "[DEFAULTED]"],
                                color=["#16A34A", "#D97706", "#DC2626"],
                            ),
                            "detail": st.column_config.TextColumn(
                                "Source or rationale", width="large"
                            ),
                        },
                        alt="CFO model financial inputs with formatted values, provenance badges, and source details",
                    )

                if vm["scenario_rows"]:
                    st.subheader(
                        "CFO sensitivity scenarios",
                        icon=":material/monitoring:",
                    )
                    scenarios_option, scenarios_alt = build_scenarios_chart_option(
                        vm["scenario_rows"]
                    )
                    st.echarts_chart(
                        scenarios_option,
                        height=260,
                        key="scenarios_echarts",
                        alt=scenarios_alt,
                    )
                    scenarios_df = build_scenarios_dataframe(vm["scenario_rows"])
                    st.dataframe(
                        scenarios_df,
                        hide_index=True,
                        key="scenarios_table",
                        column_config={
                            "scenario": st.column_config.TextColumn(
                                "Scenario", width="small"
                            ),
                            "monthly_revenue_usd": st.column_config.NumberColumn(
                                "Monthly revenue", format="dollar"
                            ),
                            "monthly_burn_usd": st.column_config.NumberColumn(
                                "Monthly burn", format="dollar"
                            ),
                            "runway_months": st.column_config.NumberColumn(
                                "Runway (months)", format="%.1f"
                            ),
                            "ltv_usd": st.column_config.NumberColumn(
                                "LTV", format="dollar"
                            ),
                            "ltv_cac_ratio": st.column_config.NumberColumn(
                                "LTV:CAC", format="%.2fx"
                            ),
                            "break_even_months": st.column_config.NumberColumn(
                                "Break-even (months)", format="%.1f"
                            ),
                            "unit_economics_positive": st.column_config.CheckboxColumn(
                                "Unit economics positive"
                            ),
                        },
                        alt="Deterministic CFO sensitivity scenarios comparing Worst, Base, and Best unit economics",
                    )

        if vm["debate_trace"]:
            with st.expander("Debate round trace", icon=":material/forum:"):
                for item in vm["debate_trace"]:
                    st.markdown(f"- {item}")

        _render_claims_explorer(vm["role_summaries"], vm["claims_rows"])
        _render_telemetry_section(vm)

        st.info(
            vm["url_check_disclosure"],
            title="Citation check disclosure",
            icon=":material/policy:",
        )

    _init_session_state()
    samples = _cached_sample_briefs()

    with st.sidebar:
        st.subheader("Board settings", icon=":material/tune:")
        st.toggle(
            "Simulate search failure",
            key="degrade_search_toggle",
            help="Enables DEGRADE_SEARCH_TEST so external search degrades cleanly and affected claims become ASSUMPTION (LOW).",
        )

        if samples:
            st.subheader("Sample briefs", icon=":material/description:")
            st.caption("Prefill the intake form with an unseen fixture brief.")
            st.selectbox(
                "Sample brief",
                options=range(len(samples)),
                format_func=lambda idx: f"{samples[idx]['id']} — {samples[idx]['title']}",
                key="selected_sample_idx",
                label_visibility="collapsed",
            )
            with st.container(horizontal=True):
                st.button(
                    "Load sample",
                    icon=":material/input:",
                    key="load_sample_btn",
                    on_click=_apply_sample_brief,
                    args=(samples,),
                )
                st.button(
                    "Clear",
                    icon=":material/restart_alt:",
                    key="clear_form_btn",
                    on_click=_reset_brief_form,
                )

        st.caption(
            "English-only global MVP · Hard caps: <= 14 LLM calls, <= 4 primary searches, 180s timeout."
        )

    st.title("Idea Evaluation Board", icon=":material/gavel:", anchor=False)
    st.caption(
        "Pre-code evaluation across CTO, CMO, CFO, Critic, Neutral Judge, and CEO waves."
    )

    tab_eval, tab_demo = st.tabs(
        [
            ":material/assignment: Evaluate idea brief",
            ":material/compare: Comparative demo summary",
        ],
        key="main_tabs",
        on_change="rerun",
    )

    if tab_eval.open:
        with tab_eval:
            with st.form("idea_brief_form", border=True):
                st.subheader("Idea brief", icon=":material/edit_note:")
                business_type = st.segmented_control(
                    "Business type",
                    options=[bt.value for bt in BusinessType],
                    required=True,
                    key="brief_business_type",
                    wrap=True,
                )
                problem = st.text_area(
                    "Problem",
                    key="brief_problem",
                    placeholder="Describe the concrete customer pain point...",
                    help="At least 20 non-whitespace characters.",
                    height=92,
                    max_chars=2000,
                )
                target_customer = st.text_area(
                    "Target customer",
                    key="brief_target_customer",
                    placeholder="Describe the specific early-adopter segment...",
                    help="At least 20 non-whitespace characters.",
                    height=92,
                    max_chars=2000,
                )
                monetization_model = st.text_area(
                    "Monetization model",
                    key="brief_monetization_model",
                    placeholder="Describe how the concept charges and retains revenue...",
                    help="At least 20 non-whitespace characters.",
                    height=92,
                    max_chars=2000,
                )
                col1, col2 = st.columns(2)
                with col1:
                    rough_budget_usd = st.number_input(
                        "Rough budget (USD)",
                        min_value=0.0,
                        max_value=100_000_000.0,
                        step=500.0,
                        key="brief_budget_usd",
                        help="Non-negative USD amount ($0 allowed).",
                    )
                with col2:
                    rough_timeline_months = st.number_input(
                        "Rough timeline (months)",
                        min_value=1,
                        max_value=120,
                        step=1,
                        key="brief_timeline_months",
                        help="Integer between 1 and 120 months.",
                    )
                submitted = st.form_submit_button(
                    "Run board evaluation",
                    type="primary",
                    icon=":material/play_arrow:",
                    key="run_evaluation_submit",
                )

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
                    st.session_state["last_validation_errors"] = errors
                else:
                    st.session_state["last_validation_errors"] = {}
                    final_state: dict[str, Any] = {}
                    event_lines: list[str] = []
                    with st.status(
                        "Running board evaluation...", expanded=True
                    ) as progress_box:
                        for event in workflow.run_board_evaluation(
                            brief,
                            degrade_search=bool(st.session_state["degrade_search_toggle"]),
                        ):
                            detail_suffix = (
                                f" — `{event.error_detail}`"
                                if event.error_detail
                                else ""
                            )
                            line = (
                                f"[{event.wave}] `{event.node_name}` -> **{event.status}** "
                                f"({event.elapsed_seconds:.1f}s | LLM: {event.llm_calls_used} | "
                                f"Search: {event.search_calls_used}){detail_suffix}"
                            )
                            event_lines.append(line)
                            st.markdown(line)
                            final_state = event.state_snapshot
                        final_status = (
                            "error"
                            if final_state.get("run_status") == "INCOMPLETE"
                            else "complete"
                        )
                        progress_box.update(
                            label="Board evaluation finished",
                            state=final_status,
                            expanded=False,
                        )
                    st.session_state["last_eval_state"] = final_state
                    st.session_state["last_eval_events"] = event_lines

            if st.session_state["last_validation_errors"]:
                err_lines = [
                    f"- **{field_name}**: {msg}"
                    for field_name, msg in st.session_state[
                        "last_validation_errors"
                    ].items()
                ]
                st.error(
                    "\n".join(err_lines),
                    title="Fix idea brief validation errors",
                    icon=":material/error:",
                )

            if st.session_state["last_eval_state"] is not None:
                _render_evaluation_results(st.session_state["last_eval_state"])

    if tab_demo.open:
        with tab_demo:
            with st.container(horizontal=True, vertical_alignment="center"):
                st.subheader("Comparative demo summary", icon=":material/compare:")
                with st.container(
                    horizontal=True, horizontal_alignment="right", width="content"
                ):
                    if st.button(
                        "Refresh artifacts",
                        icon=":material/refresh:",
                        type="tertiary",
                        key="refresh_demo_btn",
                    ):
                        _cached_comparative_demo.clear()

            summary = _cached_comparative_demo("artifacts/demo/latest")
            if summary is None:
                st.info(
                    "No comparative demo artifacts found at `artifacts/demo/latest/reveal_key.json`. "
                    "Generate them with the CLI runner below.",
                    title="No comparative demo artifacts yet",
                    icon=":material/info:",
                )
                st.code(
                    "uv run python -m idea_board.demo.runner --mode blind-demo --out artifacts/demo/latest",
                    language="bash",
                )
            else:
                st.caption(
                    summary.get("framing", "Structured comparative demonstration.")
                )
                totals, demo_df, demo_chart_option, demo_chart_alt = (
                    build_comparative_demo_frames(summary)
                )
                with st.grid(4, gap="medium"):
                    st.metric(
                        "Ideas evaluated",
                        str(totals["ideas_count"]),
                        border=True,
                        height="stretch",
                    )
                    st.metric(
                        "Board downgraded URLs",
                        str(totals["board_downgraded_urls"]),
                        border=True,
                        height="stretch",
                    )
                    st.metric(
                        "Baseline downgraded URLs",
                        str(totals["baseline_downgraded_urls"]),
                        border=True,
                        height="stretch",
                    )
                    st.metric(
                        "Arithmetic errors (Board / Baseline)",
                        f"{totals['board_arith_errors']} / {totals['baseline_arith_errors']}",
                        border=True,
                        height="stretch",
                    )

                if demo_chart_option is not None:
                    with st.container(border=True):
                        st.echarts_chart(
                            demo_chart_option,
                            height=260,
                            key="demo_comparison_chart",
                            alt=demo_chart_alt,
                        )

                st.dataframe(
                    demo_df,
                    hide_index=True,
                    key="demo_assignments_table",
                    column_config={
                        "idea_id": st.column_config.TextColumn("Idea ID", width="small"),
                        "title": st.column_config.TextColumn("Title", width="large"),
                        "failure_mode": st.column_config.TextColumn("Failure mode"),
                        "system_a": st.column_config.TextColumn("System A", width="small"),
                        "system_b": st.column_config.TextColumn("System B", width="small"),
                        "board_downgraded_urls": st.column_config.NumberColumn(
                            "Board downgraded URLs", format="%d"
                        ),
                        "baseline_downgraded_urls": st.column_config.NumberColumn(
                            "Baseline downgraded URLs", format="%d"
                        ),
                        "board_arith_errors": st.column_config.NumberColumn(
                            "Board arithmetic errors", format="%d"
                        ),
                        "baseline_arith_errors": st.column_config.NumberColumn(
                            "Baseline arithmetic errors", format="%d"
                        ),
                    },
                    alt="Comparative demo assignments and automated Board versus Baseline error counts",
                )

                raw_exp = st.expander(
                    "Raw reveal_key.json",
                    icon=":material/data_object:",
                    on_change="rerun",
                )
                if raw_exp.open:
                    with raw_exp:
                        st.json(summary)


if __name__ == "__main__":
    main()

"""Pure view-model, DataFrame, and chart-option helpers for the Streamlit UI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from idea_board.config import URL_CHECK_DISCLOSURE
from idea_board.demo.renderer import render_board_report
from idea_board.domain.models import (
    Claim,
    FinancialModelOutput,
    InputProvenance,
)

_INPUT_LABELS: dict[str, str] = {
    "price_monthly_usd": "Monthly price",
    "cac_usd": "Customer acquisition cost (CAC)",
    "monthly_churn_rate": "Monthly churn rate",
    "monthly_infra_usd": "Monthly infrastructure",
    "build_cost_usd": "Initial build cost",
}

_ROLE_META: tuple[tuple[str, str, str, str], ...] = (
    ("cto_report", "CTO", "Technical feasibility", ":material/memory:"),
    ("cmo_report", "CMO", "Market & demand", ":material/campaign:"),
    ("cfo_report", "CFO", "Financial & unit economics", ":material/payments:"),
)


def _extract_telemetry(node_events: list[Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    telemetry_rows: list[dict[str, Any]] = []
    total_llm = 0
    total_search = 0
    total_latency = 0.0
    total_hallucinated = 0

    for ev in node_events:
        llm_calls = int(getattr(ev, "llm_calls", 0) or 0)
        search_calls = int(getattr(ev, "search_calls", 0) or 0)
        latency = float(getattr(ev, "latency_seconds", 0.0) or 0.0)
        hallucinated = int(getattr(ev, "hallucinated_citations_caught", 0) or 0)
        total_llm += llm_calls
        total_search += search_calls
        total_latency += latency
        total_hallucinated += hallucinated

        telemetry_rows.append(
            {
                "wave": getattr(ev, "wave", ""),
                "node_name": getattr(ev, "node_name", ""),
                "status": getattr(ev, "status", "OK"),
                "latency_seconds": round(latency, 3),
                "llm_calls": llm_calls,
                "search_calls": search_calls,
                "hallucinated_citations_caught": hallucinated,
                "error_detail": getattr(ev, "error_detail", None) or "-",
            }
        )

    run_totals = {
        "total_llm_calls": total_llm,
        "total_search_calls": total_search,
        "total_latency_seconds": round(total_latency, 3),
        "hallucinated_citations_caught": total_hallucinated,
    }
    return telemetry_rows, run_totals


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
    telemetry_rows, run_totals = _extract_telemetry(node_events)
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
            "telemetry_rows": telemetry_rows,
            "run_totals": run_totals,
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

    claims_rows: list[dict[str, Any]] = []
    role_summaries: list[dict[str, Any]] = []
    all_claims: list[Claim] = []
    for role_key, role_label, role_title, icon in _ROLE_META:
        rep = state.get(role_key)
        if rep is None:
            continue
        rep_claims = list(getattr(rep, "claims", []) or [])
        all_claims.extend(rep_claims)
        role_summaries.append(
            {
                "role_key": role_key,
                "role_label": role_label,
                "title": role_title,
                "icon": icon,
                "summary": getattr(rep, "summary", "") or "",
                "claim_count": len(rep_claims),
            }
        )
        for claim in rep_claims:
            ref = claim.source_url or claim.formula_name or claim.rationale or "-"
            claims_rows.append(
                {
                    "role": role_label,
                    "evidence_type": claim.evidence_type,
                    "confidence": claim.confidence,
                    "statement": claim.statement,
                    "reference": ref,
                    "downgraded": bool(getattr(claim, "downgraded_from_sourced", False)),
                }
            )

    markdown_report: str | None = None
    if brief is not None and decision is not None and fm is not None:
        idea_title = f"{brief.business_type.value} Idea Brief"
        markdown_report = render_board_report(
            idea_title=idea_title,
            system_label="Idea Evaluation Board",
            brief=brief,
            decision=decision,
            financial_model=fm,
            claims=all_claims,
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
        "telemetry_rows": telemetry_rows,
        "run_totals": run_totals,
        "claims_rows": claims_rows,
        "role_summaries": role_summaries,
        "markdown_report": markdown_report,
    }


def load_comparative_demo_summary(demo_dir: Path) -> dict[str, Any] | None:
    """Load reveal_key.json for the optional read-only comparative demo summary tab."""
    reveal_path = demo_dir / "reveal_key.json"
    if not reveal_path.exists():
        return None
    return json.loads(reveal_path.read_text(encoding="utf-8"))


def load_sample_briefs(
    fixtures_path: Path = Path("fixtures/unseen_ideas.json"),
) -> list[dict[str, Any]]:
    """Load sample Idea Brief fixtures if present on disk."""
    if not fixtures_path.exists():
        return []
    data = json.loads(fixtures_path.read_text(encoding="utf-8"))
    return list(data) if isinstance(data, list) else []


def format_financial_input_value(name: str, value: float) -> str:
    """Format a CFO financial input value as percentage or USD currency."""
    if name == "monthly_churn_rate":
        return f"{value * 100:.1f}%"
    return f"${value:,.2f}"


def format_input_label(name: str) -> str:
    """Map internal CFO input key to a human-readable label."""
    return _INPUT_LABELS.get(name, name.replace("_", " ").capitalize())


def build_rubric_dataframe(rubric_rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Build a typed DataFrame for the Neutral Judge 4-dimension rubric."""
    if not rubric_rows:
        return pd.DataFrame(
            {
                "dimension": pd.Series(dtype="string"),
                "weight": pd.Series(dtype="string"),
                "score": pd.Series(dtype="int64"),
                "band": pd.Series(dtype="string"),
                "rationale": pd.Series(dtype="string"),
            }
        )
    return pd.DataFrame(rubric_rows)[["dimension", "weight", "score", "band", "rationale"]]


def build_rubric_chart_option(
    rubric_rows: list[dict[str, Any]],
) -> tuple[dict[str, Any], str]:
    """Build an ECharts horizontal bar chart option and takeaway alt for rubric scores."""
    chart_df = pd.DataFrame(
        [
            {"Dimension": row["dimension"], "Score": int(row["score"])}
            for row in rubric_rows
        ]
    )
    if chart_df.empty:
        chart_df = pd.DataFrame(
            {"Dimension": pd.Series(dtype="string"), "Score": pd.Series(dtype="int64")}
        )
        alt = "Neutral Judge rubric scores (no dimensions scored)"
    else:
        highest = chart_df.loc[chart_df["Score"].idxmax()]
        lowest = chart_df.loc[chart_df["Score"].idxmin()]
        alt = (
            f"Rubric scores from {int(lowest['Score'])} ({lowest['Dimension']}) "
            f"to {int(highest['Score'])} ({highest['Dimension']}) out of 100"
        )

    option: dict[str, Any] = {
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "grid": {"left": 140, "right": 48, "top": 28, "bottom": 24},
        "dataset": {"source": chart_df},
        "xAxis": {"type": "value", "min": 0, "max": 100},
        "yAxis": {"type": "category", "inverse": True},
        "series": [
            {
                "type": "bar",
                "name": "Score",
                "encode": {"x": "Score", "y": "Dimension"},
                "label": {"show": True, "position": "right", "formatter": "{@Score}"},
                "markLine": {
                    "symbol": "none",
                    "label": {"position": "insideEndTop"},
                    "data": [
                        {"xAxis": 45, "name": "PIVOT"},
                        {"xAxis": 70, "name": "GO"},
                    ],
                },
            }
        ],
    }
    return option, alt


def build_financial_inputs_dataframe(
    financial_rows: list[dict[str, Any]],
) -> pd.DataFrame:
    """Build a display DataFrame for CFO financial inputs with provenance badges."""
    if not financial_rows:
        return pd.DataFrame(
            {
                "input_label": pd.Series(dtype="string"),
                "display_value": pd.Series(dtype="string"),
                "badge_tags": pd.Series(dtype="object"),
                "detail": pd.Series(dtype="string"),
            }
        )
    records = [
        {
            "input_label": format_input_label(row["name"]),
            "display_value": format_financial_input_value(row["name"], float(row["value"])),
            "badge_tags": [row["badge"]],
            "detail": row["detail"],
        }
        for row in financial_rows
    ]
    return pd.DataFrame(records)


def build_scenarios_dataframe(scenario_rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Build a typed DataFrame for Worst / Base / Best CFO sensitivity scenarios."""
    if not scenario_rows:
        return pd.DataFrame(
            {
                "scenario": pd.Series(dtype="string"),
                "monthly_revenue_usd": pd.Series(dtype="float64"),
                "monthly_burn_usd": pd.Series(dtype="float64"),
                "runway_months": pd.Series(dtype="float64"),
                "ltv_usd": pd.Series(dtype="float64"),
                "ltv_cac_ratio": pd.Series(dtype="float64"),
                "break_even_months": pd.Series(dtype="float64"),
                "unit_economics_positive": pd.Series(dtype="bool"),
            }
        )
    return pd.DataFrame(scenario_rows)[
        [
            "scenario",
            "monthly_revenue_usd",
            "monthly_burn_usd",
            "runway_months",
            "ltv_usd",
            "ltv_cac_ratio",
            "break_even_months",
            "unit_economics_positive",
        ]
    ]


def build_scenarios_chart_option(
    scenario_rows: list[dict[str, Any]],
) -> tuple[dict[str, Any], str]:
    """Build a grouped bar ECharts option comparing monthly revenue vs burn."""
    chart_df = pd.DataFrame(
        [
            {
                "Scenario": row["scenario"],
                "Monthly revenue": float(row["monthly_revenue_usd"]),
                "Monthly burn": float(row["monthly_burn_usd"]),
            }
            for row in scenario_rows
        ]
    )
    if chart_df.empty:
        chart_df = pd.DataFrame(
            {
                "Scenario": pd.Series(dtype="string"),
                "Monthly revenue": pd.Series(dtype="float64"),
                "Monthly burn": pd.Series(dtype="float64"),
            }
        )
        alt = "CFO sensitivity scenarios (no scenario data)"
    else:
        base_rows = chart_df[chart_df["Scenario"] == "Base"]
        focus = base_rows.iloc[0] if not base_rows.empty else chart_df.iloc[0]
        alt = (
            f"Monthly revenue vs burn across Worst, Base, and Best scenarios; "
            f"{focus['Scenario']} revenue is ${focus['Monthly revenue']:,.0f} "
            f"against ${focus['Monthly burn']:,.0f} burn"
        )

    option: dict[str, Any] = {
        "legend": {},
        "tooltip": {"trigger": "axis", "valueFormatter": "dollar"},
        "grid": {"left": 72, "right": 24, "top": 40, "bottom": 28},
        "dataset": {"source": chart_df},
        "xAxis": {"type": "category"},
        "yAxis": {"type": "value", "axisLabel": {"formatter": "dollar"}},
        "series": [
            {"type": "bar", "name": "Monthly revenue"},
            {"type": "bar", "name": "Monthly burn"},
        ],
    }
    return option, alt


def build_claims_dataframe(claims_rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Build a typed DataFrame for specialist claims and provenance badges."""
    if not claims_rows:
        return pd.DataFrame(
            {
                "role": pd.Series(dtype="string"),
                "evidence_type": pd.Series(dtype="string"),
                "confidence": pd.Series(dtype="string"),
                "evidence_tags": pd.Series(dtype="object"),
                "confidence_tags": pd.Series(dtype="object"),
                "statement": pd.Series(dtype="string"),
                "reference": pd.Series(dtype="string"),
                "downgraded": pd.Series(dtype="bool"),
            }
        )
    records = [
        {
            "role": row["role"],
            "evidence_type": row["evidence_type"],
            "confidence": row["confidence"],
            "evidence_tags": [row["evidence_type"]],
            "confidence_tags": [row["confidence"]],
            "statement": row["statement"],
            "reference": row["reference"],
            "downgraded": bool(row["downgraded"]),
        }
        for row in claims_rows
    ]
    return pd.DataFrame(records)


def build_telemetry_dataframe(telemetry_rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Build a typed DataFrame for wave-by-wave node execution telemetry."""
    if not telemetry_rows:
        return pd.DataFrame(
            {
                "wave": pd.Series(dtype="string"),
                "node_name": pd.Series(dtype="string"),
                "status": pd.Series(dtype="string"),
                "latency_seconds": pd.Series(dtype="float64"),
                "llm_calls": pd.Series(dtype="int64"),
                "search_calls": pd.Series(dtype="int64"),
                "hallucinated_citations_caught": pd.Series(dtype="int64"),
                "error_detail": pd.Series(dtype="string"),
            }
        )
    return pd.DataFrame(telemetry_rows)[
        [
            "wave",
            "node_name",
            "status",
            "latency_seconds",
            "llm_calls",
            "search_calls",
            "hallucinated_citations_caught",
            "error_detail",
        ]
    ]


def build_comparative_demo_frames(
    summary: dict[str, Any],
) -> tuple[dict[str, int], pd.DataFrame, dict[str, Any] | None, str]:
    """Build aggregate KPI totals, table DataFrame, and ECharts option for blind demo."""
    assignments = summary.get("assignments") or []
    records: list[dict[str, Any]] = []
    board_urls = 0
    baseline_urls = 0
    board_arith = 0
    baseline_arith = 0

    for item in assignments:
        metrics = item.get("metrics") or {}
        board_m = metrics.get("board") or {}
        base_m = metrics.get("baseline") or {}
        b_url = int(board_m.get("hallucinated_citations_caught", 0) or 0)
        s_url = int(base_m.get("hallucinated_citations_caught", 0) or 0)
        b_err = int(board_m.get("cfo_arithmetic_errors", 0) or 0)
        s_err = int(base_m.get("cfo_arithmetic_errors", 0) or 0)

        board_urls += b_url
        baseline_urls += s_url
        board_arith += b_err
        baseline_arith += s_err

        records.append(
            {
                "idea_id": item.get("idea_id", ""),
                "title": item.get("title", ""),
                "failure_mode": item.get("failure_mode", ""),
                "system_a": item.get("System A", ""),
                "system_b": item.get("System B", ""),
                "board_downgraded_urls": b_url,
                "baseline_downgraded_urls": s_url,
                "board_arith_errors": b_err,
                "baseline_arith_errors": s_err,
            }
        )

    totals = {
        "ideas_count": len(assignments),
        "board_downgraded_urls": board_urls,
        "baseline_downgraded_urls": baseline_urls,
        "board_arith_errors": board_arith,
        "baseline_arith_errors": baseline_arith,
    }

    if not records:
        empty_df = pd.DataFrame(
            {
                "idea_id": pd.Series(dtype="string"),
                "title": pd.Series(dtype="string"),
                "failure_mode": pd.Series(dtype="string"),
                "system_a": pd.Series(dtype="string"),
                "system_b": pd.Series(dtype="string"),
                "board_downgraded_urls": pd.Series(dtype="int64"),
                "baseline_downgraded_urls": pd.Series(dtype="int64"),
                "board_arith_errors": pd.Series(dtype="int64"),
                "baseline_arith_errors": pd.Series(dtype="int64"),
            }
        )
        return totals, empty_df, None, ""

    demo_df = pd.DataFrame(records)
    chart_df = pd.DataFrame(
        [
            {
                "Metric": "Downgraded URLs",
                "Board": board_urls,
                "Baseline": baseline_urls,
            },
            {
                "Metric": "Arithmetic errors",
                "Board": board_arith,
                "Baseline": baseline_arith,
            },
        ]
    )
    option: dict[str, Any] = {
        "legend": {},
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 56, "right": 24, "top": 40, "bottom": 28},
        "dataset": {"source": chart_df},
        "xAxis": {"type": "category"},
        "yAxis": {"type": "value"},
        "series": [
            {"type": "bar", "name": "Board"},
            {"type": "bar", "name": "Baseline"},
        ],
    }
    alt = (
        f"Board vs Baseline across {len(assignments)} ideas: "
        f"{board_arith} vs {baseline_arith} arithmetic errors and "
        f"{board_urls} vs {baseline_urls} downgraded URLs"
    )
    return totals, demo_df, option, alt

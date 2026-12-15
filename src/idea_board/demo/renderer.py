"""Shared label-stripped Markdown renderer for blind comparative demo reports."""

from __future__ import annotations

from idea_board.config import URL_CHECK_DISCLOSURE
from idea_board.domain.models import (
    BaselineReport,
    Claim,
    FinalDecision,
    FinancialInput,
    FinancialModelOutput,
    IdeaBrief,
    ScenarioMetrics,
)

FIXED_REPORT_SECTIONS: tuple[str, ...] = (
    "Score & Verdict",
    "Executive Summary",
    "Financial Inputs & Scenarios",
    "Claims & Provenance",
    "Unblock/Kill Criteria",
    "URL Check Disclosure",
)


def _format_opt_float(val: float | None, suffix: str = "") -> str:
    if val is None:
        return "N/A"
    return f"{val:.2f}{suffix}"


def _render_shared_markdown(
    *,
    idea_title: str,
    system_label: str,
    brief: IdeaBrief,
    score: float | None,
    verdict: str | None,
    executive_summary: str,
    financial_inputs: list[FinancialInput],
    scenarios: dict[str, ScenarioMetrics],
    claims: list[Claim],
    unblock_or_kill_criteria: list[str],
    url_check_disclosure: str,
) -> str:
    lines: list[str] = [
        f"# {idea_title} — {system_label}",
        "",
        f"**Business Type**: {brief.business_type.value} | "
        f"**Rough Budget**: ${brief.rough_budget_usd:,.2f} | "
        f"**Rough Timeline**: {brief.rough_timeline_months} months",
        "",
        "## Score & Verdict",
        f"- **Score**: {score:.1f}/100" if score is not None else "- **Score**: N/A",
        f"- **Verdict**: {verdict or 'N/A'}",
        "",
        "## Executive Summary",
        executive_summary or "No summary provided.",
        "",
        "## Financial Inputs & Scenarios",
        "| Input | Value | Provenance | Source / Rationale |",
        "| --- | --- | --- | --- |",
    ]
    for inp in financial_inputs:
        detail = inp.source_url or inp.rationale or "-"
        lines.append(f"| `{inp.name}` | {inp.value:.4g} | {inp.provenance.value} | {detail} |")

    lines.extend(
        [
            "",
            "| Scenario | Monthly Rev | Monthly Burn | Runway | LTV | LTV:CAC | Break-Even |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for key in ("worst", "base", "best"):
        sc = scenarios[key]
        lines.append(
            f"| {key.title()} | ${sc.monthly_revenue_usd:,.2f} | ${sc.monthly_burn_usd:,.2f} | "
            f"{_format_opt_float(sc.runway_months, ' mo')} | ${sc.ltv_usd:,.2f} | "
            f"{sc.ltv_cac_ratio:.2f}x | {_format_opt_float(sc.break_even_months, ' mo')} |"
        )

    lines.extend(["", "## Claims & Provenance"])
    if not claims:
        lines.append("- No claims recorded.")
    else:
        for c in claims:
            ref = c.source_url or c.formula_name or c.rationale or "-"
            lines.append(
                f"- [{c.evidence_type} | {c.confidence}] {c.statement} (ref: {ref})"
            )

    lines.extend(["", "## Unblock/Kill Criteria"])
    if not unblock_or_kill_criteria:
        lines.append("- None specified.")
    else:
        for item in unblock_or_kill_criteria:
            lines.append(f"- {item}")

    lines.extend(
        [
            "",
            "## URL Check Disclosure",
            url_check_disclosure or URL_CHECK_DISCLOSURE,
            "",
        ]
    )
    return "\n".join(lines)


def render_board_report(
    *,
    idea_title: str,
    system_label: str,
    brief: IdeaBrief,
    decision: FinalDecision,
    financial_model: FinancialModelOutput,
    claims: list[Claim],
) -> str:
    """Render Board evaluation output through the shared label-stripped template."""
    seen_computed = {
        (c.evidence_type, c.formula_name, c.statement)
        for c in claims
        if c.evidence_type == "COMPUTED"
    }
    extra_computed = [
        c
        for c in financial_model.computed_claims
        if (c.evidence_type, c.formula_name, c.statement) not in seen_computed
    ]
    return _render_shared_markdown(
        idea_title=idea_title,
        system_label=system_label,
        brief=brief,
        score=decision.score,
        verdict=decision.final_verdict,
        executive_summary=decision.executive_summary,
        financial_inputs=financial_model.inputs,
        scenarios={
            "worst": financial_model.worst,
            "base": financial_model.base,
            "best": financial_model.best,
        },
        claims=claims + extra_computed,
        unblock_or_kill_criteria=decision.unblock_or_kill_criteria,
        url_check_disclosure=decision.url_check_disclosure,
    )


def render_baseline_report(
    *,
    idea_title: str,
    system_label: str,
    brief: IdeaBrief,
    report: BaselineReport,
) -> str:
    """Render single-pass baseline output through the identical label-stripped template."""
    return _render_shared_markdown(
        idea_title=idea_title,
        system_label=system_label,
        brief=brief,
        score=report.score,
        verdict=report.verdict,
        executive_summary=report.executive_summary,
        financial_inputs=report.financial_inputs,
        scenarios=dict(report.reported_scenarios),
        claims=report.claims,
        unblock_or_kill_criteria=report.unblock_or_kill_criteria,
        url_check_disclosure=report.url_check_disclosure,
    )

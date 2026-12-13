"""Deterministic Neutral Judge Score aggregation and conditional Veto resolution."""

from __future__ import annotations

from dataclasses import dataclass

from idea_board.domain.models import (
    BlockerCategory,
    FinancialModelOutput,
    JudgeRubricOutput,
    VerdictType,
    Veto,
)

WEIGHT_MARKET = 0.30
WEIGHT_UNIT_ECONOMICS = 0.25
WEIGHT_TECHNICAL = 0.20
WEIGHT_RISK = 0.25

VERDICT_STRICTNESS: dict[VerdictType, int] = {"GO": 0, "PIVOT": 1, "KILL": 2}


@dataclass(frozen=True)
class VerdictResolution:
    """Deterministic scoring and Veto resolution output."""

    score: float
    base_verdict: VerdictType
    final_verdict: VerdictType
    veto_capped: bool
    veto_cap_reasons: list[str]
    defaulted_inputs_to_validate: list[str]


def compute_weighted_score(judge_scores: JudgeRubricOutput) -> float:
    """Compute weighted 0-100 Score from Neutral Judge sub-scores."""
    weighted = (
        WEIGHT_MARKET * judge_scores.market_demand.score
        + WEIGHT_UNIT_ECONOMICS * judge_scores.unit_economics.score
        + WEIGHT_TECHNICAL * judge_scores.technical_feasibility.score
        + WEIGHT_RISK * judge_scores.risk_defensibility.score
    )
    return round(weighted, 1)


def map_base_verdict(score: float) -> VerdictType:
    """Map numeric 0-100 Score to base GO / PIVOT / KILL Verdict."""
    if score >= 70.0:
        return "GO"
    if score >= 45.0:
        return "PIVOT"
    return "KILL"


def _stricter(a: VerdictType, b: VerdictType) -> VerdictType:
    return a if VERDICT_STRICTNESS[a] >= VERDICT_STRICTNESS[b] else b


def resolve_verdict(
    judge_scores: JudgeRubricOutput,
    financial_model: FinancialModelOutput,
    vetoes: list[Veto],
) -> VerdictResolution:
    """Compute Score, base Verdict, and apply conditional Standing Veto caps."""
    score = compute_weighted_score(judge_scores)
    base_verdict = map_base_verdict(score)
    final_verdict: VerdictType = base_verdict

    standing_vetoes = [v for v in vetoes if v.status == "STANDING"]
    veto_cap_reasons: list[str] = []
    defaulted_inputs_to_validate = list(financial_model.defaulted_input_names)

    for veto in standing_vetoes:
        category = veto.blocker.category
        veto_cap_reasons.append(f"[{category.value}] {veto.blocker.description}")

        if category == BlockerCategory.NEGATIVE_UNIT_ECONOMICS:
            if (
                financial_model.best_case_unit_economics_negative
                and not financial_model.unit_economics_uses_defaulted_inputs
            ):
                final_verdict = _stricter(final_verdict, "KILL")
            else:
                final_verdict = _stricter(final_verdict, "PIVOT")
        elif category == BlockerCategory.TECHNICAL_INFEASIBILITY:
            if judge_scores.technical_feasibility.score <= 25:
                final_verdict = _stricter(final_verdict, "KILL")
            else:
                final_verdict = _stricter(final_verdict, "PIVOT")
        else:
            final_verdict = _stricter(final_verdict, "PIVOT")

    veto_capped = final_verdict != base_verdict
    return VerdictResolution(
        score=score,
        base_verdict=base_verdict,
        final_verdict=final_verdict,
        veto_capped=veto_capped,
        veto_cap_reasons=veto_cap_reasons,
        defaulted_inputs_to_validate=defaulted_inputs_to_validate,
    )

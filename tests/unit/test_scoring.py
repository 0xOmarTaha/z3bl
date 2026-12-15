"""Offline unit tests for Neutral Judge weighted Score aggregation and Veto resolution."""

from __future__ import annotations

import pytest

from idea_board.domain.cfo_engine import compute_financial_model
from idea_board.domain.models import (
    Blocker,
    BlockerCategory,
    BusinessType,
    DimensionScore,
    FinancialInput,
    IdeaBrief,
    InputProvenance,
    JudgeRubricOutput,
    Veto,
)
from idea_board.domain.scoring import (
    compute_weighted_score,
    map_base_verdict,
    resolve_verdict,
)


def _dim(score: int) -> DimensionScore:
    if score <= 25:
        band = "Broken (0-25)"
    elif score <= 50:
        band = "Weak (26-50)"
    elif score <= 75:
        band = "Viable with Gaps (51-75)"
    else:
        band = "Strong (76-100)"
    return DimensionScore(score=score, band=band, rationale="Rubric rationale.")


def _judge(market: int, econ: int, tech: int, risk: int) -> JudgeRubricOutput:
    return JudgeRubricOutput(
        market_demand=_dim(market),
        unit_economics=_dim(econ),
        technical_feasibility=_dim(tech),
        risk_defensibility=_dim(risk),
    )


def _brief() -> IdeaBrief:
    return IdeaBrief(
        business_type=BusinessType.B2B_SAAS,
        problem="Automated invoice reconciliation for small accounting practices.",
        target_customer="Independent bookkeeping practices with 2 to 15 staff.",
        monetization_model="Tiered monthly SaaS subscription starting at $49 per seat.",
        rough_budget_usd=10_000.0,
        rough_timeline_months=6,
    )


def _model(
    *,
    best_negative: bool = False,
    defaulted_unit_econ: bool = False,
):
    if defaulted_unit_econ:
        return compute_financial_model(_brief(), {})
    price = 10.0 if best_negative else 100.0
    cac = 500.0 if best_negative else 100.0
    churn = 0.50 if best_negative else 0.05
    prov = InputProvenance.ASSUMPTION
    return compute_financial_model(
        _brief(),
        {
            "price_monthly_usd": FinancialInput(
                name="price_monthly_usd", value=price, provenance=prov, rationale="r"
            ),
            "cac_usd": FinancialInput(
                name="cac_usd", value=cac, provenance=prov, rationale="r"
            ),
            "monthly_churn_rate": FinancialInput(
                name="monthly_churn_rate", value=churn, provenance=prov, rationale="r"
            ),
            "monthly_infra_usd": FinancialInput(
                name="monthly_infra_usd", value=100.0, provenance=prov, rationale="r"
            ),
            "build_cost_usd": FinancialInput(
                name="build_cost_usd", value=5_000.0, provenance=prov, rationale="r"
            ),
        },
    )


def _veto(
    veto_id: str,
    category: BlockerCategory,
    status: str = "STANDING",
    description: str = "Severe blocker",
) -> Veto:
    return Veto(
        veto_id=veto_id,
        blocker=Blocker(
            category=category,
            target_role="cfo",
            description=description,
            affected_inputs=["price_monthly_usd"],
        ),
        status=status,  # type: ignore[arg-type]
    )


def test_weighted_score_uses_30_25_20_25_weights() -> None:
    judge = _judge(80, 60, 70, 50)
    # 0.30*80 + 0.25*60 + 0.20*70 + 0.25*50 = 24 + 15 + 14 + 12.5 = 65.5
    assert compute_weighted_score(judge) == pytest.approx(65.5)


@pytest.mark.parametrize(
    ("score", "expected"),
    [(70.0, "GO"), (69.9, "PIVOT"), (45.0, "PIVOT"), (44.9, "KILL")],
)
def test_base_verdict_threshold_boundaries(score: float, expected: str) -> None:
    assert map_base_verdict(score) == expected


def test_defaulted_inputs_without_standing_veto_do_not_cap_go() -> None:
    res = resolve_verdict(
        _judge(80, 80, 80, 80),
        _model(defaulted_unit_econ=True),
        [],
    )
    assert res.base_verdict == "GO"
    assert res.final_verdict == "GO"
    assert res.veto_capped is False
    assert set(res.defaulted_inputs_to_validate) == {
        "price_monthly_usd",
        "cac_usd",
        "monthly_churn_rate",
        "monthly_infra_usd",
        "build_cost_usd",
    }


def test_standing_negative_unit_economics_forces_kill_when_best_case_negative_and_non_defaulted() -> None:
    res = resolve_verdict(
        _judge(80, 80, 80, 80),
        _model(best_negative=True, defaulted_unit_econ=False),
        [_veto("v1", BlockerCategory.NEGATIVE_UNIT_ECONOMICS)],
    )
    assert res.base_verdict == "GO"
    assert res.final_verdict == "KILL"
    assert res.veto_capped is True


def test_standing_negative_unit_economics_caps_at_pivot_when_unit_econ_defaulted() -> None:
    # Force best_case_unit_economics_negative=True while unit_economics_uses_defaulted_inputs=True
    fm = _model(defaulted_unit_econ=True).model_copy(
        update={"best_case_unit_economics_negative": True}
    )
    res = resolve_verdict(
        _judge(80, 80, 80, 80),
        fm,
        [_veto("v1", BlockerCategory.NEGATIVE_UNIT_ECONOMICS)],
    )
    assert res.base_verdict == "GO"
    assert res.final_verdict == "PIVOT"
    assert res.veto_capped is True
    assert "price_monthly_usd" in res.defaulted_inputs_to_validate


def test_standing_technical_infeasibility_forces_kill_only_when_tech_score_le_25() -> None:
    res_kill = resolve_verdict(
        _judge(90, 90, 25, 90),  # 0.3*90+0.25*90+0.2*25+0.25*90 = 77.0 -> GO
        _model(),
        [_veto("v1", BlockerCategory.TECHNICAL_INFEASIBILITY)],
    )
    assert res_kill.final_verdict == "KILL"
    assert res_kill.veto_capped is True

    res_pivot = resolve_verdict(
        _judge(90, 90, 26, 90),
        _model(),
        [_veto("v1", BlockerCategory.TECHNICAL_INFEASIBILITY)],
    )
    assert res_pivot.final_verdict == "PIVOT"
    assert res_pivot.veto_capped is True


@pytest.mark.parametrize(
    "category",
    [
        BlockerCategory.ENTRENCHED_FREE_INCUMBENT,
        BlockerCategory.UNJUSTIFIED_CRITICAL_ASSUMPTION,
    ],
)
def test_other_standing_vetoes_cap_go_at_pivot(category: BlockerCategory) -> None:
    res = resolve_verdict(
        _judge(80, 80, 80, 80),
        _model(),
        [_veto("v1", category)],
    )
    assert res.base_verdict == "GO"
    assert res.final_verdict == "PIVOT"
    assert res.veto_capped is True


def test_standing_veto_on_already_pivot_base_discloses_reasons_with_veto_capped_false() -> None:
    res = resolve_verdict(
        _judge(60, 60, 60, 60),
        _model(),
        [_veto("v1", BlockerCategory.ENTRENCHED_FREE_INCUMBENT, description="Free rival")],
    )
    assert res.base_verdict == "PIVOT"
    assert res.final_verdict == "PIVOT"
    assert res.veto_capped is False
    assert len(res.veto_cap_reasons) == 1


def test_multi_veto_ignores_resolved_and_applies_strictest_standing_precedence() -> None:
    res = resolve_verdict(
        _judge(90, 90, 20, 90),
        _model(defaulted_unit_econ=True),
        [
            _veto("v_res", BlockerCategory.NEGATIVE_UNIT_ECONOMICS, status="RESOLVED", description="Fixed"),
            _veto("v_inc", BlockerCategory.ENTRENCHED_FREE_INCUMBENT, status="STANDING", description="Incumbent"),
            _veto("v_tech", BlockerCategory.TECHNICAL_INFEASIBILITY, status="STANDING", description="Impossible"),
        ],
    )
    assert res.final_verdict == "KILL"
    assert res.veto_capped is True
    assert len(res.veto_cap_reasons) == 2
    assert not any("Fixed" in r for r in res.veto_cap_reasons)

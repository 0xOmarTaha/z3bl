"""Offline unit tests for deterministic CFO financial engine and benchmark defaults."""

from __future__ import annotations

import pytest

from idea_board.domain.benchmarks import get_benchmark_defaults
from idea_board.domain.cfo_engine import compute_financial_model, count_cfo_arithmetic_errors
from idea_board.domain.models import (
    BusinessType,
    FinancialInput,
    IdeaBrief,
    InputProvenance,
)


def _make_brief(
    *,
    business_type: BusinessType = BusinessType.B2B_SAAS,
    rough_budget_usd: float = 12_000.0,
    rough_timeline_months: int = 6,
) -> IdeaBrief:
    return IdeaBrief(
        business_type=business_type,
        problem="Automated invoice reconciliation for small accounting practices.",
        target_customer="Independent bookkeeping practices with 2 to 15 staff.",
        monetization_model="Tiered monthly SaaS subscription starting at $49 per seat.",
        rough_budget_usd=rough_budget_usd,
        rough_timeline_months=rough_timeline_months,
    )


def _make_inputs(
    price: float = 50.0,
    cac: float = 100.0,
    churn: float = 0.05,
    infra: float = 200.0,
    build: float = 6_000.0,
    *,
    provenance: InputProvenance = InputProvenance.ASSUMPTION,
) -> dict[str, FinancialInput]:
    return {
        "price_monthly_usd": FinancialInput(
            name="price_monthly_usd", value=price, provenance=provenance
        ),
        "cac_usd": FinancialInput(name="cac_usd", value=cac, provenance=provenance),
        "monthly_churn_rate": FinancialInput(
            name="monthly_churn_rate", value=churn, provenance=provenance
        ),
        "monthly_infra_usd": FinancialInput(
            name="monthly_infra_usd", value=infra, provenance=provenance
        ),
        "build_cost_usd": FinancialInput(
            name="build_cost_usd", value=build, provenance=provenance
        ),
    }


def test_base_scenario_closed_form_formulas_match_spec() -> None:
    brief = _make_brief(rough_budget_usd=12_000.0, rough_timeline_months=6)
    output = compute_financial_model(brief, _make_inputs())

    # Base: price=50, cac=100, churn=0.05, infra=200, build=6000, new_customers=10
    expected_ltv = round(50.0 / 0.05, 2)  # 1000.0
    expected_ltv_cac = round(1000.0 / 100.0, 2)  # 10.0
    expected_rev = round(10 * 50.0 * (1.0 - (1.0 - 0.05) ** 12) / 0.05, 2)
    # acq = 1000, amortized_build = 1000, infra = 200 -> costs = 2200
    expected_raw_burn = (200.0 + 1000.0 + 1000.0) - expected_rev
    expected_burn = 0.0 if expected_raw_burn <= 0 else round(max(expected_raw_burn, 1.0), 2)

    assert output.base.ltv_usd == expected_ltv
    assert output.base.ltv_cac_ratio == expected_ltv_cac
    assert output.base.unit_economics_positive is True
    assert output.base.monthly_revenue_usd == expected_rev
    assert output.base.monthly_burn_usd == expected_burn
    assert output.base.runway_months is None  # profitable in steady-state Year 1


def test_ltv_equal_to_cac_is_not_unit_economics_positive() -> None:
    brief = _make_brief()
    # price=50, churn=0.10 -> LTV=500; cac=500 -> LTV == CAC
    output = compute_financial_model(brief, _make_inputs(price=50.0, cac=500.0, churn=0.10))
    assert output.base.ltv_usd == 500.0
    assert output.base.unit_economics_positive is False


def test_profitable_zero_net_burn_yields_none_runway() -> None:
    brief = _make_brief(rough_budget_usd=5_000.0, rough_timeline_months=6)
    output = compute_financial_model(
        brief, _make_inputs(price=200.0, cac=10.0, churn=0.05, infra=50.0, build=600.0)
    )
    assert output.base.monthly_burn_usd == 0.0
    assert output.base.runway_months is None


def test_zero_budget_with_positive_burn_yields_zero_runway_and_required_funding() -> None:
    brief = _make_brief(rough_budget_usd=0.0, rough_timeline_months=6)
    output = compute_financial_model(
        brief, _make_inputs(price=10.0, cac=100.0, churn=0.10, infra=500.0, build=6_000.0)
    )
    assert output.base.monthly_burn_usd > 0.0
    assert output.base.runway_months == 0.0
    assert output.required_funding_usd > 6_000.0


def test_required_funding_is_never_negative() -> None:
    brief = _make_brief(rough_budget_usd=0.0, rough_timeline_months=6)
    output = compute_financial_model(
        brief, _make_inputs(price=500.0, cac=10.0, churn=0.02, infra=10.0, build=0.0)
    )
    assert output.required_funding_usd == 0.0


def test_unachievable_break_even_returns_none() -> None:
    brief = _make_brief()
    # price=10, churn=0.50 -> max monthly rev = 10 * 10 * (1 - 0.5^12)/0.5 ~= 200
    # acq = 10 * 100 = 1000 -> operating profit < 0
    output = compute_financial_model(
        brief, _make_inputs(price=10.0, cac=100.0, churn=0.50, infra=200.0, build=5_000.0)
    )
    assert output.base.break_even_months is None
    assert output.best_case_unit_economics_negative is True


def test_safe_denominator_guards_prevent_zero_division() -> None:
    brief = _make_brief()
    output = compute_financial_model(
        brief, _make_inputs(price=20.0, cac=0.0, churn=0.0, infra=50.0, build=1_000.0)
    )
    # eff_churn = 0.005 -> LTV = 4000.0; eff_cac = 1.0 -> LTV:CAC = 4000.0
    assert output.base.ltv_usd == 4000.0
    assert output.base.ltv_cac_ratio == 4000.0


@pytest.mark.parametrize(
    ("business_type", "expected_price"),
    [
        (BusinessType.B2B_SAAS, 49.0),
        (BusinessType.CONSUMER_APP, 9.99),
        (BusinessType.MARKETPLACE, 29.0),
        (BusinessType.DEV_TOOL, 29.0),
        (BusinessType.OTHER_DIGITAL, 19.0),
    ],
)
def test_all_five_business_type_defaults_apply_when_missing(
    business_type: BusinessType, expected_price: float
) -> None:
    brief = _make_brief(business_type=business_type)
    output = compute_financial_model(brief, {})
    by_name = {inp.name: inp for inp in output.inputs}
    assert by_name["price_monthly_usd"].value == expected_price
    assert by_name["price_monthly_usd"].provenance == InputProvenance.DEFAULTED_ASSUMPTION
    assert output.assumption_ratio == 1.0
    assert len(output.defaulted_input_names) == 5
    assert output.unit_economics_uses_defaulted_inputs is True


def test_infra_and_build_defaults_do_not_flag_unit_economics_defaulted() -> None:
    brief = _make_brief()
    partial = {
        "price_monthly_usd": FinancialInput(
            name="price_monthly_usd",
            value=49.0,
            provenance=InputProvenance.SOURCED,
            source_url="https://example.com/pricing",
        ),
        "cac_usd": FinancialInput(
            name="cac_usd",
            value=200.0,
            provenance=InputProvenance.ASSUMPTION,
            rationale="B2B benchmark",
        ),
        "monthly_churn_rate": FinancialInput(
            name="monthly_churn_rate",
            value=0.05,
            provenance=InputProvenance.ASSUMPTION,
            rationale="SMB SaaS benchmark",
        ),
    }
    output = compute_financial_model(brief, partial)
    assert output.unit_economics_uses_defaulted_inputs is False
    assert set(output.defaulted_input_names) == {"monthly_infra_usd", "build_cost_usd"}
    assert output.assumption_ratio == pytest.approx(4 / 5)


def test_computed_claims_carry_canonical_formula_names() -> None:
    brief = _make_brief()
    output = compute_financial_model(brief, _make_inputs())
    formula_names = {c.formula_name for c in output.computed_claims}
    assert all(c.evidence_type == "COMPUTED" for c in output.computed_claims)
    assert {
        "ltv_usd",
        "ltv_cac_ratio",
        "monthly_revenue_usd",
        "monthly_burn_usd",
        "runway_months",
        "break_even_months",
        "required_funding_usd",
    }.issubset(formula_names)


def test_count_cfo_arithmetic_errors_zero_on_exact_output() -> None:
    brief = _make_brief()
    output = compute_financial_model(brief, _make_inputs())
    reported = {"worst": output.worst, "base": output.base, "best": output.best}
    assert count_cfo_arithmetic_errors(output.inputs, reported, brief) == 0


def test_count_cfo_arithmetic_errors_detects_drift_and_none_mismatch() -> None:
    brief = _make_brief()
    output = compute_financial_model(brief, _make_inputs())
    mutated_base = output.base.model_copy(
        update={
            "ltv_usd": output.base.ltv_usd + 20.0,  # >1% and >0.05
            "runway_months": 12.0,  # None vs numeric mismatch
        }
    )
    reported = {"worst": output.worst, "base": mutated_base, "best": output.best}
    assert count_cfo_arithmetic_errors(output.inputs, reported, brief) == 2


def test_benchmark_table_contains_all_five_business_types() -> None:
    for bt in BusinessType:
        defaults = get_benchmark_defaults(bt)
        assert set(defaults.keys()) == {
            "price_monthly_usd",
            "cac_usd",
            "monthly_churn_rate",
            "monthly_infra_usd",
            "build_cost_usd",
        }

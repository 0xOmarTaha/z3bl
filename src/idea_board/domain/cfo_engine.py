"""Deterministic Python CFO financial modeling engine and arithmetic verifier."""

from __future__ import annotations

from typing import Literal

from idea_board.domain.benchmarks import (
    MAX_WORST_CHURN_RATE,
    MIN_POSITIVE_BURN_USD,
    UNIT_ECONOMICS_INPUT_NAMES,
    get_benchmark_defaults,
    safe_cac,
    safe_churn,
)
from idea_board.domain.models import (
    CFO_INPUT_KEYS,
    Claim,
    FinancialInput,
    FinancialInputName,
    FinancialModelOutput,
    IdeaBrief,
    InputProvenance,
    ScenarioMetrics,
)

SCENARIO_MULTIPLIERS: dict[str, dict[str, float | int]] = {
    "worst": {
        "price": 0.80,
        "cac": 1.30,
        "churn": 1.30,
        "infra": 1.25,
        "build": 1.25,
        "new_customers": 5,
    },
    "base": {
        "price": 1.00,
        "cac": 1.00,
        "churn": 1.00,
        "infra": 1.00,
        "build": 1.00,
        "new_customers": 10,
    },
    "best": {
        "price": 1.20,
        "cac": 0.80,
        "churn": 0.80,
        "infra": 0.90,
        "build": 0.90,
        "new_customers": 20,
    },
}


def _resolve_inputs(
    brief: IdeaBrief,
    provided_inputs: dict[str, FinancialInput] | list[FinancialInput],
) -> list[FinancialInput]:
    """Merge provided CFO inputs with documented BusinessType defaults."""
    if isinstance(provided_inputs, list):
        provided_map = {item.name: item for item in provided_inputs}
    else:
        provided_map = dict(provided_inputs)

    defaults = get_benchmark_defaults(brief.business_type)
    resolved: list[FinancialInput] = []
    for key in CFO_INPUT_KEYS:
        name: FinancialInputName = key  # type: ignore[assignment]
        if name in provided_map:
            resolved.append(provided_map[name])
        else:
            resolved.append(
                FinancialInput(
                    name=name,
                    value=defaults[name],
                    provenance=InputProvenance.DEFAULTED_ASSUMPTION,
                    source_url=None,
                    rationale=f"Documented {brief.business_type.value} benchmark default.",
                )
            )
    return resolved


def _compute_scenario(
    scenario_name: Literal["worst", "base", "best"],
    values: dict[str, float],
    brief: IdeaBrief,
) -> tuple[ScenarioMetrics, float]:
    """Compute closed-form Year-1 / 12-month metrics and return (metrics, eff_cac)."""
    mult = SCENARIO_MULTIPLIERS[scenario_name]
    eff_price = max(0.0, values["price_monthly_usd"] * float(mult["price"]))
    eff_cac = safe_cac(values["cac_usd"] * float(mult["cac"]))
    raw_churn = values["monthly_churn_rate"] * float(mult["churn"])
    if scenario_name == "worst":
        eff_churn = safe_churn(min(raw_churn, MAX_WORST_CHURN_RATE))
    else:
        eff_churn = safe_churn(raw_churn)
    eff_infra = max(0.0, values["monthly_infra_usd"] * float(mult["infra"]))
    eff_build = max(0.0, values["build_cost_usd"] * float(mult["build"]))
    monthly_new_customers = int(mult["new_customers"])

    ltv_usd = round(eff_price / eff_churn, 2)
    ltv_cac_ratio = round(ltv_usd / eff_cac, 2)
    unit_economics_positive = ltv_usd > eff_cac

    monthly_revenue_usd = round(
        monthly_new_customers * eff_price * (1.0 - (1.0 - eff_churn) ** 12) / eff_churn,
        2,
    )
    monthly_acquisition_spend = monthly_new_customers * eff_cac
    amortized_build_monthly = eff_build / brief.rough_timeline_months
    raw_net_burn = (
        eff_infra + monthly_acquisition_spend + amortized_build_monthly
    ) - monthly_revenue_usd

    if raw_net_burn <= 0.0:
        monthly_burn_usd = 0.0
        runway_months = None
    else:
        monthly_burn_usd = round(max(raw_net_burn, MIN_POSITIVE_BURN_USD), 2)
        runway_months = round(brief.rough_budget_usd / monthly_burn_usd, 2)

    monthly_operating_profit = monthly_revenue_usd - (eff_infra + monthly_acquisition_spend)
    break_even_months = (
        round(eff_build / monthly_operating_profit, 2)
        if monthly_operating_profit > 0.0
        else None
    )

    metrics = ScenarioMetrics(
        monthly_revenue_usd=monthly_revenue_usd,
        monthly_burn_usd=monthly_burn_usd,
        runway_months=runway_months,
        ltv_usd=ltv_usd,
        ltv_cac_ratio=ltv_cac_ratio,
        break_even_months=break_even_months,
        unit_economics_positive=unit_economics_positive,
    )
    return metrics, eff_cac


def _compute_required_funding_usd(values: dict[str, float], brief: IdeaBrief) -> float:
    """Compute base-scenario max cumulative cash shortfall over rough_timeline_months."""
    eff_price = max(0.0, values["price_monthly_usd"])
    eff_cac = safe_cac(values["cac_usd"])
    eff_churn = safe_churn(values["monthly_churn_rate"])
    eff_infra = max(0.0, values["monthly_infra_usd"])
    eff_build = max(0.0, values["build_cost_usd"])
    monthly_new_customers = 10
    monthly_acquisition_spend = monthly_new_customers * eff_cac

    cumulative = eff_build
    max_shortfall = cumulative
    for k in range(1, brief.rough_timeline_months + 1):
        month_rev = (
            monthly_new_customers
            * eff_price
            * (1.0 - (1.0 - eff_churn) ** k)
            / eff_churn
        )
        month_op_burn = (eff_infra + monthly_acquisition_spend) - month_rev
        cumulative += month_op_burn
        if cumulative > max_shortfall:
            max_shortfall = cumulative

    return round(max(0.0, max_shortfall), 2)


def compute_financial_model(
    brief: IdeaBrief,
    provided_inputs: dict[str, FinancialInput] | list[FinancialInput],
) -> FinancialModelOutput:
    """Execute deterministic CFO financial formulas across worst/base/best scenarios."""
    inputs = _resolve_inputs(brief, provided_inputs)
    values = {inp.name: float(inp.value) for inp in inputs}

    worst, _ = _compute_scenario("worst", values, brief)
    base, _ = _compute_scenario("base", values, brief)
    best, _ = _compute_scenario("best", values, brief)
    required_funding_usd = _compute_required_funding_usd(values, brief)

    assumption_count = sum(
        1
        for inp in inputs
        if inp.provenance in (InputProvenance.ASSUMPTION, InputProvenance.DEFAULTED_ASSUMPTION)
    )
    assumption_ratio = round(assumption_count / len(CFO_INPUT_KEYS), 4)
    defaulted_input_names = [
        inp.name for inp in inputs if inp.provenance == InputProvenance.DEFAULTED_ASSUMPTION
    ]
    unit_economics_uses_defaulted_inputs = any(
        name in UNIT_ECONOMICS_INPUT_NAMES for name in defaulted_input_names
    )
    best_case_unit_economics_negative = not best.unit_economics_positive

    runway_str = (
        "Profitable / zero net burn"
        if base.runway_months is None
        else f"{base.runway_months:.2f} months"
    )
    break_even_str = (
        "Unachievable in Year-1 steady state"
        if base.break_even_months is None
        else f"{base.break_even_months:.2f} months"
    )
    computed_claims = [
        Claim(
            statement=f"Base-case LTV is ${base.ltv_usd:,.2f}.",
            evidence_type="COMPUTED",
            formula_name="ltv_usd",
            confidence="HIGH",
        ),
        Claim(
            statement=f"Base-case LTV:CAC ratio is {base.ltv_cac_ratio:.2f}x.",
            evidence_type="COMPUTED",
            formula_name="ltv_cac_ratio",
            confidence="HIGH",
        ),
        Claim(
            statement=f"Base-case Year-1 steady-state monthly revenue is ${base.monthly_revenue_usd:,.2f}.",
            evidence_type="COMPUTED",
            formula_name="monthly_revenue_usd",
            confidence="HIGH",
        ),
        Claim(
            statement=f"Base-case monthly net burn is ${base.monthly_burn_usd:,.2f}.",
            evidence_type="COMPUTED",
            formula_name="monthly_burn_usd",
            confidence="HIGH",
        ),
        Claim(
            statement=f"Base-case runway is {runway_str}.",
            evidence_type="COMPUTED",
            formula_name="runway_months",
            confidence="HIGH",
        ),
        Claim(
            statement=f"Base-case break-even timeline is {break_even_str}.",
            evidence_type="COMPUTED",
            formula_name="break_even_months",
            confidence="HIGH",
        ),
        Claim(
            statement=(
                f"Base-case required funding over {brief.rough_timeline_months} months "
                f"is ${required_funding_usd:,.2f}."
            ),
            evidence_type="COMPUTED",
            formula_name="required_funding_usd",
            confidence="HIGH",
        ),
    ]

    return FinancialModelOutput(
        inputs=inputs,
        worst=worst,
        base=base,
        best=best,
        assumption_ratio=assumption_ratio,
        defaulted_input_names=defaulted_input_names,
        unit_economics_uses_defaulted_inputs=unit_economics_uses_defaulted_inputs,
        best_case_unit_economics_negative=best_case_unit_economics_negative,
        required_funding_usd=required_funding_usd,
        computed_claims=computed_claims,
    )


def count_cfo_arithmetic_errors(
    financial_inputs: list[FinancialInput],
    reported_scenarios: dict[Literal["worst", "base", "best"], ScenarioMetrics],
    brief: IdeaBrief,
) -> int:
    """Verify reported scenario metrics against deterministic CFO formulas."""
    expected_model = compute_financial_model(brief, financial_inputs)
    expected_map: dict[str, ScenarioMetrics] = {
        "worst": expected_model.worst,
        "base": expected_model.base,
        "best": expected_model.best,
    }
    fields = (
        "monthly_revenue_usd",
        "monthly_burn_usd",
        "runway_months",
        "ltv_usd",
        "ltv_cac_ratio",
        "break_even_months",
    )

    errors = 0
    for scenario_key, expected_metrics in expected_map.items():
        reported_metrics = reported_scenarios.get(scenario_key)  # type: ignore[arg-type]
        if reported_metrics is None:
            errors += len(fields)
            continue
        for field in fields:
            exp_val = getattr(expected_metrics, field)
            rep_val = getattr(reported_metrics, field)
            if (exp_val is None) != (rep_val is None):
                errors += 1
            elif exp_val is not None and rep_val is not None:
                abs_diff = abs(float(rep_val) - float(exp_val))
                rel_diff = abs_diff / max(abs(float(exp_val)), 1e-9)
                if rel_diff > 0.01 and abs_diff > 0.05:
                    errors += 1
    return errors

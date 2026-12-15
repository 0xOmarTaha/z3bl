"""Documented 5-business-type CFO benchmark defaults and safe denominator guards."""

from __future__ import annotations

from idea_board.domain.models import BusinessType, FinancialInputName

MIN_CHURN_RATE = 0.005
MAX_WORST_CHURN_RATE = 0.95
MIN_CAC_USD = 1.0
MIN_POSITIVE_BURN_USD = 1.0

UNIT_ECONOMICS_INPUT_NAMES: frozenset[str] = frozenset(
    {"price_monthly_usd", "cac_usd", "monthly_churn_rate"}
)

BENCHMARK_DEFAULTS: dict[BusinessType, dict[FinancialInputName, float]] = {
    BusinessType.B2B_SAAS: {
        "price_monthly_usd": 49.00,
        "cac_usd": 250.00,
        "monthly_churn_rate": 0.05,
        "monthly_infra_usd": 150.00,
        "build_cost_usd": 8000.00,
    },
    BusinessType.CONSUMER_APP: {
        "price_monthly_usd": 9.99,
        "cac_usd": 25.00,
        "monthly_churn_rate": 0.10,
        "monthly_infra_usd": 200.00,
        "build_cost_usd": 6000.00,
    },
    BusinessType.MARKETPLACE: {
        "price_monthly_usd": 29.00,
        "cac_usd": 80.00,
        "monthly_churn_rate": 0.07,
        "monthly_infra_usd": 250.00,
        "build_cost_usd": 10000.00,
    },
    BusinessType.DEV_TOOL: {
        "price_monthly_usd": 29.00,
        "cac_usd": 120.00,
        "monthly_churn_rate": 0.04,
        "monthly_infra_usd": 180.00,
        "build_cost_usd": 7000.00,
    },
    BusinessType.OTHER_DIGITAL: {
        "price_monthly_usd": 19.00,
        "cac_usd": 60.00,
        "monthly_churn_rate": 0.08,
        "monthly_infra_usd": 120.00,
        "build_cost_usd": 5000.00,
    },
}


def get_benchmark_defaults(business_type: BusinessType) -> dict[FinancialInputName, float]:
    """Return a copy of the documented CFO benchmark defaults for a BusinessType."""
    return dict(BENCHMARK_DEFAULTS[business_type])


def safe_churn(monthly_churn_rate: float) -> float:
    """Apply safe lower-bound denominator guard to monthly churn rate."""
    return max(monthly_churn_rate, MIN_CHURN_RATE)


def safe_cac(cac_usd: float) -> float:
    """Apply safe lower-bound denominator guard to CAC."""
    return max(cac_usd, MIN_CAC_USD)

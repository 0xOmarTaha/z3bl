"""Canonical Pydantic domain models and IdeaBrief intake validation."""

from __future__ import annotations

import math
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from idea_board.config import URL_CHECK_DISCLOSURE

MAX_BUDGET_USD = 100_000_000.0
MAX_TIMELINE_MONTHS = 120
MIN_PROSE_LENGTH = 20

CFO_INPUT_KEYS: tuple[str, ...] = (
    "price_monthly_usd",
    "cac_usd",
    "monthly_churn_rate",
    "monthly_infra_usd",
    "build_cost_usd",
)

FinancialInputName = Literal[
    "price_monthly_usd",
    "cac_usd",
    "monthly_churn_rate",
    "monthly_infra_usd",
    "build_cost_usd",
]


class BusinessType(str, Enum):
    """Supported MVP digital business categories."""

    B2B_SAAS = "B2B SaaS"
    CONSUMER_APP = "Consumer App/SaaS"
    MARKETPLACE = "Marketplace"
    DEV_TOOL = "Developer Tool/API"
    OTHER_DIGITAL = "Other Digital"


class IdeaBrief(BaseModel):
    """Immutable structured 6-field Idea Brief submitted by a Founder."""

    model_config = ConfigDict(frozen=True)

    business_type: BusinessType
    problem: str = Field(min_length=MIN_PROSE_LENGTH)
    target_customer: str = Field(min_length=MIN_PROSE_LENGTH)
    monetization_model: str = Field(min_length=MIN_PROSE_LENGTH)
    rough_budget_usd: float = Field(ge=0.0, le=MAX_BUDGET_USD)
    rough_timeline_months: int = Field(ge=1, le=MAX_TIMELINE_MONTHS)


def validate_idea_brief(raw: dict[str, Any]) -> tuple[IdeaBrief | None, dict[str, str]]:
    """Validate raw 6-field intake payload before any LLM or search tool runs."""
    errors: dict[str, str] = {}

    raw_bt = raw.get("business_type")
    parsed_bt: BusinessType | None = None
    if isinstance(raw_bt, BusinessType):
        parsed_bt = raw_bt
    elif isinstance(raw_bt, str):
        try:
            parsed_bt = BusinessType(raw_bt.strip())
        except ValueError:
            errors["business_type"] = (
                "Select a valid Business Type: "
                + ", ".join(bt.value for bt in BusinessType)
                + "."
            )
    else:
        errors["business_type"] = "Business Type is required."

    cleaned_prose: dict[str, str] = {}
    for field_name in ("problem", "target_customer", "monetization_model"):
        val = raw.get(field_name)
        if not isinstance(val, str):
            errors[field_name] = f"{field_name} must be at least {MIN_PROSE_LENGTH} characters."
            continue
        stripped = val.strip()
        if len(stripped) < MIN_PROSE_LENGTH:
            errors[field_name] = (
                f"{field_name} must be at least {MIN_PROSE_LENGTH} non-whitespace characters "
                f"(got {len(stripped)})."
            )
        else:
            cleaned_prose[field_name] = stripped

    raw_budget = raw.get("rough_budget_usd")
    parsed_budget: float | None = None
    if isinstance(raw_budget, bool) or not isinstance(raw_budget, (int, float)):
        errors["rough_budget_usd"] = "Rough Budget (USD) must be a finite number >= 0."
    else:
        budget_f = float(raw_budget)
        if not math.isfinite(budget_f) or budget_f < 0.0 or budget_f > MAX_BUDGET_USD:
            errors["rough_budget_usd"] = (
                f"Rough Budget (USD) must be between 0 and {MAX_BUDGET_USD:,.0f}."
            )
        else:
            parsed_budget = budget_f

    raw_timeline = raw.get("rough_timeline_months")
    parsed_timeline: int | None = None
    if isinstance(raw_timeline, bool) or not isinstance(raw_timeline, int):
        errors["rough_timeline_months"] = (
            f"Rough Timeline (months) must be an integer between 1 and {MAX_TIMELINE_MONTHS}."
        )
    elif raw_timeline < 1 or raw_timeline > MAX_TIMELINE_MONTHS:
        errors["rough_timeline_months"] = (
            f"Rough Timeline (months) must be between 1 and {MAX_TIMELINE_MONTHS}."
        )
    else:
        parsed_timeline = raw_timeline

    if errors or parsed_bt is None or parsed_budget is None or parsed_timeline is None:
        return None, errors

    brief = IdeaBrief(
        business_type=parsed_bt,
        problem=cleaned_prose["problem"],
        target_customer=cleaned_prose["target_customer"],
        monetization_model=cleaned_prose["monetization_model"],
        rough_budget_usd=parsed_budget,
        rough_timeline_months=parsed_timeline,
    )
    return brief, {}


class SearchResult(BaseModel):
    """Single retrieved search snippet stored in SharedState.search_ledger."""

    query: str
    url: str
    title: str
    snippet: str
    provider: Literal["tavily", "serper", "ddg"]
    role: Literal["cto", "cmo"]


class Claim(BaseModel):
    """Discrete factual or numeric assertion with provenance and confidence."""

    statement: str = Field(min_length=1)
    evidence_type: Literal["SOURCED", "COMPUTED", "ASSUMPTION"]
    source_url: str | None = None
    formula_name: str | None = None
    confidence: Literal["HIGH", "MEDIUM", "LOW"] = "MEDIUM"
    rationale: str | None = None
    downgraded_from_sourced: bool = False

    @field_validator("evidence_type", "confidence", mode="before")
    @classmethod
    def _upper_literal(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value


class InputProvenance(str, Enum):
    """Provenance tag for each CFO financial input."""

    SOURCED = "SOURCED"
    ASSUMPTION = "ASSUMPTION"
    DEFAULTED_ASSUMPTION = "DEFAULTED_ASSUMPTION"


class FinancialInput(BaseModel):
    """Single CFO model input with explicit provenance."""

    name: FinancialInputName
    value: float
    provenance: InputProvenance
    source_url: str | None = None
    rationale: str | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _normalize_name(cls, value: Any) -> Any:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("provenance", mode="before")
    @classmethod
    def _normalize_provenance(cls, value: Any) -> Any:
        if isinstance(value, str):
            key = value.strip().upper().replace(" ", "_").replace("-", "_")
            if key in InputProvenance.__members__:
                return InputProvenance[key]
            if "DEFAULTED" in key:
                return InputProvenance.DEFAULTED_ASSUMPTION
            if key in {"COMPUTED", "PROXY", "ESTIMATED", "INFERRED"}:
                return InputProvenance.ASSUMPTION
        return value


class ScenarioMetrics(BaseModel):
    """Closed-form Year-1 / 12-month financial scenario metrics."""

    monthly_revenue_usd: float
    monthly_burn_usd: float
    runway_months: float | None
    ltv_usd: float
    ltv_cac_ratio: float
    break_even_months: float | None
    unit_economics_positive: bool


class FinancialModelOutput(BaseModel):
    """Deterministic CFO engine output."""

    inputs: list[FinancialInput]
    worst: ScenarioMetrics
    base: ScenarioMetrics
    best: ScenarioMetrics
    assumption_ratio: float = Field(ge=0.0, le=1.0)
    defaulted_input_names: list[str] = Field(default_factory=list)
    unit_economics_uses_defaulted_inputs: bool = False
    best_case_unit_economics_negative: bool = False
    required_funding_usd: float = Field(ge=0.0)
    computed_claims: list[Claim] = Field(default_factory=list)


class SpecialistReport(BaseModel):
    """Structured output produced by CTO, CMO, or CFO specialist nodes."""

    role: Literal["cto", "cmo", "cfo"]
    summary: str
    claims: list[Claim] = Field(default_factory=list)
    numeric_figures: dict[str, float | None] = Field(default_factory=dict)
    rebuttal_note: str | None = None
    numeric_inputs_changed: bool = False

    @field_validator("role", mode="before")
    @classmethod
    def _lower_role(cls, value: Any) -> Any:
        return value.strip().lower() if isinstance(value, str) else value


class BlockerCategory(str, Enum):
    """Fixed taxonomy of Critic Blockers eligible for a Veto."""

    NEGATIVE_UNIT_ECONOMICS = "Negative Unit Economics"
    ENTRENCHED_FREE_INCUMBENT = "Entrenched Free Incumbent"
    UNJUSTIFIED_CRITICAL_ASSUMPTION = "Unjustified Critical Assumption"
    TECHNICAL_INFEASIBILITY = "Technical Infeasibility"


class Blocker(BaseModel):
    """Categorized severe flaw backing a Critic Veto."""

    category: BlockerCategory
    target_role: Literal["cto", "cmo", "cfo"]
    description: str = Field(min_length=1)
    affected_inputs: list[str] = Field(default_factory=list)

    @field_validator("category", mode="before")
    @classmethod
    def _normalize_category(cls, value: Any) -> Any:
        if isinstance(value, str):
            cleaned = value.strip()
            key = cleaned.upper().replace(" ", "_").replace("-", "_")
            if key in BlockerCategory.__members__:
                return BlockerCategory[key]
            for member in BlockerCategory:
                if member.value.lower() == cleaned.lower():
                    return member
        return value

    @field_validator("target_role", mode="before")
    @classmethod
    def _lower_target_role(cls, value: Any) -> Any:
        return value.strip().lower() if isinstance(value, str) else value


class Veto(BaseModel):
    """Formal Critic hold tied to a categorized Blocker."""

    veto_id: str = Field(min_length=1)
    blocker: Blocker
    status: Literal["OPEN", "RESOLVED", "STANDING"] = "OPEN"
    resolution_note: str | None = None

    @field_validator("status", mode="before")
    @classmethod
    def _upper_status(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value


class Challenge(BaseModel):
    """Targeted Critic challenge directed at a specialist role."""

    target_role: Literal["cto", "cmo", "cfo"]
    severity: Literal["HIGH", "MEDIUM", "LOW"]
    question: str = Field(min_length=1)
    affects_numbers: bool = False

    @field_validator("target_role", mode="before")
    @classmethod
    def _lower_target_role(cls, value: Any) -> Any:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("severity", mode="before")
    @classmethod
    def _upper_severity(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value


class CriticReview(BaseModel):
    """Wave 3 / Wave 4 Critic audit output."""

    challenges: list[Challenge] = Field(default_factory=list)
    vetoes: list[Veto] = Field(default_factory=list)
    audit_summary: str = ""


RubricBand = Literal[
    "Broken (0-25)",
    "Weak (26-50)",
    "Viable with Gaps (51-75)",
    "Strong (76-100)",
]


class DimensionScore(BaseModel):
    """Single Neutral Judge rubric dimension score."""

    score: int = Field(ge=0, le=100)
    band: RubricBand
    rationale: str = Field(min_length=1)

    @field_validator("band", mode="before")
    @classmethod
    def _normalize_band(cls, value: Any) -> Any:
        if isinstance(value, str):
            low = value.strip().lower()
            if "broken" in low:
                return "Broken (0-25)"
            if "weak" in low:
                return "Weak (26-50)"
            if "viable" in low:
                return "Viable with Gaps (51-75)"
            if "strong" in low:
                return "Strong (76-100)"
        return value


class JudgeRubricOutput(BaseModel):
    """Neutral Judge 4-dimension rubric evaluation (temperature = 0)."""

    market_demand: DimensionScore
    unit_economics: DimensionScore
    technical_feasibility: DimensionScore
    risk_defensibility: DimensionScore


VerdictType = Literal["GO", "PIVOT", "KILL"]


class FinalDecision(BaseModel):
    """Locked Score, Verdict, Veto cap disclosures, and CEO synthesis."""

    status: Literal["COMPLETED", "INCOMPLETE"]
    score: float | None = Field(default=None, ge=0.0, le=100.0)
    base_verdict: VerdictType | None = None
    final_verdict: VerdictType | None = None
    veto_capped: bool = False
    veto_cap_reasons: list[str] = Field(default_factory=list)
    defaulted_inputs_to_validate: list[str] = Field(default_factory=list)
    executive_summary: str = ""
    unblock_or_kill_criteria: list[str] = Field(default_factory=list)
    url_check_disclosure: str = URL_CHECK_DISCLOSURE


class BaselineReport(BaseModel):
    """Parity single-pass baseline output for the blind comparative demo."""

    claims: list[Claim] = Field(default_factory=list)
    financial_inputs: list[FinancialInput] = Field(min_length=5, max_length=5)
    reported_scenarios: dict[Literal["worst", "base", "best"], ScenarioMetrics]
    score: float = Field(ge=0.0, le=100.0)
    verdict: VerdictType
    executive_summary: str = ""
    unblock_or_kill_criteria: list[str] = Field(default_factory=list)
    url_check_disclosure: str = URL_CHECK_DISCLOSURE


class NodeExecutionEvent(BaseModel):
    """Append-only execution telemetry emitted by each graph node."""

    node_name: str
    wave: str
    llm_calls: int = Field(default=0, ge=0)
    search_calls: int = Field(default=0, ge=0)
    search_retry_calls: int = Field(default=0, ge=0)
    fallback_search_calls: int = Field(default=0, ge=0)
    latency_seconds: float = Field(default=0.0, ge=0.0)
    hallucinated_citations_caught: int = Field(default=0, ge=0)
    status: Literal["OK", "RETRIED", "DEGRADED", "SKIPPED_BUDGET", "FAILED"]
    error_detail: str | None = None


class RunMetrics(BaseModel):
    """Immutable run metrics derived deterministically from append-only events."""

    model_config = ConfigDict(frozen=True)

    total_llm_calls: int = Field(ge=0, le=14)
    total_search_calls: int = Field(ge=0, le=4)
    search_retry_calls: int = Field(ge=0, le=4)
    fallback_search_calls: int = Field(ge=0, le=4)
    total_latency_seconds: float = Field(ge=0.0)
    hallucinated_citations_caught: int = Field(ge=0)
    degraded_tools: list[str] = Field(default_factory=list)
    debate_rounds_executed: int = Field(ge=0, le=1)
    node_events: list[NodeExecutionEvent] = Field(default_factory=list)

    @classmethod
    def from_events(
        cls,
        node_events: list[NodeExecutionEvent],
        degraded_tools: list[str],
        debate_round: int,
    ) -> RunMetrics:
        """Aggregate RunMetrics deterministically from append-only node events."""
        return cls(
            total_llm_calls=sum(e.llm_calls for e in node_events),
            total_search_calls=sum(e.search_calls for e in node_events),
            search_retry_calls=sum(e.search_retry_calls for e in node_events),
            fallback_search_calls=sum(e.fallback_search_calls for e in node_events),
            total_latency_seconds=round(sum(e.latency_seconds for e in node_events), 4),
            hallucinated_citations_caught=sum(
                e.hallucinated_citations_caught for e in node_events
            ),
            degraded_tools=list(dict.fromkeys(degraded_tools)),
            debate_rounds_executed=max(0, min(1, debate_round)),
            node_events=list(node_events),
        )

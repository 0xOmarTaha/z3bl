# Data Model & State Transitions: Idea Evaluation Board

**Feature**: `001-idea-evaluation-board` | **Date**: 2026-12-13

## 1. Intake & Evidence Models

### `BusinessType` (Enum)
- `B2B_SAAS = "B2B SaaS"`
- `CONSUMER_APP = "Consumer App/SaaS"`
- `MARKETPLACE = "Marketplace"`
- `DEV_TOOL = "Developer Tool/API"`
- `OTHER_DIGITAL = "Other Digital"`

### `IdeaBrief` (Immutable Input)
| Field | Type | Validation Rules |
| --- | --- | --- |
| `business_type` | `BusinessType` | Required selector |
| `problem` | `str` | Stripped, `len >= 20` |
| `target_customer` | `str` | Stripped, `len >= 20` |
| `monetization_model` | `str` | Stripped, `len >= 20` |
| `rough_budget_usd` | `float` | `>= 0.0` (`0` explicitly allowed) |
| `rough_timeline_months` | `int` | `>= 1` (strict positive integer) |

**Intake Boundary Rules**: Reject `NaN`/`inf` and enforce finite bounds `0.0 <= rough_budget_usd <= 100_000_000.0` and strict integer `1 <= rough_timeline_months <= 120` (rejecting booleans and non-integer floats such as `2.5`); English-only is disclosed as an MVP UI notice without automated language rejection.

### `SearchResult`
- `query: str`, `url: str`, `title: str`, `snippet: str`, `provider: Literal["tavily", "serper", "ddg"]`, `role: Literal["cto", "cmo"]`

### `Claim`
| Field | Type | Rules |
| --- | --- | --- |
| `statement` | `str` | Non-empty assertion |
| `evidence_type` | `Literal["SOURCED", "COMPUTED", "ASSUMPTION"]` | Provenance tag |
| `source_url` | `str | None` | Allowed only for `SOURCED`; downgraded to `ASSUMPTION` if not verbatim in `search_ledger` |
| `formula_name` | `str | None` | Stamped exclusively by CFO Python engine for `COMPUTED` |
| `confidence` | `Literal["HIGH", "MEDIUM", "LOW"]` | Forced to `LOW` on downgraded/degraded claims |
| `rationale` | `str | None` | Required proxy/rationale when `ASSUMPTION` is justified |
| `downgraded_from_sourced` | `bool` | `True` when URL gatekeeper downgraded `SOURCED` → `ASSUMPTION` |

---

## 2. Deterministic CFO Financial Model & Defaults

### `InputProvenance` (Enum)
- `SOURCED` | `ASSUMPTION` | `DEFAULTED_ASSUMPTION`

### `FinancialInput`
- `name: Literal["price_monthly_usd", "cac_usd", "monthly_churn_rate", "monthly_infra_usd", "build_cost_usd"]`
- `value: float`
- `provenance: InputProvenance`
- `source_url: str | None` (allowed only when `provenance == SOURCED`; if not verbatim in `search_ledger`, the gatekeeper downgrades the input to `ASSUMPTION` before `assumption_ratio` is computed and counts it in `hallucinated_citations_caught`)
- `rationale: str | None`

### Documented Business-Type Benchmark Defaults (`benchmarks.py`)
Applied whenever an input is missing from both `IdeaBrief` and Wave 1 outputs, tagged `DEFAULTED_ASSUMPTION` (`confidence = LOW`):

| Business Type | `price_monthly_usd` | `cac_usd` | `monthly_churn_rate` | `monthly_infra_usd` | `build_cost_usd` |
| --- | --- | --- | --- | --- | --- |
| `B2B SaaS` | `$49.00` | `$250.00` | `0.05` (5%/mo) | `$150.00` | `$8,000.00` |
| `Consumer App/SaaS` | `$9.99` | `$25.00` | `0.10` (10%/mo) | `$200.00` | `$6,000.00` |
| `Marketplace` | `$29.00` | `$80.00` | `0.07` (7%/mo) | `$250.00` | `$10,000.00` |
| `Developer Tool/API` | `$29.00` | `$120.00` | `0.04` (4%/mo) | `$180.00` | `$7,000.00` |
| `Other Digital` | `$19.00` | `$60.00` | `0.08` (8%/mo) | `$120.00` | `$5,000.00` |

**Safe Denominator Guards**: `eff_churn = max(monthly_churn_rate, 0.005)`, `eff_cac = max(cac_usd, 1.0)`. The burn denominator guard (`max(raw_net_burn, 1.0)`) MUST be applied **only when `raw_net_burn > 0`** (after checking `raw_net_burn <= 0` for profitability).

### Scenario Multipliers & Monthly New Customer Cohorts
Closed-form Year-1 / 12-month retention model across three scenarios:
- `worst`: `price * 0.80`, `cac * 1.30`, `min(churn * 1.30, 0.95)`, `infra * 1.25`, `build * 1.25`, `monthly_new_customers = 5`
- `base`: `price * 1.00`, `cac * 1.00`, `churn * 1.00`, `infra * 1.00`, `build * 1.00`, `monthly_new_customers = 10`
- `best`: `price * 1.20`, `cac * 0.80`, `max(churn * 0.80, 0.005)`, `infra * 0.90`, `build * 0.90`, `monthly_new_customers = 20`

### Exact Closed-Form Formulas & Canonical `formula_name` Registry
Let `eff_price`, `eff_cac`, `eff_churn`, `eff_infra`, `eff_build` be the scenario-adjusted inputs with `Safe Denominator Guards` applied:
- `ltv_usd`: `round(eff_price / eff_churn, 2)`
- `ltv_cac_ratio`: `round(ltv_usd / eff_cac, 2)`
- `unit_economics_positive`: `ltv_usd > eff_cac` (unambiguous strict inequality; eliminates `>= 1.0` vs. `>` ambiguity at `LTV == CAC`)
- `monthly_revenue_usd`: `round(monthly_new_customers * eff_price * (1.0 - (1.0 - eff_churn) ** 12) / eff_churn, 2)`
- `monthly_acquisition_spend = monthly_new_customers * eff_cac`, `amortized_build_monthly = eff_build / rough_timeline_months`, `raw_net_burn = (eff_infra + monthly_acquisition_spend + amortized_build_monthly) - monthly_revenue_usd`
- `monthly_burn_usd`: `0.0` if `raw_net_burn <= 0`, else `round(max(raw_net_burn, 1.0), 2)`
- `runway_months`: `None` if `raw_net_burn <= 0` (profitable / zero net burn), else `round(rough_budget_usd / monthly_burn_usd, 2)` (yields `0.0` when `rough_budget_usd == 0.0` and `raw_net_burn > 0`)
- `break_even_months`: let `monthly_operating_profit = monthly_revenue_usd - (eff_infra + monthly_acquisition_spend)`; `round(eff_build / monthly_operating_profit, 2)` if `monthly_operating_profit > 0`, else `None`
- `required_funding_usd` (base scenario, `>= 0.0`): let `month_revenue(k) = monthly_new_customers * eff_price * (1.0 - (1.0 - eff_churn) ** k) / eff_churn` and `month_op_burn(k) = (eff_infra + monthly_acquisition_spend) - month_revenue(k)`; with `shortfall(0) = eff_build` and `shortfall(t) = eff_build + sum(month_op_burn(k) for k in 1..t)`, compute `round(max(0.0, max(shortfall(t) for t in 0..rough_timeline_months)), 2)` (maximum cumulative cash shortfall over `rough_timeline_months` in the base scenario without double-counting `eff_build`, never below `0.0`).

### `ScenarioMetrics` (for `worst`, `base`, `best`)
- `monthly_revenue_usd: float`, `monthly_burn_usd: float`, `runway_months: float | None` (`None` when `raw_net_burn <= 0`), `ltv_usd: float`, `ltv_cac_ratio: float`, `break_even_months: float | None`, `unit_economics_positive: bool` (`ltv_usd > eff_cac`)

### `FinancialModelOutput`
- `inputs: list[FinancialInput]` (5 inputs)
- `worst: ScenarioMetrics`, `base: ScenarioMetrics`, `best: ScenarioMetrics`
- `assumption_ratio: float` (`count(ASSUMPTION + DEFAULTED_ASSUMPTION) / 5`)
- `defaulted_input_names: list[str]`
- `unit_economics_uses_defaulted_inputs: bool` (`True` iff any of `{"price_monthly_usd", "cac_usd", "monthly_churn_rate"}` has `provenance == InputProvenance.DEFAULTED_ASSUMPTION`)
- `best_case_unit_economics_negative: bool` (`not best.unit_economics_positive`, i.e., `best.ltv_usd <= best_eff_cac`; canonical definition of "negative unit economics" for FR-012 and FR-018)
- `required_funding_usd: float` (`>= 0.0`; deterministic base-scenario maximum cumulative cash shortfall over `rough_timeline_months`)
- `computed_claims: list[Claim]` (stamped with canonical `formula_name` strings from the registry above)

---

## 3. Specialist, Critic, Judge & Decision Models

### `SpecialistReport`
- `role: Literal["cto", "cmo", "cfo"]`
- `summary: str`
- `claims: list[Claim]`
- `numeric_figures: dict[str, float | None]`
- `rebuttal_note: str | None`
- `numeric_inputs_changed: bool` (computed deterministically in Python only as `True` iff any key in `{"price_monthly_usd", "cac_usd", "monthly_churn_rate", "monthly_infra_usd", "build_cost_usd"}` changed `None`-ness or value by `> 1e-6` vs. Wave 1)

### `BlockerCategory` (Enum)
- `NEGATIVE_UNIT_ECONOMICS`
- `ENTRENCHED_FREE_INCUMBENT`
- `UNJUSTIFIED_CRITICAL_ASSUMPTION`
- `TECHNICAL_INFEASIBILITY`

### `Veto` & `CriticReview`
- `Blocker`: `category: BlockerCategory`, `target_role: Literal["cto", "cmo", "cfo"]`, `description: str`, `affected_inputs: list[str]`
- `Veto`: `veto_id: str`, `blocker: Blocker`, `status: Literal["OPEN", "RESOLVED", "STANDING"]`, `resolution_note: str | None`
- `Challenge`: `target_role: Literal["cto", "cmo", "cfo"]`, `severity: Literal["HIGH", "MEDIUM", "LOW"]`, `question: str`, `affects_numbers: bool`
- `CriticReview`: `challenges: list[Challenge]`, `vetoes: list[Veto]`, `audit_summary: str`

### `JudgeRubricOutput` (`temperature = 0`)
- Four `DimensionScore` objects (`score: int` in `0..100`, `band: Literal["Broken (0-25)", "Weak (26-50)", "Viable with Gaps (51-75)", "Strong (76-100)"]`, `rationale: str`):
  - `market_demand` (weight `0.30`)
  - `unit_economics` (weight `0.25`)
  - `technical_feasibility` (weight `0.20`)
  - `risk_defensibility` (weight `0.25`)

### `FinalDecision`
- `status: Literal["COMPLETED", "INCOMPLETE"]`
- `score: float | None` (`None` when `INCOMPLETE`)
- `base_verdict: Literal["GO", "PIVOT", "KILL"] | None`
- `final_verdict: Literal["GO", "PIVOT", "KILL"] | None`
- `veto_capped: bool` (`True` iff `final_verdict != base_verdict`; standing `Vetoes` are always displayed even when `base_verdict` is already `PIVOT` or `KILL`, while `veto_capped` flags an actual verdict downgrade)
- `veto_cap_reasons: list[str]`
- `defaulted_inputs_to_validate: list[str]`
- `executive_summary: str`
- `unblock_or_kill_criteria: list[str]`
- `url_check_disclosure: str` (mandatory constant: verifies URL existence in retrieved results, not semantic support)

### `BaselineReport` (Comparative Demo Parity Model)
- `claims: list[Claim]`
- `financial_inputs: list[FinancialInput]` (5 inputs)
- `reported_scenarios: dict[Literal["worst", "base", "best"], ScenarioMetrics]`
- `score: float` (`0.0..100.0`)
- `verdict: Literal["GO", "PIVOT", "KILL"]`
- `executive_summary: str`
- `unblock_or_kill_criteria: list[str]`
- `url_check_disclosure: str` (mandatory constant)

Deterministic arithmetic error verifier `count_cfo_arithmetic_errors(financial_inputs, reported_scenarios, brief) -> int`: recomputes `compute_financial_model()` from `financial_inputs` + `brief` and counts scenario metric fields (`monthly_revenue_usd`, `monthly_burn_usd`, `runway_months`, `ltv_usd`, `ltv_cac_ratio`, `break_even_months`) differing by `> 1%` relative AND `> 0.05` absolute (or `None` vs numeric mismatch); MUST be run identically on both Board (`FinancialModelOutput`) and baseline (`BaselineReport`) outputs rather than hardcoding `0` for Board runs.

### `RunMetrics` & `SharedState`
- `NodeExecutionEvent`: `node_name: str`, `wave: str`, `llm_calls: int`, `search_calls: int` (distinct primary Tavily queries), `search_retry_calls: int`, `fallback_search_calls: int`, `latency_seconds: float`, `hallucinated_citations_caught: int`, `status: Literal["OK", "RETRIED", "DEGRADED", "SKIPPED_BUDGET", "FAILED"]`
- `RunMetrics` (immutable Pydantic model derived deterministically via `RunMetrics.from_events(node_events, degraded_tools, debate_round)` to avoid concurrent write races):
  - `total_llm_calls: int` (`0..14`)
  - `total_search_calls: int` (`0..4`; distinct primary Tavily queries, `<= 3` CMO + `<= 1` CTO)
  - `search_retry_calls: int` (`0..4`; one re-send per failed/timed-out/empty primary query, not counted against `total_search_calls`)
  - `fallback_search_calls: int` (`0..4`; Serper/DuckDuckGo attempts, not counted against `total_search_calls`)
  - `total_latency_seconds: float` (`>= 0.0`)
  - `hallucinated_citations_caught: int` (`>= 0`)
  - `degraded_tools: list[str]`
  - `debate_rounds_executed: int` (`0` or `1`)
  - `node_events: list[NodeExecutionEvent]`
- `SharedState` (`TypedDict`):
  - `brief: IdeaBrief`
  - `search_ledger: Annotated[list[SearchResult], operator.add]`
  - `degraded_tools: Annotated[list[str], operator.add]`
  - `node_events: Annotated[list[NodeExecutionEvent], operator.add]`
  - `cto_report: SpecialistReport | None`, `cmo_report: SpecialistReport | None`, `cfo_report: SpecialistReport | None`
  - `financial_model: FinancialModelOutput | None`
  - `critic_review: CriticReview | None`
  - `debate_round: int` (`0` or `1`)
  - `debate_not_completed: bool`
  - `judge_scores: JudgeRubricOutput | None`
  - `final_decision: FinalDecision | None`
  - `run_status: Literal["RUNNING", "COMPLETED", "INCOMPLETE"]`
  - `failed_stage: str | None`

---

## 4. State Transitions

### `Veto` Lifecycle
```text
Critic Wave 3 raises Blocker -> Veto(status="OPEN")
  ├─ If Debate skipped (budget/timeout) ---------> Veto(status="STANDING") + debate_not_completed=True
  └─ If Debate runs -> Critic Re-eval:
       ├─ Blocker addressed with evidence -------> Veto(status="RESOLVED")
       └─ Blocker remains unresolved ------------> Veto(status="STANDING")
```

### Wave & Conditional Debate Routing
```text
START
  └─> [cto_node || cmo_node] (Wave 1, search_ledger reducer)
        └─> cfo_node (Wave 2, Python formulas + LLM interpretation)
              └─> critic_node (Wave 3)
                    ├─ (no OPEN veto AND no HIGH challenge) ------------------> neutral_judge
                    ├─ (insufficient unreserved budget for full debate:
                    │    remaining_calls - 2 < needed_debate_calls OR
                    │    remaining_seconds - 60 < 30, or mid-debate timeout) -> mark OPEN->STANDING, debate_not_completed=True -> neutral_judge
                    └─ (OPEN veto OR HIGH challenge, upfront admission passes) ->
                         [challenged cto/cmo in parallel]
                           └─> (if CFO challenged OR CTO/CMO changed numbers) -> cfo_debate_node -> critic_reeval -> neutral_judge
                           └─> (else) -----------------------------------------> critic_reeval -> neutral_judge
neutral_judge (temp=0) -> score_veto_resolver (Python) -> ceo_node -> END
```

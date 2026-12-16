"""Offline integration tests for LangGraph Wave 1-5 routing, debate, budget, and degradation."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel

from idea_board.config import URL_CHECK_DISCLOSURE
from idea_board.domain.models import (
    Blocker,
    BlockerCategory,
    BusinessType,
    Challenge,
    Claim,
    CriticReview,
    DimensionScore,
    IdeaBrief,
    JudgeRubricOutput,
    RunMetrics,
    SearchResult,
    SpecialistReport,
    Veto,
)
from idea_board.graph.workflow import run_board_evaluation
from idea_board.llm.budget import NodeTimeoutError, RunBudgetGuard
from idea_board.tools.search import SearchClient

T = TypeVar("T", bound=BaseModel)


def _brief(budget_usd: float = 0.0) -> IdeaBrief:
    return IdeaBrief(
        business_type=BusinessType.B2B_SAAS,
        problem="Automated invoice reconciliation for small accounting practices.",
        target_customer="Independent bookkeeping practices with 2 to 15 staff.",
        monetization_model="Tiered monthly SaaS subscription starting at $49 per seat.",
        rough_budget_usd=budget_usd,
        rough_timeline_months=6,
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


class FakeLLMClient:
    """Deterministic offline LLM stub dispatching by node_name."""

    def __init__(self, handlers: dict[str, Callable[..., Any]] | None = None) -> None:
        self.handlers = handlers or {}
        self.calls: list[dict[str, Any]] = []

    def invoke_structured(
        self,
        schema: type[T],
        *,
        messages: list[dict[str, str]],
        budget: RunBudgetGuard,
        temperature: float = 0.2,
        chat_template_kwargs: dict[str, object] | None = None,
        reserved: bool = False,
        node_name: str = "llm_call",
        node_start: float | None = None,
        start_on_fallback: bool = False,
    ) -> T:
        budget.record_llm_call(reserved=reserved)
        self.calls.append(
            {
                "node_name": node_name,
                "schema": schema.__name__,
                "temperature": temperature,
                "reserved": reserved,
                "start_on_fallback": start_on_fallback,
                "messages": messages,
            }
        )
        if node_name in self.handlers:
            result = self.handlers[node_name](schema, budget)
            return schema.model_validate(result)

        # Default clean-run responses
        name = schema.__name__
        if name == "_QueryPlan":
            q = ["saas tech stack cost"] if "cto" in node_name else ["saas pricing", "saas cac"]
            return schema.model_validate({"queries": q})
        if name == "SpecialistReport":
            if "cto" in node_name:
                return schema.model_validate(
                    SpecialistReport(
                        role="cto",
                        summary="Feasible with off-the-shelf stack.",
                        claims=[
                            Claim(
                                statement="Cloud hosting costs ~$150/mo.",
                                evidence_type="SOURCED",
                                source_url="https://cto.example.com/1",
                                confidence="HIGH",
                            ),
                            Claim(
                                statement="Hallucinated URL should be downgraded.",
                                evidence_type="SOURCED",
                                source_url="https://fake.example.com/nope",
                                confidence="HIGH",
                            ),
                        ],
                        numeric_figures={
                            "monthly_infra_usd": 150.0,
                            "build_cost_usd": 5000.0,
                        },
                    )
                )
            if "cmo" in node_name:
                return schema.model_validate(
                    SpecialistReport(
                        role="cmo",
                        summary="Clear B2B willingness to pay.",
                        claims=[
                            Claim(
                                statement="Peers charge $49/mo.",
                                evidence_type="SOURCED",
                                source_url="https://cmo.example.com/1",
                                confidence="HIGH",
                            )
                        ],
                        numeric_figures={
                            "price_monthly_usd": 49.0,
                            "cac_usd": 120.0,
                            "monthly_churn_rate": 0.04,
                        },
                    )
                )
            return schema.model_validate(
                SpecialistReport(
                    role="cfo",
                    summary="Deterministic projections computed.",
                    claims=[],
                    numeric_figures={},
                )
            )
        if name == "_CFOInputExtraction":
            return schema.model_validate(
                {
                    "inputs": [
                        {
                            "name": "price_monthly_usd",
                            "value": 49.0,
                            "provenance": "SOURCED",
                            "source_url": "https://cmo.example.com/1",
                        },
                        {
                            "name": "cac_usd",
                            "value": 120.0,
                            "provenance": "ASSUMPTION",
                            "rationale": "Outbound B2B benchmark",
                        },
                        {
                            "name": "monthly_churn_rate",
                            "value": 0.04,
                            "provenance": "ASSUMPTION",
                            "rationale": "SMB SaaS average",
                        },
                        {
                            "name": "monthly_infra_usd",
                            "value": 150.0,
                            "provenance": "SOURCED",
                            "source_url": "https://cto.example.com/1",
                        },
                        {
                            "name": "build_cost_usd",
                            "value": 5000.0,
                            "provenance": "ASSUMPTION",
                            "rationale": "Lean MVP build",
                        },
                    ]
                }
            )
        if name == "CriticReview":
            return schema.model_validate(
                CriticReview(challenges=[], vetoes=[], audit_summary="Clean audit.")
            )
        if name == "JudgeRubricOutput":
            return schema.model_validate(
                JudgeRubricOutput(
                    market_demand=_dim(80),
                    unit_economics=_dim(80),
                    technical_feasibility=_dim(80),
                    risk_defensibility=_dim(80),
                )
            )
        if name == "_CEOSynthesis":
            return schema.model_validate(
                {
                    "executive_summary": "Solid niche B2B SaaS.",
                    "unblock_or_kill_criteria": ["Validate 10 paid pilots within 60 days."],
                }
            )
        raise AssertionError(f"Unhandled schema {name} in FakeLLMClient")


def _ok_search() -> SearchClient:
    return SearchClient(
        tavily_fn=lambda q, r: [
            SearchResult(
                query=q,
                url=f"https://{r}.example.com/1",
                title="Result",
                snippet="Market/tech snippet",
                provider="tavily",
                role=r,
            )
        ],
        serper_fn=lambda q, r: [],
        ddg_fn=lambda q, r: [],
    )


def test_us1_clean_zero_budget_run_streams_waves_and_skips_debate() -> None:
    llm = FakeLLMClient()
    events = list(
        run_board_evaluation(
            _brief(budget_usd=0.0),
            llm_client=llm,
            search_client=_ok_search(),
        )
    )
    final_state = events[-1].state_snapshot
    decision = final_state["final_decision"]
    fm = final_state["financial_model"]

    assert final_state["run_status"] == "COMPLETED"
    assert final_state["debate_round"] == 0
    assert decision.score == 80.0
    assert decision.final_verdict == "GO"
    assert decision.url_check_disclosure == URL_CHECK_DISCLOSURE
    assert fm.required_funding_usd >= 0.0

    # Hallucinated CTO URL was downgraded
    cto_claims = final_state["cto_report"].claims
    assert any(c.downgraded_from_sourced and c.evidence_type == "ASSUMPTION" for c in cto_claims)
    metrics = RunMetrics.from_events(
        final_state["node_events"],
        final_state["degraded_tools"],
        final_state["debate_round"],
    )
    assert metrics.hallucinated_citations_caught == 1
    assert metrics.total_llm_calls <= 9


def test_us2_direct_cfo_challenge_runs_cfo_debate_without_cto_or_cmo() -> None:
    def critic_wave3(schema: Any, budget: Any) -> CriticReview:
        return CriticReview(
            challenges=[
                Challenge(
                    target_role="cfo",
                    severity="HIGH",
                    question="Justify churn sensitivity.",
                    affects_numbers=False,
                )
            ],
            vetoes=[
                Veto(
                    veto_id="v1",
                    blocker=Blocker(
                        category=BlockerCategory.UNJUSTIFIED_CRITICAL_ASSUMPTION,
                        target_role="cfo",
                        description="Churn lacks proxy",
                        affected_inputs=["monthly_churn_rate"],
                    ),
                    status="OPEN",
                )
            ],
            audit_summary="Direct CFO challenge.",
        )

    def critic_reeval(schema: Any, budget: Any) -> CriticReview:
        return CriticReview(
            challenges=[],
            vetoes=[
                Veto(
                    veto_id="v1",
                    blocker=Blocker(
                        category=BlockerCategory.UNJUSTIFIED_CRITICAL_ASSUMPTION,
                        target_role="cfo",
                        description="Churn lacks proxy",
                        affected_inputs=["monthly_churn_rate"],
                    ),
                    status="RESOLVED",
                    resolution_note="Benchmark proxy added.",
                )
            ],
            audit_summary="Resolved.",
        )

    llm = FakeLLMClient(
        handlers={
            "critic_node": critic_wave3,
            "critic_reeval_node": critic_reeval,
        }
    )
    events = list(
        run_board_evaluation(_brief(budget_usd=5000.0), llm_client=llm, search_client=_ok_search())
    )
    called_nodes = [c["node_name"] for c in llm.calls]
    assert "cto_rebuttal_node" not in called_nodes
    assert "cmo_rebuttal_node" not in called_nodes
    assert "cfo_debate_node" in called_nodes
    assert events[-1].state_snapshot["debate_round"] == 1
    assert events[-1].state_snapshot["final_decision"].final_verdict == "GO"


def test_us2_python_overrides_llm_numeric_inputs_changed_flag() -> None:
    def critic_wave3(schema: Any, budget: Any) -> CriticReview:
        return CriticReview(
            challenges=[
                Challenge(
                    target_role="cto",
                    severity="HIGH",
                    question="Verify build cost.",
                    affects_numbers=True,
                ),
                Challenge(
                    target_role="cmo",
                    severity="HIGH",
                    question="Verify CAC.",
                    affects_numbers=True,
                ),
            ],
            vetoes=[],
            audit_summary="Check CTO and CMO.",
        )

    # LLM falsely sets numeric_inputs_changed=False, yet actually changes build_cost_usd
    def cto_rebuttal(schema: Any, budget: Any) -> SpecialistReport:
        return SpecialistReport(
            role="cto",
            summary="Revised build cost upward.",
            claims=[],
            numeric_figures={"monthly_infra_usd": 150.0, "build_cost_usd": 12000.0},
            rebuttal_note="Updated build cost to $12k.",
            numeric_inputs_changed=False,  # LLM lies; Python diff MUST catch > 1e-6 change
        )

    # LLM falsely sets numeric_inputs_changed=True, yet keeps identical figures
    def cmo_rebuttal(schema: Any, budget: Any) -> SpecialistReport:
        return SpecialistReport(
            role="cmo",
            summary="No numeric change.",
            claims=[],
            numeric_figures={
                "price_monthly_usd": 49.0,
                "cac_usd": 120.0,
                "monthly_churn_rate": 0.04,
            },
            rebuttal_note="Figures unchanged.",
            numeric_inputs_changed=True,  # LLM lies; Python diff MUST set False
        )

    llm = FakeLLMClient(
        handlers={
            "critic_node": critic_wave3,
            "cto_rebuttal_node": cto_rebuttal,
            "cmo_rebuttal_node": cmo_rebuttal,
        }
    )
    events = list(
        run_board_evaluation(_brief(budget_usd=10_000.0), llm_client=llm, search_client=_ok_search())
    )
    final_state = events[-1].state_snapshot
    assert final_state["cto_report"].numeric_inputs_changed is True
    assert final_state["cmo_report"].numeric_inputs_changed is False
    called_nodes = [c["node_name"] for c in llm.calls]
    assert "cfo_debate_node" in called_nodes


def test_us2_python_skips_cfo_debate_when_no_figures_changed_and_cfo_not_challenged() -> None:
    def critic_wave3(schema: Any, budget: Any) -> CriticReview:
        return CriticReview(
            challenges=[
                Challenge(
                    target_role="cmo",
                    severity="HIGH",
                    question="Clarify wedge.",
                    affects_numbers=False,
                )
            ],
            vetoes=[],
            audit_summary="CMO only.",
        )

    def cmo_rebuttal(schema: Any, budget: Any) -> SpecialistReport:
        return SpecialistReport(
            role="cmo",
            summary="Wedge clarified.",
            claims=[],
            numeric_figures={
                "price_monthly_usd": 49.0,
                "cac_usd": 120.0,
                "monthly_churn_rate": 0.04,
            },
            rebuttal_note="Same numbers.",
            numeric_inputs_changed=True,  # Ignored by Python diff
        )

    llm = FakeLLMClient(
        handlers={"critic_node": critic_wave3, "cmo_rebuttal_node": cmo_rebuttal}
    )
    events = list(
        run_board_evaluation(_brief(budget_usd=10_000.0), llm_client=llm, search_client=_ok_search())
    )
    final_state = events[-1].state_snapshot
    assert final_state["cmo_report"].numeric_inputs_changed is False
    assert "cfo_debate_node" not in [c["node_name"] for c in llm.calls]


def test_us2_insufficient_unreserved_budget_skips_debate_and_marks_veto_standing() -> None:
    def critic_wave3(schema: Any, budget: Any) -> CriticReview:
        return CriticReview(
            challenges=[
                Challenge(
                    target_role="cmo",
                    severity="HIGH",
                    question="Free incumbent.",
                    affects_numbers=False,
                )
            ],
            vetoes=[
                Veto(
                    veto_id="v1",
                    blocker=Blocker(
                        category=BlockerCategory.ENTRENCHED_FREE_INCUMBENT,
                        target_role="cmo",
                        description="Google Sheets is free",
                    ),
                    status="OPEN",
                )
            ],
            audit_summary="Open veto.",
        )

    # Set max_llm_calls=10 so after 8 clean Wave1-3 calls only 2 reserved calls remain -> debate skipped
    guard = RunBudgetGuard(max_llm_calls=10, reserved_calls=2)
    llm = FakeLLMClient(handlers={"critic_node": critic_wave3})
    events = list(
        run_board_evaluation(
            _brief(budget_usd=5000.0),
            llm_client=llm,
            search_client=_ok_search(),
            budget=guard,
        )
    )
    final_state = events[-1].state_snapshot
    assert final_state["debate_not_completed"] is True
    assert final_state["critic_review"].vetoes[0].status == "STANDING"
    assert final_state["final_decision"].final_verdict == "PIVOT"
    assert final_state["final_decision"].veto_capped is True


def test_us3_total_search_outage_degrades_gracefully_with_low_assumptions() -> None:
    def failing_search(q: str, r: str) -> list[SearchResult]:
        raise RuntimeError("offline")

    search = SearchClient(
        tavily_fn=failing_search,
        serper_fn=failing_search,
        ddg_fn=failing_search,
        serper_enabled=True,
    )
    llm = FakeLLMClient()
    events = list(
        run_board_evaluation(_brief(budget_usd=1000.0), llm_client=llm, search_client=search)
    )
    final_state = events[-1].state_snapshot
    assert final_state["run_status"] == "COMPLETED"
    assert "tavily" in final_state["degraded_tools"]
    for claim in final_state["cto_report"].claims + final_state["cmo_report"].claims:
        assert claim.evidence_type == "ASSUMPTION"
        assert claim.confidence == "LOW"


def test_us3_core_stage_timeout_halts_as_incomplete_without_score_or_verdict() -> None:
    def timing_out_cfo(schema: Any, budget: Any) -> Any:
        raise NodeTimeoutError("cfo_node timed out")

    llm = FakeLLMClient(handlers={"cfo_extract_node": timing_out_cfo})
    events = list(
        run_board_evaluation(_brief(budget_usd=1000.0), llm_client=llm, search_client=_ok_search())
    )
    final_state = events[-1].state_snapshot
    decision = final_state["final_decision"]
    assert final_state["run_status"] == "INCOMPLETE"
    assert final_state["failed_stage"] == "cfo_node"
    assert decision.status == "INCOMPLETE"
    assert decision.score is None
    assert decision.base_verdict is None
    assert decision.final_verdict is None


def test_us3_wave4_malformed_output_marks_vetoes_standing_and_proceeds_to_judge_ceo() -> None:
    def critic_wave3(schema: Any, budget: Any) -> CriticReview:
        return CriticReview(
            challenges=[
                Challenge(
                    target_role="cmo",
                    severity="HIGH",
                    question="Check incumbent.",
                    affects_numbers=False,
                )
            ],
            vetoes=[
                Veto(
                    veto_id="v1",
                    blocker=Blocker(
                        category=BlockerCategory.ENTRENCHED_FREE_INCUMBENT,
                        target_role="cmo",
                        description="Free incumbent",
                    ),
                    status="OPEN",
                )
            ],
            audit_summary="Open veto.",
        )

    def broken_rebuttal(schema: Any, budget: Any) -> Any:
        raise ValueError("Exhausted JSON repair")

    llm = FakeLLMClient(
        handlers={"critic_node": critic_wave3, "cmo_rebuttal_node": broken_rebuttal}
    )
    events = list(
        run_board_evaluation(_brief(budget_usd=5000.0), llm_client=llm, search_client=_ok_search())
    )
    final_state = events[-1].state_snapshot
    assert final_state["run_status"] == "COMPLETED"
    assert final_state["debate_not_completed"] is True
    assert final_state["critic_review"].vetoes[0].status == "STANDING"
    assert final_state["final_decision"].final_verdict == "PIVOT"


def test_us2_worst_case_full_debate_completes_within_13_llm_calls_and_updates_financial_model() -> None:
    def critic_wave3(schema: Any, budget: Any) -> CriticReview:
        return CriticReview(
            challenges=[
                Challenge(target_role="cto", severity="HIGH", question="Check build.", affects_numbers=True),
                Challenge(target_role="cmo", severity="HIGH", question="Check CAC.", affects_numbers=True),
            ],
            vetoes=[
                Veto(
                    veto_id="v1",
                    blocker=Blocker(
                        category=BlockerCategory.UNJUSTIFIED_CRITICAL_ASSUMPTION,
                        target_role="cfo",
                        description="Verify revised numbers.",
                    ),
                    status="OPEN",
                )
            ],
            audit_summary="Challenge all 3.",
        )

    def cto_rebuttal(schema: Any, budget: Any) -> SpecialistReport:
        return SpecialistReport(
            role="cto",
            summary="Build cost revised.",
            claims=[],
            numeric_figures={"monthly_infra_usd": 150.0, "build_cost_usd": 15000.0},
            rebuttal_note="Build cost updated to $15k.",
        )

    def cmo_rebuttal(schema: Any, budget: Any) -> SpecialistReport:
        return SpecialistReport(
            role="cmo",
            summary="CAC revised.",
            claims=[],
            numeric_figures={
                "price_monthly_usd": 49.0,
                "cac_usd": 200.0,
                "monthly_churn_rate": 0.04,
            },
            rebuttal_note="CAC updated to $200.",
        )

    def critic_reeval(schema: Any, budget: Any) -> CriticReview:
        return CriticReview(
            challenges=[],
            vetoes=[
                Veto(
                    veto_id="v1",
                    blocker=Blocker(
                        category=BlockerCategory.UNJUSTIFIED_CRITICAL_ASSUMPTION,
                        target_role="cfo",
                        description="Verify revised numbers.",
                    ),
                    status="RESOLVED",
                    resolution_note="Updated numbers verified.",
                )
            ],
            audit_summary="Resolved.",
        )

    llm = FakeLLMClient(
        handlers={
            "critic_node": critic_wave3,
            "cto_rebuttal_node": cto_rebuttal,
            "cmo_rebuttal_node": cmo_rebuttal,
            "critic_reeval_node": critic_reeval,
        }
    )
    events = list(
        run_board_evaluation(_brief(budget_usd=5000.0), llm_client=llm, search_client=_ok_search())
    )
    final_state = events[-1].state_snapshot
    metrics = RunMetrics.from_events(
        final_state["node_events"],
        final_state["degraded_tools"],
        final_state["debate_round"],
    )
    assert metrics.total_llm_calls <= 13
    fm_inputs = {inp.name: inp.value for inp in final_state["financial_model"].inputs}
    assert fm_inputs["build_cost_usd"] == 15000.0
    assert fm_inputs["cac_usd"] == 200.0


def test_us3_core_stage_retries_once_on_timeout_and_recovers() -> None:
    attempts = {"n": 0}

    def flaky_critic(schema: Any, budget: Any) -> CriticReview:
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise NodeTimeoutError("transient timeout")
        return CriticReview(challenges=[], vetoes=[], audit_summary="Recovered.")

    llm = FakeLLMClient(handlers={"critic_node": flaky_critic})
    events = list(
        run_board_evaluation(_brief(budget_usd=1000.0), llm_client=llm, search_client=_ok_search())
    )
    final_state = events[-1].state_snapshot
    assert final_state["run_status"] == "COMPLETED"
    critic_events = [e for e in final_state["node_events"] if e.node_name == "critic_node"]
    assert len(critic_events) == 1
    assert critic_events[0].status == "RETRIED"
    critic_calls = [c for c in llm.calls if c["node_name"] == "critic_node"]
    assert len(critic_calls) == 2
    assert critic_calls[0]["start_on_fallback"] is False
    assert critic_calls[1]["start_on_fallback"] is True
    assert critic_calls[1]["reserved"] is False


def test_us3_degraded_run_still_counts_hallucinated_urls_and_strips_computed_formula_name() -> None:
    def failing_search(q: str, r: str) -> list[SearchResult]:
        raise RuntimeError("offline")

    def cto_with_hallucination_and_computed(schema: Any, budget: Any) -> SpecialistReport:
        return SpecialistReport(
            role="cto",
            summary="Degraded CTO report.",
            claims=[
                Claim(
                    statement="Hallucinated URL under outage.",
                    evidence_type="SOURCED",
                    source_url="https://fake.example.com/outage",
                    confidence="HIGH",
                ),
                Claim(
                    statement="LLM self-assigned computed claim.",
                    evidence_type="COMPUTED",
                    formula_name="ltv_usd",
                    confidence="HIGH",
                ),
            ],
            numeric_figures={"monthly_infra_usd": 150.0, "build_cost_usd": 5000.0},
        )

    search = SearchClient(
        tavily_fn=failing_search,
        serper_fn=failing_search,
        ddg_fn=failing_search,
        serper_enabled=True,
    )
    llm = FakeLLMClient(handlers={"cto_node": cto_with_hallucination_and_computed})
    events = list(
        run_board_evaluation(_brief(budget_usd=1000.0), llm_client=llm, search_client=search)
    )
    final_state = events[-1].state_snapshot
    assert final_state["run_status"] == "COMPLETED"
    assert "tavily" in final_state["degraded_tools"]
    cto_claims = final_state["cto_report"].claims
    assert len(cto_claims) == 2
    for claim in cto_claims:
        assert claim.evidence_type == "ASSUMPTION"
        assert claim.confidence == "LOW"
        assert claim.source_url is None
        assert claim.formula_name is None
    assert cto_claims[0].downgraded_from_sourced is True
    metrics = RunMetrics.from_events(
        final_state["node_events"],
        final_state["degraded_tools"],
        final_state["debate_round"],
    )
    assert metrics.hallucinated_citations_caught >= 1


def test_us3_cto_synthesis_timeout_retries_only_synthesis_without_rerunning_query_or_search() -> None:
    synth_attempts = {"n": 0}
    search_calls = {"n": 0}

    def counting_search(q: str, r: str) -> list[SearchResult]:
        search_calls["n"] += 1
        return [
            SearchResult(
                query=q,
                url=f"https://{r}.example.com/1",
                title="Result",
                snippet="Snippet",
                provider="tavily",
                role=r,
            )
        ]

    def flaky_cto_synth(schema: Any, budget: Any) -> SpecialistReport:
        synth_attempts["n"] += 1
        if synth_attempts["n"] == 1:
            raise NodeTimeoutError("synthesis timed out")
        return SpecialistReport(
            role="cto",
            summary="Recovered on fallback.",
            claims=[],
            numeric_figures={"monthly_infra_usd": 150.0, "build_cost_usd": 5000.0},
        )

    search = SearchClient(tavily_fn=counting_search, serper_fn=lambda q, r: [], ddg_fn=lambda q, r: [])
    llm = FakeLLMClient(handlers={"cto_node": flaky_cto_synth})
    events = list(
        run_board_evaluation(_brief(budget_usd=1000.0), llm_client=llm, search_client=search)
    )
    final_state = events[-1].state_snapshot
    assert final_state["run_status"] == "COMPLETED"
    cto_query_calls = [c for c in llm.calls if c["node_name"] == "cto_query_node"]
    cto_synth_calls = [c for c in llm.calls if c["node_name"] == "cto_node"]
    assert len(cto_query_calls) == 1
    assert len(cto_synth_calls) == 2
    assert cto_synth_calls[1]["start_on_fallback"] is True
    cto_events = [e for e in final_state["node_events"] if e.node_name == "cto_node"]
    assert cto_events[0].status == "RETRIED"


def test_us3_judge_and_ceo_timeout_retry_once_on_fallback_and_recover_or_halt() -> None:
    judge_attempts = {"n": 0}
    ceo_attempts = {"n": 0}

    def flaky_judge(schema: Any, budget: Any) -> JudgeRubricOutput:
        judge_attempts["n"] += 1
        if judge_attempts["n"] == 1:
            raise NodeTimeoutError("judge timeout")
        return JudgeRubricOutput(
            market_demand=_dim(80),
            unit_economics=_dim(80),
            technical_feasibility=_dim(80),
            risk_defensibility=_dim(80),
        )

    def flaky_ceo(schema: Any, budget: Any) -> dict[str, Any]:
        ceo_attempts["n"] += 1
        if ceo_attempts["n"] == 1:
            raise NodeTimeoutError("ceo timeout")
        return {
            "executive_summary": "Recovered CEO synthesis.",
            "unblock_or_kill_criteria": ["Validate 5 pilots."],
        }

    llm = FakeLLMClient(handlers={"neutral_judge_node": flaky_judge, "ceo_node": flaky_ceo})
    events = list(
        run_board_evaluation(_brief(budget_usd=1000.0), llm_client=llm, search_client=_ok_search())
    )
    final_state = events[-1].state_snapshot
    assert final_state["run_status"] == "COMPLETED"
    judge_calls = [c for c in llm.calls if c["node_name"] == "neutral_judge_node"]
    ceo_calls = [c for c in llm.calls if c["node_name"] == "ceo_node"]
    assert judge_calls[0]["reserved"] is True
    assert judge_calls[1]["reserved"] is False
    assert judge_calls[1]["start_on_fallback"] is True
    assert ceo_calls[0]["reserved"] is True
    assert ceo_calls[1]["reserved"] is False
    assert ceo_calls[1]["start_on_fallback"] is True

    # When no unreserved budget remains, Judge timeout halts as INCOMPLETE
    tight_guard = RunBudgetGuard(max_llm_calls=10, reserved_calls=2)  # 8 unreserved calls used in Wave1-3
    def always_timeout_judge(schema: Any, budget: Any) -> JudgeRubricOutput:
        raise NodeTimeoutError("judge timeout")

    llm_fail = FakeLLMClient(handlers={"neutral_judge_node": always_timeout_judge})
    events_fail = list(
        run_board_evaluation(
            _brief(budget_usd=1000.0),
            llm_client=llm_fail,
            search_client=_ok_search(),
            budget=tight_guard,
        )
    )
    assert events_fail[-1].state_snapshot["run_status"] == "INCOMPLETE"
    assert events_fail[-1].state_snapshot["failed_stage"] == "neutral_judge_node"


def test_us2_cfo_debate_refreshes_provenance_reverts_retracted_none_and_passes_updated_fm() -> None:
    from idea_board.domain.models import InputProvenance

    def cfo_extract_partial(schema: Any, budget: Any) -> dict[str, Any]:
        # Omit cac_usd so it is DEFAULTED_ASSUMPTION in Wave 2; provide SOURCED price_monthly_usd
        return {
            "inputs": [
                {
                    "name": "price_monthly_usd",
                    "value": 49.0,
                    "provenance": "SOURCED",
                    "source_url": "https://cmo.example.com/1",
                },
                {
                    "name": "monthly_churn_rate",
                    "value": 0.04,
                    "provenance": "ASSUMPTION",
                    "rationale": "SMB SaaS",
                },
                {
                    "name": "monthly_infra_usd",
                    "value": 150.0,
                    "provenance": "SOURCED",
                    "source_url": "https://cto.example.com/1",
                },
                {
                    "name": "build_cost_usd",
                    "value": 5000.0,
                    "provenance": "ASSUMPTION",
                    "rationale": "Lean MVP",
                },
            ]
        }

    def critic_wave3(schema: Any, budget: Any) -> CriticReview:
        return CriticReview(
            challenges=[
                Challenge(target_role="cto", severity="HIGH", question="Check build.", affects_numbers=True),
                Challenge(target_role="cmo", severity="HIGH", question="Check price & CAC.", affects_numbers=True),
            ],
            vetoes=[],
            audit_summary="Challenge CTO and CMO.",
        )

    def cto_rebuttal(schema: Any, budget: Any) -> SpecialistReport:
        # Retract build_cost_usd to None -> should revert to B2B SaaS default ($8,000 DEFAULTED_ASSUMPTION)
        return SpecialistReport(
            role="cto",
            summary="Retracted build estimate.",
            claims=[],
            numeric_figures={"monthly_infra_usd": 150.0, "build_cost_usd": None},
            rebuttal_note="Build scope uncertain; defer to benchmark.",
        )

    def cmo_rebuttal(schema: Any, budget: Any) -> SpecialistReport:
        # Revise SOURCED price_monthly_usd -> 59.0 (must become ASSUMPTION, source_url=None)
        # Supply previously defaulted cac_usd -> 180.0 (must become ASSUMPTION, not DEFAULTED_ASSUMPTION)
        return SpecialistReport(
            role="cmo",
            summary="Revised pricing and CAC.",
            claims=[],
            numeric_figures={
                "price_monthly_usd": 59.0,
                "cac_usd": 180.0,
                "monthly_churn_rate": 0.04,
            },
            rebuttal_note="Updated pricing and CAC proxy.",
        )

    llm = FakeLLMClient(
        handlers={
            "cfo_extract_node": cfo_extract_partial,
            "critic_node": critic_wave3,
            "cto_rebuttal_node": cto_rebuttal,
            "cmo_rebuttal_node": cmo_rebuttal,
        }
    )
    events = list(
        run_board_evaluation(_brief(budget_usd=5000.0), llm_client=llm, search_client=_ok_search())
    )
    final_state = events[-1].state_snapshot
    fm = final_state["financial_model"]
    by_name = {inp.name: inp for inp in fm.inputs}

    assert by_name["price_monthly_usd"].value == 59.0
    assert by_name["price_monthly_usd"].provenance == InputProvenance.ASSUMPTION
    assert by_name["price_monthly_usd"].source_url is None

    assert by_name["cac_usd"].value == 180.0
    assert by_name["cac_usd"].provenance == InputProvenance.ASSUMPTION
    assert "cac_usd" not in fm.defaulted_input_names

    assert by_name["build_cost_usd"].value == 8000.0
    assert by_name["build_cost_usd"].provenance == InputProvenance.DEFAULTED_ASSUMPTION
    assert "build_cost_usd" in fm.defaulted_input_names

    cfo_debate_calls = [c for c in llm.calls if c["node_name"] == "cfo_debate_node"]
    assert len(cfo_debate_calls) == 1
    assert "Recomputed Deterministic Financial Model" in cfo_debate_calls[0]["messages"][1]["content"]
    assert "8000.0" in cfo_debate_calls[0]["messages"][1]["content"]


def test_us2_critic_reeval_promotes_open_and_omitted_vetoes_to_standing() -> None:
    def critic_wave3(schema: Any, budget: Any) -> CriticReview:
        return CriticReview(
            challenges=[],
            vetoes=[
                Veto(
                    veto_id="v_open",
                    blocker=Blocker(
                        category=BlockerCategory.ENTRENCHED_FREE_INCUMBENT,
                        target_role="cmo",
                        description="Free incumbent",
                    ),
                    status="OPEN",
                ),
                Veto(
                    veto_id="v_omitted",
                    blocker=Blocker(
                        category=BlockerCategory.UNJUSTIFIED_CRITICAL_ASSUMPTION,
                        target_role="cto",
                        description="Omitted veto",
                    ),
                    status="OPEN",
                ),
            ],
            audit_summary="Two open vetoes.",
        )

    def critic_reeval_bad_llm(schema: Any, budget: Any) -> CriticReview:
        # LLM leaves v_open as OPEN and omits v_omitted completely
        return CriticReview(
            challenges=[],
            vetoes=[
                Veto(
                    veto_id="v_open",
                    blocker=Blocker(
                        category=BlockerCategory.ENTRENCHED_FREE_INCUMBENT,
                        target_role="cmo",
                        description="Free incumbent",
                    ),
                    status="OPEN",
                )
            ],
            audit_summary="Incomplete re-eval.",
        )

    llm = FakeLLMClient(
        handlers={
            "critic_node": critic_wave3,
            "critic_reeval_node": critic_reeval_bad_llm,
        }
    )
    events = list(
        run_board_evaluation(_brief(budget_usd=5000.0), llm_client=llm, search_client=_ok_search())
    )
    final_state = events[-1].state_snapshot
    vetoes = {v.veto_id: v for v in final_state["critic_review"].vetoes}
    assert vetoes["v_open"].status == "STANDING"
    assert vetoes["v_omitted"].status == "STANDING"
    assert final_state["final_decision"].final_verdict == "PIVOT"
    assert final_state["final_decision"].veto_capped is True


def test_invoke_core_step_preserves_primary_and_retry_timeout_errors() -> None:
    def cmo_query_always_times_out(schema: Any, budget: Any) -> Any:
        raise NodeTimeoutError("Stage 'cmo_query_node' timed out across providers: nim: timed out")

    llm = FakeLLMClient(handlers={"cmo_query_node": cmo_query_always_times_out})
    events = list(
        run_board_evaluation(
            _brief(budget_usd=5000.0),
            llm_client=llm,
            search_client=_ok_search(),
        )
    )
    final_state = events[-1].state_snapshot
    assert final_state["run_status"] == "INCOMPLETE"
    cmo_fail = next(
        ev for ev in final_state["node_events"] if ev.node_name == "cmo_node" and ev.status == "FAILED"
    )
    assert "nim: timed out" in (cmo_fail.error_detail or "")
    assert "Retry fallback failed:" in (cmo_fail.error_detail or "")


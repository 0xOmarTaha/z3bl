"""Offline integration tests for fair blind comparative demo parity, rendering, and consistency."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from idea_board.config import URL_CHECK_DISCLOSURE
from idea_board.demo.baseline import run_single_pass_baseline
from idea_board.demo.renderer import (
    FIXED_REPORT_SECTIONS,
    render_baseline_report,
    render_board_report,
)
from idea_board.demo.runner import run_blind_demo, run_consistency_check
from idea_board.domain.cfo_engine import compute_financial_model, count_cfo_arithmetic_errors
from idea_board.domain.models import (
    BaselineReport,
    BusinessType,
    Claim,
    DimensionScore,
    FinalDecision,
    FinancialInput,
    IdeaBrief,
    InputProvenance,
    JudgeRubricOutput,
    SearchResult,
    validate_idea_brief,
)
from idea_board.llm.budget import RunBudgetGuard
from idea_board.tools.search import SearchClient
from tests.integration.test_graph_routing import FakeLLMClient

T = TypeVar("T", bound=BaseModel)


def _sample_brief() -> IdeaBrief:
    return IdeaBrief(
        business_type=BusinessType.B2B_SAAS,
        problem="Automated invoice reconciliation for small accounting practices.",
        target_customer="Independent bookkeeping practices with 2 to 15 staff.",
        monetization_model="Tiered monthly SaaS subscription starting at $49 per seat.",
        rough_budget_usd=5000.0,
        rough_timeline_months=6,
    )


def _sample_ledger() -> list[SearchResult]:
    return [
        SearchResult(
            query="accounting saas pricing",
            url="https://cto.example.com/1",
            title="Infra",
            snippet="Hosting costs $150/mo",
            provider="tavily",
            role="cto",
        ),
        SearchResult(
            query="bookkeeping cac",
            url="https://cmo.example.com/1",
            title="Pricing",
            snippet="Peers charge $49/mo",
            provider="tavily",
            role="cmo",
        ),
    ]


class _BaselineStubLLM:
    def __init__(self, report: BaselineReport) -> None:
        self.report = report
        self.seen_messages: list[list[dict[str, str]]] = []
        self.seen_kwargs: list[dict[str, object] | None] = []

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
    ) -> T:
        budget.record_llm_call(reserved=reserved)
        self.seen_messages.append(messages)
        self.seen_kwargs.append(chat_template_kwargs)
        return schema.model_validate(self.report)


def test_unseen_ideas_fixture_has_five_valid_diverse_briefs() -> None:
    fixture_path = Path("fixtures/unseen_ideas.json")
    raw_items = json.loads(fixture_path.read_text(encoding="utf-8"))
    assert len(raw_items) == 5

    failure_modes: set[str] = set()
    for item in raw_items:
        brief, errors = validate_idea_brief(item)
        assert errors == {}
        assert brief is not None
        failure_modes.add(item["failure_mode"])

    assert len(failure_modes) == 5


def test_baseline_shares_exact_search_ledger_and_applies_gatekeeper() -> None:
    brief = _sample_brief()
    ledger = _sample_ledger()
    fm = compute_financial_model(brief, {})
    raw_baseline = BaselineReport(
        claims=[
            Claim(
                statement="Grounded claim",
                evidence_type="SOURCED",
                source_url="https://cmo.example.com/1",
                confidence="HIGH",
            ),
            Claim(
                statement="Hallucinated claim",
                evidence_type="SOURCED",
                source_url="https://fake.example.com/bad",
                confidence="HIGH",
            ),
        ],
        financial_inputs=[
            FinancialInput(
                name="price_monthly_usd",
                value=49.0,
                provenance=InputProvenance.SOURCED,
                source_url="https://fake.example.com/input",
            ),
            FinancialInput(name="cac_usd", value=120.0, provenance=InputProvenance.ASSUMPTION),
            FinancialInput(
                name="monthly_churn_rate", value=0.05, provenance=InputProvenance.ASSUMPTION
            ),
            FinancialInput(
                name="monthly_infra_usd",
                value=150.0,
                provenance=InputProvenance.SOURCED,
                source_url="https://cto.example.com/1",
            ),
            FinancialInput(
                name="build_cost_usd", value=5000.0, provenance=InputProvenance.ASSUMPTION
            ),
        ],
        reported_scenarios={"worst": fm.worst, "base": fm.base, "best": fm.best},
        score=68.0,
        verdict="PIVOT",
        executive_summary="Needs pilot validation.",
        unblock_or_kill_criteria=["Sign 5 paying firms within 45 days."],
    )
    stub = _BaselineStubLLM(raw_baseline)
    out, caught = run_single_pass_baseline(brief, ledger, llm_client=stub)

    assert caught == 2
    assert out.claims[0].evidence_type == "SOURCED"
    assert out.claims[1].evidence_type == "ASSUMPTION"
    assert out.claims[1].confidence == "LOW"
    assert out.financial_inputs[0].provenance == InputProvenance.ASSUMPTION
    assert out.financial_inputs[3].provenance == InputProvenance.SOURCED
    assert "https://cmo.example.com/1" in json.dumps(stub.seen_messages[0])


def test_renderer_strips_system_labels_and_keeps_fixed_sections() -> None:
    brief = _sample_brief()
    fm = compute_financial_model(brief, {})
    decision = FinalDecision(
        status="COMPLETED",
        score=74.5,
        base_verdict="GO",
        final_verdict="PIVOT",
        veto_capped=True,
        veto_cap_reasons=["[Entrenched Free Incumbent] Free rival exists"],
        defaulted_inputs_to_validate=["cac_usd"],
        executive_summary="Board evaluated Debate Round output.",
        unblock_or_kill_criteria=["Close 10 paid customers in 60 days."],
    )
    claims = [
        Claim(
            statement="Peers charge $49/mo.",
            evidence_type="SOURCED",
            source_url="https://cmo.example.com/1",
            confidence="HIGH",
        )
    ]
    board_md = render_board_report(
        idea_title="Idea 01",
        system_label="System A",
        brief=brief,
        decision=decision,
        financial_model=fm,
        claims=claims,
    )
    baseline_report = BaselineReport(
        claims=claims,
        financial_inputs=fm.inputs,
        reported_scenarios={"worst": fm.worst, "base": fm.base, "best": fm.best},
        score=74.5,
        verdict="PIVOT",
        executive_summary="Single-pass summary.",
        unblock_or_kill_criteria=["Close 10 paid customers in 60 days."],
    )
    baseline_md = render_baseline_report(
        idea_title="Idea 01",
        system_label="System B",
        brief=brief,
        report=baseline_report,
    )

    for section in FIXED_REPORT_SECTIONS:
        assert f"## {section}" in board_md
        assert f"## {section}" in baseline_md

    assert URL_CHECK_DISCLOSURE in board_md
    assert URL_CHECK_DISCLOSURE in baseline_md
    # System-identifying labels stripped from chrome/headers, while content words preserved
    assert "Veto-Capped" not in board_md
    assert "Single-Pass Baseline" not in baseline_md
    assert "Debate Round" in board_md  # content inside executive_summary is never scrubbed


def test_count_cfo_arithmetic_errors_is_never_hardcoded_for_board() -> None:
    brief = _sample_brief()
    fm = compute_financial_model(brief, {})
    bad_base = fm.base.model_copy(update={"ltv_usd": fm.base.ltv_usd + 100.0})
    mutated_fm = fm.model_copy(update={"base": bad_base})
    assert (
        count_cfo_arithmetic_errors(
            mutated_fm.inputs,
            {"worst": mutated_fm.worst, "base": mutated_fm.base, "best": mutated_fm.best},
            brief,
        )
        >= 1
    )


def test_blind_demo_runner_randomizes_ab_and_separates_reveal_key(tmp_path: Path) -> None:
    def ok_search() -> SearchClient:
        return SearchClient(
            tavily_fn=lambda q, r: [
                SearchResult(
                    query=q,
                    url=f"https://{r}.example.com/1",
                    title="Result",
                    snippet="Snippet",
                    provider="tavily",
                    role=r,
                )
            ],
            serper_fn=lambda q, r: [],
            ddg_fn=lambda q, r: [],
        )

    class DualFakeLLM(FakeLLMClient):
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
        ) -> T:
            if schema.__name__ == "BaselineReport":
                budget.record_llm_call(reserved=reserved)
                fm = compute_financial_model(_sample_brief(), {})
                return schema.model_validate(
                    BaselineReport(
                        claims=[],
                        financial_inputs=fm.inputs,
                        reported_scenarios={"worst": fm.worst, "base": fm.base, "best": fm.best},
                        score=70.0,
                        verdict="GO",
                        executive_summary="Baseline summary.",
                        unblock_or_kill_criteria=["Run 5 interviews."],
                    )
                )
            return super().invoke_structured(
                schema,
                messages=messages,
                budget=budget,
                temperature=temperature,
                chat_template_kwargs=chat_template_kwargs,
                reserved=reserved,
                node_name=node_name,
            )

    reveal = run_blind_demo(
        out_dir=tmp_path,
        fixtures_path=Path("fixtures/unseen_ideas.json"),
        seed=42,
        llm_client=DualFakeLLM(),
        search_client_factory=ok_search,
    )

    assert (tmp_path / "blind_scoring_sheet.md").exists()
    assert (tmp_path / "reveal_key.json").exists()
    sheet_text = (tmp_path / "blind_scoring_sheet.md").read_text(encoding="utf-8")
    assert "structured demonstration, not statistical proof" in sheet_text
    assert "board" not in sheet_text.lower()

    for idx in range(1, 6):
        sys_a = tmp_path / f"idea_0{idx}_system_A.md"
        sys_b = tmp_path / f"idea_0{idx}_system_B.md"
        assert sys_a.exists()
        assert sys_b.exists()
        assignment = reveal["assignments"][idx - 1]
        board_path = sys_a if assignment["System A"] == "board" else sys_b
        assert board_path.read_text(encoding="utf-8").count("ref: ltv_usd") == 1

    assert len(reveal["assignments"]) == 5


def test_blind_demo_raises_clear_error_on_incomplete_board_run(tmp_path: Path) -> None:
    import pytest
    from idea_board.llm.budget import NodeTimeoutError

    def timing_out_cfo(schema: Any, budget: Any) -> Any:
        raise NodeTimeoutError("cfo timeout")

    llm = FakeLLMClient(handlers={"cfo_extract_node": timing_out_cfo})
    with pytest.raises(RuntimeError, match="idea_01.*cfo_node"):
        run_blind_demo(
            out_dir=tmp_path,
            fixtures_path=Path("fixtures/unseen_ideas.json"),
            seed=1,
            llm_client=llm,
            search_client_factory=lambda: SearchClient(
                tavily_fn=lambda q, r: [],
                serper_fn=lambda q, r: [],
                ddg_fn=lambda q, r: [],
            ),
        )


def test_consistency_mode_passes_within_3_and_fails_above_3() -> None:
    from idea_board.config import STANDARD_REASONING_KWARGS

    def _dim(s: int) -> DimensionScore:
        return DimensionScore(score=s, band="Strong (76-100)", rationale="r")

    stable_llm = FakeLLMClient()
    passed, spreads = run_consistency_check(repeats=3, llm_client=stable_llm)
    assert passed is True
    assert all(v <= 3 for v in spreads.values())

    class KwargsCheckingJudgeLLM(FakeLLMClient):
        def __init__(self) -> None:
            super().__init__()
            self.seen_kwargs: list[dict[str, object] | None] = []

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
            self.seen_kwargs.append(chat_template_kwargs)
            return super().invoke_structured(
                schema,
                messages=messages,
                budget=budget,
                temperature=temperature,
                chat_template_kwargs=chat_template_kwargs,
                reserved=reserved,
                node_name=node_name,
                node_start=node_start,
                start_on_fallback=start_on_fallback,
            )

    parity_llm = KwargsCheckingJudgeLLM()
    passed_parity, _ = run_consistency_check(repeats=2, llm_client=parity_llm)
    assert passed_parity is True
    assert all(kw == STANDARD_REASONING_KWARGS for kw in parity_llm.seen_kwargs)
    assert all(
        "MQTT sensor gateways" in c["messages"][1]["content"]
        or "negative gross margin" in c["messages"][1]["content"]
        for c in parity_llm.calls
    )

    calls = {"n": 0}

    def drifting_judge(schema: Any, budget: Any) -> JudgeRubricOutput:
        calls["n"] += 1
        s = 80 if calls["n"] % 2 == 1 else 60
        return JudgeRubricOutput(
            market_demand=_dim(s),
            unit_economics=_dim(80),
            technical_feasibility=_dim(80),
            risk_defensibility=_dim(80),
        )

    drifting_llm = FakeLLMClient(handlers={"neutral_judge_node": drifting_judge})
    passed_drift, spreads_drift = run_consistency_check(repeats=3, llm_client=drifting_llm)
    assert passed_drift is False
    assert spreads_drift["market_demand"] > 3

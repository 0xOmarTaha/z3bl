"""CLI runner for Neutral Judge consistency check and 5-unseen-idea blind comparative demo."""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from idea_board.config import STANDARD_REASONING_KWARGS
from idea_board.domain.cfo_engine import compute_financial_model, count_cfo_arithmetic_errors
from idea_board.domain.models import (
    BusinessType,
    Claim,
    CriticReview,
    FinancialInput,
    IdeaBrief,
    InputProvenance,
    JudgeRubricOutput,
    RunMetrics,
    SearchResult,
    SpecialistReport,
    validate_idea_brief,
)
from idea_board.graph.workflow import run_board_evaluation
from idea_board.llm.budget import RunBudgetGuard
from idea_board.llm.client import BoardLLMClient
from idea_board.llm.prompts import build_neutral_judge_messages
from idea_board.tools.search import SearchClient

from idea_board.demo.baseline import run_single_pass_baseline
from idea_board.demo.renderer import render_baseline_report, render_board_report

_CONSISTENCY_FIXTURES: tuple[
    tuple[
        str,
        IdeaBrief,
        dict[str, FinancialInput],
        list[Claim],
        list[Claim],
    ],
    ...,
] = (
    (
        "strong_b2b_saas",
        IdeaBrief(
            business_type=BusinessType.B2B_SAAS,
            problem="Wholesale bakeries lose inventory when walk-in coolers fail overnight.",
            target_customer="Regional wholesale bakeries with 5 to 40 delivery routes.",
            monetization_model="$149/month per facility SaaS subscription plus $15/sensor.",
            rough_budget_usd=12000.0,
            rough_timeline_months=4,
        ),
        {
            "price_monthly_usd": FinancialInput(
                name="price_monthly_usd",
                value=149.0,
                provenance=InputProvenance.ASSUMPTION,
                rationale="Facility tier pricing",
            ),
            "cac_usd": FinancialInput(
                name="cac_usd",
                value=250.0,
                provenance=InputProvenance.ASSUMPTION,
                rationale="Direct B2B outreach",
            ),
            "monthly_churn_rate": FinancialInput(
                name="monthly_churn_rate",
                value=0.03,
                provenance=InputProvenance.ASSUMPTION,
                rationale="Mission-critical compliance retention",
            ),
            "monthly_infra_usd": FinancialInput(
                name="monthly_infra_usd",
                value=150.0,
                provenance=InputProvenance.ASSUMPTION,
                rationale="Telemetry ingestion",
            ),
            "build_cost_usd": FinancialInput(
                name="build_cost_usd",
                value=6000.0,
                provenance=InputProvenance.ASSUMPTION,
                rationale="Lean MVP",
            ),
        },
        [
            Claim(
                statement="Off-the-shelf MQTT sensor gateways and cloud time-series DB fit a 4-month build.",
                evidence_type="ASSUMPTION",
                confidence="HIGH",
                rationale="Standard IoT telemetry stack",
            ),
            Claim(
                statement="Monthly telemetry ingestion and alerting infrastructure costs ~$150/month.",
                evidence_type="ASSUMPTION",
                confidence="MEDIUM",
                rationale="Managed cloud tier estimate",
            ),
        ],
        [
            Claim(
                statement="FDA cold-chain audit failures impose $15k+ batch losses per incident.",
                evidence_type="ASSUMPTION",
                confidence="HIGH",
                rationale="Stated in founder brief and commercial bakery benchmarks",
            ),
            Claim(
                statement="Direct outreach to regional bakeries yields ~$250 CAC at $149/mo pricing.",
                evidence_type="ASSUMPTION",
                confidence="MEDIUM",
                rationale="Niche B2B field sales proxy",
            ),
        ],
    ),
    (
        "broken_unit_economics",
        IdeaBrief(
            business_type=BusinessType.MARKETPLACE,
            problem="Neighborhood florists struggle with same-day local bouquet delivery.",
            target_customer="Single-location neighborhood florists fulfilling 5-20 bouquets daily.",
            monetization_model="Flat $5 delivery fee charged to florist while paying $14 per trip.",
            rough_budget_usd=15000.0,
            rough_timeline_months=6,
        ),
        {
            "price_monthly_usd": FinancialInput(
                name="price_monthly_usd",
                value=5.0,
                provenance=InputProvenance.ASSUMPTION,
                rationale="Stated $5 fee",
            ),
            "cac_usd": FinancialInput(
                name="cac_usd",
                value=80.0,
                provenance=InputProvenance.ASSUMPTION,
                rationale="Local sales outreach",
            ),
            "monthly_churn_rate": FinancialInput(
                name="monthly_churn_rate",
                value=0.15,
                provenance=InputProvenance.ASSUMPTION,
                rationale="High margin pressure",
            ),
            "monthly_infra_usd": FinancialInput(
                name="monthly_infra_usd",
                value=250.0,
                provenance=InputProvenance.ASSUMPTION,
                rationale="Dispatch infra",
            ),
            "build_cost_usd": FinancialInput(
                name="build_cost_usd",
                value=10000.0,
                provenance=InputProvenance.ASSUMPTION,
                rationale="Dispatch app",
            ),
        },
        [
            Claim(
                statement="Dispatch routing and courier mobile app require ~$10,000 MVP build.",
                evidence_type="ASSUMPTION",
                confidence="MEDIUM",
                rationale="Two-sided marketplace baseline",
            ),
        ],
        [
            Claim(
                statement="Charging $5 per delivery while paying $14 per courier trip yields negative gross margin.",
                evidence_type="ASSUMPTION",
                confidence="HIGH",
                rationale="Directly derived from monetization model",
            ),
        ],
    ),
)


def run_consistency_check(
    *,
    repeats: int = 3,
    llm_client: Any = None,
) -> tuple[bool, dict[str, int]]:
    """Run Neutral Judge N times on 2 fixed fixtures and verify spread <= 3 points."""
    client = llm_client or BoardLLMClient()
    max_spreads: dict[str, int] = {
        "market_demand": 0,
        "unit_economics": 0,
        "technical_feasibility": 0,
        "risk_defensibility": 0,
    }

    for _, brief, inputs, cto_claims, cmo_claims in _CONSISTENCY_FIXTURES:
        fm = compute_financial_model(brief, inputs)
        cto = SpecialistReport(
            role="cto",
            summary="Fixed CTO fixture.",
            claims=cto_claims,
        )
        cmo = SpecialistReport(
            role="cmo",
            summary="Fixed CMO fixture.",
            claims=cmo_claims,
        )
        cfo = SpecialistReport(
            role="cfo", summary="Fixed CFO fixture.", claims=fm.computed_claims
        )
        critic = CriticReview(challenges=[], vetoes=[], audit_summary="Fixed Critic fixture.")
        messages = build_neutral_judge_messages(brief, cto, cmo, cfo, fm, critic)

        dim_scores: dict[str, list[int]] = {k: [] for k in max_spreads}
        for _ in range(repeats):
            guard = RunBudgetGuard()
            rubric = client.invoke_structured(
                JudgeRubricOutput,
                messages=messages,
                budget=guard,
                temperature=0.0,
                chat_template_kwargs=STANDARD_REASONING_KWARGS,
                reserved=True,
                node_name="neutral_judge_node",
            )
            for dim in dim_scores:
                dim_scores[dim].append(getattr(rubric, dim).score)

        for dim, vals in dim_scores.items():
            spread = max(vals) - min(vals)
            max_spreads[dim] = max(max_spreads[dim], spread)

    passed = all(spread <= 3 for spread in max_spreads.values())
    return passed, max_spreads


def _build_blind_scoring_sheet(idea_entries: list[dict[str, str]]) -> str:
    lines = [
        "# Blind Comparative Evaluation Scoring Sheet",
        "",
        "> **Framing**: This evaluation is a **structured demonstration, not statistical proof**.",
        "> Score each pair (`System A` vs. `System B`) independently before opening `reveal_key.json`.",
        "",
        "## Scoring Rubric (4 Observable Criteria)",
        "1. **Downgraded Unverified URLs** *(automated integer count in `reveal_key.json`)*",
        "2. **Financial Arithmetic Errors** *(automated integer count in `reveal_key.json`)*",
        "3. **Cross-Functional Contradictions Surfaced** *(count distinct explicit conflicts linking >= 2 domains, e.g., pricing vs. CAC, build cost vs. budget, incumbent vs. acquisition)*",
        "4. **Concrete Unblock / Kill Criteria** *(score `0–2`: `0` = missing/generic, `1` = specific action without metric/time bound, `2` = concrete action with falsifiable numeric or time threshold)*",
        "",
        "## Reviewer Scores",
        "",
        "| Idea | System | Contradictions Surfaced (Count) | Unblock/Kill Criteria (0-2) | Notes |",
        "| --- | --- | --- | --- | --- |",
    ]
    for entry in idea_entries:
        lines.append(f"| {entry['id']} ({entry['title']}) | System A | | | |")
        lines.append(f"| {entry['id']} ({entry['title']}) | System B | | | |")
    lines.append("")
    return "\n".join(lines)


def run_blind_demo(
    *,
    out_dir: Path,
    fixtures_path: Path = Path("fixtures/unseen_ideas.json"),
    seed: int | None = None,
    llm_client: Any = None,
    search_client_factory: Callable[[], SearchClient] | None = None,
) -> dict[str, Any]:
    """Execute 5-unseen-idea Board vs. parity baseline blind comparative demo."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_items = json.loads(fixtures_path.read_text(encoding="utf-8"))
    rng = random.Random(seed)

    assignments: list[dict[str, Any]] = []
    sheet_entries: list[dict[str, str]] = []

    for idx, item in enumerate(raw_items, start=1):
        idea_id = item.get("id", f"idea_0{idx}")
        idea_title = item.get("title", f"Idea {idx:02d}")
        brief, errors = validate_idea_brief(item)
        if brief is None:
            raise ValueError(f"Invalid fixture {idea_id}: {errors}")

        client = llm_client or BoardLLMClient()
        search = search_client_factory() if search_client_factory else SearchClient()

        events = list(
            run_board_evaluation(brief, llm_client=client, search_client=search)
        )
        final_state = events[-1].state_snapshot
        fm = final_state.get("financial_model")
        decision = final_state.get("final_decision")
        if (
            final_state.get("run_status") == "INCOMPLETE"
            or fm is None
            or decision is None
            or decision.status == "INCOMPLETE"
        ):
            failed_stage = final_state.get("failed_stage") or "unknown"
            raise RuntimeError(
                f"Blind demo Board evaluation incomplete for {idea_id} at stage '{failed_stage}'."
            )
        ledger: list[SearchResult] = final_state.get("search_ledger", [])

        board_claims = []
        for role_key in ("cto_report", "cmo_report", "cfo_report"):
            rep = final_state.get(role_key)
            if rep is not None:
                board_claims.extend(rep.claims)

        board_metrics = RunMetrics.from_events(
            final_state.get("node_events", []),
            final_state.get("degraded_tools", []),
            final_state.get("debate_round", 0),
        )
        board_arith_errors = count_cfo_arithmetic_errors(
            fm.inputs,
            {"worst": fm.worst, "base": fm.base, "best": fm.best},
            brief,
        )

        baseline_report, baseline_caught = run_single_pass_baseline(
            brief, ledger, llm_client=client
        )
        baseline_arith_errors = count_cfo_arithmetic_errors(
            baseline_report.financial_inputs,
            dict(baseline_report.reported_scenarios),
            brief,
        )

        if rng.choice([True, False]):
            system_a_kind, system_b_kind = "board", "baseline"
        else:
            system_a_kind, system_b_kind = "baseline", "board"

        board_md = render_board_report(
            idea_title=idea_title,
            system_label="System A" if system_a_kind == "board" else "System B",
            brief=brief,
            decision=decision,
            financial_model=fm,
            claims=board_claims,
        )
        baseline_md = render_baseline_report(
            idea_title=idea_title,
            system_label="System A" if system_a_kind == "baseline" else "System B",
            brief=brief,
            report=baseline_report,
        )

        sys_a_md = board_md if system_a_kind == "board" else baseline_md
        sys_b_md = baseline_md if system_a_kind == "board" else board_md

        (out_dir / f"idea_{idx:02d}_system_A.md").write_text(sys_a_md, encoding="utf-8")
        (out_dir / f"idea_{idx:02d}_system_B.md").write_text(sys_b_md, encoding="utf-8")

        sheet_entries.append({"id": idea_id, "title": idea_title})
        assignments.append(
            {
                "idea_id": idea_id,
                "title": idea_title,
                "failure_mode": item.get("failure_mode", ""),
                "System A": system_a_kind,
                "System B": system_b_kind,
                "metrics": {
                    "board": {
                        "hallucinated_citations_caught": board_metrics.hallucinated_citations_caught,
                        "cfo_arithmetic_errors": board_arith_errors,
                    },
                    "baseline": {
                        "hallucinated_citations_caught": baseline_caught,
                        "cfo_arithmetic_errors": baseline_arith_errors,
                    },
                },
            }
        )

    sheet_md = _build_blind_scoring_sheet(sheet_entries)
    (out_dir / "blind_scoring_sheet.md").write_text(sheet_md, encoding="utf-8")

    reveal_payload = {
        "framing": "Structured comparative demonstration, not statistical proof.",
        "assignments": assignments,
    }
    (out_dir / "reveal_key.json").write_text(
        json.dumps(reveal_payload, indent=2), encoding="utf-8"
    )
    return reveal_payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Idea Evaluation Board demo & consistency CLI")
    parser.add_argument(
        "--mode",
        choices=["consistency", "blind-demo"],
        required=True,
    )
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--out", type=Path, default=Path("artifacts/demo/latest"))
    parser.add_argument("--fixtures", type=Path, default=Path("fixtures/unseen_ideas.json"))
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args(argv)

    if args.mode == "consistency":
        passed, spreads = run_consistency_check(repeats=args.repeats)
        print(f"Neutral Judge consistency spreads: {spreads} -> {'PASS' if passed else 'FAIL'}")
        return 0 if passed else 1

    run_blind_demo(out_dir=args.out, fixtures_path=args.fixtures, seed=args.seed)
    print(f"Blind comparative demo artifacts written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

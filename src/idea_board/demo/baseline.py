"""Parity single-pass baseline for the blind comparative demonstration."""

from __future__ import annotations

from typing import Any

from idea_board.config import STANDARD_REASONING_KWARGS, URL_CHECK_DISCLOSURE
from idea_board.domain.gatekeeper import validate_claims, validate_financial_inputs
from idea_board.domain.models import BaselineReport, IdeaBrief, SearchResult
from idea_board.llm.budget import RunBudgetGuard
from idea_board.llm.client import BoardLLMClient
from idea_board.llm.prompts import (
    JUDGE_RUBRIC_TEXT,
    format_brief_context,
    format_search_snippets,
)


def build_baseline_messages(
    brief: IdeaBrief,
    search_ledger: list[SearchResult],
) -> list[dict[str, str]]:
    """Build single-pass baseline prompt with identical context and gatekeeper rules."""
    return [
        {
            "role": "system",
            "content": (
                "You are an expert startup advisor evaluating an Idea Brief in a single pass. "
                "Produce a BaselineReport JSON object:\n"
                "1. Emit discrete Claims tagged SOURCED (only using exact URLs from the retrieved "
                "search results) or ASSUMPTION (with rationale when justified).\n"
                "2. Provide all 5 financial_inputs (price_monthly_usd, cac_usd, monthly_churn_rate, "
                "monthly_infra_usd, build_cost_usd) with provenance.\n"
                "3. Compute worst, base, and best ScenarioMetrics.\n"
                "4. Score 0-100 and assign verdict (GO >= 70, PIVOT 45-69.9, KILL < 45) using:\n"
                f"{JUDGE_RUBRIC_TEXT}\n"
                "5. Write executive_summary and concrete unblock_or_kill_criteria."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Idea Brief:\n{format_brief_context(brief)}\n\n"
                f"Retrieved Search Results:\n{format_search_snippets(search_ledger)}"
            ),
        },
    ]


def run_single_pass_baseline(
    brief: IdeaBrief,
    search_ledger: list[SearchResult],
    *,
    llm_client: Any = None,
    budget: RunBudgetGuard | None = None,
) -> tuple[BaselineReport, int]:
    """Run parity single-pass baseline and apply the identical URL gatekeeper."""
    client = llm_client or BoardLLMClient()
    guard = budget or RunBudgetGuard()
    raw_report = client.invoke_structured(
        BaselineReport,
        messages=build_baseline_messages(brief, search_ledger),
        budget=guard,
        temperature=0.2,
        chat_template_kwargs=STANDARD_REASONING_KWARGS,
        reserved=False,
        node_name="baseline_single_pass",
    )

    validated_claims, caught_claims = validate_claims(
        raw_report.claims, search_ledger, allow_computed=False
    )
    validated_inputs, caught_inputs = validate_financial_inputs(
        raw_report.financial_inputs, search_ledger
    )
    total_caught = caught_claims + caught_inputs

    validated_report = raw_report.model_copy(
        update={
            "claims": validated_claims,
            "financial_inputs": validated_inputs,
            "url_check_disclosure": URL_CHECK_DISCLOSURE,
        }
    )
    return validated_report, total_caught

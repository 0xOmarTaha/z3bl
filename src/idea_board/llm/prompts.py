"""Role prompts and the 4-anchor Neutral Judge rubric mirroring spec FR-016."""

from __future__ import annotations

import json

from idea_board.domain.models import (
    CriticReview,
    FinancialModelOutput,
    IdeaBrief,
    SearchResult,
    SpecialistReport,
)

JUDGE_RUBRIC_TEXT = """
Score each of the four dimensions on a 0-100 integer scale using these exact four bands:
- "Broken (0-25)"
- "Weak (26-50)"
- "Viable with Gaps (51-75)"
- "Strong (76-100)"

Dimension descriptors:
1. Market & Demand (30%):
   - 0-25 Broken: No verifiable customer pain or budget; entrenched free incumbent directly solves the problem with no clear wedge.
   - 26-50 Weak: Pain is niche or weakly evidenced; crowded incumbents dominate and acquisition path is largely unvalidated.
   - 51-75 Viable with Gaps: Clear customer pain and reachable segment, with identifiable differentiation, but demand proof or distribution channels still have gaps.
   - 76-100 Strong: Acute, evidenced willingness-to-pay pain in a defined niche with clear differentiation and credible acquisition channel.

2. Unit Economics (25%):
   - 0-25 Broken: Best-case unit economics negative (ltv_usd <= eff_cac).
   - 26-50 Weak: Best case positive (ltv_usd > eff_cac) but base case negative, or base case positive with no achievable break-even (break_even_months is None).
   - 51-75 Viable with Gaps: Base case positive with achievable break-even, but not meeting the 76-100 criteria.
   - 76-100 Strong: Base LTV:CAC >= 3.0, worst case still positive (ltv_usd > eff_cac), and break-even within the timeline (break_even_months <= rough_timeline_months).
   *Unit Economics budget rule*: A $0 Rough Budget MUST NOT lower the Unit Economics score on its own; report required_funding_usd instead.

3. Technical Feasibility (20%):
   - 0-25 Broken: Technically infeasible within budget/timeline (requires unproven R&D, unavailable APIs/data, or prohibited infrastructure).
   - 26-50 Weak: High build/integration complexity or severe regulatory/platform dependency risk that likely exceeds stated budget or timeline.
   - 51-75 Viable with Gaps: Buildable with existing stack and APIs, but carries non-trivial integration, scaling, or maintenance risks needing mitigation.
   - 76-100 Strong: Straightforward build using proven off-the-shelf components cleanly within stated budget and timeline.

4. Risk & Defensibility (25%):
   - 0-25 Broken: Fatal unmitigated platform, legal, or incumbent-copy risk with zero moat or switching cost.
   - 26-50 Weak: High single-platform dependency or thin feature wrapper easily replicated by incumbents, with weak mitigation options.
   - 51-75 Viable with Gaps: Manageable execution and competitive risks with a plausible wedge (workflow lock-in, niche data, or distribution), though moat is still forming.
   - 76-100 Strong: Clear, durable defensibility (proprietary workflow/data, switching costs, or strong niche positioning) and well-bounded operational risks.
""".strip()


def format_brief_context(brief: IdeaBrief) -> str:
    """Serialize an IdeaBrief cleanly for LLM prompts."""
    return json.dumps(brief.model_dump(mode="json"), separators=(",", ":"))


def format_search_snippets(snippets: list[SearchResult]) -> str:
    """Serialize retrieved search snippets for grounded specialist synthesis."""
    if not snippets:
        return "NO EXTERNAL SEARCH RESULTS AVAILABLE (mark affected claims as ASSUMPTION with LOW confidence)."
    return json.dumps(
        [
            {
                "url": s.url,
                "title": s.title,
                "snippet": s.snippet,
                "provider": s.provider,
                "role": s.role,
            }
            for s in snippets
        ],
        separators=(",", ":"),
    )


def build_query_gen_messages(role: str, brief: IdeaBrief, max_queries: int) -> list[dict[str, str]]:
    """Build fast query-generation messages (enable_thinking=false)."""
    focus = (
        "technical feasibility, required APIs/infrastructure, and build/hosting costs"
        if role == "cto"
        else "market demand, competitors, pricing benchmarks, and customer acquisition cost"
    )
    return [
        {
            "role": "system",
            "content": (
                f"You are the {role.upper()} on an Idea Evaluation Board. "
                f"Generate up to {max_queries} concise web search queries focused on {focus}."
            ),
        },
        {"role": "user", "content": format_brief_context(brief)},
    ]


def build_specialist_messages(
    role: str,
    brief: IdeaBrief,
    snippets: list[SearchResult],
) -> list[dict[str, str]]:
    """Build Wave 1 CTO or CMO synthesis messages."""
    numeric_keys = (
        "monthly_infra_usd, build_cost_usd"
        if role == "cto"
        else "price_monthly_usd, cac_usd, monthly_churn_rate"
    )
    return [
        {
            "role": "system",
            "content": (
                f"You are the {role.upper()} on an Idea Evaluation Board. Set role='{role}' (lowercase). "
                "Emit 3-5 concise discrete Claims (1 sentence each) tagged SOURCED (only with exact URLs from the provided search results) "
                "or ASSUMPTION (with a stated proxy/rationale when justified). Never emit COMPUTED claims. "
                "Keep summary concise (2-3 sentences). "
                f"Populate numeric_figures for: {numeric_keys} (use null if unknown)."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Idea Brief:\n{format_brief_context(brief)}\n\n"
                f"Retrieved Search Results:\n{format_search_snippets(snippets)}"
            ),
        },
    ]


def build_cfo_extraction_messages(
    brief: IdeaBrief,
    cto_report: SpecialistReport,
    cmo_report: SpecialistReport,
    snippets: list[SearchResult],
) -> list[dict[str, str]]:
    """Build Wave 2 CFO input extraction messages (formulas run in Python)."""
    return [
        {
            "role": "system",
            "content": (
                "You are the CFO on an Idea Evaluation Board. Extract any grounded or explicitly "
                "proxied financial inputs (price_monthly_usd, cac_usd, monthly_churn_rate, "
                "monthly_infra_usd, build_cost_usd) from the Idea Brief and Wave 1 reports. "
                "Omit any input that has no grounded value or stated proxy so Python applies "
                "documented BusinessType benchmark defaults."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Idea Brief:\n{format_brief_context(brief)}\n\n"
                f"CTO Report:\n{cto_report.model_dump_json()}\n\n"
                f"CMO Report:\n{cmo_report.model_dump_json()}\n\n"
                f"Search Results:\n{format_search_snippets(snippets)}"
            ),
        },
    ]


def build_cfo_interpretation_messages(
    brief: IdeaBrief,
    financial_model: FinancialModelOutput,
) -> list[dict[str, str]]:
    """Build Wave 2 / Wave 4 CFO interpretation messages around deterministic Python outputs."""
    return [
        {
            "role": "system",
            "content": (
                "You are the CFO on an Idea Evaluation Board. Summarize the deterministic Python "
                "financial model concisely (2-3 sentences, 2-4 brief Claims) without inventing or altering any numbers. Set role='cfo'."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Idea Brief:\n{format_brief_context(brief)}\n\n"
                f"Deterministic Financial Model:\n{financial_model.model_dump_json()}"
            ),
        },
    ]


def build_critic_messages(
    brief: IdeaBrief,
    cto_report: SpecialistReport,
    cmo_report: SpecialistReport,
    cfo_report: SpecialistReport,
    financial_model: FinancialModelOutput,
) -> list[dict[str, str]]:
    """Build Wave 3 Critic audit messages enforcing Blocker taxonomy and proxied-assumption rule."""
    return [
        {
            "role": "system",
            "content": (
                "You are the Critic on an Idea Evaluation Board. Audit CTO, CMO, and CFO outputs "
                "for cross-functional contradictions, unsupported Claims, and severe flaws.\n"
                "Rules:\n"
                "1. Raise a Veto ONLY for a categorized Blocker: Negative Unit Economics, "
                "Entrenched Free Incumbent, Unjustified Critical Assumption, or Technical Infeasibility.\n"
                "2. Reasonable proxied Assumptions (with a stated rationale or benchmark) MUST NOT "
                "trigger an Unjustified Critical Assumption Veto. Only material Assumptions lacking "
                "a non-empty proxy/rationale (including downgraded unverified Sourced Claims with no "
                "fallback rationale) that feed a CFO input or core feasibility conclusion qualify.\n"
                "3. Set every new Veto status='OPEN'. Emit at most 3 concise challenges and only genuine Blocker Vetoes (1 sentence per description/question/audit_summary)."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Idea Brief:\n{format_brief_context(brief)}\n\n"
                f"CTO:\n{cto_report.model_dump_json()}\n\n"
                f"CMO:\n{cmo_report.model_dump_json()}\n\n"
                f"CFO:\n{cfo_report.model_dump_json()}\n\n"
                f"Financial Model:\n{financial_model.model_dump_json(exclude={'computed_claims'})}"
            ),
        },
    ]


def build_rebuttal_messages(
    role: str,
    brief: IdeaBrief,
    prior_report: SpecialistReport,
    critic_review: CriticReview,
    snippets: list[SearchResult],
    *,
    financial_model: FinancialModelOutput | None = None,
) -> list[dict[str, str]]:
    """Build Wave 4 Debate Round rebuttal messages for CTO, CMO, or CFO."""
    cfo_guidance = (
        " Ground your rebuttal in the Recomputed Deterministic Financial Model without altering Python-computed figures."
        if role == "cfo" and financial_model is not None
        else ""
    )
    fm_block = (
        f"\n\nRecomputed Deterministic Financial Model:\n{financial_model.model_dump_json()}"
        if role == "cfo" and financial_model is not None
        else ""
    )
    return [
        {
            "role": "system",
            "content": (
                f"You are the {role.upper()} in Wave 4 Debate Round (max 1 round). Set role='{role}' (lowercase). "
                "Address the Critic's challenges and open Vetoes concisely in rebuttal_note (2-3 sentences), "
                "update numeric_figures only if justified by evidence, and tag 1-3 concise Claims accurately."
                f"{cfo_guidance}"
            ),
        },
        {
            "role": "user",
            "content": (
                f"Idea Brief:\n{format_brief_context(brief)}\n\n"
                f"Your Prior Report:\n{prior_report.model_dump_json()}\n\n"
                f"Critic Review:\n{critic_review.model_dump_json()}\n\n"
                f"Search Results:\n{format_search_snippets(snippets)}"
                f"{fm_block}"
            ),
        },
    ]


def build_critic_reeval_messages(
    brief: IdeaBrief,
    prior_review: CriticReview,
    cto_report: SpecialistReport,
    cmo_report: SpecialistReport,
    cfo_report: SpecialistReport,
    financial_model: FinancialModelOutput,
) -> list[dict[str, str]]:
    """Build Wave 4 Critic re-evaluation messages marking Vetoes RESOLVED or STANDING."""
    return [
        {
            "role": "system",
            "content": (
                "You are the Critic re-evaluating every OPEN Veto after the Debate Round. "
                "Mark each Veto status as 'RESOLVED' if addressed with credible evidence, or "
                "'STANDING' if unresolved, and provide a concise resolution_note."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Idea Brief:\n{format_brief_context(brief)}\n\n"
                f"Prior Critic Review:\n{prior_review.model_dump_json()}\n\n"
                f"Updated CTO:\n{cto_report.model_dump_json()}\n\n"
                f"Updated CMO:\n{cmo_report.model_dump_json()}\n\n"
                f"Updated CFO:\n{cfo_report.model_dump_json()}\n\n"
                f"Updated Financial Model:\n{financial_model.model_dump_json(exclude={'computed_claims'})}"
            ),
        },
    ]


def build_neutral_judge_messages(
    brief: IdeaBrief,
    cto_report: SpecialistReport,
    cmo_report: SpecialistReport,
    cfo_report: SpecialistReport,
    financial_model: FinancialModelOutput,
    critic_review: CriticReview,
) -> list[dict[str, str]]:
    """Build Wave 5 Neutral Judge (temperature=0) rubric scoring messages."""
    return [
        {
            "role": "system",
            "content": (
                "You are the Neutral Judge on an Idea Evaluation Board. "
                "Score the four dimensions objectively using the exact 4-anchor rubric below, keeping each dimension rationale to 1 concise sentence.\n\n"
                f"{JUDGE_RUBRIC_TEXT}"
            ),
        },
        {
            "role": "user",
            "content": (
                f"Idea Brief:\n{format_brief_context(brief)}\n\n"
                f"CTO:\n{cto_report.model_dump_json()}\n\n"
                f"CMO:\n{cmo_report.model_dump_json()}\n\n"
                f"CFO:\n{cfo_report.model_dump_json()}\n\n"
                f"Financial Model:\n{financial_model.model_dump_json(exclude={'computed_claims'})}\n\n"
                f"Critic Review:\n{critic_review.model_dump_json()}"
            ),
        },
    ]


def build_ceo_messages(
    brief: IdeaBrief,
    *,
    locked_score: float,
    base_verdict: str,
    final_verdict: str,
    veto_cap_reasons: list[str],
    defaulted_inputs: list[str],
    financial_model: FinancialModelOutput,
    critic_review: CriticReview,
) -> list[dict[str, str]]:
    """Build Wave 5 CEO synthesis messages around the locked Score and Verdict."""
    return [
        {
            "role": "system",
            "content": (
                "You are the CEO on an Idea Evaluation Board. "
                "Synthesize a concise executive_summary (3-4 sentences) and 2-4 concrete, falsifiable unblock_or_kill_criteria "
                f"around the LOCKED Score ({locked_score}) and Final Verdict ({final_verdict}). "
                "You MUST NOT alter the Score or Verdict."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Idea Brief:\n{format_brief_context(brief)}\n\n"
                f"Locked Score: {locked_score}\n"
                f"Base Verdict: {base_verdict}\n"
                f"Final Verdict: {final_verdict}\n"
                f"Standing Veto Reasons: {json.dumps(veto_cap_reasons)}\n"
                f"Defaulted Inputs to Validate: {json.dumps(defaulted_inputs)}\n"
                f"Financial Model:\n{financial_model.model_dump_json(exclude={'computed_claims'})}\n\n"
                f"Critic Review:\n{critic_review.model_dump_json()}"
            ),
        },
    ]

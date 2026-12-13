# Idea Evaluation Board Constitution

## Core Principles

### I. Deterministic Computation & Locked Scoring

All CFO financial modeling (burn rate, runway, LTV:CAC, break-even, and best/base/worst
sensitivity analysis) MUST execute through pre-built Python formulas; executing arbitrary
LLM-generated code (such as `exec()`) is strictly prohibited. Every CFO input (`price`, `cac`,
`churn`, `monthly_infra`, `build_cost`) MUST carry explicit provenance (`Sourced` vs.
`Assumption`), and the Python engine MUST compute and surface an explicit `Assumption Ratio`.

A dedicated Neutral Judge node — separate from the CEO and executed at `temperature = 0` — MUST
score four dimensions against a written 4-anchor rubric (`0–25 Broken`, `26–50 Weak`,
`51–75 Viable with Gaps`, `76–100 Strong`): Market & Demand (30%), Unit Economics (25%),
Technical Feasibility (20%), and Risk & Defensibility (25%). Deterministic Python code MUST
combine these sub-scores into a single 0–100 `Score` mapped to `GO` (>= 70), `PIVOT` (45–69),
or `KILL` (< 45). The CEO MUST synthesize narrative trade-offs and concrete unblock or kill
criteria around the locked `Score` and `Verdict`, and MUST NOT alter either value.

*Rationale*: Pre-built formulas eliminate unsafe execution and arithmetic hallucinations,
provenance-tagged inputs expose fragile financial assumptions, and decoupling `temperature = 0`
rubric scoring from CEO narrative eliminates optimism bias and conflicting headline scores.

### II. Evidence Provenance, Honest Gatekeeping & Graceful Degradation

Every discrete factual or numeric assertion produced by a `Board` role MUST be emitted as a
typed `Claim` object tagged with its evidence provenance (`Sourced`, `Computed`, or
`Assumption`) and confidence (`HIGH`, `MEDIUM`, or `LOW`):

- `Sourced` `Claims` MUST cite a `source_url` validated in Python against the run's append-only
  `search_ledger`. Any `Sourced` `Claim` whose URL is absent from `search_ledger` MUST be
  automatically downgraded to `Assumption` and counted in `hallucinated_citation_caught`.
- `Computed` `Claims` MUST carry a `formula_name` stamped exclusively by the CFO Python engine,
  never self-assigned by an LLM.
- System documentation, specs, and Founder-facing outputs MUST explicitly state that the
  citation gatekeeper verifies **URL existence and provenance in retrieved results**, not
  semantic entailment that the page supports the claim.

When a search tool fails, times out, or returns zero results, the system MUST retry once, fall
back to secondary search (Serper or DuckDuckGo), and if still unavailable MUST NOT crash the
graph: the affected role MUST continue on parametric knowledge, tag affected `Claims` as
`Assumption` with `confidence: LOW`, append the tool to `degraded_tools`, and render a
prominent **"Degraded Grounding"** warning banner in the UI.

*Rationale*: Structural provenance checks catch fabricated URLs deterministically without
overclaiming semantic verification, and graceful degradation prevents live-demo crashes while
keeping epistemic uncertainty visible to the Founder.

### III. Structured Wave Orchestration & Bounded Debate

`Board` execution MUST follow deterministic wave-based parallelism over a typed LangGraph
`SharedState` using fixed `query-gen -> tool -> synthesize` steps; open-ended ReAct tool loops,
blind full-parallel Wave 1 execution (running CFO without CTO/CMO outputs), and free-form
peer-to-peer chat loops are prohibited:

- **Wave 1 (Parallel)**: CTO and CMO execute concurrently on the immutable `Idea Brief`,
  appending retrieved results into `search_ledger` via an append-only reducer.
- **Wave 2**: CFO executes using Wave 1's typed outputs and deterministic Python formulas.
- **Wave 3**: Critic audits Wave 1 and Wave 2 outputs.
- **Wave 4 — `Debate Round` (`max_rounds = 1`, fixed)**: MUST skip directly to Neutral Judge
  (0 debate rounds) when the Critic raises no open `Veto` and no high-severity challenge. When
  triggered, challenged CTO and CMO roles execute rebuttals in parallel; CFO MUST run in debate
  whenever CFO was directly challenged OR CTO/CMO modified numeric inputs; Critic then
  re-evaluates every open `Veto`.
- **Wave 5**: Neutral Judge (`temperature = 0`) -> Python `score_veto_resolver` -> CEO
  synthesis.

The Founder-facing UI MUST stream wave-by-wave progress as nodes complete rather than blocking
until run completion.

*Rationale*: Fixed-step wave sequencing prevents contradictory financial inputs, ensures CFO
re-computes on updated figures and answers direct challenges, bounds token/RPM usage, and
keeps runs observable during ~60–130s reasoning execution.

### IV. Scoped Critic Veto Over Unchecked Optimism

The Critic MUST raise a `Veto` only on the basis of at least one typed, categorized `Blocker`
from a fixed taxonomy (`NEGATIVE_UNIT_ECONOMICS`, `ENTRENCHED_FREE_INCUMBENT`,
`UNJUSTIFIED_CRITICAL_ASSUMPTION`, `TECHNICAL_INFEASIBILITY`). Reasonable proxied
`Assumptions` MUST NOT trigger a `Veto`; only *unjustified critical* `Assumptions` (material to
the `Verdict` and lacking a stated proxy or rationale) qualify.

Each `Veto` MUST follow an explicit lifecycle (`OPEN` -> `RESOLVED` or `STANDING`). If any
`Veto` remains `STANDING` after the `Debate Round`, deterministic `Verdict` logic MUST cap a
`GO` `Score` at `PIVOT` (or force `KILL` for fatal `Blockers`) and mark `veto_capped = true`.
Every constrained or negative `Verdict` MUST include concrete unblock or kill criteria.

*Rationale*: Scoped, typed veto authority preserves adversarial rigor without letting
adversarially prompted models indiscriminately kill viable ideas or reducing the Critic to
ignored advisory prose.

### V. Zero-Budget Resilience & Hard Run Caps (NON-NEGOTIABLE)

Every evaluation run MUST operate at **$0.00 API cost** and enforce hard runtime limits in code
so live demos survive free-tier rate limits:

- **Concurrency cap**: maximum 2 concurrent LLM requests with exponential backoff on `429`.
- **LLM call cap**: `<= 14` LLM calls per run (9 on a clean no-debate run, 13 on a worst-case
  full debate, plus 1 JSON-repair retry buffer).
- **Search cap**: `<= 4` Tavily basic search queries per run (at most 3 CMO + 1 CTO).
- **Timeout caps**: `<= 180s` total run timeout and `<= 40s` per node.

Primary inference MUST target `nvidia/nemotron-3-ultra-550b-a55b` on NVIDIA NIM
(`https://integrate.api.nvidia.com/v1`) using `chat_template_kwargs` with
`enable_thinking: false` for fast extraction/query generation and budgeted reasoning
(`reasoning_budget: 1024` for standard analytical nodes; `2048` for Critic). Fallback routing
MUST follow this strict priority order: `gemini-3.8-flash` (Google AI Studio free tier) as
secondary fallback, OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` strictly as emergency
fallback (50 RPD cap), and Serper/DuckDuckGo as search fallback. Groq free tier MUST NOT be
used as primary inference due to its ~8,000 TPM ceiling.

*Rationale*: Recalculated caps reflect the actual worst-case node count and 550B reasoning
latency, protecting zero-budget live demos from 429 crashes and quota exhaustion.

### VI. Ubiquitous Domain Language & Architectural Traceability

All specifications, schemas, code identifiers, tests, GitHub issues, and Founder-facing copy
MUST use the canonical terms defined in `GLOSSARY.md` (`Founder`, `Idea Brief`, `Board`,
`Claim`, `Assumption`, `Blocker`, `Veto`, `Debate Round`, `Score`, `Verdict`) and MUST NOT
drift into the explicitly avoided synonyms listed there. Any design, plan, or implementation
that conflicts with an existing ADR in `docs/adr/` MUST surface the conflict explicitly and
record a superseding ADR before merging rather than silently overriding prior decisions.

*Rationale*: Shared domain language prevents conceptual drift across contributors and agents,
and explicit ADR governance keeps architectural trade-offs auditable.

### VII. Fair & Honest Comparative Evaluation

The multi-agent thesis (adversarial context isolation + strict tool and schema boundaries) MUST
be demonstrated transparently against a single-prompt baseline under strict parity rules:

- **Unseen Ideas Only**: Evaluation MUST use 5 original, unseen `Idea Briefs` spanning distinct
  failure modes (strong niche B2B SaaS, crowded consumer app vs. free incumbents, broken unit
  economics, under-specified idea heavy on unjustified critical assumptions, and technically
  ambitious/high-infra-cost idea); famous historic companies MUST NOT be used due to LLM
  training-data contamination.
- **Apples-to-Apples Baseline Parity**: The single-prompt baseline MUST use the exact same
  primary model (`nvidia/nemotron-3-ultra-550b-a55b`), the exact same retrieved search
  snippets, the exact same structured output requirements, and the exact same URL-provenance
  gatekeeper.
- **Blind Scoring & Honest Framing**: Outputs MUST be scored blindly (hiding multi-agent vs.
  baseline identity) across four observable criteria — URL provenance failures caught,
  financial arithmetic errors, cross-functional contradictions surfaced, and concrete
  unblock/kill criteria — and MUST be presented explicitly as a **structured comparative demo,
  not statistical proof**.

*Rationale*: Fair baseline parity, unseen inputs, blind scoring, and honest demo framing make
the multi-agent value proposition academically defensible rather than rigged theater.

## Technical & Operational Constraints

- **Product & MVP Scope Boundaries**:
  - Target user is strictly pre-code early-stage `Founders` submitting a **structured 1-page `Idea Brief`** (business type, problem, target customer, monetization model each >= 20 stripped characters, non-negative USD rough budget allowing `$0`, and positive integer timeline in months); submissions failing any field rule MUST be rejected at intake.
  - MVP market and language scope is **English-only, Global (digital/SaaS focus)**.
  - Explicitly out of MVP scope (prohibited during the 3-day sprint): full-page scraping
    (Firecrawl/Playwright), arbitrary LLM code-execution sandboxes, user authentication,
    persistent accounts/history databases, multi-turn post-verdict chat, custom PDF styling,
    and Arabic/MENA localization.
- **Runtime, UI & `SharedState` Contracts**:
  - Core orchestration (LangGraph), Pydantic typed models (`IdeaBrief`, `Claim`, `Blocker`,
    `Veto`, `CriticReview`, `FinancialModelOutput`, `JudgeRubricOutput`, `FinalDecision`,
    `RunMetrics`), deterministic CFO engine, weighted `Score`/veto resolver, and URL-provenance
    gatekeeper MUST be implemented in Python.
  - `SharedState` MUST treat `brief` as immutable and use append-only reducers for
    `search_ledger` and `degraded_tools` to prevent concurrent write races in parallel waves.
  - The Founder-facing interface MUST be built in Streamlit with live wave streaming and
    visible badges for `Claim` provenance, `Assumption Ratio`, standing `Veto` caps, and
    `Degraded Grounding`.
- **Secrets & Configuration Hygiene**: Provider credentials (NVIDIA NIM, Google AI Studio,
  OpenRouter, Tavily, Serper) MUST be supplied via environment variables (e.g., `.env`) and
  MUST NEVER be hardcoded or committed to version control.
- **Sprint Simplicity (3-Day / 3-Dev / $0)**: Designs MUST prioritize deterministic testability
  and live-demo stability over speculative infrastructure. Introducing paid APIs, unbounded
  agent loops, scraping browsers, or arbitrary code execution requires a MAJOR constitution
  amendment and corresponding ADR.

## Development Workflow & Quality Gates

- **Day-1 & Pre-Demo Provider Smoke Test**: Every configured provider — NVIDIA NIM
  (`nvidia/nemotron-3-ultra-550b-a55b` with `chat_template_kwargs` and structured JSON output),
  `gemini-3.8-flash` fallback, OpenRouter `:free` emergency endpoint, and Tavily/Serper/DDG
  search fallback — MUST pass a runnable smoke test on Day 1 before feature integration and
  again prior to the live demo.
- **Deterministic Offline Test Suite**: Automated unit and contract tests MUST verify CFO
  financial formulas, `Assumption Ratio` calculation, rubric weighted-score aggregation,
  `Score` -> `Verdict` thresholds, `Veto` lifecycle and verdict capping, `Claim` URL-provenance
  downgrading, graceful search degradation, CFO debate routing (both direct challenge and
  upstream numeric change), and run-cap enforcement without making live LLM API calls.
- **Neutral Judge Consistency Gate**: Before demo freeze, the Neutral Judge node
  (`temperature = 0`) MUST pass a repeat-run consistency check against fixed `Idea Brief` and
  `Claim` fixtures to verify sub-score stability.
- **Blind 5-Idea Demo Gate**: Before final presentation, the 5-unseen-idea side-by-side demo
  MUST be executed with parity between the `Board` and single-prompt baseline and reviewed via
  blind scoring.
- **Issue Tracking & Triage**: Specs and vertical tracer-bullet tickets live in GitHub Issues
  on `0xOmarTaha/z3bl` managed via `gh` CLI using the five canonical triage labels
  (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`) defined in
  `docs/agents/triage-labels.md`.
- **Constitution & ADR Gate**: Every Spec Kit plan (`plan.md`), task list, and pull request
  MUST verify compliance with this constitution, `GLOSSARY.md`, and `docs/adr/` before merging.

## Governance

This constitution is the authoritative governance document for the Idea Evaluation Board
project and supersedes conflicting ad-hoc practices or implementation shortcuts. Runtime agent
and repository conventions are maintained in `AGENTS.md`, `GLOSSARY.md`, and `docs/agents/`.

- **Amendment Procedure**: Proposed amendments MUST update `.specify/memory/constitution.md`
  alongside any affected ADR in `docs/adr/` or glossary entry in `GLOSSARY.md`, include a
  rationale and migration impact summary, and be reviewed by the repository maintainer before
  adoption.
- **Versioning Policy**: Constitution versions follow Semantic Versioning (`MAJOR.MINOR.PATCH`):
  - `MAJOR`: Backward-incompatible principle removals, redefinitions, or relaxations of core
    invariants (deterministic CFO engine, URL-provenance gatekeeper, graceful degradation,
    locked scoring, scoped veto, hard run caps, or fair blind evaluation).
  - `MINOR`: New principle or governance section added, or materially expanded rules and gates.
  - `PATCH`: Clarifications, wording refinements, or non-semantic fixes.
- **Compliance Review**: Every specification, plan, and code review MUST check alignment
  against all seven Core Principles and Quality Gates. Any temporary exception MUST document
  its scope, justification, and removal condition explicitly in the associated plan or ADR.

**Version**: 2.0.1 | **Ratified**: 2026-12-13 | **Last Amended**: 2026-12-13

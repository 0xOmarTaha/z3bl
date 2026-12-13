# Idea Evaluation Board

A multi-role advisory system that stress-tests early-stage English-language digital and SaaS startup concepts for pre-code Founders before they invest engineering effort.

## Current status

The `main` branch currently holds the project constitution (v2.0.0), domain glossary, architecture decision records (ADRs), contributor workflow docs, and the `001-idea-evaluation-board` specification, plan, data model, contracts, and task list. The Python package (`src/idea_board/`), `pyproject.toml`, and `tests/` have not been implemented yet; all tasks in [tasks.md](specs/001-idea-evaluation-board/tasks.md) remain open. See [plan.md](specs/001-idea-evaluation-board/plan.md) for the target source layout and [quickstart.md](specs/001-idea-evaluation-board/quickstart.md) for the planned setup and validation commands.

## Scope and intake

Pre-code Founders submit a structured one-page Idea Brief with six required fields for an English-language, global digital or SaaS concept:

- Business Type: `B2B SaaS`, `Consumer App/SaaS`, `Marketplace`, `Developer Tool/API`, or `Other Digital`
- Problem: at least 20 characters
- Target Customer: at least 20 characters
- Monetization Model: at least 20 characters
- Rough Budget: non-negative number in USD (`0` is accepted)
- Rough Timeline: positive integer in months

Submissions that fail any field rule are rejected before evaluation starts, with each failing field listed.

The MVP explicitly excludes full-page web scraping (such as Firecrawl or Playwright), arbitrary LLM code-execution sandboxes, authentication, persistent history databases, multi-turn post-verdict chat, custom PDF styling, and Arabic/MENA localization.

## Architecture and wave execution

The Board has six specialist roles: CTO, CMO, CFO, Critic, Neutral Judge, and CEO. Evaluation runs in five deterministic waves over a shared LangGraph state (`SharedState`), where `brief` is immutable and `search_ledger` and `degraded_tools` use append-only reducers:

1. Wave 1 runs CTO (technical feasibility) and CMO (market and competitor research) in parallel on the Idea Brief and appends retrieved search results to `search_ledger`.
2. Wave 2 runs CFO using Wave 1's typed outputs and fixed Python formulas for burn rate, runway, LTV:CAC, break-even timeline, and best/base/worst sensitivity scenarios. CFO tags each financial input (`price`, `cac`, `churn`, `monthly_infra`, `build_cost`) with its provenance (`Sourced`, `Assumption`, or `Defaulted Assumption`), applies documented business-type benchmark defaults when neither the Idea Brief nor Wave 1 research supplies a numeric value, marks every defaulted input in the interface, and computes an explicit Assumption Ratio.
3. Wave 3 runs Critic to audit Wave 1 and Wave 2 outputs for cross-functional contradictions and unsupported Claims. Critic can raise a Veto only when backed by a categorized Blocker: `Negative Unit Economics`, `Entrenched Free Incumbent`, `Unjustified Critical Assumption`, or `Technical Infeasibility`. Reasonable proxied Assumptions do not trigger an `Unjustified Critical Assumption` Veto.
4. Wave 4 skips straight to Neutral Judge (`0` rounds) when Critic raises no open Veto and no high-severity challenge. Otherwise it runs at most one targeted Debate Round (`max_rounds = 1`): challenged CTO and CMO roles respond in parallel, CFO runs whenever CFO was directly challenged or CTO/CMO changed numeric figures, and Critic marks each Veto as `Resolved` or `Standing`.
5. Wave 5 runs a `temperature = 0` Neutral Judge against a four-anchor rubric (`0-25 Broken`, `26-50 Weak`, `51-75 Viable with Gaps`, `76-100 Strong`) weighted across Market & Demand (30%), Unit Economics (25%), Technical Feasibility (20%), and Risk & Defensibility (25%). Python aggregates those sub-scores into a 0-100 Score mapped to `GO` (>= 70.0), `PIVOT` (45.0-69.9), or `KILL` (< 45.0). Standing Vetoes constrain the Verdict: `Negative Unit Economics` forces `KILL` only if unit economics remain negative in the best-case scenario with no defaulted inputs driving that metric, `Technical Infeasibility` forces `KILL` only if Technical Feasibility is <= 25, and all other standing Vetoes cap `GO` at `PIVOT`. CEO then writes the executive synthesis and concrete unblock or kill criteria without altering the locked Score or Verdict.

## Evidence provenance and graceful degradation

Every Claim carries a provenance tag (`Sourced`, `Computed`, or `Assumption`) and a confidence level (`High`, `Medium`, or `Low`). `Computed` is stamped exclusively by the deterministic CFO Python engine. Any `Sourced` Claim or financial input citing a URL absent from `search_ledger` is automatically downgraded to `Assumption` with `Low` confidence and counted in the downgraded-citation metric.

URL checks confirm that a cited link appeared in search results retrieved during the same run; they do not verify that the linked page semantically supports the Claim.

When primary external search fails, times out, or returns zero results, the system retries once and attempts fallback search (Serper or DuckDuckGo). If search remains unavailable, the evaluation finishes without crashing, marks affected Claims as `Assumption` with `Low` confidence, records the degraded tool in `degraded_tools`, and displays a "Degraded Grounding" warning banner in the Streamlit UI.

## Planned stack, runtime caps, and quality gates

The implementation plan and ADR-0004 specify a Python 3.11.9 stack managed with `uv`, using LangGraph, Pydantic v2, and a Streamlit UI that streams wave updates:

- Primary LLM: `nvidia/nemotron-3-ultra-550b-a55b` on NVIDIA NIM (`https://integrate.api.nvidia.com/v1`), with `chat_template_kwargs` setting `enable_thinking: false` for fast extraction and budgeted reasoning (`1024` tokens for standard analytical nodes, `2048` for Critic)
- Fallback LLMs: `gemini-3.8-flash` (Google AI Studio free tier) as secondary fallback, and OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` strictly as emergency fallback (50 RPD cap); Groq free tier is excluded as primary due to its ~8,000 TPM cap
- Search: Tavily primary with Serper and DuckDuckGo fallbacks

Each run enforces hard operational caps: `$0.00` API cost, concurrency capped at 2 with exponential backoff on `429`, at most 14 LLM calls (9 clean, 13 worst-case debate, 1 JSON-repair buffer), at most 4 primary Tavily searches (at most 3 CMO and 1 CTO), a 180-second total timeout, and 40 seconds per stage. Dedicated budget (2 LLM calls and 60 seconds) is reserved for Neutral Judge and CEO so retries and debate cannot starve final scoring. Provider credentials belong in environment variables (such as `.env`) and must never be committed.

Before demo freeze, the constitution requires a Day-1 and pre-demo live provider smoke test, an offline deterministic test suite, a Neutral Judge repeat-run consistency check, and a blind five-idea comparative demo. The comparative demo evaluates five original unseen Idea Briefs through both the Board and a parity single-pass baseline (receiving the same model, search snippets, structured output rules, URL-existence check, and label-stripped template with per-idea randomized `System A` and `System B` labels), scored blindly by external reviewers across four criteria (downgraded unverified URLs, financial arithmetic errors, cross-functional contradictions surfaced, and concrete unblock or kill criteria) and framed as a qualitative comparative demonstration.

## Issue tracking and governance

Project governance lives in [constitution.md](.specify/memory/constitution.md), and canonical domain terminology is defined in [GLOSSARY.md](GLOSSARY.md). Specs and vertical tracer-bullet tickets are tracked in GitHub Issues on `0xOmarTaha/z3bl` via the `gh` CLI using five canonical triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See [issue-tracker.md](docs/agents/issue-tracker.md) and [triage-labels.md](docs/agents/triage-labels.md) for conventions.

## Repository layout

| File | Purpose |
| --- | --- |
| [GLOSSARY.md](GLOSSARY.md) | Canonical domain terms and terms to avoid |
| [.specify/memory/constitution.md](.specify/memory/constitution.md) | Project constitution (v2.0.0) and quality gates |
| [AGENTS.md](AGENTS.md) | Agent workflow pointers for issues, triage labels, and domain docs |
| [docs/adr/0001-wave-based-parallelism.md](docs/adr/0001-wave-based-parallelism.md) | Wave-based parallelism and bounded debate decision |
| [docs/adr/0002-neutral-judge-scoring-and-scoped-veto.md](docs/adr/0002-neutral-judge-scoring-and-scoped-veto.md) | Neutral Judge rubric scoring and scoped Veto rules |
| [docs/adr/0003-deterministic-cfo-engine-and-url-provenance-gatekeeper.md](docs/adr/0003-deterministic-cfo-engine-and-url-provenance-gatekeeper.md) | Deterministic CFO engine and URL-existence gatekeeper |
| [docs/adr/0004-zero-budget-llm-stack-and-caps.md](docs/adr/0004-zero-budget-llm-stack-and-caps.md) | Zero-budget LLM stack, fallbacks, and run caps |
| [docs/agents/domain.md](docs/agents/domain.md) | Domain documentation conventions |
| [docs/agents/issue-tracker.md](docs/agents/issue-tracker.md) | GitHub Issues conventions via `gh` |
| [docs/agents/triage-labels.md](docs/agents/triage-labels.md) | Canonical triage label mapping |
| [specs/001-idea-evaluation-board/spec.md](specs/001-idea-evaluation-board/spec.md) | Feature specification, requirements, and acceptance scenarios |
| [specs/001-idea-evaluation-board/plan.md](specs/001-idea-evaluation-board/plan.md) | Architecture plan and target source layout |
| [specs/001-idea-evaluation-board/data-model.md](specs/001-idea-evaluation-board/data-model.md) | Pydantic schemas, constraints, and state reducers |
| [specs/001-idea-evaluation-board/research.md](specs/001-idea-evaluation-board/research.md) | Technical research and design decisions |
| [specs/001-idea-evaluation-board/tasks.md](specs/001-idea-evaluation-board/tasks.md) | Ordered implementation task list |
| [specs/001-idea-evaluation-board/quickstart.md](specs/001-idea-evaluation-board/quickstart.md) | Planned setup, smoke test, and validation commands |
| [specs/001-idea-evaluation-board/contracts/graph-state-and-events.md](specs/001-idea-evaluation-board/contracts/graph-state-and-events.md) | LangGraph state and streaming event contract |
| [specs/001-idea-evaluation-board/contracts/cli-and-demo-artifacts.md](specs/001-idea-evaluation-board/contracts/cli-and-demo-artifacts.md) | CLI runner and demo artifact contract |
| [specs/001-idea-evaluation-board/checklists/requirements.md](specs/001-idea-evaluation-board/checklists/requirements.md) | Specification quality checklist |
| [specs/001-idea-evaluation-board/checklists/pre-implementation.md](specs/001-idea-evaluation-board/checklists/pre-implementation.md) | Pre-implementation readiness checklist |

# Idea Evaluation Board

A multi-role advisory system designed for pre-code Founders to stress-test English-language digital or SaaS concepts before writing code.

## Current status

This repository is in the specification and planning phase for `001-idea-evaluation-board`. It contains the feature specification, architecture decision records (ADRs), domain glossary, data model, contracts, and task breakdown. The Python package (`src/idea_board/`), `pyproject.toml`, and `tests/` have not been implemented yet; all tasks in [tasks.md](specs/001-idea-evaluation-board/tasks.md) remain open. See [plan.md](specs/001-idea-evaluation-board/plan.md) for the planned package layout and [quickstart.md](specs/001-idea-evaluation-board/quickstart.md) for the planned setup and validation commands.

## How the Board works

### Intake

A Founder submits a structured one-page Idea Brief with six required fields:

- Business Type: `B2B SaaS`, `Consumer App/SaaS`, `Marketplace`, `Developer Tool/API`, or `Other Digital`
- Problem: at least 20 characters
- Target Customer: at least 20 characters
- Monetization Model: at least 20 characters
- Rough Budget: non-negative number in USD (`0` is accepted)
- Rough Timeline: positive integer in months

Submissions that fail any field rule are rejected before evaluation starts, with each failing field listed.

### Wave execution

The Board evaluates the Idea Brief in five deterministic waves:

1. Wave 1 runs CTO (technical feasibility) and CMO (market and competitor research) in parallel.
2. Wave 2 runs CFO using Wave 1 outputs and fixed Python formulas for burn rate, runway, LTV:CAC, break-even timeline, and best/base/worst sensitivity scenarios. When neither the Idea Brief nor Wave 1 research provides a numeric input, CFO applies documented business-type benchmark defaults, marks every defaulted input in the interface, and computes an explicit Assumption Ratio.
3. Wave 3 runs Critic to audit cross-functional contradictions and unsupported Claims. Critic can raise a Veto only when backed by a categorized Blocker: `Negative Unit Economics`, `Entrenched Free Incumbent`, `Unjustified Critical Assumption`, or `Technical Infeasibility`. Reasonable proxied Assumptions do not trigger an `Unjustified Critical Assumption` Veto.
4. Wave 4 skips straight to scoring (`0` rounds) when Critic raises no open Veto and no high-severity challenge. Otherwise it runs at most one targeted Debate Round (`max_rounds = 1`), re-running CFO if CFO was challenged directly or if CTO/CMO changed numeric figures, after which Critic marks each Veto as `Resolved` or `Standing`.
5. Wave 5 runs a `temperature = 0` Neutral Judge against a written four-anchor rubric across Market & Demand (30%), Unit Economics (25%), Technical Feasibility (20%), and Risk & Defensibility (25%). Python combines those sub-scores into a 0-100 Score mapped to `GO` (>= 70.0), `PIVOT` (45.0-69.9), or `KILL` (< 45.0). Standing Vetoes constrain the Verdict: `Negative Unit Economics` forces `KILL` only if unit economics remain negative in the best-case scenario with no defaulted inputs driving that metric, `Technical Infeasibility` forces `KILL` only if Technical Feasibility is <= 25, and all other standing Vetoes cap `GO` at `PIVOT`. CEO then writes the executive synthesis and concrete unblock or kill criteria without changing the locked Score or Verdict.

### Citation provenance and search degradation

Every Claim carries a provenance tag (`Sourced`, `Computed`, or `Assumption`) and a confidence level (`High`, `Medium`, or `Low`). `Computed` is restricted to outputs from the deterministic CFO engine. Any `Sourced` Claim or financial input citing a URL absent from the run's retrieved search ledger is automatically downgraded to `Assumption` with `Low` confidence.

URL checks confirm that a cited link appeared in search results retrieved during the same run; they do not verify that the linked page semantically supports the Claim.

If primary external search fails, times out, or returns zero results, the system retries once and attempts a fallback search source. If both remain unavailable, the evaluation finishes without crashing, marks affected Claims as `Assumption` with `Low` confidence, logs the degraded state, and displays a "Degraded Grounding" warning banner.

### Comparative demo

The specification includes an offline batch runner for five original, unseen Idea Briefs evaluated by both the Board and a single-pass baseline. Both systems receive identical retrieved search snippets, structured output rules, URL-existence checks, and a shared label-stripped report template. `System A` and `System B` labels are randomized per idea, with a separate reveal key held back until external reviewers submit blind scores across four criteria: downgraded unverified URLs, financial arithmetic errors, cross-functional contradictions surfaced, and concrete unblock/kill criteria. The exercise is framed as a qualitative comparative demonstration.

## Planned stack and runtime caps

The implementation plan and ADR-0004 specify a zero-budget Python 3.11.9 stack managed with `uv`, using LangGraph, Pydantic v2, and Streamlit:

- Primary LLM: `nvidia/nemotron-3-ultra-550b-a55b` on NVIDIA NIM
- Fallback LLMs: `gemini-3.8-flash` (secondary) and OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` (emergency)
- Search: Tavily primary with Serper and DuckDuckGo fallbacks

Each run enforces hard operational limits: `$0.00` API cost, at most 14 LLM calls, at most 4 primary Tavily searches (at most 3 CMO and 1 CTO), concurrency capped at 2, and a 180-second total timeout (40 seconds per stage). Dedicated budget (2 LLM calls and 60 seconds) is reserved for Neutral Judge and CEO so retries and debate cannot starve final scoring.

## Repository layout

| File | Purpose |
| --- | --- |
| [GLOSSARY.md](GLOSSARY.md) | Canonical domain terms and terms to avoid |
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

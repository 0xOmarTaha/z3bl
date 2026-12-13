# Implementation Plan: Idea Evaluation Board

**Branch**: `001-idea-evaluation-board` | **Date**: 2026-12-13 | **Spec**: [spec.md](file:///D:/z3bl/specs/001-idea-evaluation-board/spec.md)

**Input**: Feature specification from [spec.md](file:///D:/z3bl/specs/001-idea-evaluation-board/spec.md)

## Summary

Build an adversarial multi-agent **Idea Evaluation Board** for pre-code **Founders** that validates a 6-field **Idea Brief**, runs CTO and CMO concurrently in Wave 1 with bounded web search, executes a deterministic Python CFO financial engine in Wave 2 (with documented per-business-type benchmark defaults), audits cross-functional flaws via a scoped Critic **Veto** in Wave 3, runs at most one targeted **Debate Round** in Wave 4 (including CFO re-run on direct challenge or numeric changes), scores via a `temperature = 0` Neutral Judge against a written 4-anchor rubric, enforces deterministic `Score`/`Verdict` caps, and synthesizes concrete Unblock/Kill Criteria via the CEO — all streaming live in Streamlit within $0.00 cost, `<= 14` LLM calls, `<= 4` searches, and `<= 180s` runtime, paired with an offline 5-unseen-idea blind comparative demo.

## Technical Context

**Language/Version**: Python 3.11.9 (`uv` package/venv management)

**Primary Dependencies**: `langgraph`, `pydantic>=2`, `langchain-openai` (NVIDIA NIM + OpenRouter), `langchain-google-genai` (`gemini-3.8-flash` fallback), `tavily-python`, `ddgs`, `httpx`, `python-dotenv`, `streamlit`

**Storage**: Ephemeral in-memory `SharedState` per evaluation run; local filesystem JSON/Markdown artifacts under `artifacts/demo/` for the offline 5-idea comparative demo (no user database or auth in MVP)

**Testing**: `pytest` (100% offline deterministic unit/contract/graph tests with mocked LLM & search adapters) + runnable `smoke_test.py` and `consistency` CLI checks against live free-tier endpoints

**Target Platform**: Local desktop/laptop web app (Windows/macOS/Linux) running Streamlit + Python CLI runners

**Project Type**: Single Python package (`src/idea_board/`) with Streamlit web UI and CLI demo/smoke-test entrypoints

**Performance Goals**: `<= 180s` end-to-end evaluation (`<= 40s` per node), progressive wave updates streamed to the UI every ~15–30s, Neutral Judge sub-score spread `<= ±3` points on repeat runs

**Constraints**: **$0.00 API cost/run**, `<= 14` LLM calls/run (`9` clean, `13` worst-case debate, `1` repair buffer), `<= 4` Tavily searches/run (`3` CMO + `1` CTO distinct primary queries; retries and Serper/DDG fallbacks tracked separately, `<= 4` each), `Semaphore(2)` concurrency with backoff, reserved `2` calls / `60s` for Neutral Judge + CEO, no scraping browsers, no `exec()` sandboxes, English-only Global MVP, 3-developer / 3-day sprint

**Scale/Scope**: 6 **Board** roles (`CTO`, `CMO`, `CFO`, `Critic`, `Neutral Judge`, `CEO`), 5 `BusinessType` benchmark tables, 5 unseen demo **Idea Briefs** + parity single-pass baseline

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle / Gate | Pre-Research & Post-Design Status | Verification |
| --- | --- | --- |
| **I. Deterministic Computation & Locked Scoring** | **PASS** | `cfo_engine.py` uses fixed Python formulas + documented `benchmarks.py` defaults; `Neutral Judge` (`temp = 0`) scores 4-anchor rubric; `scoring.py` locks `Score`/`Verdict` before CEO runs. |
| **II. Evidence Provenance, Gatekeeping & Graceful Degradation** | **PASS** | `gatekeeper.py` validates `Sourced` URLs against append-only `search_ledger`, downgrades misses to `Assumption`, exposes URL-existence-not-support disclosure; `search.py` retries → falls back → logs `degraded_tools` cleanly. |
| **III. Structured Wave Orchestration & Bounded Debate** | **PASS** | `workflow.py` enforces fixed `query-gen -> tool -> synthesize` waves (`max_rounds = 1`), early exit when clean, CFO debate on direct challenge or upstream numeric change, and `stream_mode="updates"` UI streaming. |
| **IV. Scoped Critic Veto** | **PASS** | `Veto` requires typed `BlockerCategory`, `OPEN -> RESOLVED | STANDING` lifecycle, conditional `KILL` vs. `PIVOT` rules, and defaulted-metric `KILL` guard. |
| **V. Zero-Budget Resilience & Hard Run Caps** | **PASS** | `RunBudgetGuard` enforces `<= 14` calls, `<= 4` searches, `<= 180s` total / `40s` node, `Semaphore(2)`, reserved Judge/CEO headroom, NIM `enable_thinking` budgets, and `gemini-3.8-flash` → OpenRouter `:free` fallback. |
| **VI. Domain Language & ADR Traceability** | **PASS** | All models, docs, and UI use `GLOSSARY.md` terms and align with ADRs `0001`–`0004`. |
| **VII. Fair & Honest Comparative Evaluation** | **PASS** | `demo/runner.py` uses 5 unseen briefs, parity `baseline.py` (same model, snippets, schema, gatekeeper), shared label-stripped `renderer.py`, per-idea randomized `A`/`B`, and external blind scoring. |
| **Minor Scope Note (Q4 vs. Constitution v2.0.0)** | **NOTED (No Violation)** | Constitution v2.0.0 mentions rejecting unstructured one-liners under Constraints; Q4 refined intake to 6 explicit field rules (allowing `$0` USD budget, positive integer months, and dropping the separate one-line rule). Design follows clarified `spec.md`. |

## Project Structure

### Documentation (this feature)

```text
specs/001-idea-evaluation-board/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── graph-state-and-events.md
│   └── cli-and-demo-artifacts.md
└── checklists/
    └── requirements.md
```

### Source Code (repository root)

```text
pyproject.toml
.env.example
fixtures/
└── unseen_ideas.json
src/
└── idea_board/
    ├── __init__.py
    ├── config.py                  # Env settings, model IDs, hard cap constants
    ├── domain/
    │   ├── models.py              # Pydantic models (IdeaBrief, Claim, Blocker, Veto, RunMetrics, BaselineReport, etc.)
    │   ├── benchmarks.py          # Documented 5-business-type CFO defaults + guards
    │   ├── cfo_engine.py          # Deterministic burn/runway/LTV:CAC/break-even/sensitivity
    │   ├── gatekeeper.py          # URL-existence validator (Claims + SOURCED financial inputs) + hallucinated_citations_caught counter
    │   └── scoring.py             # Weighted Score, GO/PIVOT/KILL, conditional Veto caps
    ├── llm/
    │   ├── client.py              # NIM ChatOpenAI (chat_template_kwargs) + Gemini/OpenRouter fallback
    │   ├── budget.py              # RunBudgetGuard (reserved Judge/CEO, caps, Semaphore(2))
    │   └── prompts.py             # Role prompts + 4-anchor Judge rubric
    ├── tools/
    │   └── search.py              # Tavily primary + Serper/DDG fallback + degraded_tools handling
    ├── graph/
    │   ├── state.py               # LangGraph SharedState + append-only reducers
    │   ├── nodes.py               # CTO, CMO, CFO, Critic, Debate, Judge, CEO nodes
    │   └── workflow.py            # StateGraph wiring, conditional edges, stream_mode="updates"
    ├── demo/
    │   ├── baseline.py            # Parity single-pass baseline (same model/snippets/gatekeeper)
    │   ├── renderer.py            # Shared label-stripped Markdown template for blind review
    │   └── runner.py              # --mode consistency & --mode blind-demo CLI
    ├── cli/
    │   └── smoke_test.py          # Day-1 & pre-demo live provider smoke test
    └── ui/
        └── app.py                 # Streamlit intake, live wave stream, badges, optional summary tab
tests/
├── unit/
│   ├── test_intake.py
│   ├── test_budget.py
│   ├── test_cfo_engine.py
│   ├── test_gatekeeper.py
│   └── test_scoring.py
└── integration/
    ├── test_graph_routing.py      # Clean skip, debate CFO routing, reserved budget, degradation
    └── test_demo_parity.py        # Label stripping, randomization, reveal_key separation
```

**Structure Decision**: Single Python package layout (`src/idea_board/` + `tests/`), enabling clean parallel ownership across the 3-developer / 3-day sprint:
- **Dev 1**: `llm/`, `graph/`, and `cli/smoke_test.py`
- **Dev 2**: `domain/`, `tools/search.py`, `demo/`, and `tests/`
- **Dev 3**: `ui/app.py`, `fixtures/unseen_ideas.json`, end-to-end integration, and demo prep.

## Complexity Tracking

No constitution violations; all complexity is directly required by Constitution Principles I–VII.

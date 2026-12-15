# Idea Evaluation Board

An adversarial multi-role advisory system that stress-tests early-stage, English-language digital and SaaS startup concepts for pre-code **Founders** before they invest engineering effort. Six specialized **Board** roles run in five deterministic LangGraph waves, combining live web research, closed-form Python financial modeling, strict URL-provenance gatekeeping, a conditional single **Debate Round**, and locked rubric scoring.

For a non-technical walkthrough of the system, see [docs/project-guide.md](docs/project-guide.md).

## Contents

- [Quickstart](#quickstart)
- [Configuration](#configuration)
- [How the Board Works](#how-the-board-works)
- [Evidence Provenance, Runtime Caps & Degradation](#evidence-provenance-runtime-caps--degradation)
- [CLI & Programmatic Usage](#cli--programmatic-usage)
- [Testing & Quality Gates](#testing--quality-gates)
- [Repository Structure](#repository-structure)
- [Documentation & Governance](#documentation--governance)

## Quickstart

### Prerequisites

- Python `>= 3.11` (developed and tested on Python `3.11.9`)
- [`uv`](https://docs.astral.sh/uv/) package manager
- Free-tier API keys for live runs (the offline test suite requires no keys)

### Install

```bash
git clone https://github.com/0xOmarTaha/z3bl.git
cd z3bl
uv sync
```

### Run offline tests (no API keys required)

```bash
uv run pytest
```

### Configure credentials and launch the Founder UI

```bash
cp .env.example .env
# Populate API keys in .env (never commit .env or .streamlit/secrets.toml)
uv run python -m idea_board.cli.smoke_test
uv run streamlit run src/idea_board/ui/app.py
```

On Windows PowerShell, use `Copy-Item .env.example .env` instead of `cp`.

## Configuration

Settings are loaded from `.env` (or process environment variables) by `get_settings()` in [`src/idea_board/config.py`](src/idea_board/config.py). Template keys live in [`.env.example`](.env.example).

| Variable | Required for live runs | Purpose |
| --- | --- | --- |
| `NVIDIA_API_KEY` | Yes (primary LLM) | NVIDIA NIM (`https://integrate.api.nvidia.com/v1`), model `nvidia/nemotron-3-ultra-550b-a55b` |
| `GEMINI_API_KEY` | Yes (secondary LLM) | Google AI Studio fallback, model `gemini-3.8-flash` |
| `OPENROUTER_API_KEY` | Yes (emergency LLM) | OpenRouter (`https://openrouter.ai/api/v1`), model `nvidia/nemotron-3-ultra-550b-a55b:free` |
| `TAVILY_API_KEY` | Yes (primary search) | Tavily web search for Wave 1 CTO/CMO grounding |
| `SERPER_API_KEY` | Optional | Serper (`https://google.serper.dev/search`) search fallback before DuckDuckGo (`ddgs`, no key required) |
| `DEGRADE_SEARCH_TEST` | Optional (`false`) | Set to `true` (`1`/`yes`/`on`) to default the Streamlit UI's simulated search-outage toggle on |

Streamlit theming (dual light/dark Geist theme) is configured in [`.streamlit/config.toml`](.streamlit/config.toml).

## How the Board Works

### 1. Structured Idea Brief intake

Before any LLM or search call executes, `validate_idea_brief()` in [`src/idea_board/domain/models.py`](src/idea_board/domain/models.py) validates six required fields:

| Field | Rule |
| --- | --- |
| `business_type` | One of `B2B SaaS`, `Consumer App/SaaS`, `Marketplace`, `Developer Tool/API`, `Other Digital` |
| `problem` | At least 20 non-whitespace characters |
| `target_customer` | At least 20 non-whitespace characters |
| `monetization_model` | At least 20 non-whitespace characters |
| `rough_budget_usd` | Finite number from `0` to `100,000,000` USD (`0` is valid; booleans rejected) |
| `rough_timeline_months` | Integer from `1` to `120` months (booleans and floats rejected) |

Invalid submissions return field-specific errors immediately without entering the graph.

**Out of scope for this MVP:** full-page web scraping, arbitrary LLM code execution, user authentication, persistent run history databases, post-verdict multi-turn chat, custom PDF styling, and non-English localization.

### 2. Five-wave LangGraph pipeline

The **Board** runs six specialist roles (CTO, CMO, CFO, Critic, Neutral Judge, CEO) over a typed LangGraph `SharedState` ([`src/idea_board/graph/state.py`](src/idea_board/graph/state.py)) where `brief` is immutable and `search_ledger`, `degraded_tools`, and `node_events` use append-only reducers.

```mermaid
flowchart LR
    Brief["Idea Brief"] --> W1["Wave 1: CTO + CMO (parallel)"]
    W1 --> W2["Wave 2: CFO deterministic model"]
    W2 --> W3["Wave 3: Critic Blocker/Veto audit"]
    W3 -->|No open Veto or HIGH challenge| W5["Wave 5: Judge Score -> Veto cap -> CEO Verdict"]
    W3 -->|Open Veto or HIGH challenge| Admit["Wave 4: Debate Round admission"]
    Admit -->|Budget sufficient| Rebut["Challenged rebuttals -> Critic re-eval"]
    Admit -->|Reserved budget hit| W5
    Rebut --> W5
    W1 -.->|Core stage failure| Inc["Incomplete Run (no Score/Verdict)"]
    W2 -.->|Core stage failure| Inc
    W3 -.->|Core stage failure| Inc
```

- **Wave 1 — CTO & CMO (parallel):** Run bounded query generation, search, and synthesis concurrently (`<= 1` primary search for CTO, `<= 3` for CMO), appending raw snippets to `search_ledger`.
- **Wave 2 — Deterministic CFO:** Validates any `SOURCED` financial URLs against `search_ledger`, then runs `compute_financial_model()` ([`src/idea_board/domain/cfo_engine.py`](src/idea_board/domain/cfo_engine.py)) over five inputs (`price_monthly_usd`, `cac_usd`, `monthly_churn_rate`, `monthly_infra_usd`, `build_cost_usd`). Missing numeric values fall back to documented per-`BusinessType` benchmark defaults ([`src/idea_board/domain/benchmarks.py`](src/idea_board/domain/benchmarks.py)), flagged as `DEFAULTED_ASSUMPTION`. Python computes burn rate, runway, `required_funding_usd` (base-case max cumulative cash shortfall over `rough_timeline_months`), LTV:CAC, break-even months, Worst/Base/Best scenarios, and `assumption_ratio`.
- **Wave 3 — Critic:** Audits Wave 1 and Wave 2 outputs for cross-functional contradictions and unsupported **Claims**. Raises a **Veto** only when backed by a categorized **Blocker**: `Negative Unit Economics`, `Entrenched Free Incumbent`, `Unjustified Critical Assumption`, or `Technical Infeasibility`.
- **Wave 4 — Conditional Debate Round (`max_rounds = 1`):** Skipped when no `OPEN` **Veto** and no `HIGH` challenge exist. When triggered, `debate_admit_node` verifies that Neutral Judge + CEO reserved headroom remains; otherwise debate is skipped with `debate_not_completed = True` and open **Vetoes** marked `STANDING`. Admitted rebuttals run challenged CTO/CMO in parallel, re-run CFO if directly challenged or if upstream numeric inputs changed, and finish with `critic_reeval_node` resolving or preserving each **Veto** as `STANDING`.
- **Wave 5 — Neutral Judge, Veto Cap Resolver & CEO:**
  - `neutral_judge_node` runs at `temperature = 0` against a four-anchor rubric (`0–25 Broken`, `26–50 Weak`, `51–75 Viable with Gaps`, `76–100 Strong`) weighted across Market & Demand (`30%`), Unit Economics (`25%`), Technical Feasibility (`20%`), and Risk & Defensibility (`25%`).
  - `score_veto_resolver_node` ([`src/idea_board/domain/scoring.py`](src/idea_board/domain/scoring.py)) computes the `0–100` **Score**, maps the base **Verdict** (`GO >= 70.0`, `PIVOT 45.0–69.9`, `KILL < 45.0`), and applies conditional `STANDING` **Veto** caps:
    - `Negative Unit Economics` forces `KILL` only when best-case unit economics are negative **and** no defaulted inputs drive unit economics; otherwise caps at `PIVOT`.
    - `Technical Infeasibility` forces `KILL` only when Technical Feasibility `<= 25`; otherwise caps at `PIVOT`.
    - All other `STANDING` **Vetoes** cap `GO` at `PIVOT`.
  - `ceo_node` writes the executive summary and concrete unblock or kill criteria without altering the locked **Score** or **Verdict**.

## Evidence Provenance, Runtime Caps & Degradation

### Citation gatekeeper

Every **Claim** is typed with provenance (`SOURCED`, `COMPUTED`, or `ASSUMPTION`) and confidence (`HIGH`, `MEDIUM`, or `LOW`). In [`src/idea_board/domain/gatekeeper.py`](src/idea_board/domain/gatekeeper.py):

- `COMPUTED` is reserved exclusively for the Python CFO engine; any LLM-emitted `COMPUTED` **Claim** is downgraded to `ASSUMPTION (LOW)` with `formula_name = None`.
- `SOURCED` **Claims** and `SOURCED` financial inputs are checked by exact case-sensitive string match (after stripping outer whitespace) against raw `SearchResult.url` entries in `search_ledger`. Unmatched URLs are downgraded to `ASSUMPTION (LOW)` (`downgraded_from_sourced = True`) and counted in `hallucinated_citations_caught`.
- Every report displays the mandatory disclosure from [`src/idea_board/config.py`](src/idea_board/config.py):
  > *"Citation check verifies that cited URLs appeared in retrieved search results for this run; it does not verify that the linked page semantically supports the claim."*

### Hard runtime caps & provider fallback

Enforced by `RunBudgetGuard` ([`src/idea_board/llm/budget.py`](src/idea_board/llm/budget.py)) and `BoardLLMClient` ([`src/idea_board/llm/client.py`](src/idea_board/llm/client.py)):

| Guard | Value | Source |
| --- | --- | --- |
| Total LLM calls per run | `<= 14` | `MAX_LLM_CALLS` |
| Primary searches per run | `<= 4` (`<= 3` CMO, `<= 1` CTO) | `MAX_PRIMARY_SEARCHES`, `MAX_CMO_SEARCHES`, `MAX_CTO_SEARCHES` |
| Search retry / fallback counters | `<= 4` retries, `<= 4` fallbacks (separate from primary quota) | `MAX_SEARCH_RETRIES`, `MAX_FALLBACK_SEARCHES` |
| Total run wall-clock cap | `<= 180.0s` | `MAX_TOTAL_RUNTIME_SECONDS` |
| Per-stage wall-clock cap | `<= 40.0s` | `MAX_NODE_TIMEOUT_SECONDS` |
| Max concurrent LLM calls | `2` (with backoff on `429`) | `MAX_CONCURRENT_LLM_CALLS` |
| Reserved Neutral Judge + CEO headroom | `2` calls, `60.0s` (+ `30.0s` debate headroom) | `RESERVED_JUDGE_CEO_CALLS`, `RESERVED_JUDGE_CEO_SECONDS`, `MIN_DEBATE_TIME_HEADROOM_SECONDS` |
| Max Debate Rounds | `1` | `MAX_DEBATE_ROUNDS` |

- **LLM fallback chain:** NVIDIA NIM (`nvidia/nemotron-3-ultra-550b-a55b`) -> Google AI Studio (`gemini-3.8-flash`) -> OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`), with `<think>`/code-fence stripping and structured JSON repair. Per the operational amendment in [ADR-0004](docs/adr/0004-zero-budget-llm-stack-and-caps.md), `FAST_EXTRACT_KWARGS`, `STANDARD_REASONING_KWARGS`, and `CRITIC_REASONING_KWARGS` default to `{"enable_thinking": False}` to stay within the 40s/180s caps on free-tier NIM, while `SMOKE_REASONING_KWARGS` uses `{"enable_thinking": True, "reasoning_budget": 256}` in the smoke test.
- **Search degradation:** Each failed/empty Tavily query retries once, then falls back to Serper (if `SERPER_API_KEY` is set) and DuckDuckGo (`ddgs`). On total search outage, the run completes without crashing, marks affected **Claims** as `ASSUMPTION (LOW)`, appends `"tavily"` to `degraded_tools`, and displays a **Degraded Grounding** banner in the UI.
- **Core stage failure:** If a required core stage exhausts retries, times out, or fails structured parsing, the graph routes to `incomplete_node` and emits `FinalDecision(status="INCOMPLETE", score=None, base_verdict=None, final_verdict=None)` instead of fabricating a **Score** or **Verdict**.

## CLI & Programmatic Usage

### Live provider smoke test

Verifies NVIDIA NIM (including thinking-mode parsing), Gemini, OpenRouter, Tavily, DuckDuckGo, and Serper (when `SERPER_API_KEY` is set). Exits `0` if every checked provider passes, or `1` if any check fails:

```bash
uv run python -m idea_board.cli.smoke_test
```

### Neutral Judge consistency check

Runs `neutral_judge_node` repeatedly at `temperature = 0` against two fixed fixtures and verifies weighted **Score** spread stays within `<= 3.0` points (exits `0` on pass, `1` on fail):

```bash
uv run python -m idea_board.demo.runner --mode consistency --repeats 3
```

### Blind 5-idea comparative demo

Evaluates the five curated unseen **Idea Briefs** in [`fixtures/unseen_ideas.json`](fixtures/unseen_ideas.json) through both the **Board** and a parity single-pass baseline (sharing identical Wave 1 search snippets and the same URL gatekeeper), writing anonymized `idea_01..05_system_{A,B}.md`, `blind_scoring_sheet.md`, and a separate `reveal_key.json`:

```bash
uv run python -m idea_board.demo.runner --mode blind-demo --out artifacts/demo/latest
```

Optional flags on `idea_board.demo.runner`: `--fixtures <path>` (default `fixtures/unseen_ideas.json`), `--seed <int>` (deterministic `System A`/`System B` assignment), `--repeats <int>` (default `3`, used in `consistency` mode).

### Streamlit Founder dashboard

```bash
uv run streamlit run src/idea_board/ui/app.py
```

The UI supports sample **Idea Brief** loading, field-level intake validation, live wave streaming, CFO sensitivity tables and charts, Critic **Veto** / **Debate Round** inspection, Markdown report export, a sidebar toggle for simulated search failure (`DEGRADE_SEARCH_TEST`), and a read-only Comparative Demo summary tab.

### Programmatic usage (including error paths)

```python
from idea_board.domain.models import validate_idea_brief
from idea_board.graph.workflow import run_board_evaluation

brief, errors = validate_idea_brief(
    {
        "business_type": "B2B SaaS",
        "problem": "Manual invoice reconciliation slows down small bookkeeping teams every month.",
        "target_customer": "Independent accounting practices with 2 to 15 staff in North America.",
        "monetization_model": "Tiered monthly subscription starting at $49 per seat.",
        "rough_budget_usd": 0.0,
        "rough_timeline_months": 6,
    }
)

if errors or brief is None:
    # Intake validation fails fast before any LLM or search call runs.
    raise ValueError(f"Invalid Idea Brief: {errors}")

# Requires configured provider API keys in .env (or injected offline fakes).
final_snapshot = {}
for event in run_board_evaluation(brief):
    print(f"[{event.wave}] {event.node_name}: {event.status} ({event.elapsed_seconds}s)")
    final_snapshot = event.state_snapshot

decision = final_snapshot.get("final_decision")
if decision is None or decision.status == "INCOMPLETE":
    failed_stage = final_snapshot.get("failed_stage")
    print(f"Run halted as INCOMPLETE at stage: {failed_stage}")
else:
    print(f"Score: {decision.score}/100 | Verdict: {decision.final_verdict}")
```

## Testing & Quality Gates

The deterministic offline test suite runs with zero live API calls (`144` tests across 12 unit and integration modules, including in-process Streamlit `AppTest` coverage):

```bash
uv run pytest -v
```

**Current status against [`specs/001-idea-evaluation-board/tasks.md`](specs/001-idea-evaluation-board/tasks.md):**

- Implemented and verified offline: `T001`–`T038` and convergence fixes `T042`–`T049`.
- Pending live-credential / external review gates: `T039` (live provider smoke test), `T040` (live Neutral Judge consistency and 5-idea blind-demo execution), and `T041` (external blind review scoring).

## Repository Structure

```text
.
├── .streamlit/config.toml            # Dual light/dark Streamlit BI theme
├── .env.example                      # Environment variable template
├── pyproject.toml                    # Python >=3.11 package & pytest config (uv)
├── fixtures/unseen_ideas.json        # 5 unseen Idea Briefs for blind demo
├── src/idea_board/
│   ├── config.py                     # Model IDs, NIM presets, hard caps, Settings
│   ├── domain/                       # models, benchmarks, cfo_engine, gatekeeper, scoring
│   ├── graph/                        # SharedState, BoardNodes, LangGraph workflow
│   ├── llm/                          # RunBudgetGuard, BoardLLMClient, role prompts
│   ├── tools/                        # SearchClient (Tavily -> retry -> Serper/DDG)
│   ├── demo/                         # Parity baseline, label-stripped renderer, CLI runner
│   ├── cli/                          # Live provider smoke test CLI
│   └── ui/                           # Streamlit Founder app & view_model helpers
├── tests/
│   ├── unit/                         # Intake, budget, CFO, gatekeeper, scoring, LLM, search, CLI, UI
│   └── integration/                  # Graph routing, blind demo parity, Streamlit AppTest
├── docs/                             # Project guide, ADRs 0001-0004, agent workflow docs
└── specs/001-idea-evaluation-board/  # Spec, plan, data model, contracts, tasks, quickstart
```

## Documentation & Governance

| Document | Purpose |
| --- | --- |
| [docs/project-guide.md](docs/project-guide.md) | Non-technical A-to-Z walkthrough and engineering overview |
| [GLOSSARY.md](GLOSSARY.md) | Canonical domain terminology and avoided synonyms |
| [.specify/memory/constitution.md](.specify/memory/constitution.md) | Project constitution (`v2.0.1`) and quality gates |
| [docs/adr/0001-wave-based-parallelism.md](docs/adr/0001-wave-based-parallelism.md) | Wave-based parallelism and bounded Debate Round |
| [docs/adr/0002-neutral-judge-scoring-and-scoped-veto.md](docs/adr/0002-neutral-judge-scoring-and-scoped-veto.md) | Neutral Judge rubric scoring and scoped Veto rules |
| [docs/adr/0003-deterministic-cfo-engine-and-url-provenance-gatekeeper.md](docs/adr/0003-deterministic-cfo-engine-and-url-provenance-gatekeeper.md) | Deterministic CFO engine and URL-existence gatekeeper |
| [docs/adr/0004-zero-budget-llm-stack-and-caps.md](docs/adr/0004-zero-budget-llm-stack-and-caps.md) | Zero-budget LLM stack, fallbacks, caps, and NIM operational amendment |
| [specs/001-idea-evaluation-board/spec.md](specs/001-idea-evaluation-board/spec.md) | Feature specification and acceptance scenarios |
| [specs/001-idea-evaluation-board/data-model.md](specs/001-idea-evaluation-board/data-model.md) | Pydantic schemas, constraints, and state reducers |
| [specs/001-idea-evaluation-board/contracts/graph-state-and-events.md](specs/001-idea-evaluation-board/contracts/graph-state-and-events.md) | LangGraph state and streaming event contract |
| [specs/001-idea-evaluation-board/contracts/cli-and-demo-artifacts.md](specs/001-idea-evaluation-board/contracts/cli-and-demo-artifacts.md) | CLI runner and blind demo artifact contract |
| [specs/001-idea-evaluation-board/quickstart.md](specs/001-idea-evaluation-board/quickstart.md) | End-to-end validation commands |
| [AGENTS.md](AGENTS.md) | Agent workflow pointers for issues, triage labels, and domain docs |

Issues are tracked on GitHub (`0xOmarTaha/z3bl`) via `gh` using the five triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See [docs/agents/issue-tracker.md](docs/agents/issue-tracker.md), [docs/agents/triage-labels.md](docs/agents/triage-labels.md), and [docs/agents/domain.md](docs/agents/domain.md).

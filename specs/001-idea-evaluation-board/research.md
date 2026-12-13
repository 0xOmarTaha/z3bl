# Phase 0 Research: Idea Evaluation Board

**Feature**: `001-idea-evaluation-board` | **Date**: 2026-12-13

## 1. Orchestration & Parallel Streaming (LangGraph `StateGraph`)

- **Decision**: Implement the **Board** as a typed LangGraph `StateGraph` with wave-based fan-out/fan-in (`START -> [cto_node || cmo_node] -> cfo_node -> critic_node`), conditional Wave 4 `Debate Round` (`max_rounds = 1`) running challenged CTO/CMO nodes in parallel followed by conditional CFO debate (when CFO was directly challenged OR CTO/CMO updated numeric inputs), append-only reducers (`Annotated[list[...], operator.add]`) for `search_ledger`, `degraded_tools`, and `node_events`, and `graph.stream(initial_state, stream_mode="updates")` for live Streamlit wave progress.
- **Rationale**: Append-only reducers prevent LangGraph `InvalidUpdateError` when parallel Wave 1 or Wave 4 nodes emit updates concurrently. `stream_mode="updates"` emits discrete per-node patches as each wave completes (~15–30s per wave) so the **Founder** never stares at a frozen screen.
- **Alternatives considered**:
  - *Free-form peer-to-peer agent chat*: Rejected as non-deterministic, difficult to debug in a 3-day sprint, and prone to 429 rate-limit bursts.
  - *Open-ended ReAct tool loops*: Rejected because unbounded tool iterations break the `<= 14` LLM call cap.
  - *Mutating a single shared `RunMetrics` dict across parallel branches*: Rejected due to concurrent state-overwrite races in LangGraph fan-in.

## 2. Primary & Fallback LLM Integration (`nvidia/nemotron-3-ultra-550b-a55b`)

- **Decision**: Use `langchain-openai` `ChatOpenAI` configured for NVIDIA NIM (`https://integrate.api.nvidia.com/v1`, model `nvidia/nemotron-3-ultra-550b-a55b`) with `extra_body={"chat_template_kwargs": ...}`:
  - Fast query-gen & parameter extraction: `{"enable_thinking": false}`
  - Standard analytical nodes (CTO, CMO, CFO interpretation, Judge, CEO): `{"enable_thinking": true, "reasoning_budget": 1024}`
  - Critic audit & re-eval: `{"enable_thinking": true, "reasoning_budget": 2048}`
  - Neutral Judge: pinned to `temperature = 0`.
  Wrap all model calls in a shared `invoke_structured()` adapter that strips `<think>...</think>` blocks and markdown code fences before Pydantic `model_validate()`, allowing at most 1 JSON-repair retry drawn strictly from unreserved budget. Fallback chain: `gemini-3.8-flash` (`langchain-google-genai`, Google AI Studio free tier) secondary; OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` strictly emergency (50 RPD cap).
- **Rationale**: `extra_body` is the supported OpenAI/LangChain parameter for provider extensions; reasoning budgets bound 550B latency within the 40s/node cap; stripping reasoning blocks prevents Pydantic parse failures on reasoning models.
- **Alternatives considered**:
  - *OpenRouter `:free` as primary*: Rejected because $0 accounts cap at 50 RPD (~4 runs/day).
  - *Groq free tier as primary*: Rejected because ~8,000 TPM is too tight for multi-snippet search context.
  - *Unbudgeted thinking*: Rejected due to 60s+ tail latencies that violate node timeouts.

## 3. Search & Graceful Degradation Chain

- **Decision**: Execute fixed `query-gen -> tool -> synthesize` steps using Tavily basic search (`tavily-python`, hard-capped at `<= 4` queries/run: at most 3 CMO + 1 CTO). On failure/timeout/empty results, retry once, then fall back to Serper (`httpx` POST) or DuckDuckGo (`ddgs`). If still unavailable, return empty results without raising, append the tool name to `degraded_tools`, force affected `Claims` to `ASSUMPTION` with `confidence = LOW`, and render a prominent **"Degraded Grounding"** warning banner in Streamlit.
- **Rationale**: Tavily's free tier (1,000 credits/mo, 100 RPM, no card) provides clean snippets without scraping fragile HTML pages; deterministic fallback + graceful degradation guarantees the demo never crashes during transient outages.
- **Alternatives considered**:
  - *Firecrawl / Playwright full-page scraping*: Rejected due to Firecrawl's 10 RPM / 2 concurrent browser limits and 3-day sprint fragility.
  - *Failing the run on search outage*: Rejected as brittle for live academic demos.

## 4. Budget Reservation & Timeout Guard (`RunBudgetGuard`)

- **Decision**: Implement a thread-safe `RunBudgetGuard` tracking wall-clock elapsed time (`<= 180s`), total LLM calls (`<= 14`), search queries (`<= 4` total, partitioned as `<= 3` CMO + `<= 1` CTO), and concurrency (`asyncio.Semaphore(2)` / `threading.Semaphore(2)` with exponential backoff on `429`), while **reserving 2 LLM calls and 60s strictly for Neutral Judge + CEO**. Retries and `Debate Round` nodes may only draw from unreserved headroom (`remaining_calls > 2` and `remaining_seconds > 60`), and Wave 4 requires upfront admission (`remaining_calls - 2 >= needed_debate_calls` and `remaining_seconds - 60 >= 30`).
  - If a core stage (Waves 1–3) times out, retry once on fallback if unreserved budget allows; otherwise halt cleanly with `RunStatus.INCOMPLETE`, listing completed stages and emitting **no `Score` or `Verdict`**.
  - If Wave 4 (`Debate Round`) fails upfront admission, times out mid-debate, or exhausts unreserved headroom, mark all remaining `OPEN` `Vetoes` as `STANDING`, set `debate_not_completed = True`, proceed directly to Neutral Judge → CEO, and display a **"Debate Not Completed"** warning.
- **Rationale**: Satisfies FR-020 and Q3 clarification deterministically so debate or retries can never starve final scoring and synthesis.
- **Alternatives considered**:
  - *Unreserved shared pool*: Rejected because debate retries can starve Judge/CEO.
  - *Emitting partial scores when Wave 1–3 fails*: Rejected because missing CTO/CMO/CFO inputs produce misleading verdicts.

## 5. Documented Business-Type CFO Benchmark Defaults

- **Decision**: Maintain an explicit documented default table in `src/idea_board/domain/benchmarks.py` for all five `BusinessType` values (`B2B SaaS`, `Consumer App/SaaS`, `Marketplace`, `Developer Tool/API`, `Other Digital`) covering `price_monthly_usd`, `cac_usd`, `monthly_churn_rate`, `monthly_infra_usd`, and `build_cost_usd`, plus safe non-zero denominator guards (`monthly_churn_rate >= 0.005`, `cac_usd >= 1.0`, and `monthly_burn >= 1.0` applied only after checking `raw_net_burn <= 0`). Exact closed-form formulas and scenario multipliers are canonically defined in `data-model.md`. Tag every defaulted input as `InputProvenance.DEFAULTED_ASSUMPTION` (`confidence = LOW`), include it in `assumption_ratio`, mark it visibly in the UI, and propagate `unit_economics_uses_defaulted_inputs: bool` (driven by `{"price_monthly_usd", "cac_usd", "monthly_churn_rate"}`) to `scoring.py` so any metric depending on a defaulted input **never forces `KILL` on its own** (caps `GO` → `PIVOT` and lists defaulted inputs the **Founder** must validate).
- **Rationale**: Prevents division-by-zero crashes on under-specified concepts (e.g., Demo Idea #4) while ensuring synthetic benchmark defaults cannot falsely kill an idea.
- **Alternatives considered**:
  - *Single SaaS-only fallback table*: Rejected as inaccurate for Marketplaces, Consumer Apps, and `Other Digital`.
  - *Skipping missing metrics*: Rejected because partial blanks break sensitivity scenarios and rubric scoring.

## 6. Conditional `Blocker` → `KILL` vs. `PIVOT` Verdict Resolution

- **Decision**: Compute `Score` and `Verdict` in pure Python (`src/idea_board/domain/scoring.py`):
  - `Score = round(0.30 * market + 0.25 * economics + 0.20 * tech + 0.25 * risk, 1)`
  - Base `Verdict`: `GO` (`>= 70.0`), `PIVOT` (`45.0 <= Score < 70.0`), `KILL` (`< 45.0`)
  - Standing `Veto` cap rules:
    - `NEGATIVE_UNIT_ECONOMICS` forces `KILL` iff `best_case_unit_economics_negative is True` AND `not unit_economics_uses_defaulted_inputs`; otherwise caps `GO` → `PIVOT` (and lists defaulted inputs to validate when defaulted).
    - `TECHNICAL_INFEASIBILITY` forces `KILL` iff `judge_scores.technical_feasibility.score <= 25`; otherwise caps `GO` → `PIVOT`.
    - `ENTRENCHED_FREE_INCUMBENT` and `UNJUSTIFIED_CRITICAL_ASSUMPTION` cap `GO` → `PIVOT`.
- **Rationale**: Eliminates LLM score/verdict drift and encodes every Q1/Q2 condition as testable unit assertions.
- **Alternatives considered**:
  - *Critic-assigned `Fatal`/`Standard` flags*: Rejected as subjective and inconsistent across runs.

## 7. Offline Batch Blind Comparative Demo Protocol

- **Decision**: `src/idea_board/demo/runner.py` runs 5 original, unseen `IdeaBrief`s through both the **Board** and a parity single-pass baseline (`baseline.py`) using the exact same `nvidia/nemotron-3-ultra-550b-a55b` model, exact same Wave 1 `search_ledger` snippets, exact same Pydantic report structure, and exact same `gatekeeper.py` URL check. Both outputs render through one shared `renderer.py` Markdown template with all system-identifying labels stripped. For each idea, `System A`/`System B` assignment is randomized independently, outputting `idea_01..05_system_{A,B}.md`, `blind_scoring_sheet.md`, and a separate `reveal_key.json` withheld from external reviewers until after scoring. An optional read-only summary tab in Streamlit is scheduled as lowest priority.
- **Rationale**: Prevents training-data contamination, confirmation bias, and formatting tells, keeping the comparative demo academically defensible within 3 days.
- **Alternatives considered**:
  - *Interactive in-app blind-scoring UI*: Rejected as unnecessary UI overhead for a 3-day sprint.

## 8. Python Toolchain & Offline Test Strategy

- **Decision**: Python 3.11 (`uv` + `pyproject.toml`), Pydantic v2, `langgraph`, `langchain-openai`, `langchain-google-genai`, `tavily-python`, `ddgs`, `httpx`, `python-dotenv`, `streamlit`, `pytest`. All unit, contract, and graph-routing tests run 100% offline using deterministic mock adapters (`0` live API calls), while live providers are validated separately via `smoke_test.py` on Day 1 and pre-demo.
- **Rationale**: Matches verified local environment (`Python 3.11.9`, `uv 0.13.10`), enables fast parallel work across 3 developers, and preserves free-tier quotas for live demos.
- **Alternatives considered**:
  - *Running live LLM calls in pytest*: Rejected because it burns free-tier RPD/RPM limits and introduces flaky CI failures.

---

description: "Executable, user-story-ordered implementation tasks for Idea Evaluation Board"
---

# Tasks: Idea Evaluation Board

**Input**: Design documents from `specs/001-idea-evaluation-board/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/graph-state-and-events.md`, `contracts/cli-and-demo-artifacts.md`, `quickstart.md`

**Tests**: Required by project constitution (deterministic offline unit/integration suite with zero live API calls, plus live Day-1 smoke test and Neutral Judge consistency check).

**Organization**: Tasks are grouped by user story (`US1`–`US4`) to enable independent MVP delivery and parallel execution across a 3-developer / 3-day sprint.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Maps to user stories in `spec.md` (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Exact repository file paths included in every task

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization, dependency configuration, and repository layout

- [X] T001 Create Python package and test directories (`src/idea_board/{domain,llm,tools,graph,demo,cli,ui}/`, `tests/{unit,integration}/`, `fixtures/`) with `__init__.py` files per `specs/001-idea-evaluation-board/plan.md`
- [X] T002 Initialize Python 3.11 project with `uv` dependencies (`langgraph`, `pydantic>=2`, `langchain-openai`, `langchain-google-genai`, `tavily-python`, `ddgs`, `httpx`, `python-dotenv`, `streamlit`, `pytest`) in `pyproject.toml`
- [X] T003 [P] Create environment template `.env.example` and runtime configuration loader (env vars, model IDs, hard cap constants) in `src/idea_board/config.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core schemas, benchmarks, budget guard, multi-provider LLM client, LangGraph state, and Day-1 smoke test that MUST complete before user stories

**⚠️ CRITICAL**: No user story work begins until Phase 2 is complete

- [X] T004 Implement canonical Pydantic domain models in `src/idea_board/domain/models.py` enforcing every constrained field from `specs/001-idea-evaluation-board/data-model.md`: `IdeaBrief.business_type`, `IdeaBrief.problem`, `IdeaBrief.target_customer`, `IdeaBrief.monetization_model`, `IdeaBrief.rough_budget_usd`, `IdeaBrief.rough_timeline_months`, `SearchResult.provider`, `SearchResult.role`, `Claim.statement`, `Claim.evidence_type`, `Claim.source_url`, `Claim.formula_name`, `Claim.confidence`, `Claim.rationale`, `Claim.downgraded_from_sourced`, `FinancialInput.name`, `FinancialInput.provenance`, `FinancialInput.source_url`, `FinancialInput.rationale`, `ScenarioMetrics.runway_months`, `ScenarioMetrics.break_even_months`, `ScenarioMetrics.unit_economics_positive`, `FinancialModelOutput.inputs`, `FinancialModelOutput.assumption_ratio`, `FinancialModelOutput.defaulted_input_names`, `FinancialModelOutput.unit_economics_uses_defaulted_inputs`, `FinancialModelOutput.best_case_unit_economics_negative`, `FinancialModelOutput.required_funding_usd`, `FinancialModelOutput.computed_claims`, `SpecialistReport.role`, `SpecialistReport.numeric_figures`, `SpecialistReport.rebuttal_note`, `SpecialistReport.numeric_inputs_changed`, `Blocker.category`, `Blocker.target_role`, `Veto.status`, `Veto.resolution_note`, `Challenge.target_role`, `Challenge.severity`, `Challenge.affects_numbers`, `DimensionScore.score`, `DimensionScore.band`, `JudgeRubricOutput.market_demand`, `JudgeRubricOutput.unit_economics`, `JudgeRubricOutput.technical_feasibility`, `JudgeRubricOutput.risk_defensibility`, `FinalDecision.status`, `FinalDecision.score`, `FinalDecision.base_verdict`, `FinalDecision.final_verdict`, `FinalDecision.veto_capped`, `FinalDecision.url_check_disclosure`, `NodeExecutionEvent.status`, `RunMetrics.total_llm_calls`, `RunMetrics.total_search_calls`, `RunMetrics.search_retry_calls`, `RunMetrics.fallback_search_calls`, `RunMetrics.total_latency_seconds`, `RunMetrics.hallucinated_citations_caught`, `RunMetrics.debate_rounds_executed`, `BaselineReport.financial_inputs`, `BaselineReport.reported_scenarios`, `BaselineReport.score`, `BaselineReport.verdict`, and `BaselineReport.url_check_disclosure`
- [X] T005 [P] Implement documented 5-business-type CFO benchmark default table (including `Other Digital`) and safe denominator guards from `specs/001-idea-evaluation-board/data-model.md` in `src/idea_board/domain/benchmarks.py`
- [X] T006 [P] Implement thread-safe `RunBudgetGuard` (<= 14 LLM calls, <= 4 primary searches partitioned strictly as `<= 3` CMO + `<= 1` CTO with separate `<= 4` retry and `<= 4` fallback counters that never consume the primary quota, <= 180s total, <= 40s per node, `Semaphore(2)` concurrency with exponential backoff, reserved 2 calls / 60s headroom for Neutral Judge + CEO, and upfront Wave 4 debate admission checking `remaining_calls - 2 >= needed_debate_calls` and `remaining_seconds - 60 >= 30`) in `src/idea_board/llm/budget.py`
- [X] T007 Implement multi-provider LLM client (`nvidia/nemotron-3-ultra-550b-a55b` on NVIDIA NIM via `extra_body={"chat_template_kwargs": ...}` supporting per-node presets: `enable_thinking: false` for query-gen/extraction, `reasoning_budget: 1024` for standard analytical nodes, `reasoning_budget: 2048` for Critic; `gemini-3.8-flash` secondary fallback; OpenRouter `:free` emergency fallback; and `invoke_structured()` stripping `<think>` blocks/fences with 1 unreserved JSON-repair retry) in `src/idea_board/llm/client.py`
- [X] T008 [P] Implement LangGraph `SharedState` in `src/idea_board/graph/state.py` enforcing `specs/001-idea-evaluation-board/data-model.md` reducers and state constraints (`SharedState.brief`, `SharedState.search_ledger`, `SharedState.degraded_tools`, `SharedState.node_events`, `SharedState.debate_round`, `SharedState.debate_not_completed`, `SharedState.run_status`, `SharedState.failed_stage`, `SharedState.cto_report`, `SharedState.cmo_report`, `SharedState.cfo_report`, `SharedState.financial_model`, `SharedState.critic_review`, `SharedState.judge_scores`, `SharedState.final_decision`)
- [X] T009 [P] Implement search tool adapter (Tavily primary `<= 4` distinct queries partitioned as `<= 3` CMO and `<= 1` CTO via `RunBudgetGuard`, 1 re-send per failed/timed-out/empty query, Serper `httpx` and DuckDuckGo `ddgs` fallback, retry/fallback attempts recorded separately from the primary quota, and zero-crash `degraded_tools` reporting) citing `specs/001-idea-evaluation-board/data-model.md` (`SearchResult.provider`, `SearchResult.role`, `SharedState.degraded_tools`, `RunMetrics.total_search_calls`, `RunMetrics.search_retry_calls`, `RunMetrics.fallback_search_calls`) in `src/idea_board/tools/search.py`
- [X] T010 Implement Day-1 and pre-demo live provider smoke test CLI requiring every configured provider (NVIDIA NIM, `gemini-3.8-flash`, OpenRouter `:free`, Tavily, DuckDuckGo, and Serper when `SERPER_API_KEY` is set) to pass per `specs/001-idea-evaluation-board/contracts/cli-and-demo-artifacts.md` in `src/idea_board/cli/smoke_test.py`

**Checkpoint**: Foundation ready and live providers smoke-tested — User Stories 1–4 can now proceed in parallel across the 3-developer team.

---

## Phase 3: User Story 1 - Submit Structured Idea Brief and Receive Grounded Board Verdict (Priority: P1) 🎯 MVP

**Goal**: Enable a pre-code **Founder** to submit a validated 6-field **Idea Brief**, watch live Wave 1/2/5 execution, and receive a deterministic CFO financial model with **Assumption Ratio**, URL-provenance-validated **Claims**, explicit URL-check disclosure, locked Neutral Judge **Score**/`Verdict`, and CEO synthesis.

**Independent Test**: Submit one invalid brief (blocked with field errors) and one valid `$0` USD budget brief (streams wave progress and outputs locked `Score`/`Verdict`, deterministic financials with `[DEFAULTED]` badges and `Assumption Ratio`, `0` unverified URLs as `SOURCED`, and URL-check disclosure).

### Tests for User Story 1 (Offline Deterministic — Write First)

- [X] T011 [P] [US1] Write offline unit tests for `validate_idea_brief()` covering valid `$0` budget, <20-char and whitespace-only prose, negative budget, `NaN`/`inf`, upper bounds (`rough_budget_usd > 100_000_000.0`, `rough_timeline_months > 120`), booleans (`True`/`False`), fractional floats (`2.5`), and non-positive month timeline in `tests/unit/test_intake.py`
- [X] T012 [P] [US1] Write offline unit tests for `RunBudgetGuard` covering `<= 14` LLM calls, `<= 4` primary searches (`<= 3` CMO, `<= 1` CTO) with retry/fallback attempts counted separately (`<= 4` each) and never consuming the primary quota, `<= 180s` total / `<= 40s` stage timeouts, `Semaphore(2)` concurrency, `429` exponential backoff, reserved `2` calls / `60s` Judge+CEO headroom, and upfront Wave 4 debate admission in `tests/unit/test_budget.py`
- [X] T013 [P] [US1] Write offline unit tests for deterministic CFO formulas (burn, runway including `None` on profitable/zero net burn and `0.0` on `$0` budget, `required_funding_usd` `>= 0.0` base-scenario max cumulative cash shortfall over `rough_timeline_months` for `$0` budget reporting, LTV:CAC, break-even, worst/base/best scenarios, all 5 business-type defaults incl. `Other Digital`, safe denominator guards, and `Assumption Ratio`) in `tests/unit/test_cfo_engine.py`
- [X] T014 [P] [US1] Write offline unit tests for URL-existence citation gatekeeper (`SOURCED` exact case-sensitive match after outer whitespace strip against raw `SearchResult.url` vs. auto-downgrade to `ASSUMPTION` with `confidence == "LOW"` on trailing-slash, query-parameter, and case-mismatch URLs, `SOURCED` `FinancialInput` with an unlisted URL downgraded to `ASSUMPTION` before `assumption_ratio` is computed, `RunMetrics.hallucinated_citations_caught` count, and downgrading LLM-self-assigned `COMPUTED` claims to `ASSUMPTION (LOW)` with `formula_name=None`) in `tests/unit/test_gatekeeper.py`
- [X] T015 [P] [US1] Write offline unit tests for Neutral Judge weighted `Score` aggregation (30/25/20/25) and `GO`/`PIVOT`/`KILL` base verdict mapping in `tests/unit/test_scoring.py`

### Implementation for User Story 1

- [X] T016 [P] [US1] Implement `validate_idea_brief()` per `specs/001-idea-evaluation-board/contracts/graph-state-and-events.md` citing `specs/001-idea-evaluation-board/data-model.md` (`IdeaBrief.business_type`, `IdeaBrief.problem`, `IdeaBrief.target_customer`, `IdeaBrief.monetization_model`, `IdeaBrief.rough_budget_usd`, `IdeaBrief.rough_timeline_months`) in `src/idea_board/domain/models.py`
- [X] T017 [P] [US1] Implement deterministic CFO engine (`compute_financial_model()`) with the documented closed-form formulas, scenario multipliers, `$0` budget handling, `required_funding_usd` base-scenario max cumulative cash shortfall over `rough_timeline_months` (`>= 0.0`), 5 business-type defaults, positive-only burn guard, and `COMPUTED` `Claim.formula_name` stamping citing `specs/001-idea-evaluation-board/data-model.md` (`FinancialInput.name`, `FinancialInput.provenance`, `ScenarioMetrics.runway_months`, `ScenarioMetrics.break_even_months`, `ScenarioMetrics.unit_economics_positive`, `FinancialModelOutput.inputs`, `FinancialModelOutput.assumption_ratio`, `FinancialModelOutput.defaulted_input_names`, `FinancialModelOutput.unit_economics_uses_defaulted_inputs`, `FinancialModelOutput.best_case_unit_economics_negative`, `FinancialModelOutput.required_funding_usd`, `FinancialModelOutput.computed_claims`) in `src/idea_board/domain/cfo_engine.py`
- [X] T018 [P] [US1] Implement deterministic URL-provenance citation gatekeeper validating `Claim.source_url` and `SOURCED` `FinancialInput.source_url` (via `validate_financial_inputs()`, downgrading unlisted URLs to `ASSUMPTION`) using exact case-sensitive string equality after stripping outer whitespace against raw `SearchResult.url` values in `SharedState.search_ledger` (no trailing-slash, query-parameter, or redirect normalization), downgrading any LLM-self-assigned `COMPUTED` claim to `ASSUMPTION` (`confidence="LOW"`, `formula_name=None`), setting `Claim.downgraded_from_sourced` and `Claim.confidence`, and enforcing `FinalDecision.url_check_disclosure` per `specs/001-idea-evaluation-board/data-model.md` (`Claim.evidence_type`, `Claim.source_url`, `Claim.formula_name`, `Claim.confidence`, `Claim.downgraded_from_sourced`, `FinancialInput.provenance`, `FinancialInput.source_url`, `SharedState.search_ledger`, `FinalDecision.url_check_disclosure`) in `src/idea_board/domain/gatekeeper.py`
- [X] T019 [P] [US1] Implement base deterministic weighted `Score` calculation and `GO`/`PIVOT`/`KILL` mapping citing `specs/001-idea-evaluation-board/data-model.md` (`JudgeRubricOutput.market_demand`, `JudgeRubricOutput.unit_economics`, `JudgeRubricOutput.technical_feasibility`, `JudgeRubricOutput.risk_defensibility`, `FinalDecision.score`, `FinalDecision.base_verdict`, `FinalDecision.final_verdict`) in `src/idea_board/domain/scoring.py`
- [X] T020 [US1] Author structured role prompts and 4-anchor written Neutral Judge rubric mirroring the FR-016 per-dimension 4-band descriptor table (including the four mutually exclusive Unit Economics bands and the `$0` `Rough Budget` rule: never lower the Unit Economics score on its own; report `required_funding_usd` instead) (`CTO`, `CMO`, `CFO`, `Neutral Judge` emitting exact `DimensionScore.band` `Literal` strings, `CEO`) in `src/idea_board/llm/prompts.py`
- [X] T021 [US1] Implement Wave 1 parallel `cto_node` (`<= 1` search) + `cmo_node` (`<= 3` searches) (fixed query-gen -> search -> synthesize), Wave 2 `cfo_node` (running `validate_financial_inputs()` before `compute_financial_model()`), Wave 5 `neutral_judge_node` (`temperature=0`) -> `score_veto_resolver` -> `ceo_node` (passing per-node NIM `chat_template_kwargs` presets), and streaming `run_board_evaluation()` (`stream_mode="updates"`) in `src/idea_board/graph/nodes.py` and `src/idea_board/graph/workflow.py`
- [X] T022 [US1] Build Streamlit Founder interface (6-field `IdeaBrief` intake form with English-only MVP UI notice and field validation feedback, live wave progress streaming, `Claim` provenance & `[DEFAULTED]` badges, `Assumption Ratio`, `required_funding_usd` display especially when `rough_budget_usd == 0`, mandatory URL-existence disclosure, locked `Score`/`Verdict`, and CEO synthesis) per `specs/001-idea-evaluation-board/contracts/graph-state-and-events.md` in `src/idea_board/ui/app.py`

**Checkpoint**: User Story 1 is independently runnable and demoable as the core MVP.

---

## Phase 4: User Story 2 - Adversarial Critic Audit, Scoped Veto, and Single Debate Round (Priority: P2)

**Goal**: Add Wave 3 Critic auditing with categorized `Blockers`, conditional Wave 4 `Debate Round` (`max_rounds = 1`) supporting parallel CTO/CMO rebuttals and CFO debate routing, reserved-budget debate protection, and deterministic `Veto` verdict capping.

**Independent Test**: Run offline graph tests covering (a) clean 0-debate skip, (b) direct CFO challenge without CTO/CMO, (c) CTO/CMO numeric revision triggering CFO recomputation, (d) conditional `Negative Unit Economics` / `Technical Infeasibility` `KILL` vs. `PIVOT` caps including the defaulted-input `KILL` guard, and (e) budget-skipped debate leaving open `Vetoes` `STANDING` with `"Debate Not Completed"`.

### Tests for User Story 2 (Offline Deterministic — Write First)

- [X] T023 [P] [US2] Add unit tests for conditional `Standing` `Veto` capping (`Negative Unit Economics` best-case + non-defaulted `KILL` guard, `Technical Infeasibility` `<= 25` `KILL` rule, `PIVOT` cap with `defaulted_inputs_to_validate`, and multi-`Veto` resolution verifying `Resolved` ignored, independent `Standing` evaluation, `KILL > PIVOT > GO` precedence on mixed `Resolved` + defaulted-`PIVOT` + fatal-`KILL` sets, and aggregated `veto_cap_reasons` + `defaulted_inputs_to_validate`) in `tests/unit/test_scoring.py`
- [X] T024 [P] [US2] Write offline integration tests for Wave 3/4 conditional routing (clean 0-round skip, parallel CTO/CMO rebuttals, direct CFO challenge, `SpecialistReport.numeric_inputs_changed` computed strictly via Python diffing of the 5 CFO keys `> 1e-6` or `None`-ness change vs. Wave 1 ignoring any LLM-emitted flag, upstream numeric-change CFO rerun, and reserved Judge/CEO budget skipping debate with `Standing` vetoes + `debate_not_completed`) in `tests/integration/test_graph_routing.py`

### Implementation for User Story 2

- [X] T025 [US2] Extend `resolve_verdict()` with conditional `Standing` `Veto` caps, defaulted-input `KILL` guard, and multi-`Veto` resolution (`Resolved` ignored, all `Standing` `Vetoes` evaluated independently, strictest `Verdict` wins `KILL > PIVOT > GO`, aggregating all `veto_cap_reasons` and `defaulted_inputs_to_validate`) citing `specs/001-idea-evaluation-board/data-model.md` (`Blocker.category`, `Veto.status`, `FinalDecision.veto_capped`, `FinalDecision.final_verdict`, `FinancialModelOutput.unit_economics_uses_defaulted_inputs`, `FinancialModelOutput.best_case_unit_economics_negative`, `JudgeRubricOutput.technical_feasibility`) in `src/idea_board/domain/scoring.py`
- [X] T026 [US2] Add Critic Wave 3 audit, specialist rebuttal, and Critic re-evaluation prompts enforcing categorized `Blocker` taxonomy and proxied-assumption exclusion in `src/idea_board/llm/prompts.py`
- [X] T027 [US2] Implement `critic_node` (`reasoning_budget: 2048`), conditional Wave 4 `Debate Round` citing `specs/001-idea-evaluation-board/data-model.md` (`SharedState.debate_round`, `SharedState.debate_not_completed`, `SpecialistReport.numeric_inputs_changed`) — max `1` round, parallel challenged CTO/CMO rebuttals, `SpecialistReport.numeric_inputs_changed` computed deterministically in Python only by diffing the 5 CFO keys (`> 1e-6` or `None`-ness change vs. Wave 1, ignoring any LLM-emitted flag), `cfo_debate_node` triggered on direct CFO challenge OR `SpecialistReport.numeric_inputs_changed`, `critic_reeval_node`, and upfront admission + mid-debate timeout/budget/exhausted-malformed-output fallback marking remaining `OPEN` `Vetoes` `STANDING` with `SharedState.debate_not_completed=True` — in `src/idea_board/graph/nodes.py` and `src/idea_board/graph/workflow.py`
- [X] T028 [US2] Render Critic `Vetoes`, `Debate Round` trace, `Veto-Capped` notice, `defaulted_inputs_to_validate`, and `"Debate Not Completed"` warning banner in `src/idea_board/ui/app.py`

**Checkpoint**: User Stories 1 and 2 operate together with full adversarial veto and bounded debate guarantees.

---

## Phase 5: User Story 3 - Graceful Grounding Degradation Under Search Failure (Priority: P3)

**Goal**: Ensure external search outages degrade cleanly via retry -> fallback -> low-confidence `Assumption` continuation with a `"Degraded Grounding"` banner, and core-stage timeout breaches halt cleanly as `Incomplete Run` without emitting a `Score` or `Verdict`.

**Independent Test**: Simulate primary + fallback search failures and verify the run completes with `ASSUMPTION (LOW)` claims and `"Degraded Grounding"` banner; simulate a core-stage timeout exhaustion and verify `Incomplete Run` omits `Score` and `Verdict`.

### Tests for User Story 3 (Offline Deterministic — Write First)

- [X] T029 [P] [US3] Add offline integration tests for Tavily retry -> Serper/DuckDuckGo fallback -> total-outage graceful degradation (`degraded_tools`, forced `ASSUMPTION (LOW)` claims), core-stage timeout or exhausted malformed-output retry -> `INCOMPLETE` run with `failed_stage` and no `Score`/`Verdict`, and Wave 4 exhausted malformed-output -> `STANDING` vetoes + `debate_not_completed=True` -> Judge + CEO in `tests/integration/test_graph_routing.py`

### Implementation for User Story 3

- [X] T030 [US3] Wire search degradation (forcing affected `Claims` to `ASSUMPTION` with `Claim.confidence="LOW"`) and core-stage timeout or exhausted malformed-output 1-retry-then-`INCOMPLETE` halting citing `specs/001-idea-evaluation-board/data-model.md` (`Claim.confidence`, `SharedState.run_status`, `SharedState.failed_stage`, `FinalDecision.status`, `FinalDecision.score`, `FinalDecision.base_verdict`, `FinalDecision.final_verdict` with `status="INCOMPLETE"`, `score=None`, `base_verdict=None`, `final_verdict=None`) into `src/idea_board/graph/nodes.py` and `src/idea_board/graph/workflow.py`
- [X] T031 [US3] Add **"Degraded Grounding"** warning banner, simulated search-failure demo toggle (`DEGRADE_SEARCH_TEST`), and **"Incomplete Run"** error view (listing completed stages with `Score`/`Verdict` omitted) per `specs/001-idea-evaluation-board/contracts/graph-state-and-events.md` in `src/idea_board/ui/app.py`

**Checkpoint**: Evaluation runs survive search failures gracefully and fail honestly on unrecoverable core-stage timeouts.

---

## Phase 6: User Story 4 - Fair Blind Comparative Demo on Five Unseen Ideas (Priority: P4)

**Goal**: Provide an offline batch comparative demo runner executing 5 original unseen `IdeaBrief`s across both the **Board** and a parity single-pass baseline, exporting identical label-stripped `System A`/`System B` reports (randomized per idea), `blind_scoring_sheet.md`, and a separate `reveal_key.json` for external reviewers, plus the Neutral Judge repeat-run consistency CLI mode.

**Independent Test**: Run `tests/integration/test_demo_parity.py` verifying identical snippets/gatekeeper parity, zero system-identifying label leaks in rendered Markdown, per-idea randomized `A`/`B`, and separate `reveal_key.json`.

### Tests for User Story 4 (Offline Deterministic — Write First)

- [X] T032 [P] [US4] Write offline integration tests verifying parity snippet sharing, automated `count_cfo_arithmetic_errors()` detection on both Board and baseline reports, identical label-stripped Markdown rendering (no Board/baseline/debate identifiers), per-idea randomized `System A`/`System B` assignment, and separate `reveal_key.json` generation in `tests/integration/test_demo_parity.py`

### Implementation for User Story 4

- [X] T033 [P] [US4] Author 5 curated original unseen `IdeaBrief` fixtures spanning all 5 failure modes in `fixtures/unseen_ideas.json`
- [X] T034 [P] [US4] Implement parity single-pass baseline (same `nvidia/nemotron-3-ultra-550b-a55b` model, identical Wave 1 `search_ledger` snippets from the Board run, same `gatekeeper.py` URL check applied to both `claims` and `SOURCED` `financial_inputs`) returning `BaselineReport` citing `specs/001-idea-evaluation-board/data-model.md` (`BaselineReport.financial_inputs`, `BaselineReport.reported_scenarios`, `BaselineReport.score`, `BaselineReport.verdict`, `BaselineReport.url_check_disclosure`) in `src/idea_board/demo/baseline.py`
- [X] T035 [P] [US4] Implement shared label-stripped Markdown report renderer formatting both **Board** and baseline outputs identically without system-identifying headers and always rendering the mandatory `url_check_disclosure` in `src/idea_board/demo/renderer.py`
- [X] T036 [US4] Implement batch CLI runner supporting `--mode consistency` (Neutral Judge `temperature=0` `<= ±3` point repeat check against the 2 fixed fixtures: `1` strong B2B SaaS, `1` broken unit-economics) and `--mode blind-demo` (running the Board first per idea to capture `search_ledger` for `baseline.py`, computing `cfo_arithmetic_errors` identically on both Board `FinancialModelOutput` and baseline `BaselineReport` via `count_cfo_arithmetic_errors(financial_inputs, reported_scenarios, brief)` without hardcoding `0` for Board, and exporting `idea_01..05_system_{A,B}.md`, `blind_scoring_sheet.md`, and separate `reveal_key.json` framed explicitly as a structured demonstration) per `specs/001-idea-evaluation-board/contracts/cli-and-demo-artifacts.md` in `src/idea_board/demo/runner.py`
- [X] T037 [US4] *(Optional / Lowest Priority)* Add read-only comparative demo summary tab loading completed blind-scored results in `src/idea_board/ui/app.py`

**Checkpoint**: All four user stories are complete and independently verifiable.

---

## Phase 7: Polish & Cross-Cutting Verification

**Purpose**: End-to-end validation, documentation consistency, and pre-demo readiness

- [X] T038 [P] Verify constitution, `GLOSSARY.md`, and ADR compliance: canonical terms with no avoided synonyms across code identifiers, Pydantic schemas, tests, UI copy, prompts, and rendered demo reports; check the implementation against `docs/adr/0001`–`0004` and record a superseding ADR in `docs/adr/` for any conflict before merging
- [ ] T039 Run full offline deterministic test suite (`uv run pytest`) and live provider smoke test (`uv run python -m idea_board.cli.smoke_test`) per `specs/001-idea-evaluation-board/quickstart.md`
- [ ] T040 Execute Neutral Judge consistency check (`uv run python -m idea_board.demo.runner --mode consistency --repeats 3`) and 5-unseen-idea blind demo generation (`uv run python -m idea_board.demo.runner --mode blind-demo --out artifacts/demo/latest`) per `specs/001-idea-evaluation-board/quickstart.md`
- [ ] T041 Run the blind review gate: send the 10 anonymized `artifacts/demo/latest/idea_0N_system_{A,B}.md` reports and `blind_scoring_sheet.md` (without `reveal_key.json`) to reviewers outside the development team, collect completed sheets in `artifacts/demo/latest/scores/`, then open `reveal_key.json` and record the unblinded results, reviewer count, and "structured demonstration, not statistical proof" framing in `artifacts/demo/latest/results.md`

---

## Dependencies & Execution Order

### Phase Dependencies
- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — BLOCKS all user stories (`T009` provides search for `T010` smoke test and `US1`; `T010` validates live providers on Day 1).
- **Phase 3 (US1 — P1 MVP)**: Depends on Phase 2.
- **Phase 4 (US2 — P2)**: Depends on Phase 2 and extends US1's `scoring.py`, `nodes.py`, `workflow.py`, `app.py`.
- **Phase 5 (US3 — P3)**: Depends on Phase 2 (`T009` already provides base `tools/search.py`; US3 wires degradation/`INCOMPLETE` handling into `nodes.py`, `workflow.py`, `app.py`, and tests).
- **Phase 6 (US4 — P4)**: `T033`–`T035` can start after Phase 2 in parallel; `T036` integrates with `workflow.py` (US1/US2). `T037` is optional / lowest priority.
- **Phase 7 (Polish)**: Depends on completion of US1–US4 (excluding optional `T037` if time-constrained); `T041` depends on `T040`.

### Parallel Team Split (3 Developers / 3 Days)
- **Dev 1 (Orchestration & LLM)**: `T006`, `T007`, `T008`, `T010` → `T020`, `T021` → `T026`, `T027` → `T030`
- **Dev 2 (Domain, Tools, Tests & Demo)**: `T004`, `T005`, `T009` → `T011`–`T019` → `T023`–`T025` → `T029` → `T032`, `T034`, `T035`, `T036`
- **Dev 3 (Setup, UI, Fixtures & QA)**: `T001`, `T002`, `T003` → `T022` → `T028` → `T031` → `T033`, `T037` (lowest priority), `T038`–`T041`

## Parallel Example: User Story 1
```text
# Offline tests + pure domain modules run concurrently in separate files:
T011 tests/unit/test_intake.py        || T016 src/idea_board/domain/models.py
T012 tests/unit/test_budget.py        || T006 src/idea_board/llm/budget.py (Phase 2)
T013 tests/unit/test_cfo_engine.py    || T017 src/idea_board/domain/cfo_engine.py
T014 tests/unit/test_gatekeeper.py    || T018 src/idea_board/domain/gatekeeper.py
T015 tests/unit/test_scoring.py       || T019 src/idea_board/domain/scoring.py
```

## Implementation Strategy

### MVP First (Day 1–Day 2 Morning)
1. Complete Phase 1 + Phase 2 and pass Day-1 `smoke_test.py` (`T010`).
2. Complete Phase 3 (**User Story 1**) and verify offline `pytest` + live Streamlit end-to-end run.
3. **Checkpoint**: Core MVP is demoable even before Debate or Comparative Demo.

### Incremental Delivery (Day 2–Day 3)
4. Add Phase 4 (**User Story 2** — Critic `Veto` + `Debate Round` + reserved budget).
5. Add Phase 5 (**User Story 3** — total-outage `"Degraded Grounding"` + `"Incomplete Run"`).
6. Add Phase 6 (**User Story 4** — 5-unseen-idea blind demo + Judge consistency check; defer `T037` if tight on time).
7. Run Phase 7 final validation gates (`T039`, `T040`) and the external blind review gate (`T041`) before live presentation.


---

## Phase 8: Convergence

- [X] T042 CRITICAL: Run `validate_claims()` before degraded-mode `ASSUMPTION (LOW)` enforcement and clear `formula_name=None` in `_force_claims_low_assumption()` in `src/idea_board/graph/nodes.py` so degraded runs still count hallucinated `SOURCED` URLs (`downgraded_from_sourced=True`, `hallucinated_citations_caught`) and strip LLM-self-assigned `COMPUTED` `formula_name`, with regression test in `tests/integration/test_graph_routing.py` per Constitution II (`contradicts`)
- [X] T043 Enforce stage-level `<= 40s` wall-clock timeout across multi-call/multi-provider stages (propagating remaining stage/run seconds to provider HTTP timeouts in `src/idea_board/llm/client.py` and passing stage-level `node_start` from `src/idea_board/graph/nodes.py`) and retry timed-out core stages (including `neutral_judge_node` and `ceo_node`) once on the fallback reasoning path (`gemini` -> `openrouter`) within unreserved budget without re-running already-completed sub-steps, with tests in `tests/unit/test_llm_client.py` and `tests/integration/test_graph_routing.py` per FR-020 (`partial`)
- [X] T044 Fix `cfo_debate_node()` in `src/idea_board/graph/nodes.py` and `build_rebuttal_messages()` in `src/idea_board/llm/prompts.py` to refresh `FinancialInput.provenance` when CTO/CMO revises or supplies numeric figures (clearing stale `DEFAULTED_ASSUMPTION` or `SOURCED` provenance), revert retracted (`None`) figures to documented `BusinessType` benchmark defaults, and pass the recomputed `updated_fm` into the CFO debate rebuttal prompt, with tests in `tests/integration/test_graph_routing.py` per FR-015 (`partial`)
- [X] T045 Render deterministic Worst/Base/Best CFO sensitivity scenarios (`monthly_revenue_usd`, `monthly_burn_usd`, `runway_months`, `ltv_usd`, `ltv_cac_ratio`, `break_even_months`) and Neutral Judge 4-dimension rubric sub-scores/bands in `build_decision_view_model()` and `main()` in `src/idea_board/ui/app.py`, and display `defaulted_inputs_to_validate` whenever non-empty even when no `Veto` is standing, with unit tests in `tests/unit/test_ui_helpers.py` per FR-005 / FR-018 (`partial`)
- [X] T046 Eliminate duplicate `financial_model.computed_claims` rendering between `src/idea_board/demo/runner.py` (`board_claims`) and `src/idea_board/demo/renderer.py` (`render_board_report()`) and guard `run_blind_demo()` against `INCOMPLETE` Board runs (`financial_model is None`) with a clear error naming the idea and `failed_stage`, with regression assertions in `tests/integration/test_demo_parity.py` per Constitution VII / FR-021 (`contradicts`)
- [X] T047 Normalize `critic_reeval_node()` output deterministically in `src/idea_board/graph/nodes.py` so any `OPEN` `Veto` left unresolved or omitted from `prior_review` by the Critic LLM is preserved as `STANDING` rather than silently dropped before `resolve_verdict()`, with a regression test in `tests/integration/test_graph_routing.py` per FR-015 / Constitution IV (`partial`)
- [X] T048 Pass `chat_template_kwargs=STANDARD_REASONING_KWARGS` and populate realistic fixed CTO/CMO `Claim` lists in `_CONSISTENCY_FIXTURES` inside `run_consistency_check()` in `src/idea_board/demo/runner.py` so the Neutral Judge consistency gate matches production `neutral_judge_node` configuration and `IdeaBrief` + `Claim` fixture contract, with assertions in `tests/integration/test_demo_parity.py` per SC-007 (`partial`)
- [X] T049 Parse NIM `reasoning_budget=256` `_SmokePong` output in `_default_llm_probe()` in `src/idea_board/cli/smoke_test.py` using `strip_thinking_and_fences()` / `_extract_json_payload()` from `src/idea_board/llm/client.py` so braces inside `<think>...</think>` blocks do not break the smoke test, with a unit test in `tests/unit/test_smoke_test.py` per T010 / contracts/cli-and-demo-artifacts.md (`partial`)

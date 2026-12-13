# Contract: Graph Streaming, Intake Validation & UI Disclosures

**Feature**: `001-idea-evaluation-board`

## 1. Intake Validation Contract
- **Function**: `validate_idea_brief(raw: dict) -> tuple[IdeaBrief | None, dict[str, str]]`
- **Behavior**:
  - Validates all 6 fields (`business_type`, `problem`, `target_customer`, `monetization_model`, `rough_budget_usd`, `rough_timeline_months`).
  - Returns `(IdeaBrief, {})` when valid (including `rough_budget_usd == 0.0`).
  - Returns `(None, field_errors)` before invoking any LLM or search tool when any field fails.

## 2. Streaming Evaluation Contract
- **Function**: `run_board_evaluation(brief: IdeaBrief, *, degrade_search: bool = False) -> Iterator[WaveUpdateEvent]`
- **WaveUpdateEvent**:
  - `wave: Literal["wave_1", "wave_2", "wave_3", "wave_4_debate", "wave_5_decision", "incomplete"]`
  - `node_name: str`
  - `status: Literal["OK", "RETRIED", "DEGRADED", "SKIPPED_BUDGET", "FAILED"]`
  - `elapsed_seconds: float`
  - `llm_calls_used: int`
  - `search_calls_used: int`
  - `state_snapshot: SharedState`
- **Guarantees**:
  - Yields an event immediately as each node finishes (`stream_mode="updates"`).
  - Never exceeds `14` LLM calls, `4` primary search queries (`<= 3` CMO, `<= 1` CTO; retries and fallback attempts tracked separately, `<= 4` each), `40s` per stage, or `180s` total runtime.
  - Reserved Judge (`1` call) + CEO (`1` call) budget (`2` calls, `60s`) is never consumed by retries or Wave 4 debate.
  - Wave 4 debate requires upfront admission (`remaining_calls - 2 >= needed_debate_calls` and `remaining_seconds - 60 >= 30`); if upfront admission fails or any Wave 4 node times out/exhausts unreserved budget mid-debate, remaining `OPEN` vetoes become `STANDING` with `debate_not_completed = True` and evaluation proceeds to Neutral Judge + CEO.
  - If a stage returns malformed structured output after exhausting its 1 unreserved JSON-repair retry (and fallback model retry if unreserved budget allows), it follows the same failure path as a timeout: core stages (Waves 1–3, Judge, CEO) halt cleanly as `INCOMPLETE` with `failed_stage` set and no `Score`/`Verdict`; Wave 4 debate nodes mark remaining `OPEN` vetoes `STANDING`, set `debate_not_completed = True`, and proceed to Judge + CEO.

## 3. Mandatory UI Display & Disclosure Contracts
1. **URL Check Disclosure (Always Shown on Completed Runs)**:
   - Must display: *"Citation check verifies that cited URLs appeared in retrieved search results for this run; it does not verify that the linked page semantically supports the claim."*
2. **Degraded Grounding Banner**:
   - Triggered whenever `state["degraded_tools"]` is non-empty; lists degraded tools and notes affected `Claims` were forced to `ASSUMPTION (LOW)`.
3. **Debate Not Completed Warning**:
   - Triggered whenever `state["debate_not_completed"]` is `True`; informs the **Founder** that Wave 4 was skipped/timed out, open `Vetoes` remain `STANDING`, and the Judge/CEO proceeded using reserved budget.
4. **Defaulted Financial Inputs & Veto-Cap Notice**:
   - Every CFO input with `provenance == DEFAULTED_ASSUMPTION` renders a `[DEFAULTED]` badge alongside the `Assumption Ratio`.
   - Whenever any `Veto` is `STANDING`, standing `Vetoes`, `defaulted_inputs_to_validate` (if any), and `unblock_or_kill_criteria` are always displayed; when `veto_capped == True` (`final_verdict != base_verdict`), also renders the `base_verdict -> final_verdict` cap badge.
5. **Incomplete Run View**:
   - Triggered when `run_status == "INCOMPLETE"`; shows completed stages, `failed_stage`, and **omits `Score` and `Verdict` entirely**.

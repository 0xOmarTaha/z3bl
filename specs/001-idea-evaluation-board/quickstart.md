# Quickstart Validation Guide: Idea Evaluation Board

**Feature**: `001-idea-evaluation-board` | **Date**: 2026-12-13

## 1. Prerequisites
- Python `3.11+` and `uv` installed.
- Free-tier API keys configured in `.env` (never committed):
  - `NVIDIA_API_KEY` (NVIDIA NIM — primary)
  - `GEMINI_API_KEY` (Google AI Studio — secondary fallback)
  - `OPENROUTER_API_KEY` (OpenRouter `:free` — emergency fallback only)
  - `TAVILY_API_KEY` (Tavily primary search)
  - `SERPER_API_KEY` (optional Serper search fallback; DuckDuckGo requires no key)

## 2. Install Dependencies
```powershell
uv sync
```

## 3. Day-1 & Pre-Demo Provider Smoke Test
Verify live connectivity, `chat_template_kwargs`, structured JSON parsing, fallbacks, and search before building or demoing:
```powershell
uv run python -m idea_board.cli.smoke_test
```
**Expected**: Exit code `0` with `[PASS]` reported for NVIDIA NIM, `gemini-3.8-flash`, OpenRouter `:free`, and Tavily/fallback search.

## 4. Offline Deterministic Test Suite (Zero API Calls)
Verify intake validation, CFO formulas & business-type defaults, URL-provenance gatekeeper, conditional `Veto` caps, defaulted-input `KILL` guard, CFO debate routing, search degradation, and reserved Judge/CEO budget:
```powershell
uv run pytest
```
**Expected**: All unit and contract tests pass offline with `0` live LLM/search API calls.

## 5. Neutral Judge Consistency Check
Verify `temperature = 0` sub-score stability (`<= ±3` points across consecutive runs) against fixed fixtures (see [cli-and-demo-artifacts.md](file:///D:/z3bl/specs/001-idea-evaluation-board/contracts/cli-and-demo-artifacts.md)):
```powershell
uv run python -m idea_board.demo.runner --mode consistency --repeats 3
```

## 6. Interactive Streamlit Validation
Launch the **Founder** UI:
```powershell
uv run streamlit run src/idea_board/ui/app.py
```
Validate these four flows (per [graph-state-and-events.md](file:///D:/z3bl/specs/001-idea-evaluation-board/contracts/graph-state-and-events.md)):
1. **Invalid intake**: Submit < 20 chars in `Problem` or negative budget → blocked before graph execution with field-specific errors.
2. **Valid `$0` budget brief**: Submit a complete brief with `rough_budget_usd = 0` → streams Wave 1..5 progress, displays `[DEFAULTED]` badges (if any), `Assumption Ratio`, URL-existence disclosure, locked `Score`, and `Verdict`.
3. **Degraded Grounding**: Enable simulated search failure toggle/flag → completes cleanly with `ASSUMPTION (LOW)` claims and **"Degraded Grounding"** banner.
4. **Adversarial Critic Veto & Debate Round**: Submit a flawed or assumption-heavy brief → Wave 3 Critic raises a categorized `Blocker` + `Veto`, Wave 4 executes one targeted `Debate Round`, and output displays standing `Veto` / `Veto-Capped` notice and concrete unblock or kill criteria.

## 7. Offline 5-Unseen-Idea Blind Comparative Demo
Generate anonymized `System A`/`System B` reports, `blind_scoring_sheet.md`, and separate `reveal_key.json`:
```powershell
uv run python -m idea_board.demo.runner --mode blind-demo --out artifacts/demo/latest
```
**Expected**: External reviewers score `idea_01..05_system_{A,B}.md` using `blind_scoring_sheet.md` before viewing `reveal_key.json`.

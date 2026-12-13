# Contract: CLI Runners & Blind Comparative Demo Artifacts

**Feature**: `001-idea-evaluation-board`

## 1. Day-1 & Pre-Demo Provider Smoke Test
- **Command**: `uv run python -m idea_board.cli.smoke_test`
- **Behavior**:
  - Verifies NVIDIA NIM (`nvidia/nemotron-3-ultra-550b-a55b` with `enable_thinking=false` and `reasoning_budget=256` + Pydantic structured output).
  - Verifies `gemini-3.8-flash` secondary fallback.
  - Verifies OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` emergency endpoint (1 minimal ping only to conserve 50 RPD).
  - Verifies Tavily primary search and DuckDuckGo/Serper fallback.
- **Exit Code**: `0` only when **every** configured provider passes: NVIDIA NIM (primary), `gemini-3.8-flash` (secondary fallback), OpenRouter `:free` (emergency fallback), Tavily (primary search), and DuckDuckGo fallback (plus Serper whenever `SERPER_API_KEY` is configured); non-zero with per-provider error summary otherwise.

## 2. Neutral Judge Repeat-Run Consistency Check
- **Command**: `uv run python -m idea_board.demo.runner --mode consistency --repeats 3`
- **Behavior**:
  - Runs the Neutral Judge (`temperature = 0`) against 2 fixed `IdeaBrief` + `Claim` fixtures (1 strong B2B SaaS, 1 broken unit-economics concept) `N` times (default `N = 3`) using the per-dimension 4-band rubric descriptors defined in `spec.md` (FR-016) and mirrored in `src/idea_board/llm/prompts.py`.
  - Computes max sub-score spread per dimension; passes iff spread `<= 3` points across all 4 dimensions.

## 3. Offline 5-Unseen-Idea Blind Comparative Demo Runner
- **Command**: `uv run python -m idea_board.demo.runner --mode blind-demo --out artifacts/demo/latest`
- **Parity Rules**:
  - Evaluates 5 original unseen `IdeaBrief` fixtures (`fixtures/unseen_ideas.json`).
  - Runs the **Board** first per idea to capture its Wave 1 `search_ledger`, then passes the **exact same `search_ledger` snippets** to `baseline.py` (same `nvidia/nemotron-3-ultra-550b-a55b` model, returning a `BaselineReport` validated by the same `gatekeeper.py` URL check).
- **Output Artifact Bundle** (`artifacts/demo/latest/`):
  - `idea_01_system_A.md`, `idea_01_system_B.md` … `idea_05_system_A.md`, `idea_05_system_B.md`: rendered via one shared `renderer.py` template with **all system-identifying labels removed** and `A`/`B` randomized independently per idea. Fixed shared sections are: (1) Score & Verdict, (2) Executive Summary, (3) Financial Inputs & Scenarios, (4) Claims & Provenance, (5) Unblock/Kill Criteria, and (6) URL Check Disclosure; omit or strip system-identifying headers, wave logs, Debate Round transcripts, and Veto-cap/system badges only, and never scrub words inside report content.
  - `blind_scoring_sheet.md`: blank scoring rubric for **external reviewers** covering all 4 observable metrics (downgraded unverified URLs, financial arithmetic errors, cross-functional contradictions surfaced, concrete unblock/kill criteria) and framing the exercise explicitly as a **structured demonstration, not statistical proof**. Scoring rules in `blind_scoring_sheet.md`: Metrics 1–2 use automated integer counts from `reveal_key.json` (revealed post-scoring); Metric 3 counts distinct explicit conflicts linking >= 2 domains (e.g., pricing vs. CAC, build cost vs. budget, incumbent vs. acquisition); Metric 4 scores `0–2` (`0` = missing/generic, `1` = specific action without metric/time bound, `2` = concrete action with falsifiable numeric or time threshold).
  - `reveal_key.json`: maps `(idea_id, System A/B) -> ("board" | "baseline")` plus automated metric counts (`hallucinated_citations_caught`, and `cfo_arithmetic_errors` computed for both Board and baseline reports via the same `count_cfo_arithmetic_errors(financial_inputs, reported_scenarios, brief)` checker — never hardcoded to `0` for Board runs); kept separate from `blind_scoring_sheet.md` until external reviewers submit scores.

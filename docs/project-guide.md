# Idea Evaluation Board — Project Guide (A to Z)

This guide explains the **Idea Evaluation Board** from start to finish. **Part 1** is written for non-technical readers who want to understand what the product does, how an evaluation works, and why you can trust its results. **Part 2** gives a light, approachable look under the hood at the technology and engineering design.

---

## Part 1: Understanding the Project (Non-Technical Guide)

### 1. What Is the Idea Evaluation Board?

Think of the **Idea Evaluation Board** as a virtual startup advisory panel. Before a **Founder** spends months or money writing code, they submit a one-page description of their business concept (an **Idea Brief**) and watch six specialized roles—CTO, CMO, CFO, Critic, Neutral Judge, and CEO—stress-test it in real time.

Most people who ask a standard AI chatbot *"Is my startup idea good?"* run into three common problems:

1. **Polite agreement:** A single chatbot tends to be encouraging and overlook fatal flaws.
2. **Made-up math:** Language models frequently miscalculate financial metrics like burn rate or customer lifetime value.
3. **Invented links:** AI assistants can fabricate website URLs that look real but were never actually searched.

The Idea Evaluation Board solves these problems by separating **live research**, **exact calculator math**, **adversarial critique**, and **impartial rubric scoring** into distinct steps with strict rules.

---

### 2. Who It Is For & What Is In / Out of Scope

**Who it is for:** Pre-code **Founders** testing early-stage, English-language digital or software concepts across five business categories:

- **B2B SaaS** (software sold to businesses)
- **Consumer App/SaaS** (apps or subscriptions sold to everyday consumers)
- **Marketplace** (platforms connecting buyers and sellers)
- **Developer Tool/API** (software tools or infrastructure sold to developers)
- **Other Digital** (any other digital product or workflow)

**What it does not do (by design in this MVP):**

- No user accounts or login screens
- No saved database of past evaluations (you can download your report as a `.md` file instead)
- No open-ended follow-up chat after the final verdict
- No custom-styled PDF exports
- No full-website scraping
- No non-English or regional localization

---

### 3. Meet the Six Roles on the Board

Every **Idea Brief** is reviewed by six independent roles on the **Board**, each with a clear job:

| Role | What They Do | Real-World Equivalent |
| :--- | :--- | :--- |
| **CTO** | Evaluates whether the product can realistically be built within the Founder's budget and timeline, and estimates build and monthly hosting costs. | Chief Technology Officer |
| **CMO** | Searches the web for market demand, real competitors, free alternatives, pricing norms, and how much it costs to acquire a customer. | Chief Marketing Officer |
| **CFO** | Takes the financial inputs and runs fixed, exact formulas (never AI guesswork) to model Worst, Base, and Best scenarios. | Chief Financial Officer |
| **Critic** | Audits the CTO, CMO, and CFO findings for contradictions or weak logic, and can raise formal **Vetoes** if it finds a severe **Blocker**. | Devil's Advocate / Risk Auditor |
| **Neutral Judge** | Scores the idea from `0` to `100` across four weighted pillars using a strict written rubric, completely separate from the debate. | Impartial Referee |
| **CEO** | Writes the final executive summary and a concrete "what to prove or kill next" checklist—without being allowed to change the locked **Score** or **Verdict**. | Board Chair / Executive Synthesizer |

---

### 4. How an Evaluation Works from A to Z

#### Step 1: Submitting the One-Page Idea Brief

To start an evaluation, the **Founder** fills out a short form with six required fields:

1. **Business Type:** One of the five categories (`B2B SaaS`, `Consumer App/SaaS`, `Marketplace`, `Developer Tool/API`, or `Other Digital`).
2. **Problem:** What concrete customer pain point the product solves (at least 20 characters).
3. **Target Customer:** Who the early adopters are (at least 20 characters).
4. **Monetization Model:** How the business charges and keeps revenue (at least 20 characters).
5. **Rough Budget (USD):** Available starting budget in US dollars (`$0` is allowed for zero-budget concepts).
6. **Rough Timeline (months):** Target launch or validation timeline (`1` to `120` months).

If any field is missing or too short, the app stops and highlights the exact fields to fix before running any analysis. The sidebar also includes five pre-loaded sample ideas so anyone can try the system with one click.

#### Step 2: The Five Evaluation Waves

Once the **Idea Brief** passes validation, the **Board** runs through up to five structured waves:

```mermaid
flowchart TD
    Brief["1. Validated Idea Brief"] --> W1["Wave 1: CTO & CMO Research (Parallel)"]
    W1 --> W2["Wave 2: CFO Exact Financial Modeling"]
    W2 --> W3["Wave 3: Critic Audit & Blocker Check"]
    W3 -->|"No open Veto & no high-severity challenge"| W5J["Wave 5: Neutral Judge Rubric Scoring"]
    W3 -->|"Open Veto or high-severity challenge"| W4["Wave 4: Targeted Debate Round (Max 1 Round)"]
    W4 --> W5J
    W5J --> W5R["Score & Standing Veto Resolver"]
    W5R --> W5C["CEO Executive Summary & Next Steps"]
```

Here is what happens in each wave:

- **Wave 1 — Independent Research (CTO & CMO in Parallel):**
  The CTO and CMO work at the exact same time without seeing each other's notes, so one cannot bias the other. Both can run live web searches to ground their findings in real market and technical data.
- **Wave 2 — Financial Modeling (CFO):**
  The CFO collects five key numbers: monthly price (`price_monthly_usd`), customer acquisition cost (`cac_usd`), monthly customer churn rate (`monthly_churn_rate`), monthly infrastructure cost (`monthly_infra_usd`), and initial build cost (`build_cost_usd`).
  - Each input is tagged with where it came from: **`[SOURCED]`** (backed by a real search link), **`[ASSUMPTION]`** (reasoned estimate), or **`[DEFAULTED]`** (filled in from documented industry benchmarks because neither the Founder nor Wave 1 research provided a number).
  - The CFO calculates the **Assumption Ratio** (what share of the five financial inputs are assumptions or defaults) and models **Worst**, **Base**, and **Best** scenarios for monthly revenue, monthly net burn, cash runway, customer lifetime value (`LTV`), `LTV:CAC` ratio, break-even timeline, and total required funding.
- **Wave 3 — Adversarial Audit (Critic):**
  The Critic cross-checks the CTO, CMO, and CFO reports for contradictions (for example, the CMO promising enterprise sales while the CTO budgets for a bare-bones prototype, or the math losing money on every customer). The Critic can only raise a formal **Veto** if it identifies one of four defined **Blockers**:
  1. `Negative Unit Economics`
  2. `Entrenched Free Incumbent`
  3. `Unjustified Critical Assumption`
  4. `Technical Infeasibility`
- **Wave 4 — Targeted Debate Round (Only If Needed, Max 1 Round):**
  If the Critic raises no open **Veto** and no high-severity challenge, the system skips Wave 4 completely. Otherwise, it triggers **at most one** focused **Debate Round**:
  - Only the challenged roles (CTO and/or CMO) respond.
  - If either role changes any numeric figures—or if the CFO was directly challenged—the CFO recalculates the financial model.
  - The Critic then reviews the rebuttal and marks each **Veto** as either **Resolved** or **Standing**.
- **Wave 5 — Scoring, Verdict & Executive Brief (Neutral Judge & CEO):**
  The Neutral Judge scores the concept from `0` to `100` across four weighted pillars:
  - **Market & Demand:** `30%`
  - **Unit Economics:** `25%`
  - **Risk & Defensibility:** `25%`
  - **Technical Feasibility:** `20%`

  Each pillar is graded against four written rubric bands: **`0–25 Broken`**, **`26–50 Weak`**, **`51–75 Viable with Gaps`**, and **`76–100 Strong`**.

#### Step 3: Understanding the Final Verdict (`GO`, `PIVOT`, `KILL`)

After the Neutral Judge assigns the four pillar scores, fixed rules calculate the weighted **Score** and determine the **Verdict**:

- **`GO`** (`70.0 – 100.0`): Strong fundamentals; worth building and validating with customers.
- **`PIVOT`** (`45.0 – 69.9`): Viable core, but meaningful gaps or risks need to be reshaped first.
- **`KILL`** (`0.0 – 44.9`): Fundamental flaws make the concept unlikely to succeed as proposed.

If any **Veto** remains **Standing** after the **Debate Round**, it constrains the final **Verdict** so serious risks cannot be smoothed over:

- **`Negative Unit Economics`** forces **`KILL`** *only* if the business still loses money per customer even in the **Best** scenario *and* none of the core unit-economics inputs were generic industry defaults. (Otherwise, it caps the verdict at **`PIVOT`** and flags the defaulted numbers to validate.)
- **`Technical Infeasibility`** forces **`KILL`** *only* if Technical Feasibility scored `25` or lower.
- **All other standing Vetoes** cap a **`GO`** down to **`PIVOT`**.

Finally, the CEO writes a plain-English executive summary and concrete **unblock or kill criteria** (specific tests the Founder should run next). The CEO cannot alter the locked **Score** or **Verdict**.

#### Step 4: Exploring the Results in the App

Inside the web interface, the **Founder** sees:

1. **Live Progress Stream:** A wave-by-wave status box showing which role is running, how many seconds have elapsed, and how many AI/search calls have been used.
2. **Headline Decision Cards:** The final **Verdict** badge (with a `"Veto-capped"` badge if applicable), **Score**, **Assumption Ratio**, and **Required Funding (Base)**—plus a dedicated callout when a `$0` budget idea still requires funding over its timeline.
3. **Executive Summary & Next Steps:** The CEO's summary and actionable unblock/kill checklist, plus a one-click **`Export report (.md)`** button.
4. **Neutral Judge Rubric Breakdown:** A visual chart and table of the four pillar scores, weights, bands, and rationales.
5. **CFO Financial Inputs & Sensitivity Scenarios:** Color-coded provenance badges (`[SOURCED]`, `[ASSUMPTION]`, `[DEFAULTED]`) and a Worst / Base / Best comparison chart and table.
6. **Debate Round Trace (When Triggered):** An expandable log showing what the Critic challenged, how the roles responded, and whether each Veto was resolved or stood.
7. **Claims & Provenance Explorer:** A searchable, filterable table of every **Claim** made by the CTO, CMO, and CFO, showing whether it is `SOURCED`, `COMPUTED`, or an `ASSUMPTION`, along with its confidence level.
8. **Comparative Demo Summary Tab:** A second tab that displays blind side-by-side comparison metrics between the full **Board** and a single-prompt baseline across five unseen test ideas.

---

### 5. Built-In Safeguards (Why the Output Is Trustworthy)

- **Exact Math, Not AI Guessing:** The AI never performs financial arithmetic. Every revenue, burn, runway, LTV, and break-even number is computed by deterministic formulas.
- **Citation Gatekeeper (No Invented Links):** Every time a specialist marks a **Claim** or financial number as `SOURCED`, the system checks whether that exact URL actually appeared in the web search results fetched during that run. If the link is missing or invented, it is automatically downgraded to an `ASSUMPTION` with `LOW` confidence and counted in the downgraded-citations metric.
  > *Important transparency note:* The citation check confirms that a cited URL appeared in search results retrieved during the run; it does not verify that a human read the linked page and confirmed it semantically supports the claim.
- **Graceful Degradation ("Degraded Grounding"):** If external web search fails or times out, the system retries and falls back to backup search providers. If search remains unavailable, the evaluation still finishes cleanly without crashing, marks affected claims as `ASSUMPTION (LOW)`, and displays a **"Degraded grounding"** warning banner so the Founder knows live web data was unavailable.
- **Zero-Cost & Speed Guardrails:** The system is designed to run at `$0.00` API cost within a 3-minute (`180s`) ceiling, reserving dedicated time and AI calls for the Neutral Judge and CEO so earlier retries or debate can never prevent a final decision.

---

### 6. Plain-English Glossary

| Term | Meaning in This Project |
| :--- | :--- |
| **Founder** | The early-stage user who submits an **Idea Brief** before writing code. |
| **Idea Brief** | The structured one-page summary of the startup concept (6 required fields). |
| **Board** | The six-role advisory panel (CTO, CMO, CFO, Critic, Neutral Judge, CEO). |
| **Claim** | A specific factual or numeric statement made by a Board role, tagged with its evidence type. |
| **Assumption** | A **Claim** backed by neither a retrieved search URL nor an exact formula. |
| **Blocker** | A severe flaw identified by the Critic in one of four categories that prevents a `GO` **Verdict**. |
| **Veto** | A formal hold raised by the Critic based on a **Blocker**; if still standing after debate, it caps or lowers the **Verdict**. |
| **Debate Round** | At most one targeted rebuttal cycle triggered only when the Critic raises a **Veto** or high-severity challenge. |
| **Score** | The `0–100` weighted rating calculated from the Neutral Judge's four rubric scores. |
| **Verdict** | The final recommendation: `GO`, `PIVOT`, or `KILL`. |
| **Unit Economics** | Whether you make more money from a customer over their lifetime (**LTV**) than it costs to acquire them (**CAC**). |
| **Churn** | The percentage of paying customers who cancel each month. |
| **Burn Rate & Runway** | How much cash the business loses per month (**burn**) and how many months the starting budget lasts (**runway**). |

---

## Part 2: Under the Hood (Light Technical Overview)

This section gives a high-level orientation to how the software is built without diving into low-level implementation details.

### 1. Technology Stack at a Glance

| Layer | Technology / Tool | Role in the System |
| :--- | :--- | :--- |
| **Language & Packaging** | Python 3.11+ with `uv` | Dependency management and fast script/test execution (`pyproject.toml`). |
| **Web Interface** | Streamlit + ECharts | Interactive Founder form, live wave progress streaming, filterable tables, and charts (`src/idea_board/ui/app.py`). |
| **Workflow Orchestration** | LangGraph (`StateGraph`) | Wires the 5 waves, parallel branches, and conditional Debate Round routing (`src/idea_board/graph/workflow.py`). |
| **Data Validation** | Pydantic v2 | Enforces strict schemas on the `IdeaBrief`, `Claim`s, `FinancialInput`s, `CriticReview`, and `JudgeRubricOutput` (`src/idea_board/domain/models.py`). |
| **AI Models (Zero-Budget Chain)** | NVIDIA NIM (`nvidia/nemotron-3-ultra-550b-a55b`) → Google AI Studio (`gemini-3.8-flash`) → OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`) | Provides structured JSON reasoning with automatic fallback on rate limits or timeouts (`src/idea_board/llm/client.py`). |
| **Web Search (Fallback Chain)** | Tavily (primary) → Serper (optional fallback) → DuckDuckGo (`ddgs`, keyless fallback) | Grounds CTO and CMO claims in live web snippets (`src/idea_board/tools/search.py`). |

### 2. How the Codebase Is Organized

| Path | Responsibility |
| :--- | :--- |
| `src/idea_board/domain/` | Core business rules: Pydantic schemas (`models.py`), deterministic financial formulas (`cfo_engine.py`), 5-business-type benchmark defaults (`benchmarks.py`), URL allowlist gatekeeper (`gatekeeper.py`), and weighted score/veto resolver (`scoring.py`). |
| `src/idea_board/graph/` | LangGraph shared state (`state.py`), role node execution (`nodes.py`), and wave routing (`workflow.py`). |
| `src/idea_board/llm/` | Multi-provider LLM client with JSON repair (`client.py`), role prompt builders (`prompts.py`), and hard runtime/call caps (`budget.py`). |
| `src/idea_board/tools/` | Bounded web search adapter with retry, fallback, and zero-crash degradation (`search.py`). |
| `src/idea_board/ui/` | Streamlit web app (`app.py`) and presentation/dataframe builders (`view_model.py`). |
| `src/idea_board/cli/` & `src/idea_board/demo/` | Live provider smoke test (`smoke_test.py`), Neutral Judge consistency runner, and 5-idea blind comparative demo (`runner.py`, `baseline.py`, `renderer.py`). |
| `fixtures/unseen_ideas.json` | Five unseen startup briefs used for sample loading and blind comparative testing. |
| `tests/` | Offline deterministic `pytest` unit and integration suites that run with zero live API calls. |

### 3. Key Engineering Principles Behind the System

- **Wave-based parallelism with append-only evidence:** LangGraph manages a `SharedState` where the `brief` is immutable and `search_ledger` and `degraded_tools` use append-only reducers so parallel Wave 1 workers never overwrite each other's retrieved URLs or failure records.
- **Deterministic Python boundaries around probabilistic AI:** Language models generate qualitative analysis and structured proposals, while deterministic Python handles all financial math (`cfo_engine.py`), URL-existence verification (`gatekeeper.py`), and score/veto aggregation (`scoring.py`). The Neutral Judge runs at `temperature = 0` for repeatable scoring.
- **Hard runtime & budget caps:** `RunBudgetGuard` enforces `<= 14` LLM calls, `<= 4` primary searches (`<= 3` CMO, `<= 1` CTO), concurrency `<= 2`, `40s` per stage, and `180s` total runtime—while reserving `2` LLM calls and `60s` exclusively for the Neutral Judge and CEO.
- **Multi-layered verification:** Quality is verified through an offline `pytest` suite, a live provider smoke test, a repeat-run Neutral Judge consistency check (`<= ±3` points across repeats), and a blind 5-idea comparative demo against a parity single-pass baseline.

### 4. Running It Locally & Further Reading

Common commands (after configuring free-tier keys in `.env` from `.env.example`):

```powershell
uv sync                                        # Install dependencies
uv run pytest                                  # Run offline deterministic tests (0 API calls)
uv run python -m idea_board.cli.smoke_test     # Verify live LLM & search providers
uv run streamlit run src/idea_board/ui/app.py  # Launch the Founder web app
```

For deeper documentation, see:

- [README.md](../README.md) — Project overview and scope
- [GLOSSARY.md](../GLOSSARY.md) — Canonical domain terms and terms to avoid
- [quickstart.md](../specs/001-idea-evaluation-board/quickstart.md) — Validation flows and demo commands
- [Architecture Decision Records (ADRs)](adr/) — Detailed rationale behind wave parallelism, scoring/vetoes, the CFO/gatekeeper design, and the zero-budget stack

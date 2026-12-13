# Feature Specification: Idea Evaluation Board

**Feature Branch**: `001-idea-evaluation-board`

**Created**: 2026-12-13

**Status**: Draft

**Input**: User description: "Multi-agent startup Idea Evaluation Board for pre-code Founders with wave-based specialist analysis, deterministic financial modeling, honest URL-existence citation gatekeeping, scoped Critic Veto and bounded Debate Round, Neutral Judge rubric scoring, CEO synthesis, graceful grounding degradation, and a fair blind 5-unseen-idea comparative demo."

## Clarifications

### Session 2026-12-13

- Q: Which categorized Blockers should force a KILL Verdict versus cap a GO Verdict at PIVOT when a Critic Veto remains Standing? → A: Fixed conditional mapping — `Negative Unit Economics` forces `KILL` only if unit economics remain negative even in the best-case scenario; `Technical Infeasibility` forces `KILL` only if the Neutral Judge's Technical Feasibility sub-score is <= 25; otherwise both, along with `Entrenched Free Incumbent` and `Unjustified Critical Assumption`, cap `GO` to `PIVOT`. *(Refined by the Q2 defaulted-input guard: the `Negative Unit Economics` `KILL` also requires that none of its driving inputs were system-defaulted. FR-018 is the canonical rule.)*
- Q: How should the CFO financial model behave when neither the Idea Brief nor Wave 1 research provides a numeric value for one or more required inputs? → A: Apply documented business-type benchmark defaults (with safe non-zero guards) tagged as `Low`-confidence **Assumptions**; mark every defaulted input in the UI; a metric depending on any defaulted input can never force `KILL` on its own — it caps `GO` to `PIVOT` and explicitly lists the defaulted inputs the **Founder** must validate. *(Scope: this cap replaces a `KILL` that a `Standing` `Negative Unit Economics` **Veto** would otherwise force; without a `Standing` **Veto**, defaulted inputs are disclosed for validation but do not cap the **Verdict**. FR-018 is the canonical rule.)*
- Q: What should the system display when a Board stage exceeds its per-stage timeout or the evaluation hits its 3-minute overall time limit or 14-call ceiling before finishing? → A: Reserve dedicated call and time budget for the Neutral Judge and CEO so retries or debate can never consume it; retry a timed-out stage once on the fallback reasoning path if unreserved budget allows; if a core stage still fails or hits limits, halt cleanly with an **Incomplete Run** status showing completed stages and emit no **Score** or **Verdict**; if only the **Debate Round** times out or cannot fit in the remaining unreserved budget, keep all open **Vetoes** as `Standing`, continue to the Neutral Judge and CEO, and display a **"Debate Not Completed"** warning.
- Q: What exact intake fields and minimum validation rules should make an Idea Brief valid before an evaluation can start? → A: Require **Business Type** (`B2B SaaS`, `Consumer App/SaaS`, `Marketplace`, `Developer Tool/API`, or `Other Digital`, each with its own documented CFO default set), prose fields (`Problem`, `Target Customer`, `Monetization Model`) each ≥ 20 characters, non-negative numeric `Rough Budget` in USD (allowing `0`), and `Rough Timeline` as a positive integer in months; drop the separate single-line rejection rule.
- Q: How should reviewers inspect and blind-score the paired outputs of the 5-unseen-idea comparative demonstration? → A: Batch demo runner saves paired anonymized `System A`/`System B` reports rendered through the exact same report template with system-identifying labels removed, A/B assignment randomized per idea, a separate reveal key, and a blind-scoring sheet; reviewers outside the development team see the reveal key only after submitting scores; the read-only summary view in the interface is the lowest-priority task.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Submit Structured Idea Brief and Receive Grounded Board Verdict (Priority: P1)

A pre-code **Founder** submits a structured one-page **Idea Brief** (business type, problem, target customer, monetization model, non-negative rough budget in USD, and positive integer timeline in months) for an English-language digital or SaaS concept. The **Founder** watches live wave-by-wave progress as the **Board** evaluates technical feasibility and live market competition concurrently, builds deterministic financial projections from those findings, scores the concept via a Neutral Judge against a written rubric, and presents a final **Verdict** (`GO`, `PIVOT`, or `KILL`) with provenance-tagged **Claims**, an explicit **Assumption Ratio**, and concrete unblock or kill criteria.

**Why this priority**: This is the core MVP journey that delivers end-to-end value to a **Founder** and establishes structured intake, deterministic financial calculations, evidence provenance labeling, and locked rubric scoring.

**Independent Test**: Can be fully tested by submitting one valid structured **Idea Brief** and one invalid **Idea Brief** (e.g., short prose field, negative budget, or non-positive timeline), verifying that the invalid submission is rejected with field-specific validation feedback while the valid **Idea Brief** streams wave progress and outputs a locked **Score**, **Verdict**, financial model with **Assumption Ratio**, verified provenance labels, explicit URL-check disclosure, and CEO synthesis.

**Acceptance Scenarios**:

1. **Given** a **Founder** omits any required field, enters fewer than 20 characters in `Problem`, `Target Customer`, or `Monetization Model`, enters a negative budget, or enters a non-positive/non-integer month timeline, **When** the **Founder** attempts to start an evaluation, **Then** the system rejects the submission before evaluation begins and lists each failing field and rule.
2. **Given** a **Founder** submits a complete structured **Idea Brief**, **When** the evaluation runs, **Then** technical feasibility (CTO) and market/competitor analysis (CMO) run concurrently first, financial modeling (CFO) runs next using their structured figures, and live wave progress updates appear as each stage finishes.
3. **Given** specialist **Board** roles emit factual and numeric **Claims**, **When** the final report is assembled, **Then** every **Claim** is tagged as `Sourced`, `Computed`, or **Assumption** with a confidence level (`High`, `Medium`, or `Low`), any `Sourced` **Claim** citing a URL absent from the run's retrieved search ledger is automatically downgraded to **Assumption**, and the report explicitly discloses that URL checks verify source URL existence in retrieved results rather than semantic support.
4. **Given** financial inputs are assembled for the CFO model, **When** financial projections (burn rate, runway, LTV:CAC, break-even, and best/base/worst sensitivity scenarios) are generated, **Then** every numeric metric is computed via fixed deterministic formulas with input provenance recorded and an explicit **Assumption Ratio** displayed prominently.
5. **Given** the Neutral Judge scores all four rubric dimensions, **When** the final **Verdict** is produced, **Then** a single weighted 0–100 **Score** is calculated deterministically, mapped to `GO` (`>= 70.0`), `PIVOT` (`45.0–69.9`, i.e., `45.0 <= Score < 70.0`), or `KILL` (`< 45.0`), and the CEO writes the executive synthesis and concrete unblock or kill criteria without altering the locked **Score** or **Verdict**.

---

### User Story 2 - Adversarial Critic Audit, Scoped Veto, and Single Debate Round (Priority: P2)

After Wave 1 and Wave 2 complete, the Critic audits CTO, CMO, and CFO outputs for cross-functional contradictions, unsupported **Claims**, and severe flaws. When the Critic identifies a high-severity challenge or raises a **Veto** backed by a categorized **Blocker**, the system runs exactly one targeted **Debate Round** so challenged roles can defend or update their **Claims** (including re-running financial calculations whenever CFO is challenged or upstream numbers change), after which the Critic marks each **Veto** as `Resolved` or `Standing`, constraining the final **Verdict** if any **Veto** remains `Standing`.

**Why this priority**: Adversarial friction and scoped veto enforcement are the central differentiation over a single agreeable assistant and prevent unchecked optimism on flawed concepts.

**Independent Test**: Can be fully tested using three **Idea Brief** cases: (a) a clean concept with no high-severity challenges or **Vetoes** that skips the **Debate Round**, (b) a concept where Critic challenges CTO/CMO or CFO and the **Veto** is resolved after one **Debate Round**, and (c) a concept with an unresolved **Blocker** whose `Standing` **Veto** caps a ≥ 70 **Score** from `GO` to `PIVOT` (or `KILL` for fatal **Blockers**).

**Acceptance Scenarios**:

1. **Given** the Critic finds no open **Veto** and no high-severity challenge, **When** Wave 3 completes, **Then** the system skips the **Debate Round** (`0` debate rounds) and routes directly to the Neutral Judge.
2. **Given** the Critic identifies a categorized **Blocker** (`Negative Unit Economics`, `Entrenched Free Incumbent`, `Unjustified Critical Assumption`, or `Technical Infeasibility`), **When** the Critic raises a **Veto**, **Then** the system initiates one targeted **Debate Round** (`max_rounds = 1`) where challenged CTO and CMO roles respond concurrently.
3. **Given** a **Debate Round** is active and either the Critic directly challenged the CFO OR CTO/CMO rebuttals changed numeric inputs (such as build cost, infrastructure cost, pricing, or acquisition cost), **When** CTO/CMO rebuttals finish, **Then** the CFO re-executes deterministic financial calculations and submits its rebuttal before Critic re-evaluation.
4. **Given** the Critic only finds reasonable proxied **Assumptions** (backed by a stated rationale or benchmark), **When** Wave 3 runs, **Then** those **Assumptions** do not trigger an `Unjustified Critical Assumption` **Veto**.
5. **Given** one or more **Vetoes** remain `Standing` after Critic re-evaluation, **When** the final **Verdict** is resolved, **Then** `Negative Unit Economics` forces `KILL` only if unit economics remain negative even in the best-case scenario and none of the inputs driving that metric were system-defaulted (otherwise it caps `GO` at `PIVOT` and lists the defaulted inputs to validate), `Technical Infeasibility` forces `KILL` only if the Neutral Judge's Technical Feasibility sub-score is <= 25, and any other `Standing` **Veto** caps `GO` at `PIVOT`; the report displays a clear **Veto**-capped notice, and the CEO lists concrete unblock or kill criteria needed to lift the **Veto**.

---

### User Story 3 - Graceful Grounding Degradation Under Search Failure (Priority: P3)

When external market or technical lookup fails, times out, or returns zero results during an evaluation, the system retries once, attempts a fallback lookup source, and if still unavailable completes the evaluation smoothly without crashing while clearly communicating reduced evidence reliability to the **Founder**.

**Why this priority**: Live academic demonstrations and real-world runs on zero-budget external search services frequently encounter transient outages or empty queries; silent crashes or disguised ungrounded claims destroy trust.

**Independent Test**: Can be fully tested by simulating primary and fallback search failures during an evaluation run and verifying that the run finishes within its time budget, marks all affected **Claims** as low-confidence **Assumptions**, logs the degraded lookup state, and displays a prominent **"Degraded Grounding"** warning banner.

**Acceptance Scenarios**:

1. **Given** primary external search fails or returns zero results during Wave 1, **When** the role retries once and fallback search succeeds, **Then** retrieved results populate the run's search ledger normally and the run continues without degradation.
2. **Given** both primary and fallback external search fail or return zero results, **When** the affected role continues evaluation, **Then** the evaluation does not crash, all affected **Claims** are marked as **Assumptions** with `Low` confidence, the degraded lookup is recorded, and the final report displays a prominent **"Degraded Grounding"** warning banner.

---

### User Story 4 - Fair Blind Comparative Demo on Five Unseen Ideas (Priority: P4)

A batch runner executes a curated suite of five original, unseen **Idea Briefs** through both the **Board** and a single-pass baseline that receives identical retrieved search information, identical structured output rules, and identical URL-existence validation. Both outputs are rendered through the exact same report template with system-identifying labels removed and `System A`/`System B` assignment randomized independently per idea, accompanied by a separate reveal key and blind-scoring sheet so reviewers outside the development team score all four observable criteria before seeing the reveal key. A read-only comparison summary view in the interface is treated as the lowest-priority task.

**Why this priority**: Provides an honest, contamination-free, apples-to-apples way to demonstrate why multi-role isolation and tool boundaries improve quality over a single well-crafted prompt.

**Independent Test**: Can be fully tested by executing the 5-unseen-idea batch runner, confirming both systems receive identical retrieved search snippets, pass through the same URL-existence check, render through the identical label-stripped report template with per-idea randomized `System A`/`System B` labels, output a separate reveal key and blind-scoring sheet for external reviewers, and frame the findings explicitly as a qualitative demonstration.

**Acceptance Scenarios**:

1. **Given** the 5 original, unseen **Idea Briefs** (strong niche B2B SaaS, crowded consumer app vs. free incumbents, broken unit economics, under-specified assumption-heavy concept, and high-infrastructure technical concept), **When** the comparative demo runs, **Then** both the **Board** and single-pass baseline evaluate the same briefs using identical retrieved search snippets, identical structured output requirements, and the same URL-existence gatekeeper.
2. **Given** paired outputs from both systems are generated, **When** exported for external blind review, **Then** both outputs render through the identical report template with all system-identifying labels stripped, `System A`/`System B` assignment is randomized per idea, the reveal key is stored separately so reviewers outside the development team see it only after submitting blind scores across all four observable criteria (downgraded unverified URLs, financial arithmetic errors, cross-functional contradictions surfaced, and concrete unblock/kill criteria), and the summary report explicitly labels the exercise as a structured demonstration rather than statistical proof.

---

### Edge Cases

- **Invalid or incomplete intake submission**: Rejected before any **Board** role runs, listing each missing or invalid **Idea Brief** field (including prose under 20 characters, negative USD budget, or non-positive/non-integer month timeline); a `$0` USD budget is explicitly accepted.
- **Direct CFO challenge without CTO/CMO challenge**: During a **Debate Round**, if only the CFO was challenged by the Critic, CTO and CMO do not re-run while the CFO still executes its rebuttal and recomputation before Critic re-evaluation.
- **Upstream numeric revision during debate**: If CTO or CMO revises cost, pricing, or acquisition figures during a **Debate Round**, the CFO recomputes financial projections before Critic re-evaluation so the Critic never judges stale financial outputs.
- **High numeric Score with Standing Veto**: If the Neutral Judge awards a weighted **Score** ≥ 70 while a Critic **Veto** remains `Standing`, the **Verdict** MUST NOT be `GO` — it is forced to `KILL` only when `Negative Unit Economics` stays negative even in the best-case scenario (with no defaulted inputs driving that metric) or `Technical Infeasibility` has a Neutral Judge Technical Feasibility sub-score <= 25, and otherwise capped at `PIVOT` — and MUST disclose the **Veto** cap.
- **Missing financial inputs & defaulted metrics**: When neither the **Idea Brief** nor Wave 1 research supplies a required financial input, the CFO applies documented business-type benchmark defaults (guarding against zero denominators), marks each defaulted input visibly in the interface, and prevents any metric relying on a defaulted input from forcing `KILL` on its own: when a `Standing` `Negative Unit Economics` **Veto** would otherwise force `KILL`, the **Verdict** is instead capped at `PIVOT` and the defaulted inputs to validate are listed. Defaulted inputs alone, without a `Standing` **Veto**, never cap the **Verdict**.
- **Fabricated or mismatched citation URL**: If any **Board** role attaches a URL to a `Sourced` **Claim** that does not exist verbatim in the current run's retrieved search ledger, the gatekeeper downgrades it to **Assumption** and increments the downgraded-citation count.
- **Proxied vs. unjustified Assumptions**: A reasonable **Assumption** citing a clear rationale or industry proxy does not trigger an `Unjustified Critical Assumption` **Blocker**; only material **Assumptions** lacking rationale qualify.
- **Zero-challenge clean run**: When the Critic identifies no **Veto** and no high-severity challenges, the **Debate Round** is skipped cleanly (`0` rounds) to preserve speed and quota.
- **Total search outage**: When both primary and fallback search fail, the evaluation still completes with a **"Degraded Grounding"** warning banner and low-confidence **Assumption** tags.
- **Repeat Neutral Judge evaluation**: Re-running the Neutral Judge on identical fixed **Idea Brief** and **Claim** fixtures yields consistent sub-scores without wide drift.
- **Runaway execution or slow stage**: Dedicated call and time headroom is reserved for the Neutral Judge and CEO so retries and debate cannot starve them. A timed-out core stage retries once via the fallback reasoning path within unreserved budget; if it still fails or overall limits are hit, the run halts with an **Incomplete Run** status showing completed stages and emits no **Score** or **Verdict**. If only the **Debate Round** times out or cannot fit in the remaining unreserved budget, open **Vetoes** stay `Standing`, evaluation proceeds to the Neutral Judge and CEO, and a **"Debate Not Completed"** warning is displayed.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST collect a structured one-page **Idea Brief** containing six required fields: **Business Type** (`B2B SaaS`, `Consumer App/SaaS`, `Marketplace`, `Developer Tool/API`, or `Other Digital`), `Problem` (≥ 20 characters), `Target Customer` (≥ 20 characters), `Monetization Model` (≥ 20 characters), `Rough Budget` (non-negative numeric value in USD, allowing `0`), and `Rough Timeline` (positive integer in months) for English-language digital/SaaS concepts.
- **FR-002**: System MUST reject any **Idea Brief** failing field presence, minimum length, non-negative USD budget, or positive integer month timeline validation at intake, displaying each failing field before starting an evaluation.
- **FR-003**: System MUST execute **Board** evaluation in deterministic waves: Wave 1 runs CTO (technical feasibility) and CMO (market and competitor research) concurrently; Wave 2 runs CFO using Wave 1's structured outputs; Wave 3 runs Critic auditing Wave 1 and Wave 2 outputs.
- **FR-004**: System MUST stream live wave-by-wave progress updates to the **Founder** as each **Board** stage completes rather than blocking until full completion.
- **FR-005**: System MUST compute all CFO financial metrics — burn rate, runway, LTV:CAC, break-even timeline, and best/base/worst sensitivity scenarios — using fixed deterministic financial formulas rather than free-form estimated calculations.
- **FR-006**: System MUST tag every financial input (`price`, customer acquisition cost, churn, monthly infrastructure cost, and build cost) with its provenance (`Sourced`, **Assumption**, or `Defaulted Assumption`), apply documented business-type benchmark defaults — including a dedicated documented default set for `Other Digital` alongside all four other business types, with safe non-zero guards — whenever an input is missing from both the **Idea Brief** and Wave 1 research, mark every defaulted input clearly in the interface, and compute and prominently display the resulting **Assumption Ratio**.
- **FR-007**: System MUST represent every discrete factual or numeric assertion from every **Board** role as a structured **Claim** labeled with its provenance (`Sourced`, `Computed`, or **Assumption**) and confidence (`High`, `Medium`, or `Low`).
- **FR-008**: System MUST validate every `Sourced` **Claim** and every `Sourced` CFO financial input against the exact list of URLs retrieved during the current evaluation run; any `Sourced` **Claim** or financial input whose URL is absent from that retrieved ledger MUST be automatically downgraded to **Assumption** with `Low` confidence (for financial inputs, before the **Assumption Ratio** is computed) and tallied in the run's downgraded-citation metric.
- **FR-009**: System MUST restrict `Computed` provenance exclusively to outputs produced by the deterministic financial model, tagged with their calculation reference.
- **FR-010**: System MUST explicitly state in Founder-facing views and documentation that citation verification confirms **URL existence in retrieved search results**, not semantic verification that the linked page supports the **Claim**.
- **FR-011**: System MUST handle failed, timed-out, or empty external search lookups by retrying once, attempting a fallback search source (retry and fallback attempts are tracked separately from the primary query cap; see FR-020), and — if still unavailable — completing the evaluation without crashing, marking affected **Claims** as low-confidence **Assumptions**, recording the degraded state, and showing a prominent **"Degraded Grounding"** warning banner.
- **FR-012**: System MUST permit the Critic to raise a **Veto** only when backed by at least one categorized **Blocker** from a fixed taxonomy: `Negative Unit Economics`, `Entrenched Free Incumbent`, `Unjustified Critical Assumption`, or `Technical Infeasibility`.
- **FR-013**: System MUST ensure reasonable proxied **Assumptions** (with a stated rationale or benchmark) do not trigger an `Unjustified Critical Assumption` **Veto**.
- **FR-014**: System MUST skip the **Debate Round** (`0` rounds) and route directly to scoring whenever the Critic raises no open **Veto** and no high-severity challenge.
- **FR-015**: System MUST execute at most one targeted **Debate Round** (`max_rounds = 1`) when triggered: challenged CTO and CMO roles respond concurrently; CFO MUST execute in the **Debate Round** whenever directly challenged by the Critic OR whenever CTO/CMO rebuttals change numeric inputs; Critic then re-evaluates and marks each **Veto** as `Resolved` or `Standing`.
- **FR-016**: System MUST use a dedicated Neutral Judge — separate from the CEO and specialist roles — to score four weighted dimensions on a 0–100 scale against a written 4-anchor rubric (`0–25 Broken`, `26–50 Weak`, `51–75 Viable with Gaps`, `76–100 Strong`): Market & Demand (30%), Unit Economics (25%), Technical Feasibility (20%), and Risk & Defensibility (25%).
- **FR-017**: System MUST deterministically aggregate the four rubric sub-scores into a single 0–100 **Score** mapped to a base **Verdict** (`GO` `>= 70.0`, `PIVOT` `45.0–69.9` i.e. `45.0 <= Score < 70.0`, `KILL` `< 45.0`).
- **FR-018**: System MUST enforce any `Standing` Critic **Veto** deterministically: `Negative Unit Economics` forces `KILL` only if unit economics remain negative even in the best-case scenario AND none of the inputs driving that negative metric were system-defaulted; `Technical Infeasibility` forces `KILL` only if the Neutral Judge's Technical Feasibility sub-score is <= 25; when a `Standing` `Negative Unit Economics` **Veto** cannot force `KILL` because a driving input was defaulted, the **Verdict** MUST instead be capped at `PIVOT` (`GO` becomes `PIVOT`; a base `PIVOT` or `KILL` is unchanged) while listing the defaulted input(s) the **Founder** must validate; defaulted inputs without a `Standing` **Veto** MUST NOT cap the **Verdict** on their own; all other `Standing` **Vetoes** (including `Entrenched Free Incumbent`, `Unjustified Critical Assumption`, and non-fatal cases) cap `GO` at `PIVOT`; `veto_capped` is set whenever `final_verdict != base_verdict`, and standing **Vetoes** plus any `defaulted_inputs_to_validate` MUST always be disclosed in the final output even when the base **Verdict** is already `PIVOT` or `KILL`.
- **FR-019**: System MUST pass the locked **Score** and final **Verdict** to the CEO role to produce an executive synthesis and concrete **Unblock or Kill Criteria** without allowing the CEO to modify the **Score** or **Verdict**.
- **FR-020**: System MUST enforce bounded per-run operational limits (at most 14 reasoning calls, at most 4 distinct primary (Tavily) search queries partitioned as at most 3 CMO and 1 CTO, where each primary query may be re-sent once and then sent once to the fallback source per FR-011 — retry and fallback attempts do not consume the primary quota but are tracked separately and capped at 4 each, at most 3 minutes total runtime, and `<= 40` seconds per stage) at $0.00 usage cost per run, reserving dedicated call and time budget for the Neutral Judge and CEO that retries and debate MUST NOT consume; a timed-out core stage retries once on the fallback path within unreserved budget before halting as an **Incomplete Run** with no **Score** or **Verdict**, whereas a timed-out or budget-excluded **Debate Round** preserves open **Vetoes** as `Standing`, proceeds to the Neutral Judge and CEO, and displays a **"Debate Not Completed"** warning.
- **FR-021**: System MUST provide an offline batch comparative demonstration runner covering 5 original, unseen **Idea Briefs** evaluated by both the **Board** and a single-pass baseline using identical retrieved search results, identical structured output rules, identical URL-existence validation, and the exact same report template with all system-identifying labels removed.
- **FR-022**: System MUST randomize `System A`/`System B` assignment independently per idea and save anonymized paired reports, a blind-scoring sheet (covering downgraded unverified URLs, financial arithmetic errors, cross-functional contradictions surfaced, and concrete unblock/kill criteria), and a separate reveal key so reviewers outside the development team see the key only after submitting scores, presenting findings explicitly as a structured comparative demonstration rather than statistical proof; an in-app read-only comparison summary view is optional and lowest priority.

### Key Entities

- **Founder**: Pre-code early-stage creator submitting an **Idea Brief** to stress-test a concept before building.
- **Idea Brief**: Immutable structured one-page intake record containing business type (`B2B SaaS`, `Consumer App/SaaS`, `Marketplace`, `Developer Tool/API`, or `Other Digital`), problem statement, target customer, monetization model, non-negative rough budget in USD, and positive integer rough timeline in months.
- **Board**: Six-role evaluation panel consisting of CTO, CMO, CFO, Critic, Neutral Judge, and CEO.
- **Claim**: Discrete factual or numeric assertion carrying statement text, provenance (`Sourced`, `Computed`, or **Assumption**), optional verified source URL or calculation reference, and confidence (`High`, `Medium`, or `Low`).
- **Financial Model**: Deterministic set of financial projections (burn rate, runway, LTV:CAC, break-even timeline, best/base/worst scenarios), input provenance records, and computed **Assumption Ratio**.
- **Blocker**: Categorized severe flaw (`Negative Unit Economics`, `Entrenched Free Incumbent`, `Unjustified Critical Assumption`, or `Technical Infeasibility`) justifying a **Veto**.
- **Veto**: Formal Critic hold tied to one or more **Blockers** with lifecycle status `Open`, `Resolved`, or `Standing`, capable of capping the final **Verdict**.
- **Debate Round**: Single bounded rebuttal cycle (`max_rounds = 1`) linking challenged specialist roles, conditional CFO recomputation/rebuttal, and Critic re-evaluation.
- **Rubric Evaluation**: Neutral Judge output containing four 0–100 weighted dimension sub-scores and written rubric justifications.
- **Score & Verdict**: Deterministically computed 0–100 **Score**, base **Verdict**, **Veto**-capped final **Verdict** (`GO`, `PIVOT`, or `KILL`), CEO executive narrative, and concrete unblock/kill criteria.
- **Comparative Demo Run**: Offline batch artifact bundle containing 5 unseen **Idea Briefs**, paired label-stripped `System A`/`System B` reports rendered through one shared template (with per-idea randomized assignment), a separate reveal key for post-scoring unblinding by external reviewers, and blind-scoring records across four observable criteria.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: **Founders** can submit a complete structured **Idea Brief** and receive a complete **Board** report and **Verdict** in under 3 minutes end-to-end, observing progressive wave updates roughly every 15–30 seconds.
- **SC-002**: 100% of invalid or incomplete **Idea Brief** submissions (missing fields, prose under 20 characters, negative USD budget, or non-positive/non-integer month timeline) are blocked at intake with field-specific feedback before evaluation starts, while valid `$0` USD budget briefs are accepted.
- **SC-003**: 100% of `Sourced` **Claims** in every generated report reference a URL retrieved during that exact run (0 unverified URLs remain labeled `Sourced`), and 100% of reports prominently display the URL-existence-not-support disclosure.
- **SC-004**: 100% of generated financial models produce arithmetically exact burn rate, runway, LTV:CAC, break-even, and sensitivity outputs matching deterministic formulas (0 arithmetic errors) and display an explicit **Assumption Ratio**.
- **SC-005**: 100% of evaluations ending with at least one `Standing` **Veto** enforce the verdict cap (`GO` is never emitted while any **Veto** stands) and include concrete unblock or kill criteria.
- **SC-006**: 100% of simulated search-failure runs complete cleanly without crashing, label affected **Claims** as low-confidence **Assumptions**, and display the **"Degraded Grounding"** warning banner.
- **SC-007**: Repeat evaluations of fixed **Idea Brief** and **Claim** fixtures by the Neutral Judge remain consistent within ±3 points per 0–100 sub-score across consecutive runs.
- **SC-008**: All 5 original, unseen **Idea Briefs** complete offline batch comparative runs against the parity single-pass baseline at $0.00 usage cost, exporting label-stripped identical-template `System A`/`System B` reports (randomized per idea), a separate reveal key, and a blind-scoring sheet completed by reviewers outside the development team before unblinding, framed explicitly as a structured demonstration.

## Assumptions

- Target audience for the MVP is pre-code early-stage **Founders** evaluating English-language, global digital/SaaS startup concepts.
- The system operates within a zero-budget constraint for a 3-developer, 3-day academic capstone delivery; evaluation sessions are ephemeral with no user authentication, personal accounts, or persistent run history.
- Explicitly out of MVP scope: full-page web scraping, arbitrary user/model code execution, multi-turn post-verdict chat, custom PDF export styling, and Arabic/MENA market localization.
- External search and reasoning services are validated via an operational smoke test on Day 1 and before live demonstrations.
- The 5-unseen-idea side-by-side evaluation is designed and presented as an honest, blind-scored structured demonstration rather than a statistically significant benchmark.

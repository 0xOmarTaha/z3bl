# Idea Evaluation Board

A multi-role advisory system that stress-tests early-stage startup concepts for pre-code founders through independent specialist analysis, structured challenge, and deterministic scoring.

## Language

**Founder**:
A pre-code, early-stage user who submits an **Idea Brief** to evaluate a business concept before investing engineering effort.
_Avoid_: User, client, entrepreneur

**Idea Brief**:
A structured one-page summary of a startup concept (business type, problem, target customer, monetization model, rough budget, and timeline) submitted by a **Founder** for evaluation.
_Avoid_: Prompt, pitch, input

**Board**:
The panel of distinct specialist roles (CTO, CMO, CFO, Critic, Neutral Judge, and CEO) that evaluates an **Idea Brief** through parallel analysis, adversarial review, and synthesis.
_Avoid_: Crew, swarm, team

**Claim**:
A discrete factual or numeric assertion produced by a **Board** role, tagged with its evidence provenance (`Sourced`, `Computed`, or **Assumption**).
_Avoid_: Fact, point, assertion

**Assumption**:
A **Claim** backed by neither a retrieved external source nor a deterministic calculation; an **Assumption** is *unjustified* when it lacks a stated proxy or rationale, and *critical* when changing it would materially alter the **Verdict**.
_Avoid_: Guess, estimate, hypothesis

**Blocker**:
A severe, categorized flaw identified by the Critic — such as negative unit economics, an entrenched free incumbent, technical infeasibility, or an unjustified critical **Assumption** — that prevents a `GO` **Verdict**.
_Avoid_: Issue, warning, risk

**Veto**:
A formal hold raised by the Critic on the basis of at least one **Blocker**; if still standing after the **Debate Round**, it caps the final **Verdict** (`GO` capped at `PIVOT`, or `KILL` for fatal **Blockers**).
_Avoid_: Rejection, override, block

**Debate Round**:
A single targeted rebuttal cycle triggered only when the Critic raises a **Veto** or high-severity challenge, in which challenged roles defend or revise their **Claims** and the Critic re-evaluates whether each **Veto** is resolved or standing.
_Avoid_: Discussion, chat loop, iteration

**Score**:
A single 0–100 numeric rating calculated deterministically from weighted sub-scores assigned by a neutral judge against a written rubric.
_Avoid_: Rating, grade, rank

**Verdict**:
The final recommendation (`GO`, `PIVOT`, or `KILL`) derived from the **Score** and constrained by any standing **Veto**, accompanied by concrete unblock or kill criteria.
_Avoid_: Decision, result, outcome

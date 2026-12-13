# Neutral judge rubric scoring with a deterministic weighted score and scoped Critic veto

A dedicated Neutral Judge node (separate from the CEO, running at `temperature = 0` and checked via repeat-run consistency) scores four dimensions against a written 4-anchor rubric: Market & Demand (30%), Unit Economics (25%), Technical Feasibility (20%), and Risk & Defensibility (25%). Python combines those sub-scores into a single 0–100 Score mapped to `GO` (≥ 70), `PIVOT` (45–69), or `KILL` (< 45). The Critic holds a scoped Veto triggered only by typed Blockers (including unjustified critical assumptions, not reasonable proxied assumptions); if a Veto still stands after the Debate Round, it caps `GO` to `PIVOT` (or `KILL` for fatal Blockers), and the CEO then synthesizes the narrative trade-offs and concrete unblock/kill criteria around the locked Score and Verdict.

## Considered Options
- **Dual scores (CEO score + Critic score):** Rejected because conflicting headline scores confuse the Founder.
- **Self-scoring specialists or CEO-assigned scores:** Rejected because specialists and narrative synthesizers anchor on their own framing rather than a shared rubric.
- **Unconditional Critic veto forcing `KILL`:** Rejected because adversarially prompted LLMs over-trigger vetoes.
- **Advisory-only Critic (no veto):** Rejected because it weakens the adversarial friction that justifies a multi-agent design over a single prompt.

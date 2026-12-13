# Wave-based parallelism instead of full parallel or peer-to-peer chat

We run CTO and CMO simultaneously in Wave 1, run CFO in Wave 2 using their typed outputs, and run Critic in Wave 3. If Critic raises a Veto or high-severity challenge, a single fixed Debate Round (`max_rounds = 1`) runs challenged CTO/CMO nodes in parallel, then runs CFO whenever CFO was directly challenged or CTO/CMO updated numeric inputs, followed by Critic re-evaluation. This delivers real concurrent execution without forcing the CFO to invent conflicting assumptions or burning free-tier rate limits on open-ended peer chatter.

## Considered Options
- **Full parallel Wave 1 (CTO + CMO + CFO together):** Rejected because CFO unit economics depend on CTO cost and CMO CAC/pricing; running CFO blind guarantees contradictory assumptions before debate starts.
- **Debate routing that skips CFO unless CTO/CMO change numbers:** Rejected because the Critic must be able to challenge CFO assumptions, sensitivity ranges, or interpretations directly.
- **Free-form peer-to-peer chat:** Rejected as non-deterministic, hard to debug in a 3-day sprint, and prone to 429 rate-limit failures on zero-budget APIs.

# Deterministic CFO financial engine and URL-provenance citation gatekeeper

The CFO runs pre-built Python financial formulas (burn rate, runway, LTV:CAC, break-even, sensitivity) instead of executing arbitrary LLM-generated code, and every agent outputs typed `Claim` objects validated against an allowlist of URLs returned by search tools in the current run. Any `Sourced` claim whose URL does not exist in the run's search ledger is automatically downgraded to `Assumption` in code; we explicitly document that this gatekeeper verifies **URL existence/provenance in retrieved results**, not semantic entailment that the page supports the claim.

## Considered Options
- **Arbitrary LLM-generated Python `exec()` sandbox:** Rejected as unsafe and brittle to harden within a 3-day college deadline.
- **Prompt-only `[Source]` / `[Assumption]` tags:** Rejected because LLMs routinely fabricate URLs or bury guesses in prose.
- **Full NLI/page-scraping entailment verification:** Postponed due to free-tier scraping limits (e.g., Firecrawl's 10 RPM / 2-browser cap) and 3-day schedule constraints.

# Zero-budget NVIDIA Nemotron 3 Ultra stack with per-node reasoning budgets and hard run caps

We run `nvidia/nemotron-3-ultra-550b-a55b` on NVIDIA NIM (`https://integrate.api.nvidia.com/v1`) as the primary model with `chat_template_kwargs` toggling `enable_thinking: false` for fast extraction/query generation and budgeted reasoning (`1024–2048` tokens) for analytical nodes. To survive zero-budget rate limits during a live demo, we enforce a concurrency cap of 2 with backoff, hard per-run caps (≤ 14 LLM calls, ≤ 4 Tavily searches, ≤ 180s total timeout / 40s per node), `gemini-3.8-flash` (Google AI Studio free tier) as secondary fallback, OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` strictly as emergency fallback (50 RPD cap), and DuckDuckGo/Serper as search fallback — all verified via a Day-1 provider smoke test.

## Considered Options
- **OpenRouter `:free` as primary:** Rejected because the $0 tier caps at 50 requests/day, which exhausts in ~4 runs during development.
- **Groq free tier as primary:** Rejected because its ~8,000 TPM cap is too tight for long search-grounded prompts.
- **Single provider with no fallback or concurrency cap:** Rejected because free-tier dynamic rate limits frequently return `429` on bursty multi-agent waves.

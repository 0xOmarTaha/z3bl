"""Runtime configuration, model identifiers, and hard run-cap constants."""

from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict

# Endpoints & model identifiers (Constitution Principle V & ADR-0004)
NIM_BASE_URL = "https://integrate.api.nvidia.com/v1"
PRIMARY_MODEL_ID = "nvidia/nemotron-3-ultra-550b-a55b"
NIM_FALLBACK_MODEL_ID = "qwen/qwen4-35b-a3b"
SECONDARY_MODEL_ID = "gemini-3.8-flash"
GEMINI_FALLBACK_MODEL_ID = "gemini-3.5-flash-lite"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
EMERGENCY_MODEL_ID = "nvidia/nemotron-3-ultra-550b-a55b:free"
SERPER_API_URL = "https://google.serper.dev/search"

# Per-node NVIDIA NIM chat_template_kwargs presets
# Default analytical presets use enable_thinking=False because free-tier NIM (~10-20 tok/s)
# exceeds the 40s node / 180s total caps when generating 1024-2048 thinking tokens.
FAST_EXTRACT_KWARGS: dict[str, object] = {"enable_thinking": False}
STANDARD_REASONING_KWARGS: dict[str, object] = {"enable_thinking": False}
CRITIC_REASONING_KWARGS: dict[str, object] = {"enable_thinking": False}
SMOKE_REASONING_KWARGS: dict[str, object] = {
    "enable_thinking": True,
    "reasoning_budget": 256,
}

# Hard per-run operational caps (FR-020)
MAX_LLM_CALLS = 14
MAX_PRIMARY_SEARCHES = 4
MAX_CMO_SEARCHES = 3
MAX_CTO_SEARCHES = 1
MAX_SEARCH_RETRIES = 4
MAX_FALLBACK_SEARCHES = 4
MAX_TOTAL_RUNTIME_SECONDS = 180.0
MAX_NODE_TIMEOUT_SECONDS = 40.0
MAX_CONCURRENT_LLM_CALLS = 2
RESERVED_JUDGE_CEO_CALLS = 2
RESERVED_JUDGE_CEO_SECONDS = 60.0
MIN_DEBATE_TIME_HEADROOM_SECONDS = 30.0
MAX_DEBATE_ROUNDS = 1

# Mandatory Founder-facing URL-existence disclosure (FR-010)
URL_CHECK_DISCLOSURE = (
    "Citation check verifies that cited URLs appeared in retrieved search results "
    "for this run; it does not verify that the linked page semantically supports the claim."
)


class Settings(BaseModel):
    """Runtime settings loaded from environment variables."""

    model_config = ConfigDict(frozen=True)

    nvidia_api_key: str = ""
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    tavily_api_key: str = ""
    serper_api_key: str = ""
    degrade_search_test: bool = False
    nim_model: str = ""
    nim_fallback_model: str = ""
    gemini_model: str = ""
    gemini_fallback_model: str = ""
    openrouter_model: str = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load environment variables from .env (if present) and return Settings."""
    load_dotenv(override=False)
    return Settings(
        nvidia_api_key=os.getenv("NVIDIA_API_KEY", "").strip(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY", "").strip(),
        tavily_api_key=os.getenv("TAVILY_API_KEY", "").strip(),
        serper_api_key=os.getenv("SERPER_API_KEY", "").strip(),
        degrade_search_test=os.getenv("DEGRADE_SEARCH_TEST", "false").strip().lower()
        in {"1", "true", "yes", "on"},
        nim_model=os.getenv("NIM_MODEL", "").strip(),
        nim_fallback_model=os.getenv("NIM_FALLBACK_MODEL", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "").strip(),
        gemini_fallback_model=os.getenv("GEMINI_FALLBACK_MODEL", "").strip(),
        openrouter_model=os.getenv("OPENROUTER_MODEL", "").strip(),
    )

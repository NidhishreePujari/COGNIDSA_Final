"""Load environment variables (the .env file) and expose simple settings."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Look for the .env file next to this project folder.
ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(ENV_PATH)


class Settings:
    """Tiny settings object pulled from the environment."""

    def __init__(self) -> None:
        self.llm_provider = os.getenv("LLM_PROVIDER", "openrouter")
        self.llm_model = os.getenv("LLM_MODEL", "nvidia/nemotron-3.5-lightning:free")
        self.openrouter_api_key = os.getenv("OPENROUTER_API_KEY", "")
        # Cheap model used by the 0th (guardrail) node.
        self.guardrail_model = os.getenv("GUARDRAIL_MODEL", "") or self.llm_model
        # Output lifecycle: cap how many rendered HTML files we keep in output/
        # and how long an artifact may live before it is cleaned up.
        self.output_max_files = int(os.getenv("OUTPUT_MAX_FILES", "10"))
        self.output_ttl_hours = int(os.getenv("OUTPUT_TTL_HOURS", "24"))

        # Dedicated low-latency LLM configuration for State-Wise Help Chat tutor responses
        self.groq_api_key = os.getenv("GROQ_API_KEY", "")
        self.groq_model = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")
        self.tutor_llm_provider = os.getenv(
            "TUTOR_LLM_PROVIDER",
            "groq" if self.groq_api_key else "openrouter"
        )
        self.tutor_model = os.getenv(
            "TUTOR_MODEL",
            self.groq_model if self.groq_api_key else "google/gemma-4-31b-it:free"
        )
        # Dedicated context-aware structured misconception classifier model
        self.classifier_model = os.getenv(
            "CLASSIFIER_MODEL",
            self.groq_model if self.groq_api_key else "nvidia/nemotron-3.5-lightning:free"
        )
        self.fallback_model = os.getenv("LLM_MODEL", "nvidia/nemotron-3.5-lightning:free")

    @property
    def is_openrouter_configured(self) -> bool:
        return bool(self.openrouter_api_key)

    @property
    def is_groq_configured(self) -> bool:
        return bool(self.groq_api_key)


settings = Settings()

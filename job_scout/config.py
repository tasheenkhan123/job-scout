"""All settings in one place, read from environment variables (and the .env file)."""

import os

from dotenv import load_dotenv

# Copies the KEY=value lines from .env into os.environ.
# Variables already set in the real environment win over the file.
load_dotenv()

# Which provider to talk to. All three must be set; see .env.example for the options.
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")

# The provider's rate limits, so we can pace ourselves instead of hitting them.
# Defaults are Groq's free tier for openai/gpt-oss-120b (read from its x-ratelimit-* headers).
LLM_MAX_REQUESTS_PER_MIN = int(os.getenv("LLM_MAX_REQUESTS_PER_MIN", "30"))
LLM_MAX_TOKENS_PER_MIN = int(os.getenv("LLM_MAX_TOKENS_PER_MIN", "8000"))
LLM_MAX_ATTEMPTS = int(os.getenv("LLM_MAX_ATTEMPTS", "6"))  # 1 try + 5 retries

# Where the SQLite database file lives (gitignored: *.db).
DB_PATH = os.getenv("DB_PATH", "data/job_scout.db")

# Where Chroma (the vector database) saves its files (gitignored: data/).
CHROMA_PATH = os.getenv("CHROMA_PATH", "data/chroma")


def check_llm_settings() -> None:
    """Fail early with a clear message instead of a confusing error deep inside the library."""
    missing = [
        name
        for name, value in [("LLM_BASE_URL", LLM_BASE_URL), ("LLM_API_KEY", LLM_API_KEY), ("LLM_MODEL", LLM_MODEL)]
        if not value or value == "your-key-here" or value.startswith("<")
    ]
    if missing:
        raise SystemExit(
            f"Missing settings: {', '.join(missing)}. Copy .env.example to .env and fill them in."
        )

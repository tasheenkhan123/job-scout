"""The one place that talks to the LLM. Everything else calls `ask()`.

We use the `openai` library, but NOT necessarily OpenAI's servers: Groq, Gemini and
Ollama all accept the same request format, so `LLM_BASE_URL` in .env decides who
answers. Swapping provider is a settings change; swapping the library touches only
this file.
"""

from functools import lru_cache

from openai import OpenAI

from job_scout import config


@lru_cache(maxsize=1)
def _client() -> OpenAI:
    """Create the client once, on first use, and reuse it (it keeps a connection pool).

    Created lazily (not at import time) so a missing setting gives our clear error
    message from `check_llm_settings()` instead of a library error.
    """
    config.check_llm_settings()
    return OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY)


def ask(prompt: str, system: str | None = None, max_tokens: int = 4000) -> str:
    """Send one prompt and return the model's text reply."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    response = _client().chat.completions.create(
        model=config.LLM_MODEL,
        messages=messages,
        max_tokens=max_tokens,
    )

    choice = response.choices[0]
    # Always check *why* the model stopped before trusting the content.
    if choice.finish_reason == "length":
        raise RuntimeError("Reply was cut off: raise max_tokens.")
    if choice.finish_reason == "content_filter":
        raise RuntimeError("The provider blocked this request or reply.")

    return choice.message.content or ""

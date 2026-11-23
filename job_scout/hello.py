"""Phase 0 smoke test: prove the whole chain works (venv -> .env -> library -> API -> reply).

Run from the project root (inside WSL) with:  python -m job_scout.hello
"""

import openai

from job_scout import config
from job_scout.llm import ask


def main() -> None:
    print(f"Asking {config.LLM_MODEL or '(no model set)'} at {config.LLM_BASE_URL or '(no URL set)'}...")
    try:
        reply = ask("In one sentence, what is a good way to find small tech companies in a city?")
    except openai.AuthenticationError:
        raise SystemExit("The API key was rejected. Check LLM_API_KEY in .env.")
    except openai.NotFoundError:
        raise SystemExit("Model or URL not found. Check LLM_MODEL and LLM_BASE_URL in .env.")
    except openai.RateLimitError:
        raise SystemExit("Rate limit hit (free-tier cap). Wait a minute and try again.")
    except openai.APIConnectionError:
        raise SystemExit("Could not reach the API. Check your internet connection and LLM_BASE_URL.")
    print(reply)


if __name__ == "__main__":
    main()

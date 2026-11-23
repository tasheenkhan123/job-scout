# Handoff: Phase 0: Setup and stack decisions

**Date:** 2026-11-23
**Status:** done

## What was built
- `job_scout/config.py`: loads `.env` into settings (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`); `check_llm_settings()` fails early with a clear message.
- `job_scout/llm.py`: the ONLY file that talks to an LLM. `ask(prompt, system=None, max_tokens=4000) -> str`. Uses the `openai` library against any OpenAI-compatible provider; client created lazily; checks `finish_reason` (`length`, `content_filter`).
- `job_scout/hello.py`: smoke test; turns auth / not-found / rate-limit / connection errors into readable messages.
- `requirements.txt` (pinned: `openai==3.57.0`, `python-dotenv==1.2.4`), `.env.example` (Groq / Gemini / Ollama blocks).
- Verified: `hello` got a real reply from Groq `openai/gpt-oss-120b`.

## Decisions made (and why)
| Decision | Chosen | Why | Alternatives considered |
|---|---|---|---|
| Language | Python | Scraping/AI ecosystem, Pydantic | TypeScript |
| LLM access | `openai` lib + OpenAI-compatible endpoints | Provider is a `.env` change; I write loops myself | Provider SDKs, LangChain, LangGraph, LiteLLM |
| Provider | Groq free tier (`openai/gpt-oss-120b`) | Zero budget; ~1,000 req/day, no billing | Gemini free (~20/day on Flash, Nov 2026), Anthropic (paid), OpenRouter (50/day) |
| Upgrade path | Gemini paid key via AI Pro's $10/month Cloud credits | Better models, still free; set a spend cap first | — |
| Embeddings (Phase 2a) | Ollama locally (planned) | Free, unlimited, private; small models run on CPU | Gemini embeddings via credits |
| Database / vectors | SQLite / Chroma (planned) | Single-user local tool, no servers | Postgres + pgvector, FAISS |
| Interface | CLI now, Streamlit in Phase 3 | Fast to build; core logic separate from UI | — |
| Runtime | Python 3.12 in **WSL2 Ubuntu**; code stays in the Windows folder | Smart App Control blocks unsigned native libraries on Windows | Turn SAC off (can't easily re-enable), move repo into Linux |

## How to run it
Python runs inside WSL; the venv lives in Linux at `~/.venvs/job-scout`. From PowerShell:
```
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -m job_scout.hello
```
Install/update packages:
```
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -m pip install -r requirements.txt
```
Settings: copy `.env.example` to `.env` and fill in the Groq block (key from console.groq.com/keys).

## Known issues / shortcuts taken
- **Never run Python from Windows** for this project: Smart App Control blocks `pydantic_core` and other unsigned native packages. Always use the WSL venv.
- Ubuntu's apt sources were switched to `https://` because this network blocks plain HTTP to archive.ubuntu.com (backup: `/root/ubuntu.sources.bak-http`).
- Repo lives in OneDrive. Fine for now; if git/sync conflicts or slowness appear, move it to `~/job-scout` in Linux.
- No retries or throttling yet in `llm.py`: Groq free tier is ~30 req/min. Must be added before bulk calls (Phase 2).
- Free-tier limits were taken from third-party trackers (Nov 2026); check the Groq console for real numbers.

## Notes for the next phase
- Phase 1 (company finder) needs the SQLite schema + `Company` model; add packages to `requirements.txt` with pinned versions and install them in the WSL venv.
- Call the LLM only through `llm.ask()`; extend `llm.py` if new features (JSON output, tools) are needed.
- `chromadb`, `typer`, `streamlit` were confirmed to resolve on Python 3.14; WSL has 3.12, so re-check at install time.
- She found Q5 (rate limits) hard; it gets built in Phase 2, so explain it there with the real code.

## Concepts learned this phase
- Virtual environment: isolated folder of packages per project (not for secrets).
- `.env` / environment variables: secrets and settings outside code; `.env` gitignored, `.env.example` committed.
- API key: password + ID; if leaked, rotate it (git history keeps deleted files).
- OpenAI-compatible API: shared request format; one library, many providers.
- Native extension / code signing / Smart App Control; WSL2; root/sudo; apt.
- Rate limits, throttling, retry with exponential backoff.
- Debugging by changing one variable at a time.

# Learning Notes: Job Scout

My own interview notes. Updated every session.

## Project pitch (fill in by the end)
_What it does, who it's for, the tech stack, in 3–4 sentences._

## Key decisions
| Decision | What I chose | Why | Alternatives |
|---|---|---|---|
| Language | Python | Best scraping/AI libraries; Pydantic for typed schemas; what AI interviews expect | TypeScript (one language end to end, Zod instead of Pydantic) |
| LLM access | Plain SDK: the `openai` library against any **OpenAI-compatible** API | I see every request; I'll write the agent loop myself in Phase 2b; provider is a `.env` setting | LangChain (hides what happens), LangGraph (overkill now), LiteLLM (wraps 100+ providers, extra dependency), each provider's own SDK |
| LLM provider | Groq free tier (`openai/gpt-oss-120b`) now; Gemini paid key via AI Pro's $10/month Cloud credits as upgrade; Ollama locally for embeddings | Budget is zero. Groq: ~1,000 free requests/day, no billing setup. Gemini's free tier fell to ~20/day on Flash (Nov 2026), and AI Pro quota only applies inside the AI Studio website | Anthropic (paid only), OpenRouter (50/day free), Mistral (unclear terms) |
| Database | SQLite | One file, no server, built into Python; fits a single-user local tool | Postgres (multi-user, pgvector), but needs a server |
| Vector store | Chroma | Runs in-process, saves to a folder, metadata filters built in | pgvector (only with Postgres), FAISS (fast index, but no storage/metadata) |
| Interface | CLI now, Streamlit in Phase 3 | CLI is fastest to build; the review screen needs a UI. Core logic stays separate from both | CLI only, Streamlit only, a web framework |
| Dependencies | `venv` + `pip` + pinned `requirements.txt` | Built in, every step visible | `uv` (faster, lockfile), Poetry |
| LLM wrapper | All calls go through `job_scout/llm.py` | Rest of the code never imports the SDK, so swapping models or providers touches one file | Calling the SDK everywhere |

## Concepts and terms
### Working with Claude
- **Context window:** everything the model can "see" at once: the chat, the files it has read, tool outputs. Bigger context means more cost, and answers get worse once it's very full.
- **Handoff doc:** a short file summarising what a session built and decided, so a fresh session can continue without the whole old conversation.
- **Compaction (`/compact`):** Claude summarises the current conversation to free up space. Handy, but it costs usage and can drop details.
- **Subagent:** a helper agent with its own separate context window, started by the main agent for one task; it reports back a summary.

### Phase 0: setup
- **Virtual environment (venv):** a private folder of packages for one project (`.venv/`), so projects don't fight over versions. Like a separate toolbox per project.
- **Pinned dependencies:** `requirements.txt` lists exact versions (`==`), so the same install works next month and on another machine.
- **Environment variables / `.env`:** settings and secrets live outside the code. `.env` holds real values and is gitignored; `.env.example` is committed to show which settings exist.
- **`python -m package.module`:** runs a module as part of its package, so imports like `from job_scout import config` work without path hacks.
- **Native extension:** a Python package that ships compiled machine code (a `.pyd` file on Windows) for speed, e.g. `pydantic_core`.
- **WSL2:** a real Linux system running in a lightweight VM inside Windows. Used here so Linux Python packages run without Windows blocking them, and to match Linux servers.
- **root / sudo:** `root` is Linux's admin user; `sudo` runs one command as admin and asks for your own password.
- **apt:** Ubuntu's package manager (like pip, but for the whole OS).
- **OpenAI-compatible API:** a request format many providers accept (Groq, Gemini, Ollama...), like USB-C for LLMs. One client library, many providers; trade-off: only features they all share.
- **Rate limit:** a provider's cap on requests per minute/day. Free tiers are mostly defined by these. Handle with retries + exponential backoff (Phase 2).
- **Lazy initialisation:** creating something (the API client) on first use instead of at import time, so missing settings fail with a clear message.
- **Code signing:** a digital signature proving who built a binary and that it wasn't changed. Python's own files are signed; most pip packages are not.

## Bugs and challenges solved
- **Phase 0: `ImportError: DLL load failed ... An Application Control policy has blocked this file`.**
  Symptom: importing `anthropic` crashed inside `pydantic_core`. Process: the traceback ended at a native `.pyd`, so this was the OS refusing to load a binary, not a Python bug. Checked the registry: Windows **Smart App Control** is on (enforcing). Compared signatures: Python's own `_ssl.pyd` is `Valid`, `_pydantic_core...pyd` is `NotSigned`. Cause: Smart App Control blocks unsigned native code without good reputation. Fix: run Python inside **WSL2** (Ubuntu), where SAC doesn't apply, instead of turning off a security feature. Code stays in the Windows folder; the venv lives in Linux at `~/.venvs/job-scout`.
- **Phase 0: `apt update` hung forever in Ubuntu.**
  Process: checked running processes (apt stuck downloading for 11+ min) → DNS worked → HTTP request timed out → tested from *Windows* too: `http://archive.ubuntu.com` timed out, but `https://archive.ubuntu.com` and `http://example.com` worked. So it was the network, not WSL: plain HTTP to Ubuntu's servers is blocked/broken on my connection. Fix: switched apt sources to `https://` in `/etc/apt/sources.list.d/ubuntu.sources` (backup at `/root/ubuntu.sources.bak-http`). Lesson: narrow it down by changing one variable at a time (DNS vs connection, IPv4 vs IPv6, HTTP vs HTTPS, WSL vs Windows).

## What I'd improve next
- 

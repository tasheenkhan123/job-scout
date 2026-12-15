# Job Scout

Pick a city and an industry. Job Scout finds the **smaller companies** there, researches what each one really does
(with a source for every fact), and drafts a **personalised outreach email** that I review and send myself.

Built as a learning project to understand LLM pipelines, scraping, RAG, agents and LLM-as-judge well enough to
explain every part in an interview. Budget: $0 (Groq free tier, local embeddings).

**Stack:** Python 3.12 · Groq `openai/gpt-oss-120b` via the `openai` SDK (any OpenAI-compatible provider) · Pydantic ·
SQLite · Chroma + local MiniLM embeddings · requests + trafilatura + BeautifulSoup · Streamlit · pytest

## Architecture

```mermaid
flowchart LR
    subgraph P1["1 · Find (Phase 1)"]
        OSM[OpenStreetMap<br/>Overpass API] --> N
        BR[LLM brainstorm] --> N
        N[normalise to domain<br/>+ dedupe + blocklist] --> V[verify site loads<br/>follow redirects]
        V --> S[LLM size estimate<br/>code sets the cutoff]
    end
    subgraph P2["2 · Research (Phase 2a / 2b)"]
        C[polite crawler<br/>robots.txt, 1 s delay, retries] --> SC[site check<br/>name + spam words, free]
        SC --> X[1 LLM call: Pydantic profile<br/>every fact = URL + quote]
        X --> G[grounding check in code<br/>quote must be on the page]
        C --> E[chunk + embed<br/>local MiniLM]
    end
    subgraph P3["3 · Draft (Phase 3)"]
        R[fit ranking<br/>embeddings, free] --> CTX
        CTX[context: grounded facts<br/>+ RAG chunks per CV strength] --> W[LLM writer]
        W --> J[judge: 7 code checks<br/>+ 7 LLM checks]
        J -- fails --> W
        J --> H[human review in Streamlit<br/>edit / approve / copy]
    end
    S --> DB[(SQLite<br/>companies, pages,<br/>profiles, drafts)]
    DB --> C
    G --> DB
    E --> VDB[(Chroma<br/>company_pages)]
    DB --> R
    VDB --> CTX
    H --> DB
```

**Key ideas, one line each**
- **Adapter pattern:** every source returns the same `Company` model, so adding a source doesn't touch the pipeline.
- **Idempotent saves:** the web domain is the primary key; re-running updates rows instead of duplicating them.
- **Grounding:** the LLM must quote its source; *code* checks the quote is really on that page, else the fact is dropped.
- **Pipeline vs agent:** the fixed pipeline (2a) is the default; the agent (2b) was ~3× the tokens. Results: `docs/phase-2b-results.md`.
- **"The model suggests, the code decides":** sizes, word counts, banned phrases, signatures and email-domain checks are code.
- **Human in the loop:** nothing is ever sent. I approve each draft and send it from my own inbox.

## Setup

Python runs inside **WSL Ubuntu** on my laptop (Windows Smart App Control blocks unsigned native modules; see LEARNING_NOTES).

```bash
python3 -m venv ~/.venvs/job-scout
~/.venvs/job-scout/bin/python -m pip install -r requirements.txt
cp .env.example .env      # then put your Groq key in .env (never committed)
```

## How to run

From PowerShell, every command is `wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python ...`.
Below, `python` means that.

**The app (one flow: search → companies → profile → draft):**
```bash
python -m streamlit run job_scout/app.py --server.headless true --server.port 8501 --server.address 127.0.0.1
```
Open http://localhost:8501. Page 1 *Find & research*: search, companies ranked by fit, research one.
Page 2 *Review drafts*: write, judge, edit and approve the email. Each step shows its time and token cost.

**The same steps on the command line:**
```bash
python -m job_scout.find bengaluru software             # Phase 1: find + save companies
python -m job_scout.research nilenso.com                # Phase 2a: research one (or --all CITY INDUSTRY)
python -m job_scout.research --agent nilenso.com        # Phase 2b: the agent version (saves nothing)
python -m job_scout.drafts cv path/to/cv.pdf            # Phase 3: parse my CV once
python -m job_scout.drafts rank --top 20                # free fit ranking
python -m job_scout.drafts draft nilenso.com            # write + judge one draft
```

**Tests** (offline: the network is blocked in tests, LLM replies are faked):
```bash
python -m pytest
```
They cover normalisation and dedupe, idempotent saves, the extraction schema and grounding check, and the retry rules.

## Cost
One search + research 50 companies + draft 10 ≈ 405k tokens: **$0 but 2-3 days** on Groq's free tier,
**~$0.12-0.19** on a paid tier. Details and sources: [`docs/cost-estimate.md`](docs/cost-estimate.md).

## Project docs
- `PLAN.md`: the phases · `docs/handoffs/`: what each phase built and decided
- `LEARNING_NOTES.md`: concepts, decisions, bugs solved · `docs/interview-qa.md`: interview questions with model answers
- `docs/phase-2b-results.md`: pipeline vs agent, with numbers

## Limits (honest list)
- JavaScript-only sites give almost no text (no headless browser).
- Judge and writer are the same model (shared blind spots); a human reads every draft.
- Fit ranking uses a one-line description: a sieve, not a decision.
- Single-user local tool: the UI captures printed logs process-wide and binds to 127.0.0.1 only.

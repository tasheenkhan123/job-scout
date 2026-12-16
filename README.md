# Job Scout

**Find small companies in a city, learn what they really do, and write to them yourself.**

**Live demo: [job-scout-kappa-ruby.vercel.app](https://job-scout-kappa-ruby.vercel.app)** (read-only, with saved data;
searching, research and writing run in the local app).

Small companies rarely post jobs, so they are easy to miss. Job Scout finds them, reads their websites, and helps
write a short, specific email. You review every email and send it yourself: the app never sends anything.

![The Search screen: pick an industry and a city, and see how far along that search is](docs/screenshots/search.png)

## How it works

1. **Find.** Pick an industry and a city. Job Scout searches OpenStreetMap and asks an LLM for ideas, removes
   duplicates, and checks that each website is live.
2. **Research.** It reads each company's website and keeps only facts it can quote. Code checks that every quote is
   really on the page; if not, the fact is dropped.
3. **Write.** It drafts a short email that links one real fact about the company to your CV. 14 checks review it:
   7 rules checked by code, 7 judgement calls by a second LLM.
4. **You decide.** Edit it, approve it, copy it, and send it from your own inbox.

| Companies, ranked by how well they match your CV | One company: facts with their sources |
| --- | --- |
| ![Company list with stage tags and match bars](docs/screenshots/companies.png) | ![Company page with quoted facts and source links](docs/screenshots/company.png) |

![The email screen: the draft and its 14 checks](docs/screenshots/email.png)
*The email screen: the draft (blurred here for privacy) and its checks.*

## Highlights

- **Every fact has a source.** The LLM must quote the page; code verifies the quote before the fact is kept.
- **The model suggests, the code decides.** Anything that can be checked exactly (length, banned phrases, email
  domains) is checked by code, not by an LLM.
- **Pipeline vs agent, measured.** I built both for the research step; the agent used about 3× the tokens for
  similar results, so the simpler pipeline is the default.
- **A real performance bug.** Searches took 20+ minutes. Timing each step showed the network was the cause, not the
  code: a website check went from 15.7 s to 0.7 s.
- **$0 to run.** Free LLM tier, local embeddings, SQLite. 61 offline tests.

## Tech stack

**Backend:** Python, FastAPI, SQLite, Pydantic · **AI:** Groq LLM via the OpenAI SDK, Chroma with local MiniLM
embeddings · **Frontend:** Next.js, TypeScript, Tailwind · **Tests:** pytest

## Run it locally

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env              # add a free Groq API key
.venv/bin/python -m job_scout.api # the API, on http://127.0.0.1:8000
cd web && npm install && npm run dev   # the app, on http://localhost:3000
```

Tests: `python -m pytest` (offline; the network is blocked and LLM replies are faked).

## More

- [`LEARNING_NOTES.md`](LEARNING_NOTES.md): the decisions, concepts and bugs behind each part.
- [`docs/phase-2b-results.md`](docs/phase-2b-results.md): pipeline vs agent, with numbers.
- [`docs/cost-estimate.md`](docs/cost-estimate.md): what a full run costs.

Built as a learning project for interview prep, with Claude Code as a pair programmer.

# Job Scout: Project Plan

**One-line pitch:** Pick a city and a domain, and Job Scout finds smaller companies there, researches what each one does, and drafts a personalised outreach email that I review before sending.

**Why I'm building it:** to learn LLM pipelines, scraping, RAG and agents properly, and to be able to explain every part in an interview.

**Out of scope (on purpose):** sending emails, reply tracking, LinkedIn scraping.

---

## How we work (one phase per session)

1. Each phase runs in its **own fresh Claude session**, so the context stays small, cheap and sharp.
2. At the start of a session, Claude reads this file and the latest handoff in `docs/handoffs/`.
3. At the end of a phase (or when context reaches ~50%), Claude writes a handoff doc: `docs/handoffs/phase-N.md`, using `docs/handoffs/TEMPLATE.md`.
4. Every phase ends with an interview Q&A, and new learnings go into `LEARNING_NOTES.md`.
5. Tick the phase off below when it's done.

---

## Phases

### [x] Phase 0: Setup and stack decisions
**Goal:** a working skeleton, with a stack I chose and can justify.
- Decide (compare the options first): Python vs TypeScript · LangChain vs LangGraph vs plain SDK · SQLite vs Postgres · Chroma vs pgvector vs FAISS · CLI vs Streamlit
- Virtual environment, dependencies, `.env` for API keys (never committed)
- Folder structure, first git commit
- **Done when:** one script calls the LLM and prints a response.
- **Concepts:** virtual environments, dependency management, secrets and env vars, project structure, git basics

### [x] Phase 1: Company finder
**Goal:** city + domain → a clean, de-duplicated list of small and mid-sized companies in the database.
- Source config file (set up once, reused for every search)
- One adapter per source with a shared interface: `find_companies(city, domain) -> list[Company]`
- Normalise into one `Company` model → deduplicate by website domain → filter out big companies
- Save so that re-running updates existing rows instead of duplicating them
- **Done when:** one command gives 30–50+ relevant companies, with no duplicates.
- **Concepts:** APIs vs scraping, adapter pattern, normalisation, deduplication, idempotency, schema design

### [x] Phase 2a: Company research (fixed pipeline)
**Goal:** an accurate, sourced profile for each company.
- Crawl key pages (home, about, products, clients, careers, contact); respect robots.txt and rate limits
- HTML → clean text
- LLM fills a Pydantic schema: what they do, products, clients, tech stack, contacts
- Every fact stores its source URL (grounding, to stop hallucinations)
- Chunk + embed + store in the vector DB (the knowledge base)
- **Done when:** any company from Phase 1 has a correct profile with a source for each fact.
- **Concepts:** scraping, parsing, rate limiting, structured output, grounding, embeddings, chunking, vector DBs, RAG

### [x] Phase 2b: Company research (agent version)
**Goal:** let the LLM decide which pages to read, then compare it with 2a.
- Tools: `fetch_page`, `list_links`, `search_knowledge_base`
- Compare 2a vs 2b on cost, speed, accuracy and reliability, and write down the results
- **Done when:** I can say, with evidence, when an agent beats a pipeline.
- **Concepts:** tool calling, agent loops, agents vs pipelines, token cost

### [x] Phase 3: Personalised email drafter *(code done; the 10 final drafts wait for my updated resume)*
**Goal:** drafts good enough that I'd actually send them.
- Parse my CV once into structured data
- RAG: match company facts to my strengths
- Prompt template (short, specific, no clichés)
- LLM-as-judge quality check against a checklist
- Review screen: profile next to draft, with edit / regenerate / approve
- **Done when:** the drafts for my top 10 companies are ones I'd send.
- **Concepts:** prompt engineering, context assembly, LLM-as-judge, human-in-the-loop

### [x] Phase 4: Polish and interview prep *(done 2026-12-16; live mock interview offered, questions in `docs/interview-qa.md`)*
- Single UI flow: search → companies → profile → draft
- Error handling and retries (down sites, timeouts, blocked requests)
- Tests for deduplication and the extraction schema
- README with an architecture diagram
- Cost estimate (e.g. what researching 50 companies costs)
- Final `LEARNING_NOTES.md` + a full mock interview on the project

### [x] Phase 5: Next.js frontend *(done 2026-12-16; Q&A in `docs/interview-qa.md`, not practised live yet)*
**Goal:** a real web frontend (Next.js + TypeScript + Tailwind) over a small Python API, with the pipeline unchanged.
- `job_scout/api.py`: FastAPI app that only calls existing functions (companies, profile, research, drafts, search)
- Long steps (research ~20 s, drafting 1-3 min) run as background jobs the page polls
- `web/`: companies page (search, ranked list, detail with progress track) + draft review page (edit, preview, checks, facts)
- API calls go through a Next.js rewrite (same origin, no CORS)
- Streamlit app kept as a fallback; API tests with FastAPI's TestClient (offline)
- **Done when:** open a researched company → view facts → edit and save its draft → approve, at desktop and phone width.
- **Concepts:** FastAPI, REST, proxy vs CORS, server vs client components, long-running jobs + polling

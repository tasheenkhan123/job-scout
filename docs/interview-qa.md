# Job Scout: interview questions and model answers

Every question asked in the end-of-phase Q&As, grouped by phase. Read the model answer out loud;
make it yours (use "I", real names, real numbers). **Bold** = the words an interviewer listens for.

**30-second pitch:** "Job Scout is a Python tool I built to find and contact small software companies.
You pick a city and an industry; it finds companies from OpenStreetMap and an LLM, removes duplicates and big
firms, researches each company's website into a fact-checked profile, and drafts a personalised email that I
review and send myself. It uses Groq's free LLM tier, SQLite, Chroma for search by meaning, and a Next.js +
TypeScript frontend over a small FastAPI API."

---

## Phase 0: setup

**Q1. Walk me through what happens when you run `python -m job_scout.hello`.**
> "`-m` runs `hello.py` as part of my package. `config.py` calls `load_dotenv()`, which reads `.env` into
> **environment variables**: provider URL, API key, model name. `hello.py` calls `ask()` in `llm.py`, the **only
> file that talks to the LLM**. It checks the settings and **fails early** with a clear message if one is missing,
> creates an OpenAI client pointed at Groq's URL, and sends an **HTTPS** request with my key. Before trusting the
> reply it checks `finish_reason` (was it cut off?), then prints it."
- Say **Groq** (with a q, the inference company), not Grok (xAI's chatbot).

**Q2. Why the `openai` library if you're not using OpenAI? What does it cost you?**
> "Groq, Gemini and Ollama all accept the **OpenAI-compatible** request format. So I use one library and point it
> at whichever provider `.env` names: **switching provider is a config change, not a code change**. That mattered:
> Gemini's free tier dropped to ~20 requests a day mid-project and I moved to Groq by editing three settings.
> The cost: I only get features **every** provider shares, not provider extras. I rejected each provider's own SDK
> (more features, but **lock-in**) and LiteLLM (wraps 100+ providers, but **another dependency**)."
- Analogy: a universal TV remote has only the common buttons, but works on every TV.

**Q3. What's the difference between a virtual environment and `.env`? What if you commit your API key?**
> "Different things. A **venv** is a private folder of **libraries** for one project, so project A can use
> version 1 and project B version 2 without clashing; no secrets. **`.env`** holds **settings and secrets** like the
> API key; the code reads it at runtime, and it's in **`.gitignore`**. `.env.example` (placeholders) is committed so
> others know which settings exist. If a key is committed and pushed, **bots scan GitHub within minutes** and use
> it. Deleting the file doesn't help, **git history keeps it**. The only fix is to **rotate** the key."

**Q4 (STAR). Tell me about a challenge setting up the project.**
> **S:** "My first script crashed on Windows 11: 'DLL load failed: blocked by an Application Control policy'.
> **T:** I needed it running **without weakening security**.
> **A:** I read the bottom of the traceback: it failed loading a **compiled file** (`pydantic_core`), not my code.
> I checked the registry: **Smart App Control** was on. I compared signatures: Python's own file was **Valid**,
> the library's was **NotSigned**, which proved the cause. Instead of turning the protection off, I ran Python in
> **WSL** (Linux on Windows): the venv lives in Linux, the code stays in my Windows folder.
> **R:** It worked, security stayed on, and I learned to find the cause before choosing a fix."
- Second story: `apt` hung; I changed one thing at a time (DNS, HTTP vs HTTPS, WSL vs Windows) and found plain
  HTTP to Ubuntu's servers was blocked; switched apt to HTTPS.

**Q5. You research 50 companies, ~5 LLM calls each, on a free tier (30/min, 1,000/day). What breaks?**
> "50 × 5 = 250 calls: the **daily** limit is fine. The **per-minute** limit breaks: a plain loop sends too fast
> and gets **429** errors. I'd **throttle** (space calls out so I never hit the limit), **retry with exponential
> backoff** (wait 1, 2, 4, 8 s) when I still hit it, and **save progress** so a re-run skips finished companies."

---

## Phase 1: company finder

**Q1. Walk me through the pipeline from the command to the database.**
> "It's a pipeline of small stages, **cheap steps first**. Each **source** returns companies through one shared
> interface (the **adapter pattern**): OpenStreetMap, after **geocoding** the city, and an LLM brainstorm. Results are
> **normalised** into one Pydantic `Company` shape and **deduplicated by web domain**. A **blocklist** removes big
> firms. Then I check every website loads, 16 at a time, and **dedupe again**, because redirects reveal that two
> domains are the same site. The LLM **estimates employee count** and my code turns it into small/mid/large. Last,
> an **upsert** saves to SQLite, so a re-run updates rows instead of duplicating them."
- Analogy: a recruiter collecting names from a directory and a friend, crossing out repeats before phoning anyone.

**Q2. The LLM can hallucinate companies. How do you catch that?**
> "Two layers that do different jobs. **JSON mode + Pydantic check the format**: is the reply readable, are fields
> present? **A format check is not a truth check.** The truth check is **loading each website**: it removed 2-4
> invented companies per run. What still gets through: a **real site of the wrong company** (Zeta got
> zetaglobal.com, a US firm), **hijacked or parked domains**, and stale facts. Phase 2 fixes that by reading the page."

**Q3. What is idempotency, and how did you make saving idempotent?**
> "Running it twice gives the same result as once, like pressing a lift button twice doesn't call two lifts.
> How: the normalised **domain is the PRIMARY KEY**, and I save with an **upsert**,
> `INSERT ... ON CONFLICT(domain) DO UPDATE`. **Normalisation makes the key reliable**: `https://www.Nilenso.com/`
> and `nilenso.com` are one key. `first_seen` is never overwritten, and 'unknown' never overwrites a real size.
> Run 2 still added 29 new companies: the *saving* is idempotent, the LLM *source* isn't."
- Pydantic does NOT stop duplicates; the primary key + upsert does.

**Q4. What breaks at 50 cities?**
> "List each external dependency and its limit. **OpenStreetMap** breaks first: a free shared server already
> overloaded for one city; I'd cache (done) or download the map data once. **Groq**: ~250 calls is fine per day,
> but **8,000 tokens a minute** means waiting, so **throttle + backoff**. Website checks: skip recently checked
> sites. **SQLite won't break**: millions of rows is fine; only many simultaneous writers would need Postgres."
- Method: find the bottleneck, do the maths, and say what *won't* break too.

**Q5 (STAR). Tell me about a bug.**
> **S:** "My finder dropped large companies, using an LLM's employee estimate, then saved to SQLite.
> **T:** A re-run should correct wrong labels, since estimates are rough.
> **A:** On run 2, Whatfix and MoEngage were judged large and dropped, but the database still said mid-sized. I
> traced it to the **order of steps**: I filtered **before** saving, so a dropped company never reached the database
> and its old row was never updated. I changed it to **store every verified company and filter when reading**, and
> made 'unknown' never overwrite a real size (`COALESCE(NULLIF(...))`).
> **R:** Tested in memory, then a clean re-run: 117 rows, 117 distinct domains. Lesson: store facts, filter at read time."

---

## Phase 2a: company research (fixed pipeline)

**Q1. How do you stop the LLM making up facts, and what can't your approach catch?**
> "**Grounding.** Every fact comes with a **source URL and an exact quote**. My **own code** opens the saved page
> text in SQLite and checks the quote is really there (with a little fuzzy tolerance); if not, the fact is
> **dropped**. Example: an invented 'Call +91-... for inquiries today' for Codemancers was dropped automatically.
> What it can't catch: the LLM **misreading a real sentence**: NVIDIA Nemotron was on the page, but from a news
> headline, not their tech stack."

**Q2. You throttle AND retry. Why both?**
> "**Throttle = prevention** for limits I know: a sliding window remembers calls and tokens from the last 60 s and
> waits before going over 30 requests or 8,000 tokens. **Retry = recovery** for what I can't predict: my token
> estimate is rough, network blips, Groq 5xx errors. Retry **only timing errors** (429, network, 5xx) with
> **exponential backoff + jitter**, honouring **Retry-After**; never 400/401, they fail the same way every time. I
> also set the SDK's own retries to 0: stacked retries turned 1 call into up to 18 requests. **One place owns retries.**"
- The 1-second delay is the **crawler** being polite to a website, not the LLM throttle.

**Q3. Researching 109 companies takes ~2 hours. How do you make it 10× faster?**
> "Find the bottleneck: the **LLM token budget**, ~5,000 tokens per company against 8,000 a minute, so ~1 company
> a minute. Crawling is only ~10 s of each 60 s, so overlapping it (pipelining) saves ~15% at most: **Amdahl's
> law**. Real 10×: a **paid tier** (small money). Other options with costs: spread across providers (complexity),
> fewer tokens per company (quality), a smaller model (quality), and `--skip-done` so re-runs don't redo work."

**Q4. What are embeddings, and why chunk with overlap?**
> "An embedding turns text into a vector where **similar meanings sit close together**, so I can **measure**
> similarity (cosine distance). 'Functional programming' found Nilenso's 'Clojure, Haskell, Elixir' with **no
> shared words**. I chunk because MiniLM reads only ~**256 tokens** (the rest is silently cut), a whole-page vector
> **blurs** many topics, and small chunks fit in a prompt. **Overlap** (150 chars) keeps a sentence that straddles a
> boundary whole in one chunk. Trade-off: small = precise but loses context, so each chunk gets a header like
> 'Exotel (products page)'."

**Q5 (STAR). A bug you fixed.**
> **S:** "My LLM gives each fact an exact quote; my code checks the quote is on the page.
> **T:** On a test batch it dropped 5 of 13 facts for Exotel.
> **A:** I compared each dropped quote with the page. Most were **true**: the model skipped words with '...', used a
> non-breaking hyphen that looks like '-', or wrapped a real email in its own sentence. I split quotes at '...',
> normalised look-alike characters, checked emails by value, then added tests that **must still fail** (an
> invented quote, an invented email).
> **R:** Exotel went from 5 to 0 dropped and found Swiggy and Uber as clients; fakes were still caught. Lesson: a
> checker can fail in **two directions**."

**Warm-up A (asked at the start of 2b). Grounding vs RAG: which uses Chroma?**
> "**RAG** = search Chroma by meaning and give the closest chunks to the LLM so it can answer. **Grounding** =
> after the LLM answers, my code checks each fact's quote against the page text already saved in SQLite and drops
> facts that don't match. RAG helps the LLM **find** facts; grounding catches it **making them up**."

**Warm-up B. Per company: 10 s crawl + 50 s LLM wait. 10× faster crawling, or 2× LLM quota?**
> "The quota. 10× crawl: 1 + 50 = **51 s** (~15% faster). 2× quota: 10 + 25 = **35 s** (~40% faster). The LLM wait
> is ~80% of the time. **Amdahl's law: speed up the bottleneck first.**"
- Analogy: a 10-min walk + 50-min bus ride. Walking 10× faster saves 9 min; a 2× faster bus saves 25.

---

## Phase 2b: company research (agent version)
*(Not practised live yet: read each answer out loud.)*

**Q1. What's the difference between your research pipeline and your research agent? Who decides which pages get read?**
> "Same job, different decision-maker. The **pipeline** (2a) is a **recipe**: my code picks the homepage plus up to
> 6 key pages by keyword rules, then makes **one** LLM call. The **agent** (2b) is a **researcher**: the LLM decides
> the next step in a loop, calling tools like `list_links` and `fetch_page`, until it calls `finish()`. Everything
> else was kept identical (same extractor, same grounding check) so the comparison was fair."

**Q2. What is tool calling? Does the model run the tool?**
> "I describe each tool to the model: a name, a description and a **JSON Schema** for its arguments. The model
> replies with 'call `fetch_page` with this URL'. **My code runs it** and sends the result back. The model never
> runs anything itself. Because the model wrote the arguments, I treat them as **untrusted input**: only same-site
> URLs (it once typed `niloso.com`)."

**Q3. Why does each agent step cost more tokens than the last?**
> "The API is **stateless**: it remembers nothing between calls. So every step re-sends the **whole conversation
> so far**: the task, every tool call, every page fetched. Step 5 pays for pages 1 to 4 again. Reckonsys: 7 steps
> = ~19,700 tokens, against ~5,300 for the pipeline's single call."

**Q4. How do you stop an agent looping forever or going off track?**
> "**Caps**: 8 steps max, 3,000 characters per page, stop if the conversation passes ~6,000 tokens, stop after 2
> failed steps. A clear **stop condition**: a `finish()` tool, or a reply with no tool call. And **errors are returned
> as text** ('page did not load') so the model can try something else instead of crashing. Without caps, Hasura
> spent all 8 steps guessing URLs that 404'd."

**Q5. When does an agent beat a pipeline? Give evidence.**
> "I measured it on 8 companies. The agent cost about **3× the tokens, 6× the LLM calls and 5× the time**, and
> found **different** facts, not more: it won where the useful page had a name my keyword rules didn't know
> (Nilenso's `/work/` case studies, 4 named Exotel clients instead of 1), and lost when it broke down or skipped a
> step. So an agent wins when **the path can't be known in advance**; a pipeline wins when the steps are known,
> because it's cheaper, faster and predictable. My answer is a **hybrid**: pipeline first, agent only when the
> profile comes back thin."
- Honest limit: one run per company, and LLM output varies (Reckonsys: 7 / 15 / 11 facts on three runs), so small
  fact differences are noise; 3× tokens on every site is signal.

**Q6 (STAR). A bug the agent showed you.**
> **S:** "I compared my pipeline and my agent on 8 companies.
> **T:** Find out where each one fails.
> **A:** For Reckonsys the agent wrongly said 'this site isn't the company'. I read its steps: it called
> `list_links` on the homepage but **never fetched it**, so the homepage text with the company's name never reached
> the extractor. The same run also exposed a pipeline bug: a Groq `400 Failed to generate JSON` crashed it, because
> I only caught ValueError; I added `openai.BadRequestError`.
> **R:** Lesson: **a pipeline guarantees steps an agent may skip.** Must-have steps belong in code (give the agent
> the homepage up front)."

---

## Phase 3: personalised email drafter
*(Not practised live yet: read each answer out loud.)*

**Q1. Walk me through how one email gets drafted.**
> "Four steps. **CV**: parsed once by the LLM into `cv.json` (my phone and email removed first). **Context
> assembly**: for one company I take its fact-checked profile facts from SQLite and, for each of my strengths,
> search its pages in Chroma, keeping the 3 closest passages. **Write**: one LLM call with a fixed shape (hook,
> proof, ask) that may only use those numbered facts and my CV's own lines. **Judge**: code checks plus an LLM
> checklist; if anything fails, **one rewrite** with the judge's notes, keeping the better attempt. It's saved to
> SQLite, and I review, edit and approve it on a Streamlit screen. Nothing is ever sent automatically."

**Q2. What is context assembly, and why not just give the LLM everything?**
> "Choosing exactly what the model sees for one task. **Less but relevant beats everything**: smaller prompts are
> cheaper, fit the 8,000 tokens-a-minute limit, and leave less to get confused by or copy from. I search once **per
> strength** because embeddings run locally, so extra searches are free, and I learn **which** strength matched. The
> distance is a free fit score: Nilenso 0.50 (good fit) vs Fenopix 0.79 (weak)."

**Q3. You use an LLM to judge an LLM. How do you know the judge is any good?**
> "I **tested the tester**. My first judge passed a clearly bad email 12/12: no sign-off, one paragraph, two asks,
> a generic hook. That's **leniency** and **self-preference bias**: the same model approves text in its own style. I
> made each rule concrete, with FAIL examples, asked for **yes/no plus a reason per rule** instead of a 1-10 score,
> told it 'when in doubt, FAIL', and re-ran it on **that same bad draft**: it failed exactly the 5 right checks.
> It's still the same model as the writer, so a **human reviews** every email."

**Q4. Which checks are in code and which are in the LLM? Why split them?**
> "**Countable rules in code**: 90-150 words, banned phrases, company named, no placeholders, no '!', subject ≤ 9
> words, 3-4 paragraphs. Free, exact, instant. **Meaning needs the LLM**: is the hook specific, are claims about the
> company and about me true, is there exactly one clear ask, is the tone right. Fixed text like the greeting and
> signature is **added by code**, because the model forgot the signature once. **The model suggests, the code decides.**"

**Q5 (STAR). Tell me about the writer making things up.**
> **S:** "My drafts had to link a company fact to one of my projects.
> **T:** Every claim had to be true.
> **A:** A draft said 'I often need real-time sales charts', which isn't in my CV. Cause: my prompt said 'make the
> link explicit', so when no real link existed, the model **invented** one. I changed the rules: project details
> only from my CV's own lines, an **honest weak link is allowed**, never invent my habits or needs. The judge now
> checks claims about me in **every** paragraph.
> **R:** The next drafts with invented claims were rejected and fixed in the rewrite. Lesson: a prompt that
> demands something impossible gets a hallucination."

**Q6. Why doesn't your tool send the emails itself?**
> "**Human in the loop**, on purpose. An email goes out under my name to a real person; a wrong claim costs me
> that company. So the system only drafts. I review it next to the sourced facts, edit, approve and send it
> myself. It also keeps the project simple and safe: no email credentials, no spam risk."

**Q7. What personal data does the LLM see, and why?**
> "**Data minimisation**: only what the task needs. My CV text goes to a third-party API, so code removes my phone
> number and email with a regex **before** the LLM sees it, and puts the email back afterwards. The parsed CV is
> saved locally and is gitignored."

**Q8. How did you choose which 10 companies to email without spending tokens?**
> "A **free fit ranking**. I embedded every company's one-line description (or its researched 'what they do') and
> my CV strengths with the same local MiniLM model, and scored each company by its similarity to my **closest**
> strength: one strong link is enough for an email. One matrix multiply scores 117 companies. The first run put
> generic agencies on top, because a broad target ('builds software') matched every agency equally: **a query that
> matches everything ranks nothing**, so I dropped it. Then a human sieve: embeddings can't tell that a company is
> dead, sold, or a rebranded site."

**Q9. Your fact check is called grounding. Can a grounded fact still be wrong?**
> "Yes. Grounding proves **where** a fact came from, not **what it means**. SigTuple's profile listed
> `ananya@hospital.com` as a contact: it's really on their contact page, as an **example** address. So the review
> screen flags any email that isn't on the company's own domain. The earlier case: NVIDIA Nemotron came from a news
> headline, not their tech stack."

**Q10. How does Streamlit work, and what did that change in your code?**
> "Streamlit turns a Python script into a web page, and **re-runs the whole script on every click**.
> `st.session_state` keeps values between runs. SQLite connections can't be shared across threads, so I open a new
> one per run. I bind the server to **127.0.0.1**, so only my laptop can open it, not other devices on the Wi-Fi."

**Q11. Drafting costs ~20k tokens per company. What happens at 100 companies?**
> "100 × 20k = **2 million tokens**; the free tier gives ~200k a day, so about **10 companies a day**, and the
> 8,000 tokens-a-minute limit makes each one take 1-3 minutes. Fixes, with costs: a paid tier (money); fewer
> tokens per draft, e.g. a cheaper model for the judge or skipping the rewrite when only code checks fail
> (quality); and draft only the companies the free fit ranking puts on top (already done)."

---

## Phase 4: polish (UI, error handling, tests, cost)
*(Not practised live yet: read each answer out loud.)*

**Q1. Walk me through the app from search to email.**
> "One Streamlit app with two pages. On **Find & research** I type a city and industry; saved companies show in a
> table ranked by a **free fit score** (local embeddings vs my CV strengths). I pick one: if it's not researched, one
> click crawls up to 7 pages politely and makes **one LLM call** for a grounded profile (Searce: 18 seconds, 4,035
> tokens, 14 facts, 0 dropped). Then 'Write the draft' opens the **review page** for that company, which writes, judges
> and shows the email for me to edit and approve. The UI contains **no pipeline logic**: it calls the same functions as
> the command line, so they can't disagree."

**Q2. How does your crawler handle a site that's down, slow or blocking you?**
> "I split errors into **temporary** and **permanent**. Temporary: a timeout, a dropped connection, 429 'too many
> requests', 5xx 'server broken': **one retry** after a short backoff, or after the site's own **Retry-After** time
> (capped at 30 s). Permanent: 403 'forbidden', 404, a broken certificate: **no retry**, because it won't change and
> hammering a site that blocks bots is rude. Either way the page is skipped with a **reason a human understands**
> ('blocked: HTTP 403'), shown on the UI. One level up, a batch catches unexpected errors **per company** and moves on,
> but **stops** when the daily LLM quota is gone, so the remaining companies aren't wrongly saved as failed. And the LLM
> calls themselves have throttling + exponential backoff with jitter from Phase 2a."

**Q3. How do you test code that calls an LLM and the internet?**
> "I **don't call them in unit tests**. A `conftest.py` fixture **blocks every network connection**, so a test that
> tries fails loudly. I replace the LLM with **monkeypatch**: `llm.ask_json` returns a fixed reply containing one good
> fact, one invented quote, one malformed item and a bad contact type, and I assert exactly which survive. For HTTP, a
> fake session plays back a script like 'timeout, then 200', and I assert the request count. 41 tests, about 2 seconds,
> free, same result every run. What they **don't** prove: that the real model behaves, which is why I also ran one
> company end to end in the browser."

**Q4 (STAR). Tell me about a bug your tests found.**
> **S:** "My fact checker requires each LLM quote to appear on the source page, with some tolerance for copy slips.
> **T:** I wrote tests for that tolerance, e.g. 'a dropped comma is forgiven', which the code comment promised.
> **A:** Four tests failed. For each one I asked: **is the test wrong or the code?** Three were my test's fault. One
> was real: the tolerance needed **one continuous match covering 85%** of the quote, so a comma in the **middle** split
> it into two halves of ~50% and a **true fact was thrown away**. I added a second comparison with punctuation removed,
> and a test that a changed word ('Uber' for 'Swiggy') still fails.
> **R:** 41/41 pass; the checker is fixed in both directions. Lesson: a comment says what code should do; a test shows what it does."

**Q5. What does it cost to research 50 companies and draft 10 emails?**
> "About **405,000 tokens**: ~3,600 per company for research (measured across 8 sites), up to ~20,000 per draft
> because the judge re-reads everything and may trigger a rewrite, plus ~25k for the search. On a paid tier that's
> **12 to 19 cents**, depending on which Groq price is current. On the free tier it's **$0 but 2-3 days**, because
> of 8,000 tokens a minute and ~200k a day. So for this project **the bottleneck is rate limits, not money**: paying
> buys speed. The agent version would be ~3× the research tokens, which is why the pipeline is the default."

**Q6. What would you change to make this a product for 1,000 users?**
> "Today it's a **single-user local tool**, on purpose. For many users: a real web backend with a **job queue**
> (research takes seconds to minutes, so it shouldn't block a web request), **Postgres + pgvector** instead of SQLite +
> local Chroma, logins and per-user data, a paid LLM tier with per-user quotas, and replacing my `redirect_stdout` log
> capture (it's process-wide, so two users' logs would mix) with a logger passed into each step. Crawled pages are
> already cached in the `pages` table, so I'd also skip companies researched recently. And **CI** running the tests on
> every push."

**Q7. Why Streamlit and not React?**
> "For a one-person review tool, Streamlit turns Python into a page in a few lines and I stay in one language.
> Trade-offs: the **whole script re-runs on every click**, so state needs `session_state` or the URL, layout control
> is limited, and it isn't built for many users. If this became a product I'd move to an API + a real frontend."

---

## Phase 5: Next.js frontend over a FastAPI API
*(Not practised live yet: read each answer out loud.)*

**Q1. Walk me through what happens when you click "Research this company".**
> "The button is a **client component**. It sends `POST /api/companies/searce.com/research` to **its own origin**,
> `localhost:3000`; a **Next.js rewrite** forwards it to FastAPI on `127.0.0.1:8000`. FastAPI checks the company exists,
> puts a **job** on a one-worker queue and answers **202 Accepted** with a job id straight away. The page then polls
> `GET /api/jobs/{id}` every second and shows the log as it grows. The worker runs the **same `research_one`** the CLI
> uses, with its own SQLite connection. When the job is done, the page calls `router.refresh()`, the **server
> component** re-fetches the dossier, and the new facts appear, with the cost line: '18 s, 1 LLM call, 4,035 tokens'."

**Q2. Why background jobs and polling instead of just waiting for the response?**
> "A draft takes **1 to 3 minutes** on the free tier. A request held open that long hits **proxy timeouts**, shows
> nothing until the very end, and a refresh loses it. With **202 + a job id**, the request returns instantly and the
> page can show **live progress**; a reloaded page even finds its running job again. I chose **polling** over
> Server-Sent Events or WebSockets because it's one tiny request a second, works through any proxy, and is the least
> code. Trade-off I'd fix at scale: jobs live **in memory**, so a restart forgets them; I'd move to a **queue** like
> Celery or RQ with Redis, or a jobs table. I also run **one worker**: all jobs share one LLM budget of 8,000
> tokens a minute, so parallel jobs would only slow each other down."

**Q3. How does your frontend talk to the API? Did you have CORS problems?**
> "No, on purpose. **CORS** is the browser rule that a page can't read responses from **another origin** (scheme, host,
> port) unless that server allows it. The browser only ever calls `localhost:3000`, and a **Next.js rewrite proxies**
> `/api/*` to FastAPI, so everything is **same-origin**. The other option was CORS headers on FastAPI with an
> allow-list: it works, but it exposes the API to the browser directly and is one more thing to configure. Server
> components skip the proxy and call FastAPI **server to server**."

**Q4. What's the difference between a server component and a client component, and where did you use each?**
> "A **server component** runs on the Next.js server: it can fetch data directly, sends finished HTML, and **ships no
> JavaScript**. A **client component** (`'use client'`) runs in the browser and is needed for **state, effects and
> event handlers**. My pages are server components: they read `city`, `industry` and the open company **from the URL**,
> fetch from FastAPI and render, so there's no loading flash and the back button works. Only the interactive pieces
> are client components: the search sentence, the list filter, the draft editor, and the hook that polls jobs."

**Q5. How do you keep the human in the loop and stop bad state, if the frontend can't be trusted?**
> "The **rules live in the API**, not only in the buttons. The status body is a Pydantic `Literal['draft',
> 'approved']`, so 'sent' is a **422**: the API can't be asked to send. Drafting a company with no usable research is a
> **409**. **Saving an edit** re-runs the free **code checks** on the new text, marks the LLM's verdicts **stale**, and
> puts an approved draft back to draft, because the approval was for the old text. The UI also disables Approve until
> edits are saved, but that's convenience; the API is the guard. And it only listens on **127.0.0.1**, since it has no
> login."

**Q6. How did you test the API without a real LLM or server?**
> "FastAPI's **TestClient** calls the app **in-process**, so no socket opens and my conftest's network block still
> holds. Each test gets a **temporary SQLite file** (I monkeypatch the DB path), and I **monkeypatch** the slow or paid
> parts: ranking returns fixed scores, the drafter is a fake that saves a draft and logs one line. Then I assert
> behaviour: best fit first with unscored companies last; foreign email domains flagged; an edit marks LLM checks stale
> **once**, even after two saves; `POST` returns **202** and the polled job ends `done` with a cost; a **double click**
> returns the same job; a failing job reports its error. **9 API tests**, 50 in total, about 6 seconds."

---

## Before an interview: one-line answers to remember
- **Idempotency:** run twice = run once (primary key + upsert).
- **A format check is not a truth check** (Pydantic vs loading the website / grounding).
- **Throttle = prevention, retry = recovery;** retry only timing errors.
- **Amdahl's law:** speed up the bottleneck (the LLM wait), not the small parts.
- **RAG finds facts; grounding catches made-up facts.**
- **Agent vs pipeline:** ~3× tokens, 6× calls, 5× time, different facts not more → hybrid.
- **Test your tester:** calibrate the judge on a known-bad example.
- **The model suggests, the code decides.**
- **Retry temporary errors, never permanent ones** (timeout/429/5xx yes; 403/404/SSL no).
- **Unit tests are offline:** fake the LLM and the network; a failing test has two suspects.
- **Cost: rate limits, not money:** ~405k tokens = ~$0.15 paid, or 2-3 free days.
- **Long work = 202 + job id + polling**, not a request held open for minutes.
- **Proxy = same origin = no CORS.**
- **Server components read, client components interact.**
- **Rules live in the API, not just the buttons.**

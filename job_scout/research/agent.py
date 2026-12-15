"""Phase 2b: company research as an AGENT. The LLM decides which pages to read.

2a (pipeline) = a recipe: our code picks ~7 pages by keywords, then ONE LLM call.
2b (agent)    = a researcher: the LLM looks at the links, picks a page, reads it, picks
                the next one... until it calls finish() or hits a cap.

The agent loop, written by hand (no framework, a Phase 0 decision):

    messages = [rules, the task]
    for step in 1..MAX_STEPS:
        conversation too big?      -> stop (token cap)
        reply = llm.chat(messages, TOOLS)     # model: "call fetch_page(url)" or plain text
        no tool call?              -> stop
        run each tool in Python, append its result as a "tool" message
        finish() was called?       -> stop
    then: 2a's site check + extract_profile() + ground() on the pages the AGENT chose.

So the ONLY thing that differs from 2a is which pages get read: a fair comparison.
"""

import json
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import openai

from job_scout import llm
from job_scout.companies.normalize import domain_of
from job_scout.research import knowledge
from job_scout.research.crawl import Page, PoliteSession, html_to_text, same_site_links
from job_scout.research.profile import count_facts, extract_profile
from job_scout.research.site_check import check_site

# ---------- Caps (her choice: 8 steps, 3,000 chars) -------------------------------------
MAX_STEPS = 8  # LLM calls in the loop, failed ones included: no endless loops
PAGE_CHARS = 3000  # page text shown to the model per fetch (the full page goes into the KB)
MAX_PROMPT_TOKENS = 6000  # stop before a step would send more than this...
STEP_MAX_TOKENS = 1200  # ...plus this reply budget, so one request stays under 8,000 tokens/min
MAX_LINKS = 60  # list_links shows at most this many
MAX_ERRORS = 2  # malformed tool calls / cut-off replies before we give up
KB = "agent_pages"  # scratch Chroma collection: only pages THIS agent fetched (fair test)


def _tool(name: str, description: str, param: str, param_description: str) -> dict:
    """One tool definition in the OpenAI 'function' format: a name, what it's for (the model
    reads this to decide WHEN to use it), and a JSON Schema for its arguments."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {param: {"type": "string", "description": param_description}},
                "required": [param],
            },
        },
    }


TOOLS = [
    _tool("fetch_page", f"Read one page of the company's website as clean text (first {PAGE_CHARS} characters; "
          "the full page is saved for search_knowledge_base).", "url", "full URL on the company's own site"),
    _tool("list_links", "List the links on a page of the company's site (same site only), as 'url | link text'.",
          "url", "full URL of a page on the company's site, e.g. the homepage"),
    _tool("search_knowledge_base", "Search, by meaning, the pages you have ALREADY fetched. Use it to find "
          "details beyond the first part of a long page.", "query", "what you are looking for, e.g. 'client names'"),
    _tool("finish", "Call this when you have read enough pages, or nothing useful is left. The profile is "
          "written afterwards from the pages you fetched.", "reason", "one sentence: why you are done"),
]

SYSTEM = f"""You research one company by reading its own website with tools.
Goal: read the pages that best show (1) what the company does, (2) its products or services,
(3) named clients or customers, (4) technologies it uses, (5) contact details (email, phone, address).
Plan: fetch the homepage, list its links, then fetch only the pages most likely to add NEW facts
(about, services/products, clients/case studies, careers, contact). Skip blog posts, legal pages and logins.
You have at most {MAX_STEPS} steps and every page costs tokens, so be selective: usually 4 to 6 pages.
If the site is clearly not this company, or looks like spam or a parked domain, call finish at once.
Call finish when done. Do NOT write the profile yourself."""

TASK = """Company: {name}
City: {city}
Description from an earlier search (may be wrong): {description}
Website: {website}"""


@dataclass
class AgentRun:
    pages: list[Page]  # what the agent chose to read, homepage first
    steps: int  # LLM calls made in the loop
    stop_reason: str
    trace: list[str] = field(default_factory=list)  # "fetch_page(https://...) -> 2,950 chars"
    errors: list[str] = field(default_factory=list)


class ResearchAgent:
    """One company, one run. Holds the tools' state: the polite HTTP session (same robots.txt
    and delay rules as 2a), downloaded HTML, and the pages read so far."""

    def __init__(self, company: dict):
        self.company = company
        self.domain = company["domain"]
        self.site = domain_of(company["website"])
        self.session = PoliteSession(company["website"])
        self.html: dict[str, tuple[str, str]] = {}  # url -> (final_url, html): list_links after fetch_page is free
        self.pages: dict[str, Page] = {}  # final url -> Page, in the order they were read
        self.finished: str | None = None
        knowledge.collection(KB).delete(where={"domain": self.domain})  # fresh scratch KB per run
        self.tools = {
            "fetch_page": self.fetch_page,
            "list_links": self.list_links,
            "search_knowledge_base": self.search_knowledge_base,
            "finish": self.finish,
        }

    # ---------- The tools. Each returns TEXT for the model, errors included -------------
    # Errors are results too: "page did not load" lets the model pick another page,
    # instead of crashing the whole run.
    def _load(self, url: str) -> tuple[str, str] | str:
        """(final_url, html), or an error message for the model."""
        url = url.strip()
        if urlsplit(url).scheme not in ("http", "https") or domain_of(url) != self.site:
            return f"Error: only pages on {self.site} are allowed."
        key = url.rstrip("/")
        if key in self.html:
            return self.html[key]
        if not self.session.allowed(url):
            return "Error: robots.txt disallows this page."
        fetched = self.session.fetch_html(url)
        if not fetched:
            return f"Error: page did not load: {self.session.last_error}."  # the real reason helps the model choose
        self.html[key] = self.html[fetched[0].rstrip("/")] = fetched
        return fetched

    def fetch_page(self, url: str) -> str:
        loaded = self._load(url)
        if isinstance(loaded, str):
            return loaded
        final_url, html = loaded
        if final_url.rstrip("/") in self.pages:
            return "You already read this page."  # saves a page's worth of tokens
        title, text, full_text = html_to_text(html)
        if len(text) < 100:
            return "This page has almost no text (built with JavaScript?)."
        path = urlsplit(final_url).path.strip("/")
        page = Page(final_url, path.split("/")[-1] if path else "home", title, text, full_text)
        self.pages[final_url.rstrip("/")] = page
        knowledge.add_page(self.domain, self.company["name"], page, collection_name=KB)
        more = len(text) - PAGE_CHARS
        tail = f"\n[... {more} more characters saved; use search_knowledge_base to look inside]" if more > 0 else ""
        return f"PAGE {final_url}\nTitle: {title}\n{text[:PAGE_CHARS]}{tail}"

    def list_links(self, url: str) -> str:
        loaded = self._load(url)
        if isinstance(loaded, str):
            return loaded
        final_url, html = loaded
        seen: dict[str, str] = {}
        for link, text in same_site_links(html, final_url):
            if link.rstrip("/") != final_url.rstrip("/") and not seen.get(link):
                seen[link] = text[:50]  # keep the first non-empty link text
        lines = [f"{u} | {t}" + (" (already read)" if u.rstrip("/") in self.pages else "") for u, t in seen.items()]
        hidden = len(lines) - MAX_LINKS
        return "\n".join(lines[:MAX_LINKS]) + (f"\n... and {hidden} more links not shown" if hidden > 0 else "") \
            if lines else "No same-site links on this page."

    def search_knowledge_base(self, query: str) -> str:
        if not self.pages:
            return "Nothing fetched yet: fetch a page first."
        hits = knowledge.search(query, domain=self.domain, k=3, collection_name=KB)
        return "\n\n".join(f"[{h['url']}]\n{h['text']}" for h in hits) or "No matches."

    def finish(self, reason: str) -> str:
        self.finished = reason
        return "OK, stopping."

    def _run_tool(self, name: str, arguments: str) -> str:
        """Run one tool call. The model wrote the arguments, so check them like user input."""
        tool = self.tools.get(name)
        if tool is None:
            return f"Error: unknown tool '{name}'. Use one of: {', '.join(self.tools)}."
        try:
            args = json.loads(arguments or "{}")
            return tool(**args)
        except (json.JSONDecodeError, TypeError) as e:
            return f"Error: bad arguments for {name}: {e}"

    # ---------- The loop -----------------------------------------------------------------
    def run(self) -> AgentRun:
        c = self.company
        messages: list[dict] = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": TASK.format(name=c["name"], city=c["city"],
                                                   description=c["description"] or "(none)", website=c["website"])},
        ]
        trace, errors = [], []
        stop_reason, steps = f"step cap ({MAX_STEPS})", 0

        for steps in range(1, MAX_STEPS + 1):
            # Token cap: every step re-sends the whole conversation, so check its size FIRST.
            size = llm.estimate_tokens(messages, {"tools": TOOLS})
            if size > MAX_PROMPT_TOKENS:
                stop_reason, steps = f"token cap (conversation ~{size} tokens)", steps - 1
                break
            try:
                msg = llm.chat(messages, TOOLS, max_tokens=STEP_MAX_TOKENS, reasoning_effort="low")
            except (openai.BadRequestError, llm.ReplyCutOff) as e:
                # BadRequestError here = the model wrote a malformed tool call (Groq: "tool_use_failed").
                # Retrying the same step usually works; the step still counts toward the cap.
                errors.append(f"step {steps}: {type(e).__name__}: {str(e)[:120]}")
                print(f"  [agent] step {steps} failed: {type(e).__name__}")
                if len(errors) >= MAX_ERRORS:
                    stop_reason = f"{MAX_ERRORS} failed steps"
                    break
                continue

            calls = msg.tool_calls or []
            if not calls:
                stop_reason = "replied without calling a tool"
                break
            # The assistant's tool calls go back into the history, then one "tool" message per call
            # with the SAME id, so the model knows which result answers which call.
            messages.append({
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [{"id": t.id, "type": "function",
                                "function": {"name": t.function.name, "arguments": t.function.arguments}}
                               for t in calls],
            })
            for t in calls:
                result = self._run_tool(t.function.name, t.function.arguments)
                messages.append({"role": "tool", "tool_call_id": t.id, "content": result})
                line = f"{t.function.name}({t.function.arguments[:90]}) -> {result.splitlines()[0][:70]} ({len(result)} chars)"
                trace.append(line)
                print(f"  [agent] step {steps}: {line}")
            if self.finished:
                stop_reason = f"finish(): {self.finished}"
                break

        pages = list(self.pages.values())
        pages.sort(key=lambda p: p.page_type != "home")  # homepage first, like 2a (site check reads pages[0])
        return AgentRun(pages, steps, stop_reason, trace, errors)


def research(company: dict) -> dict:
    """Agent picks pages -> the SAME site check, extractor and grounding as 2a. Nothing saved to
    the profiles table (that's 2a's); the caller decides what to keep."""
    t0 = time.monotonic()
    run = ResearchAgent(company).run()
    result = {"pages": [p.url for p in run.pages], "steps": run.steps, "stop_reason": run.stop_reason,
              "trace": run.trace, "errors": run.errors, "site_ok": False, "flags": [], "kept": 0,
              "dropped": [], "profile": None}

    check = check_site(company["name"], company["website"], run.pages)
    result["flags"] = list(check.flags)
    if not check.blocked:
        try:
            profile, dropped = extract_profile(company, run.pages)
        except (ValueError, RuntimeError, openai.BadRequestError) as e:  # same as 2a
            result["errors"].append(f"extraction failed: {e}")
        else:
            if not profile.site_match.matches_company:
                result["flags"].append(f"LLM: site doesn't match the company: {profile.site_match.reason}")
            result.update(site_ok=check.name_found and profile.site_match.matches_company,
                          kept=count_facts(profile), dropped=dropped, profile=profile)
    result["seconds"] = round(time.monotonic() - t0)
    return result

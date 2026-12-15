"""Polite crawler: fetch a company's homepage plus a few key pages, as clean text.

How it picks pages (crawl scope "B"): read every link on the homepage, keep links on the
SAME site whose URL or visible text contains a keyword (about, product, client, career,
contact... see [research.page_keywords] in sources.toml), and take the best one per type.

Politeness rules:
  - robots.txt: a site's "rules for bots" file. We read it first and skip pages it disallows.
  - rate limit: wait `delay_seconds` between requests to the same site (or the site's own
    Crawl-delay, if it asks for longer). One site at a time, so we never hammer anyone.
  - an honest User-Agent saying who we are (from sources.toml).
"""

import re
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import requests
import trafilatura
from bs4 import BeautifulSoup

from job_scout.companies import settings
from job_scout.companies.normalize import domain_of

SKIP_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".zip", ".mp4", ".doc", ".docx", ".xml")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

# Phase 4: error handling. Which failures are worth a second try (see PoliteSession._get_with_retry).
RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_RETRY_WAIT = 30  # seconds; a site asking for longer is skipped, not waited for


def _retry_after_seconds(r: requests.Response) -> float | None:
    try:
        return float(r.headers.get("Retry-After", ""))
    except ValueError:
        return None  # missing, or an HTTP date instead of seconds: use our own backoff


def _describe_error(e: requests.RequestException) -> str:
    """Network errors -> words a person understands (shown in 'skipped' and on the UI)."""
    if isinstance(e, requests.Timeout):
        return "timed out (site too slow or down)"
    if isinstance(e, requests.exceptions.SSLError):
        return "broken HTTPS certificate"
    if isinstance(e, requests.ConnectionError):
        return "could not connect (site down or domain gone)"
    return f"request failed ({type(e).__name__})"


def _describe_status(status: int) -> str:
    if status in (401, 403):
        return f"blocked: HTTP {status} (the site refuses bots)"
    if status == 429:
        return "blocked: HTTP 429 (too many requests), still refused after a retry"
    if status in (404, 410):
        return f"page not found (HTTP {status})"
    return f"HTTP {status}"


@dataclass
class Page:
    url: str
    page_type: str  # home / about / products / clients / careers / contact
    title: str
    text: str  # clean text: what the LLM reads, what quotes are checked against, what gets embedded
    full_text: str = ""  # EVERYTHING visible incl. menus and footer; only for the site check, not stored


@dataclass
class CrawlResult:
    start_url: str
    pages: list[Page]
    skipped: list[str]  # human-readable reasons, e.g. "robots.txt disallows /careers"


class PoliteSession:
    """One site's HTTP session: knows its robots.txt rules and waits between requests."""

    def __init__(self, start_url: str):
        cfg = settings.load()
        self.cfg = cfg["research"]
        self.user_agent = cfg["user_agent"]
        self.http = requests.Session()
        self.http.headers["User-Agent"] = self.user_agent
        self.last_request = 0.0
        self.delay = self.cfg["delay_seconds"]
        self.robots = self._load_robots(start_url)
        robots_delay = self.robots.crawl_delay(self.user_agent) if self.robots else None
        self.delay = max(self.delay, float(robots_delay or 0))  # the site's own Crawl-delay wins if longer

    def _load_robots(self, start_url: str) -> RobotFileParser | None:
        """Fetch robots.txt ourselves (with our User-Agent and a timeout), then let the
        standard library parse it. Returns None = "no rules, everything allowed"."""
        parts = urlsplit(start_url)
        robots_url = urlunsplit((parts.scheme, parts.netloc, "/robots.txt", "", ""))
        try:
            r = self._get(robots_url)
        except requests.RequestException:
            return None  # no answer at all: the homepage fetch will tell us if the site is down
        if r.status_code >= 400 or "html" in r.headers.get("Content-Type", ""):
            return None  # no robots.txt (404) or a fake one (an HTML error page): allowed
        parser = RobotFileParser()
        parser.parse(r.text.splitlines())
        return parser

    def allowed(self, url: str) -> bool:
        return self.robots is None or self.robots.can_fetch(self.user_agent, url)

    def _get(self, url: str) -> requests.Response:
        # Rate limit: never two requests to this site closer together than `delay` seconds.
        wait = self.last_request + self.delay - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.last_request = time.monotonic()
        return self.http.get(url, timeout=self.cfg["timeout_seconds"], allow_redirects=True)

    def _get_with_retry(self, url: str) -> requests.Response:
        """GET, retrying TEMPORARY failures (Phase 4). Raises the last error if every try fails.

        Temporary = it might work in a few seconds: a timeout, a dropped connection, or the server
        saying "too busy" (429) / "broken right now" (500, 502, 503, 504).
        NOT retried: 403 "forbidden" (a firewall blocking bots won't change its mind), 404, and
        certificate (SSL) errors. Retrying those just wastes time and the site's patience.
        Wait: the site's own Retry-After header if it sends one (capped), else 2 s, 4 s, ...
        """
        retries = self.cfg.get("retries", 1)
        for attempt in range(retries + 1):
            try:
                r = self._get(url)
            except requests.exceptions.SSLError:
                raise  # a broken certificate stays broken
            except (requests.Timeout, requests.ConnectionError):
                if attempt == retries:
                    raise
                wait = 2 ** (attempt + 1)
            else:
                if r.status_code not in RETRY_STATUSES or attempt == retries:
                    return r
                wait = _retry_after_seconds(r) or 2 ** (attempt + 1)
            time.sleep(min(wait, MAX_RETRY_WAIT))
        raise AssertionError("unreachable")

    def fetch_html(self, url: str) -> tuple[str, str] | None:
        """Return (final_url, html), or None if it isn't a readable HTML page.
        On None, `self.last_error` says why (shown in the skipped list and on the UI)."""
        self.last_error = ""
        try:
            r = self._get_with_retry(url)
        except requests.RequestException as e:
            self.last_error = _describe_error(e)
            return None
        if r.status_code >= 400:
            self.last_error = _describe_status(r.status_code)
            return None
        if "html" not in r.headers.get("Content-Type", "html"):
            self.last_error = f"not a web page ({r.headers.get('Content-Type')})"
            return None
        if len(r.content) > self.cfg["max_page_bytes"]:
            self.last_error = f"page too big ({len(r.content) // 1000} KB)"
            return None
        # Encoding bug fix: if the server doesn't say which encoding (no "charset=" in
        # Content-Type), requests assumes Latin-1 (an old web default) and UTF-8 text turns
        # into junk like "ð¥". Most of the web is UTF-8, so try that first.
        if "charset" not in r.headers.get("Content-Type", "").lower():
            try:
                return r.url, r.content.decode("utf-8")
            except UnicodeDecodeError:
                r.encoding = r.apparent_encoding  # let charset_normalizer guess
        return r.url, r.text


def html_to_text(html: str) -> tuple[str, str, str]:
    """HTML -> (title, clean text, full text).

    trafilatura keeps the main content and drops menus, footers and cookie banners.
    On busy homepages it sometimes keeps almost nothing, so if it returns very little we
    fall back to BeautifulSoup's plain get_text() (noisier, but nothing is lost).
    Footers often hold the only email address, and trafilatura drops footers, so we add
    any emails found anywhere on the page as a final line (the LLM must quote from
    this text, so the email has to be IN it).
    """
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    full_text = soup.get_text(" ", strip=True)  # incl. menus + footer ("© 2026 Fenopix Technologies")

    text = trafilatura.extract(html, include_tables=True, include_comments=False, favor_recall=True) or ""
    if len(text) < 300:
        for tag in soup(["nav"]):
            tag.decompose()
        text = soup.get_text("\n", strip=True)

    emails = {m.lower() for m in EMAIL_RE.findall(html) if not m.lower().endswith((".png", ".jpg", ".webp", ".svg"))}
    emails |= {a["href"][7:].split("?")[0].lower() for a in soup.select('a[href^="mailto:"]')}
    emails = {e for e in emails if EMAIL_RE.fullmatch(e)}
    if emails:
        text += "\nEmails on this page: " + ", ".join(sorted(emails))
    # Collapse runs of blank lines / spaces: saves tokens, changes no meaning.
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return title, text, full_text


def same_site_links(html: str, base_url: str) -> list[tuple[str, str]]:
    """Every link on the page that stays on the same site, as (url, visible link text).

    Skips other websites, mailto:/tel:/javascript:, files (.pdf, images...) and legal/login
    paths; drops ?query and #fragment. Used by pick_links (2a: our code picks) and by the
    agent's list_links tool (2b: the LLM picks).
    """
    skip_words: list[str] = settings.load()["research"]["skip_path_words"]
    site = domain_of(base_url)
    links = []
    for a in BeautifulSoup(html, "lxml").find_all("a", href=True):
        url = urljoin(base_url, a["href"])
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or domain_of(url) != site:
            continue  # other websites (and mailto:, tel:, javascript:) are out of scope
        if parts.path.lower().endswith(SKIP_EXTENSIONS) or any(w in parts.path.lower() for w in skip_words):
            continue
        url = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))  # drop ?query and #fragment
        links.append((url, a.get_text(" ", strip=True)))
    return links


def pick_links(html: str, base_url: str) -> dict[str, str]:
    """Choose at most one same-site link per page type. Returns {page_type: url}."""
    keywords: dict[str, list[str]] = settings.load()["research"]["page_keywords"]
    candidates: dict[str, list[str]] = {t: [] for t in keywords}

    for url, text in same_site_links(html, base_url):
        # The URL path is stronger evidence than the link text ("Talk to us about..."
        # pointing at /contact is a contact page), so look at the path first.
        path, link_text = urlsplit(url).path.lower(), text.lower()
        if len(link_text.split()) > 4:
            link_text = ""  # menu links are short ("About us"); "Read about how X..." is a blog teaser
        page_type = next((t for t, words in keywords.items() if any(w in path for w in words)), None) or next(
            (t for t, words in keywords.items() if any(w in link_text for w in words)), None
        )
        if page_type:
            candidates[page_type].append(url)

    chosen: dict[str, str] = {}
    used = {base_url.rstrip("/")}
    for page_type, urls in candidates.items():
        # Shortest path first: /about beats /about/team/leadership/jane-doe.
        for url in sorted(set(urls), key=lambda u: (urlsplit(u).path.count("/"), len(u))):
            if url.rstrip("/") not in used:
                chosen[page_type] = url
                used.add(url.rstrip("/"))
                break
    return chosen


def crawl(start_url: str) -> CrawlResult:
    """Fetch the homepage, then up to max_pages-1 key pages, politely and one at a time."""
    cfg = settings.load()["research"]
    session = PoliteSession(start_url)
    skipped: list[str] = []

    if not session.allowed(start_url):
        return CrawlResult(start_url, [], ["robots.txt disallows the homepage"])
    home = session.fetch_html(start_url)
    if not home:
        return CrawlResult(start_url, [], [f"homepage did not load: {session.last_error}"])
    home_url, home_html = home
    pages = [Page(home_url, "home", *html_to_text(home_html))]

    for page_type, url in list(pick_links(home_html, home_url).items())[: cfg["max_pages"] - 1]:
        if not session.allowed(url):
            skipped.append(f"robots.txt disallows {url}")
            continue
        fetched = session.fetch_html(url)
        if not fetched:
            skipped.append(f"{page_type} page did not load ({session.last_error}): {url}")
            continue
        final_url, html = fetched
        if any(p.url == final_url for p in pages):
            continue  # two links redirected to the same page
        title, text, full_text = html_to_text(html)
        if len(text) < 100:
            skipped.append(f"{page_type} page has almost no text (built with JavaScript?): {url}")
            continue
        pages.append(Page(final_url, page_type, title, text, full_text))

    if len(text := pages[0].text) < 200:
        skipped.append(f"homepage has only {len(text)} characters of text: probably built with JavaScript")
    return CrawlResult(start_url, pages, skipped)

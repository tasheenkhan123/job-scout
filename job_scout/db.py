"""SQLite storage. The only file that writes SQL.

Key idea: IDEMPOTENT saves. `domain` is the PRIMARY KEY, so saving the same company
twice updates its row instead of adding a second one. Running a search 1 time or
10 times leaves the same table.
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from job_scout import config
from job_scout.companies.models import Company

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    domain      TEXT PRIMARY KEY,   -- dedupe key, e.g. 'nilenso.com'
    name        TEXT NOT NULL,
    website     TEXT NOT NULL,
    city        TEXT NOT NULL,
    industry    TEXT NOT NULL,
    description TEXT,
    size        TEXT,               -- small / mid / large / unknown
    sources     TEXT NOT NULL,      -- comma-separated, e.g. 'llm,osm'
    first_seen  TEXT NOT NULL,      -- set once, never overwritten
    last_seen   TEXT NOT NULL       -- updated on every run that finds it
);

-- Phase 2a: the clean text of every crawled page. Kept so we can re-run extraction
-- (or Phase 2b's agent) without crawling again, and so every quote can be re-checked.
CREATE TABLE IF NOT EXISTS pages (
    url        TEXT PRIMARY KEY,
    domain     TEXT NOT NULL REFERENCES companies(domain),
    page_type  TEXT NOT NULL,       -- home / about / products / clients / careers / contact
    title      TEXT,
    text       TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS pages_by_domain ON pages(domain);

-- Phase 2a: one profile per company. The facts are JSON (CompanyProfile in
-- research/profile.py) because they're nested lists we always read as a whole.
CREATE TABLE IF NOT EXISTS profiles (
    domain        TEXT PRIMARY KEY REFERENCES companies(domain),
    site_ok       INTEGER NOT NULL,  -- 1 = this website really is the company's (code checks + LLM verdict)
    site_flags    TEXT,              -- why not, '; '-separated
    profile_json  TEXT,              -- NULL when we didn't spend an LLM call (site blocked / unreadable)
    facts_kept    INTEGER NOT NULL DEFAULT 0,
    facts_dropped INTEGER NOT NULL DEFAULT 0,  -- failed the grounding check
    researched_at TEXT NOT NULL
);

-- Phase 3: one email draft per company. Regenerating overwrites it (no history kept).
CREATE TABLE IF NOT EXISTS drafts (
    domain       TEXT PRIMARY KEY REFERENCES companies(domain),
    subject      TEXT NOT NULL,
    body         TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'draft',  -- draft / approved (she approves; nothing is ever sent)
    checks_json  TEXT,               -- the judge's checklist results for THIS text
    context_json TEXT,               -- what the writer was given (facts + chunks), shown on the review screen
    attempts     INTEGER NOT NULL DEFAULT 1,  -- 2 = the judge rejected the first try
    updated_at   TEXT NOT NULL
);
"""

# ON CONFLICT ... DO UPDATE is SQLite's "upsert": insert, or update if the key exists.
# COALESCE(new, old) = "use the new value unless it's empty", so a weaker source
# can't wipe out a description we already had. Same for size: a new 'unknown' must not
# overwrite an earlier real estimate. first_seen is NOT in the update list.
UPSERT = """
INSERT INTO companies
    (domain, name, website, city, industry, description, size, sources, first_seen, last_seen)
VALUES
    (:domain, :name, :website, :city, :industry, :description, :size, :sources, :now, :now)
ON CONFLICT(domain) DO UPDATE SET
    name        = excluded.name,
    website     = excluded.website,
    city        = excluded.city,
    industry    = excluded.industry,
    description = COALESCE(excluded.description, companies.description),
    size        = COALESCE(NULLIF(excluded.size, 'unknown'), companies.size, excluded.size),
    sources     = excluded.sources,
    last_seen   = excluded.last_seen
"""


def connect(path: str | None = None, check_same_thread: bool = True) -> sqlite3.Connection:
    """check_same_thread=False is for the API (Phase 5): FastAPI may open the connection in one
    worker thread and use it in another. Still safe there: each request gets its OWN connection."""
    path = path or config.DB_PATH
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["name"]
    conn.executescript(SCHEMA)
    return conn


def upsert_companies(conn: sqlite3.Connection, companies: list[Company]) -> tuple[int, int]:
    """Save companies. Returns (new_rows, updated_rows)."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    new = updated = 0
    with conn:  # one transaction: all rows are saved, or none are
        for c in companies:
            old = conn.execute("SELECT sources FROM companies WHERE domain = ?", (c.domain,)).fetchone()
            # Keep every source that has ever found this company (set union).
            sources = set(c.sources) | (set(old["sources"].split(",")) if old else set())
            conn.execute(
                UPSERT,
                {
                    "domain": c.domain,
                    "name": c.name,
                    "website": c.website,
                    "city": c.city,
                    "industry": c.industry,
                    "description": c.description,
                    "size": c.size,
                    "sources": ",".join(sorted(sources)),
                    "now": now,
                },
            )
            if old:
                updated += 1
            else:
                new += 1
    return new, updated


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_company(conn: sqlite3.Connection, domain: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM companies WHERE domain = ?", (domain,)).fetchone()


def save_pages(conn: sqlite3.Connection, domain: str, pages: list) -> None:
    """Replace this company's pages with the latest crawl (old pages we no longer picked
    would otherwise linger). One transaction, so a crash never leaves half a crawl."""
    now = _now()
    with conn:
        conn.execute("DELETE FROM pages WHERE domain = ?", (domain,))
        conn.executemany(
            "INSERT OR REPLACE INTO pages (url, domain, page_type, title, text, fetched_at) VALUES (?, ?, ?, ?, ?, ?)",
            [(p.url, domain, p.page_type, p.title, p.text, now) for p in pages],
        )


def save_profile(
    conn: sqlite3.Connection, domain: str, site_ok: bool, flags: list[str],
    profile_json: str | None, kept: int, dropped: int,
) -> None:
    """Upsert: researching a company again replaces its profile (idempotent, like companies)."""
    with conn:
        conn.execute(
            """INSERT INTO profiles (domain, site_ok, site_flags, profile_json, facts_kept, facts_dropped, researched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(domain) DO UPDATE SET
                 site_ok = excluded.site_ok, site_flags = excluded.site_flags,
                 profile_json = excluded.profile_json, facts_kept = excluded.facts_kept,
                 facts_dropped = excluded.facts_dropped, researched_at = excluded.researched_at""",
            (domain, int(site_ok), "; ".join(flags) or None, profile_json, kept, dropped, _now()),
        )


def researched_domains(conn: sqlite3.Connection) -> set[str]:
    return {r["domain"] for r in conn.execute("SELECT domain FROM profiles")}


def list_companies(
    conn: sqlite3.Connection, city: str, industry: str, exclude_sizes: list[str] = ()
) -> list[sqlite3.Row]:
    """Read companies, filtering at READ time: the table keeps every verified company
    (with its latest size), so a later run can correct a size label either way."""
    placeholders = ",".join("?" * len(exclude_sizes)) or "''"
    return conn.execute(
        f"""SELECT * FROM companies
            WHERE city = ? AND industry = ? AND COALESCE(size, 'unknown') NOT IN ({placeholders})
            ORDER BY name COLLATE NOCASE""",
        (city, industry, *exclude_sizes),
    ).fetchall()


# ---------- Phase 3: drafts ----------------------------------------------------------------
def save_draft(conn: sqlite3.Connection, domain: str, subject: str, body: str, checks_json: str | None,
               context_json: str | None = None, attempts: int = 1, status: str = "draft") -> None:
    """Upsert a draft. context_json=None keeps the stored context (used when she edits the text)."""
    with conn:
        conn.execute(
            """INSERT INTO drafts (domain, subject, body, status, checks_json, context_json, attempts, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(domain) DO UPDATE SET
                 subject = excluded.subject, body = excluded.body, status = excluded.status,
                 checks_json = excluded.checks_json,
                 context_json = COALESCE(excluded.context_json, drafts.context_json),
                 attempts = excluded.attempts, updated_at = excluded.updated_at""",
            (domain, subject, body, status, checks_json, context_json, attempts, _now()),
        )


def set_draft_status(conn: sqlite3.Connection, domain: str, status: str) -> None:
    with conn:
        conn.execute("UPDATE drafts SET status = ?, updated_at = ? WHERE domain = ?", (status, _now(), domain))


def get_draft(conn: sqlite3.Connection, domain: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM drafts WHERE domain = ?", (domain,)).fetchone()


def list_draftable(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Companies with a usable profile, plus their draft status if one exists."""
    return conn.execute(
        """SELECT c.domain, c.name, p.facts_kept, d.status, d.attempts
           FROM profiles p JOIN companies c USING (domain) LEFT JOIN drafts d USING (domain)
           WHERE p.site_ok = 1 AND p.profile_json IS NOT NULL
           ORDER BY c.name COLLATE NOCASE"""
    ).fetchall()

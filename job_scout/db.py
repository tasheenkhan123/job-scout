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


def connect(path: str | None = None) -> sqlite3.Connection:
    path = path or config.DB_PATH
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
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

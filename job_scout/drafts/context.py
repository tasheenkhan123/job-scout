"""Context assembly: everything the writer may use about ONE company, in one small package.

Two sources:
  1. PROFILE FACTS (Phase 2a, SQLite `profiles`): already grounded, each with a source URL.
  2. RAG (Phase 2a's Chroma `company_pages`): for each of her strengths, search this company's
     chunks by meaning; keep the `chunks` closest overall. Embedding runs locally, so one search
     per strength costs no LLM tokens, and we learn WHICH strength matched each chunk.

Every item has a source URL, so the review screen can show where each claim came from.
"""

import json
from dataclasses import asdict, dataclass, field

from job_scout import db
from job_scout.companies import settings
from job_scout.drafts.cv import CV
from job_scout.research import knowledge


@dataclass
class Chunk:
    text: str
    url: str
    distance: float  # cosine distance: smaller = closer in meaning
    matched_strength: str  # which of her strengths found it


@dataclass
class Context:
    domain: str
    name: str
    website: str
    facts: list[dict] = field(default_factory=list)  # {"kind", "value", "source_url"}
    chunks: list[Chunk] = field(default_factory=list)

    @property
    def short_name(self) -> str:
        """"Fenopix Technologies Pvt Ltd" -> "Fenopix": for the greeting."""
        noise = set(settings.load()["research"]["name_noise_words"])
        words = [w for w in self.name.split() if w.lower().strip(".,") not in noise]
        short = " ".join(words) or self.name
        return short[0].upper() + short[1:]

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> "Context":
        d = json.loads(text)
        d["chunks"] = [Chunk(**c) for c in d.get("chunks", [])]
        return cls(**d)

    def as_prompt_text(self) -> str:
        """What the LLM sees: numbered facts F1.. and chunks C1.., so the judge can refer to them."""
        lines = [f"Company: {self.name} ({self.website})", "", "FACTS (checked against their website):"]
        lines += [f"F{i}. [{f['kind']}] {f['value']}" for i, f in enumerate(self.facts, 1)] or ["(none)"]
        lines += ["", "PASSAGES FROM THEIR WEBSITE (closest to the candidate's strengths):"]
        lines += [f"C{i}. {c.text}" for i, c in enumerate(self.chunks, 1)] or ["(none)"]
        return "\n".join(lines)


PROFILE_FIELDS = ["products", "clients", "tech_stack"]  # contacts are for HER, not for the email body


def profile_facts(profile: dict) -> list[dict]:
    facts = []
    if profile.get("what_they_do"):
        facts.append({"kind": "what_they_do", **_fact(profile["what_they_do"])})
    for kind in PROFILE_FIELDS:
        facts += [{"kind": kind, **_fact(f)} for f in profile.get(kind) or []]
    return facts


def _fact(f: dict) -> dict:
    return {"value": f["value"], "source_url": f["source_url"]}


def retrieve(domain: str, strengths: list[str], k: int) -> list[Chunk]:
    """One semantic search per strength, filtered to this company; merge, dedupe, keep the k closest."""
    best: dict[str, Chunk] = {}  # chunk text -> best match
    for strength in strengths:
        for hit in knowledge.search(strength, domain=domain, k=k):
            old = best.get(hit["text"])
            if old is None or hit["distance"] < old.distance:
                best[hit["text"]] = Chunk(hit["text"], hit["url"], hit["distance"], strength)
    return sorted(best.values(), key=lambda c: c.distance)[:k]


def build(conn, domain: str, cv: CV) -> Context:
    company = db.get_company(conn, domain)
    if company is None:
        raise SystemExit(f"Unknown company: {domain}")
    row = conn.execute("SELECT site_ok, profile_json FROM profiles WHERE domain = ?", (domain,)).fetchone()
    if row is None or not row["site_ok"] or not row["profile_json"]:
        raise SystemExit(f"{domain} has no usable profile yet. Run: python -m job_scout.research {domain}")
    k = settings.load()["drafts"]["chunks"]
    return Context(
        domain=domain,
        name=company["name"],
        website=company["website"],
        facts=profile_facts(json.loads(row["profile_json"])),
        chunks=retrieve(domain, cv.strengths, k),
    )

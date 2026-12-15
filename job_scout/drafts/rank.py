"""Fit ranking: which companies are worth an email? Free: no LLM calls.

Idea: put each company's one-line description and each of her strengths on the same
"map of meaning" (local MiniLM embeddings, the same model as the knowledge base), then
score a company by how close it sits to her NEAREST strength (cosine similarity, 0..1).

Why max and not average: a company only needs ONE strong link for a good email
(the writer picks one fact and one project), so one close strength is what matters.

Limits (say these in an interview): a one-line description is thin evidence, and MiniLM
knows nothing about company size or hiring. This is a sieve for a human, not a decision.
"""

import json
from dataclasses import dataclass

import numpy as np

from job_scout.companies import settings
from job_scout.drafts.cv import CV
from job_scout.research import knowledge


@dataclass
class Fit:
    domain: str
    name: str
    size: str
    text: str  # what was embedded
    score: float  # cosine similarity to the closest query (higher = better fit)
    matched: str  # which strength / target that was
    researched: bool  # already has a usable profile (Phase 2a)


def queries(cv: CV) -> list[str]:
    """Her CV strengths + the kind of work she is asking for (sources.toml [drafts] rank_targets)."""
    return list(cv.strengths) + settings.load()["drafts"].get("rank_targets", [])


def _unit(vectors) -> np.ndarray:
    m = np.asarray(vectors, dtype=np.float32)
    return m / np.linalg.norm(m, axis=1, keepdims=True)  # unit length: dot product = cosine similarity


def _what_they_do(profile_row) -> str | None:
    if profile_row and profile_row["profile_json"]:
        wtd = json.loads(profile_row["profile_json"]).get("what_they_do")
        return wtd and wtd.get("value")
    return None


def rank(conn, cv: CV) -> tuple[list[Fit], list[dict]]:
    """Returns (ranked companies, companies we can't judge because they have no description)."""
    drop = settings.load()["filter"]["drop_sizes"]
    profiles = {r["domain"]: r for r in conn.execute("SELECT domain, site_ok, profile_json FROM profiles")}
    rows, unknown = [], []
    for c in conn.execute("SELECT domain, name, size, description FROM companies ORDER BY name"):
        p = profiles.get(c["domain"])
        if (c["size"] or "unknown") in drop or (p and not p["site_ok"]):
            continue  # big company, or Phase 2a found the website isn't really theirs
        text = _what_they_do(p) or c["description"]  # researched profile beats the Phase 1 one-liner
        if text:
            rows.append({**dict(c), "text": f"{c['name']}: {text}"})
        else:
            unknown.append(dict(c))

    qs = queries(cv)
    embed = knowledge.embedder()
    q = _unit(embed(qs))
    texts = [c["text"] for c in rows]
    sims = _unit(embed(texts)) @ q.T  # one matrix multiply: every company vs every query
    fits = [
        Fit(c["domain"], c["name"], c["size"] or "unknown", t, float(s.max()), qs[int(s.argmax())],
            bool(profiles.get(c["domain"]) and profiles[c["domain"]]["profile_json"]))
        for c, t, s in zip(rows, texts, sims)
    ]
    return sorted(fits, key=lambda f: f.score, reverse=True), unknown


def show(fits: list[Fit], unknown: list[dict], top: int = 30) -> None:
    """R = already researched (has a profile)."""
    for i, f in enumerate(fits[:top], 1):
        print(f"{i:>2}. {f.score:.2f} {'R' if f.researched else ' '} {f.domain:<26} {f.size:<7} <- {f.matched[:40]}")
        print(f"      {f.text[:110]}")
    print()
    print(f"No description ({len(unknown)}):", ", ".join(u["domain"] for u in unknown))

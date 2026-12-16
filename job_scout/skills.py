"""Skills filter: rank companies by the skills she picks (Python, React, ...). Free: no LLM calls.

Two different signals, on purpose (say both in an interview):
- RANKING uses embeddings: the skill's sentence and each company's text go on the same "map of meaning"
  (the MiniLM model from rank.py), so "builds data pipelines" sits near Python even if the word never appears.
  Fuzzy, works for every company, but it is a guess.
- The "Uses Python" TAG uses an exact name match on a researched tech-stack fact. Strict, only for
  researched companies, but it is a fact with a source URL. A guess is never shown as a fact.
"""

import json
import re
import threading
from dataclasses import dataclass

import numpy as np

from job_scout.drafts.rank import _unit
from job_scout.research import knowledge


@dataclass(frozen=True)
class Skill:
    label: str
    text: str  # what gets embedded: a full sentence lands better on the map than one word
    names: tuple[str, ...]  # how a tech-stack fact spells it (lowercase)
    words: tuple[str, ...] = ()  # extra words that count as a mention in a description (no short, risky ones)


# A CURATED CATALOG: each skill needs a clean sentence to embed and the names to look for, which raw facts
# ("LLaMB", "NVIDIA RTX") can't give. The picker shows only the ones the saved companies MENTION (see
# available()), so the data decides the list. "Vibe coding" (building with an AI assistant) is AI / LLM apps.
SKILLS: dict[str, Skill] = {
    "python": Skill("Python", "Python programming: backend services, data pipelines and scripts in Python, Django or FastAPI",
                    ("python", "django", "flask", "fastapi")),
    "java": Skill("Java", "Java programming: enterprise backend services with Java and Spring Boot", ("java", "spring", "spring boot")),
    "javascript": Skill("JavaScript", "JavaScript programming: interactive websites and web apps", ("javascript", "js", "jquery")),
    "typescript": Skill("TypeScript", "TypeScript: typed JavaScript for large web apps", ("typescript", "ts")),
    "node": Skill("Node.js", "Node.js: JavaScript on the server, REST APIs and backend services", ("node", "node.js", "nodejs")),
    "react": Skill("React", "React: building web front ends and user interfaces", ("react", "react.js", "reactjs", "react native", "next.js")),
    "angular": Skill("Angular", "Angular: building web front ends with TypeScript", ("angular", "angularjs")),
    "php": Skill("PHP", "PHP programming: websites and web backends with Laravel or WordPress", ("php", "laravel", "wordpress")),
    "go": Skill("Go", "Go (Golang) programming: fast backend services and cloud tools", ("go", "golang")),
    "ruby": Skill("Ruby", "Ruby programming: web apps with Ruby on Rails", ("ruby", "rails", "ruby on rails")),
    "sql": Skill("SQL", "SQL databases: data storage, queries and analytics with PostgreSQL or MySQL",
                 ("sql", "postgres", "postgresql", "mysql", "sqlite", "bigquery")),
    "cpp": Skill("C/C++", "C and C++ programming: systems, embedded devices and high-performance software", ("c", "c++", "c/c++", "cpp")),
    "web": Skill("Web development", "Web development: building websites and web applications with HTML, CSS and JavaScript",
                 ("html", "html5", "css", "asp.net", "web development"), ("web app", "web apps", "website", "websites", "web development")),
    "mobile": Skill("Mobile apps", "Mobile app development for Android and iOS phones", ("android", "ios", "flutter", "kotlin", "swift"),
                    ("mobile", "android", "ios")),
    "data": Skill("Data & analytics", "Data engineering and analytics: data pipelines, warehouses, dashboards and insights",
                  ("databricks", "spark", "hive", "snowflake", "airflow", "data engineering"), ("data", "analytics", "big data")),
    "ml": Skill("Machine learning", "Machine learning: models trained on data, computer vision, NLP and deep learning",
                ("machine learning", "deep learning", "computer vision", "nlp", "pytorch", "tensorflow"), ("data science",)),
    "ai": Skill("AI / LLM apps", "AI apps built on large language models: chatbots, generative AI, agents and assistants",
                ("llm", "llms", "gpt", "openai", "claude", "generative ai", "genai", "llama", "langchain"),
                ("ai", "artificial intelligence", "chatbot", "chatbots")),
    "cloud": Skill("Cloud (AWS, Azure, GCP)", "Cloud computing on AWS, Azure or Google Cloud: deploying, hosting and scaling software",
                   ("aws", "amazon web services", "azure", "microsoft azure", "google cloud", "gcp"), ("cloud",)),
    "devops": Skill("DevOps", "DevOps: Docker, Kubernetes, CI/CD pipelines and infrastructure as code",
                    ("kubernetes", "docker", "terraform", "devops", "ci/cd")),
    "testing": Skill("Testing / QA", "Software testing and quality assurance: test automation, Selenium, QA",
                     ("selenium", "testing", "qa", "test automation"), ("testing", "quality assurance")),
    "security": Skill("Cybersecurity", "Cybersecurity: protecting software, networks and data from attacks",
                      ("cybersecurity", "security"), ("security", "cybersecurity")),
    "uiux": Skill("UI/UX design", "UI and UX design: user research, product design and interfaces",
                  ("figma", "ui/ux"), ("ui/ux", "ux", "user experience", "product design")),
}


def parse(csv: str | None) -> list[str]:
    """"python, Java" -> ["python", "java"]. Unknown names raise ValueError (the API turns that into a 422)."""
    slugs = [s.strip().lower() for s in (csv or "").split(",") if s.strip()]
    bad = [s for s in slugs if s not in SKILLS]
    if bad:
        raise ValueError(f"Unknown skill(s): {', '.join(bad)}. Known: {', '.join(SKILLS)}.")
    return list(dict.fromkeys(slugs))  # drop repeats, keep order


def _named(name: str, fact: str) -> bool:
    """Whole-word match where + # . count as part of a word: "react" is in "React.js" and "AWS Lambda",
    but "java" is not in "JavaScript", "c" is not in "C#" or "Clojure", "js" is not in "Node.js"."""
    return re.search(rf"(?<![\w+#.]){re.escape(name)}(?![\w+#])", fact) is not None


def uses(profile: dict | None, slugs: list[str]) -> list[str]:
    """Labels of the picked skills that a researched tech-stack fact NAMES (a sourced fact, not a guess)."""
    stack = [str(f.get("value", "")).lower() for f in (profile or {}).get("tech_stack") or []]
    return [SKILLS[s].label for s in slugs if any(_named(n, fact) for n in SKILLS[s].names for fact in stack)]


# Names that are safe to look for in ordinary sentences too. "Go", "C", "Spring", "Swift", "React" are fine in a
# tech-stack fact, but in a description they are usually plain English ("go to market", "swift delivery").
TEXT_SAFE = {"python", "java", "javascript", "typescript", "node.js", "nodejs", "react.js", "reactjs", "react native", "angular",
             "php", "wordpress", "golang", "ruby on rails", "sql", "postgresql", "mysql", "c++", "flutter", "kotlin", "databricks",
             "snowflake", "machine learning", "deep learning", "computer vision", "nlp", "llm", "llms", "generative ai", "genai",
             "aws", "azure", "google cloud", "kubernetes", "docker", "devops", "selenium", "figma"}


def mentions(profile: dict | None, description: str, slug: str) -> bool:
    """Does this company mention the skill? A tech-stack fact naming it, or a safe word in what it does."""
    sk = SKILLS[slug]
    stack = [str(f.get("value", "")).lower() for f in (profile or {}).get("tech_stack") or []]
    p = profile or {}
    text = " ".join([description or "", (p.get("what_they_do") or {}).get("value") or "",
                     *[x.get("value") or "" for x in p.get("products") or []]]).lower()
    return (any(_named(n, fact) for n in sk.names for fact in stack)
            or any(_named(w, text) for w in (*sk.words, *(n for n in sk.names if n in TEXT_SAFE))))


_avail: dict = {"key": None, "skills": []}


def available(conn, key) -> list[dict]:
    """The skills at least one saved company mentions, most mentioned first, with the count. The catalog is
    curated; the DATA decides which of it is shown, so no option leads to an empty list."""
    with _lock:
        if _avail["key"] != key:
            profiles = {r["domain"]: json.loads(r["profile_json"]) for r in
                        conn.execute("SELECT domain, profile_json FROM profiles WHERE site_ok AND profile_json IS NOT NULL")}
            rows = conn.execute("SELECT domain, description FROM companies").fetchall()
            counts = {slug: sum(mentions(profiles.get(r["domain"]), r["description"], slug) for r in rows) for slug in SKILLS}
            ranked = sorted((slug for slug in SKILLS if counts[slug]), key=lambda s: -counts[s])  # stable: ties keep catalog order
            _avail.update(key=key, skills=[{"slug": s, "label": SKILLS[s].label, "count": counts[s]} for s in ranked])
        return _avail["skills"]


def company_text(row, profile: dict | None) -> str:
    """Everything we know about what a company does: researched facts first, the search's one-liner otherwise."""
    what = (profile or {}).get("what_they_do") or {}
    parts = [f"{row['name']}: {what.get('value') or row['description'] or ''}"]
    if profile:
        if products := [p["value"] for p in profile.get("products") or [] if p.get("value")][:4]:
            parts.append("Products: " + "; ".join(products))
        if stack := [t["value"] for t in profile.get("tech_stack") or [] if t.get("value")]:
            parts.append("Tech stack: " + ", ".join(stack))
    return ". ".join(parts)


# Company vectors are the slow part (one embedding per company), so they are cached until the data changes.
# The skill vectors are only 12 short sentences, embedded on demand.
_cache: dict = {"key": None, "vectors": {}}
_lock = threading.Lock()


def _vectors(conn, key) -> dict[str, np.ndarray]:
    with _lock:
        if _cache["key"] != key:
            profiles = {r["domain"]: json.loads(r["profile_json"]) for r in
                        conn.execute("SELECT domain, profile_json FROM profiles WHERE site_ok AND profile_json IS NOT NULL")}
            rows = conn.execute("SELECT domain, name, description FROM companies").fetchall()
            texts = [company_text(r, profiles.get(r["domain"])) for r in rows]
            m = _unit(knowledge.embedder()(texts)) if texts else np.zeros((0, 1))
            _cache.update(key=key, vectors={r["domain"]: v for r, v in zip(rows, m)})
        return _cache["vectors"]


def scores(conn, slugs: list[str], key) -> dict[str, tuple[float, str]]:
    """{domain: (score, closest skill label)}. Score = the AVERAGE closeness to the picked skills, so a company
    that fits Python AND React beats one that fits only Python. (rank.py uses the max, because one strong CV link
    is enough for an email; here she asked for all of these skills.)"""
    vectors = _vectors(conn, key)
    if not slugs or not vectors:
        return {}
    q = _unit(knowledge.embedder()([SKILLS[s].text for s in slugs]))
    domains = list(vectors)
    sims = np.stack([vectors[d] for d in domains]) @ q.T  # every company vs every picked skill
    return {d: (round(float(s.mean()), 2), SKILLS[slugs[int(s.argmax())]].label) for d, s in zip(domains, sims)}

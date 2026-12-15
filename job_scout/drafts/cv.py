"""Her CV, parsed ONCE into structured data (data/cv.json) that every draft reuses.

Why structured instead of pasting the raw CV into every prompt:
  - the writer only needs skills + projects (not school marks): smaller prompts;
  - the RAG step searches Chroma with her `strengths`;
  - the judge checks every claim the email makes about her against this list.
Parsing = 1 LLM call. Re-run it whenever the resume changes; data/cv.json can also be edited by hand.
"""

import json
import re
from pathlib import Path

from pydantic import BaseModel, Field
from pypdf import PdfReader

from job_scout import llm

CV_JSON = Path("data/cv.json")
EXTRA = Path("data/cv_extra.md")  # projects that aren't on the PDF yet (Job Scout)


class Project(BaseModel):
    name: str
    what: str  # one plain sentence: what it is
    tech: list[str] = []
    highlights: list[str] = []  # concrete things she built, close to the CV's own words


class CV(BaseModel):
    name: str
    email: str | None = None  # filled in by CODE, never sent to the LLM
    links: list[str] = []  # GitHub, LinkedIn, live demos
    education: str = ""  # one line
    skills: list[str] = []
    projects: list[Project] = []
    activities: list[str] = []
    strengths: list[str] = Field(default=[], description="3-5 short phrases; used to search company pages")


# ---------- Reading the file ------------------------------------------------------------
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE_RE = re.compile(r"\+?\d[\d\s-]{8,}\d")


def read_text(path: str | Path) -> str:
    """PDF or text file -> plain text, plus the extra projects file if it exists."""
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        text = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    else:
        text = path.read_text(encoding="utf-8")
    if EXTRA.exists():
        text += "\n\nEXTRA PROJECTS (not on the PDF yet):\n" + EXTRA.read_text(encoding="utf-8")
    return text


def redact(text: str) -> str:
    """Data minimisation: the LLM doesn't need her phone number or email, so it never sees them."""
    return PHONE_RE.sub("[phone removed]", EMAIL_RE.sub("[email removed]", text))


# ---------- Parsing (the one LLM call) -------------------------------------------------
SYSTEM = "You turn a CV into JSON. You only use what the CV says; you never add, guess or improve anything."

PROMPT = """Turn this CV into a JSON object with exactly these keys:
{{
  "name": "full name",
  "links": ["urls or url-like handles: GitHub, LinkedIn, live demos"],
  "education": "one line: degree, college, graduation year",
  "skills": ["each technology or skill named in the CV, one per item"],
  "projects": [{{"name": "...", "what": "one plain sentence", "tech": ["..."],
                 "highlights": ["2-5 concrete things built, close to the CV's own words"]}}],
  "activities": ["clubs, hackathons, certificates, one per item"],
  "strengths": ["3-5 short phrases describing what this person is good at building, based ONLY on the
                 projects and skills, e.g. 'LLM apps with RAG and grounding'"]
}}
Include every project, also the ones under EXTRA PROJECTS. Copy names exactly as written.

CV:
{text}"""


def parse(text: str) -> CV:
    raw = llm.ask_json(PROMPT.format(text=redact(text)), system=SYSTEM, max_tokens=3500)
    cv = CV.model_validate(raw)
    emails = EMAIL_RE.findall(text)
    cv.email = emails[0] if emails else None  # put the email back in code
    return cv


def _letters(s: str) -> str:
    # PDF text loses spaces ("ProgrammingLanguages"), so compare letters and digits only.
    return re.sub(r"[^a-z0-9]", "", s.lower())


def check(cv: CV, text: str) -> list[str]:
    """Light grounding (same idea as Phase 2a, simpler): every skill and project name the LLM
    returned should appear in the CV text. Returns warnings; she reviews cv.json anyway."""
    t = _letters(text)
    names = [("skill", s) for s in cv.skills] + [("project", p.name) for p in cv.projects]
    return [f"{kind} not found in the CV text: {name}" for kind, name in names if _letters(name) not in t]


def save(cv: CV) -> None:
    CV_JSON.parent.mkdir(parents=True, exist_ok=True)
    CV_JSON.write_text(cv.model_dump_json(indent=2), encoding="utf-8")


def load() -> CV:
    if not CV_JSON.exists():
        raise SystemExit("No data/cv.json yet. Run: python -m job_scout.drafts cv <path-to-cv.pdf>")
    return CV.model_validate(json.loads(CV_JSON.read_text(encoding="utf-8")))

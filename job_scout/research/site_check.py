"""Is this website really the company's own site? Cheap checks in code, before any LLM call.

Catches the Phase 1 problems:
  - hijacked / parked domains (BrillMindz -> a gambling page): suspicious words on the page
  - wrong-but-live sites: the company's name never appears on the pages

Limitation: a name check can't tell two companies with the same name apart
(Zeta, the Bengaluru fintech, vs Zeta Global in New York). That needs MEANING, so the LLM
also judges it during profile extraction (same call, no extra cost). See profile.py.
"""

import re
from dataclasses import dataclass, field

from job_scout.companies import settings
from job_scout.companies.normalize import domain_of
from job_scout.research.crawl import Page


@dataclass
class SiteCheck:
    name_found: bool
    flags: list[str] = field(default_factory=list)  # human-readable problems; empty = looks fine

    @property
    def blocked(self) -> bool:
        """True = don't spend an LLM call on this site at all."""
        return any(f.startswith(("suspicious", "no pages")) for f in self.flags)


def _squash(text: str) -> str:
    """Lower-case, letters and digits only: 'Code-Wave Pvt. Ltd' -> 'codewavepvtltd'."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def name_variants(name: str) -> list[str]:
    """'Sourcebits (Ascendum Digital)' -> ['sourcebits', 'ascendumdigital'];
    'Nilenso Software' -> ['nilenso']. Noise words (pvt, ltd, software...) are dropped."""
    noise = set(settings.load()["research"]["name_noise_words"])
    variants = []
    for part in re.split(r"[()]", name):
        words = [w for w in re.findall(r"[a-z0-9]+", part.lower()) if w not in noise]
        squashed = "".join(words)
        if len(squashed) >= 3:  # 'ai' alone would match almost anything
            variants.append(squashed)
    return variants or [_squash(name)]


def check_site(company_name: str, start_url: str, pages: list[Page]) -> SiteCheck:
    if not pages:
        return SiteCheck(False, ["no pages could be read"])

    cfg = settings.load()["research"]
    # full_text, not text: the company's legal name is often only in the footer.
    all_text = " ".join(p.title + " " + (p.full_text or p.text) for p in pages)
    squashed = _squash(all_text)  # so 'Code Wave' on the page still matches 'Codewave'
    name_found = any(v in squashed for v in name_variants(company_name))

    flags = []
    lower = all_text.lower()
    hits = [w for w in cfg["suspicious_words"] if w in lower]
    if hits:
        flags.append(f"suspicious words on site: {', '.join(hits)}")
    if not name_found:
        flags.append(f"company name '{company_name}' not found on the site")
    if domain_of(pages[0].url) != domain_of(start_url):
        flags.append(f"homepage redirected to another domain: {domain_of(pages[0].url)}")
    return SiteCheck(name_found, flags)

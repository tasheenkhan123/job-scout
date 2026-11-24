"""LLM adapter: ask the model to brainstorm companies from what it learned in training.

Broad (it knows companies nobody mapped in OSM) but UNTRUSTED: models invent plausible
company names and websites ("hallucination"). So nothing from here is kept until the
finder has checked that the website really loads (verify.py).
"""

from pydantic import BaseModel, ValidationError

from job_scout import llm
from job_scout.companies import settings
from job_scout.companies.models import Company
from job_scout.companies.normalize import clean_url
from job_scout.companies.sources.base import SourceError

SYSTEM = (
    "You are a careful research assistant. You only name companies you are confident "
    "really exist, with their real official website. You answer in JSON."
)

PROMPT = """List up to {how_many} real {industry} companies that have an office in {city}.
Focus on: {angle}.
Only small and mid-sized companies (roughly under 1,000 employees). No big multinationals or
famous large Indian IT firms. Skip any company whose official website you are not sure of.

Reply with a JSON object exactly like this:
{{"companies": [
  {{"name": "...", "website": "https://...", "description": "one short sentence on what they do"}}
]}}"""


class Suggestion(BaseModel):
    """What we expect for ONE company in the reply. Checked item by item."""

    name: str
    website: str
    description: str | None = None


class LlmSource:
    name = "llm"

    def __init__(self) -> None:
        self.cfg = settings.load()["llm"]

    def find_companies(self, city: str, industry: str) -> list[Company]:
        companies: list[Company] = []
        errors: list[str] = []
        for angle in self.cfg["angles"]:  # one LLM call per angle
            try:
                companies += self._ask(city, industry, angle)
            except SourceError as e:  # keep the other angles' results
                errors.append(str(e))
                print(f"  [llm] '{angle}' failed: {e}")
        if errors and not companies:
            raise SourceError("; ".join(errors))
        return companies

    def _ask(self, city: str, industry: str, angle: str) -> list[Company]:
        prompt = PROMPT.format(how_many=self.cfg["how_many"], industry=industry, city=city, angle=angle)
        try:
            data = llm.ask_json(prompt, system=SYSTEM, max_tokens=self.cfg["max_tokens"])
        except Exception as e:  # rate limit, bad JSON, network: one bad call shouldn't sink the search
            raise SourceError(f"LLM call failed ({type(e).__name__}: {e})") from e

        items = data.get("companies", [])
        companies, rejected = [], 0
        for item in items if isinstance(items, list) else []:
            try:
                s = Suggestion.model_validate(item)
            except ValidationError:
                rejected += 1
                continue
            url = clean_url(s.website)
            if not url:
                rejected += 1
                continue
            companies.append(
                Company(
                    name=s.name.strip(),
                    website=url,
                    city=city.lower(),
                    industry=industry.lower(),
                    description=s.description,
                    sources=[self.name],  # size is judged later, separately (size_filter.py)
                )
            )
        print(f"  [llm] '{angle}': {len(companies)} suggestions ({rejected} malformed, skipped)")
        return companies

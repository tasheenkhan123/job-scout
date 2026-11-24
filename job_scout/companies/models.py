"""The ONE shape every source must turn its data into."""

from typing import Literal

from pydantic import BaseModel, Field

from job_scout.companies.normalize import domain_of

Size = Literal["small", "mid", "large", "unknown"]


class Company(BaseModel):
    name: str
    website: str  # full URL; after verification it's the URL the site actually ends up on
    city: str
    industry: str  # the business area, e.g. "software". NOT the web domain (see `domain`).
    description: str | None = None
    size: Size | None = None  # None = nobody has judged it yet
    sources: list[str] = Field(default_factory=list)  # e.g. ["osm", "llm"]

    @property
    def domain(self) -> str:
        """The dedupe key, always derived from `website`, so the two can never disagree."""
        return domain_of(self.website) or ""

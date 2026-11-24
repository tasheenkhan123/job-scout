"""The shared interface every source adapter follows."""

from typing import Protocol

from job_scout.companies.models import Company


class Source(Protocol):
    """Anything with a `name` and this method counts as a Source (no inheritance needed).

    Rules for adapters:
      - return Company objects only (translate the source's own format here, not later)
      - set `sources=[self.name]` on each one
      - on failure, raise SourceError: the finder reports it and carries on with the others
    """

    name: str

    def find_companies(self, city: str, industry: str) -> list[Company]: ...


class SourceError(Exception):
    """A source couldn't deliver (server down, bad reply). Not fatal for the whole search."""

"""Registry: source name (as written in sources.toml) -> adapter class."""

from job_scout.companies.sources.base import Source, SourceError
from job_scout.companies.sources.llm_brainstorm import LlmSource
from job_scout.companies.sources.osm import OsmSource

REGISTRY: dict[str, type] = {
    "osm": OsmSource,
    "llm": LlmSource,
}


def enabled_sources(names: list[str]) -> list[Source]:
    unknown = [n for n in names if n not in REGISTRY]
    if unknown:
        raise SystemExit(f"Unknown source(s) in sources.toml: {unknown}. Known: {list(REGISTRY)}")
    return [REGISTRY[n]() for n in names]


__all__ = ["Source", "SourceError", "enabled_sources"]

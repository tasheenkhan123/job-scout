"""OpenStreetMap adapter: real offices that volunteers have mapped.

Two free public APIs, both no key:
  1. Nominatim: "Bengaluru" -> the city's OSM boundary id      (geocoding)
  2. Overpass:  "all offices tagged office=it inside that area" (a query language for map data)

Data is open (ODbL licence), but the servers are shared and often overloaded, so we
send an identifying User-Agent, retry with exponential backoff, and fall back to mirrors.
"""

import hashlib
import json
import time
from pathlib import Path

import requests

from job_scout import config
from job_scout.companies import settings
from job_scout.companies.models import Company
from job_scout.companies.normalize import clean_url
from job_scout.companies.sources.base import SourceError

# OSM turns a relation id into an "area id" by adding this number (an Overpass convention).
AREA_ID_OFFSET = 3_600_000_000

# (connect, read) timeouts. CONNECTING takes under a second when a server is up, so 10 s without a connection
# means "down, try the next mirror". The ANSWER may take ~40 s (timeout_seconds in sources.toml). One number
# for both made a down server cost 90 s per address before we moved on (measured 16 Dec: overpass-api.de
# took no connections while the two other mirrors answered in ~1 s).
CONNECT_TIMEOUT = 10

# Cached Overpass answers live next to the database (data/ is gitignored).
CACHE_DIR = Path(config.DB_PATH).parent / "cache"


class OsmSource:
    name = "osm"

    def __init__(self) -> None:
        cfg = settings.load()
        self.cfg = cfg["osm"]
        self.headers = {"User-Agent": cfg["user_agent"]}

    def find_companies(self, city: str, industry: str) -> list[Company]:
        tags = self.cfg["industry_tags"].get(industry.lower())
        if not tags:
            return []  # OSM has no tag for this industry; the other sources still run
        area_id = self._city_area_id(city)
        elements = self._overpass(self._build_query(area_id, tags))
        return [c for e in elements if (c := self._to_company(e, city, industry))]

    # --- steps -------------------------------------------------------------------------

    def _city_area_id(self, city: str) -> int:
        try:
            resp = requests.get(
                self.cfg["nominatim_url"],
                params={"q": city, "format": "json", "limit": 5},
                headers=self.headers,
                timeout=(CONNECT_TIMEOUT, 30),
            )
            resp.raise_for_status()
        except requests.RequestException as e:
            # As a SourceError, the finder skips OSM and keeps the other sources. Before (16 Dec) a network
            # error here was not caught and crashed the whole search.
            raise SourceError(f"city lookup failed ({type(e).__name__})") from e
        # A city is a boundary *relation* (an outline); skip points like a bus stop called "Bengaluru".
        for place in resp.json():
            if place.get("osm_type") == "relation":
                return AREA_ID_OFFSET + int(place["osm_id"])
        raise SourceError(f"OpenStreetMap doesn't know a city area called {city!r}")

    @staticmethod
    def _build_query(area_id: int, tags: list[str]) -> str:
        # "office=it" -> nwr["office"="it"](area.city);   nwr = nodes, ways and relations
        lines = []
        for tag in tags:
            key, value = tag.split("=", 1)
            lines.append(f'  nwr["{key}"="{value}"](area.city);')
        return "\n".join(
            ["[out:json][timeout:120];", f"area(id:{area_id})->.city;", "(", *lines, ");", "out tags;"]
        )

    def _overpass(self, query: str) -> list[dict]:
        """Run a query, using a cached answer if we have a recent one."""
        # Same query text -> same file name. A hash turns a long query into a short, safe name.
        cache_file = CACHE_DIR / f"overpass-{hashlib.sha256(query.encode()).hexdigest()[:16]}.json"
        max_age = self.cfg["cache_days"] * 86_400
        if cache_file.exists() and time.time() - cache_file.stat().st_mtime < max_age:
            print(f"  [osm] using cached answer ({cache_file.name})")
            return json.loads(cache_file.read_text())

        try:
            elements = self._overpass_live(query)
        except SourceError:
            # Every server busy: an older answer beats none (offices rarely move). Same "using cached"
            # words as above, so the page shows "using saved map data".
            if not cache_file.exists():
                raise
            days = (time.time() - cache_file.stat().st_mtime) / 86_400
            print(f"  [osm] using cached answer from {days:.0f} days ago (map servers busy)")
            return json.loads(cache_file.read_text())
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(elements))
        return elements

    def _overpass_live(self, query: str) -> list[dict]:
        """POST the query, retrying across mirrors with exponential backoff: 5s, 10s, 20s, ..."""
        last_error: Exception | None = None
        endpoints = self.cfg["overpass_endpoints"]
        attempts = self.cfg["max_attempts"]
        for attempt in range(attempts):
            url = endpoints[attempt % len(endpoints)]  # rotate through the mirrors
            try:
                resp = requests.post(
                    url, data={"data": query}, headers=self.headers, timeout=(CONNECT_TIMEOUT, self.cfg["timeout_seconds"])
                )
                resp.raise_for_status()
                return resp.json()["elements"]
            except (requests.RequestException, ValueError, KeyError) as e:
                last_error = e
                if attempt == attempts - 1:
                    break  # no point waiting after the final attempt
                wait = 5 * 2**attempt
                print(f"  [osm] {url} failed ({type(e).__name__}); retrying in {wait}s")
                time.sleep(wait)
        raise SourceError(f"all Overpass servers failed after {attempts} attempts: {last_error}")

    def _to_company(self, element: dict, city: str, industry: str) -> Company | None:
        """Translate one OSM element (a dict of tags) into our Company. None = not usable."""
        tags = element.get("tags", {})
        name = tags.get("name") or tags.get("name:en")
        raw_site = tags.get("website") or tags.get("contact:website") or tags.get("url")
        url = clean_url(raw_site) if raw_site else None
        if not name or not url:
            return None  # without a website we can't dedupe or research it (Phase 2)
        return Company(
            name=name,
            website=url,
            city=city.lower(),
            industry=industry.lower(),
            description=tags.get("description"),
            sources=[self.name],
        )

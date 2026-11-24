"""Turn messy website values into one comparable key: the web domain.

Sources write websites in many ways for the same company:
    "https://www.Nilenso.com/"   "nilenso.com"   "http://nilenso.com/about"
All of them must become "nilenso.com", or deduplication misses them.
"""

from urllib.parse import urlsplit


def clean_url(raw: str) -> str | None:
    """Return a usable absolute URL, or None if the value isn't a website at all."""
    raw = raw.strip().split(";")[0].strip()  # OSM sometimes stores "a.com;b.com"
    if not raw or " " in raw:
        return None
    if "://" not in raw:
        raw = "https://" + raw  # most sites support https today; the checker falls back to http
    return raw if domain_of(raw) else None


def domain_of(url: str) -> str | None:
    """'https://www.Nilenso.com/about' -> 'nilenso.com'. None if there is no real host."""
    if "://" not in url:
        url = "https://" + url
    try:
        host = urlsplit(url).hostname  # .hostname is already lower-case, port removed
    except ValueError:
        return None
    if not host or "." not in host:
        return None
    return host.removeprefix("www.")

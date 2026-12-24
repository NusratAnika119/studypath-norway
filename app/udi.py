"""Reads UDI's country-specific study permit page live, so answers follow UDI's current rules.

UDI personalises its pages by citizenship (?c=<ISO-3 code>). We fetch the page for
universities, keep the readable text, and return it with the link. If UDI can't be
reached, we return the link only, never a guess.
"""

import re
import time
from html.parser import HTMLParser

import httpx

from . import planner

_CACHE: dict[str, tuple[float, dict]] = {}
_TTL = 12 * 3600


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "nav", "header", "footer", "noscript"):
            self._skip += 1
        if tag in ("p", "li", "h1", "h2", "h3", "h4", "br", "div"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "nav", "header", "footer", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def _extract(html: str) -> str:
    p = _Text()
    p.feed(html)
    text = re.sub(r"[ \t]+", " ", "".join(p.parts))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    start = text.find("University college or university")
    if start == -1:
        start = text.find("Requirements of the student")
    return text[max(start, 0): max(start, 0) + 4000]


def country_rules(citizenship: str) -> dict:
    country = planner.norm_country(citizenship)
    url = planner.udi_country_url(country)
    if not url:
        return {"country": country, "ok": False, "url": "https://www.udi.no/en/want-to-apply/studies/",
                "text": "I couldn't match this country to a UDI page. Open UDI and choose your citizenship."}
    cached = _CACHE.get(url)
    if cached and time.time() - cached[0] < _TTL:
        return cached[1]
    try:
        resp = httpx.get(url, timeout=15, follow_redirects=True, headers={"User-Agent": "StudyPath/0.2"})
        resp.raise_for_status()
        text = _extract(resp.text)
        out = {"country": country, "ok": bool(text), "url": url, "text": text,
               "fetched_at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}
    except httpx.HTTPError:
        out = {"country": country, "ok": False, "url": url,
               "text": "UDI's page could not be loaded right now. Please open the link to read your country's rules."}
    _CACHE[url] = (time.time(), out)
    return out

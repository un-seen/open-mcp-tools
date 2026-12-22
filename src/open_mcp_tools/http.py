"""One polite HTTP call, with an error a person can act on."""
import logging
import re

import httpx

AGENT = "open-mcp-tools/0.1"
# httpx logs every URL it asks, and a URL holds what a person searched for.
logging.getLogger("httpx").setLevel(logging.WARNING)

KEEP = {"llc", "pllc", "pa", "pc", "pllp", "llp", "usa", "us", "md", "dds", "ne", "nw", "se", "sw", "po"}


def titled(text: str | None) -> str | None:
    """Register capitals as a person writes them: 1st St SW, 360 Dental Care PLLC."""
    if not text:
        return None
    word = lambda m: m[0].upper() if m[0].lower() in KEEP else m[0] if m[0][0].isdigit() else m[0].capitalize()
    return re.sub(r"[a-z0-9']+", word, text.lower())


class SourceError(Exception):
    """The source did not answer. Never read this as "nothing found"."""


async def fetch(method: str, url: str, *, source: str, **kw) -> dict:
    headers = {"User-Agent": AGENT, "Accept": "application/json", **kw.pop("headers", {})}
    last = ""
    for _ in range(2):
        try:
            async with httpx.AsyncClient(timeout=25, follow_redirects=True) as c:
                r = await c.request(method, url, headers=headers, **kw)
        except httpx.HTTPError as e:
            last = type(e).__name__
            continue
        if r.status_code >= 500:
            last = f"HTTP {r.status_code}"
            continue
        if r.status_code >= 400:
            raise SourceError(f"{source} refused the request (HTTP {r.status_code}).")
        try:
            return r.json()
        except ValueError:
            raise SourceError(f"{source} answered with something that is not JSON.") from None
    raise SourceError(f"{source} did not answer ({last}). Try again in a minute.")

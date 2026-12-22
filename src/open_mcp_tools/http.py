"""One polite HTTP call, with an error a person can act on, and the small readers every tool shares."""
import asyncio
import logging
import re

import httpx

# Sources that allow programs ask them to say what they are.
AGENT = "open-mcp-tools/0.1 (automated client; MCP server that looks up one public record at a time when a person asks)"
# httpx logs every URL it asks, and a URL holds what a person searched for.
logging.getLogger("httpx").setLevel(logging.WARNING)

KEEP = {"llc", "pllc", "pa", "pc", "pllp", "llp", "usa", "us", "md", "dds", "ne", "nw", "se", "sw", "po", "ii", "iii", "iv", "dme"}
SMALL = {"of", "at", "and", "the", "for", "in", "on", "to", "from"}


def titled(text: str | None) -> str | None:
    """Register capitals as a person writes them: 1st St SW, 360 Dental Care PLLC."""
    if not text:
        return None
    def word(m) -> str:
        w = m[0]
        if w in KEEP:
            return w.upper()
        return w if w[0].isdigit() or (w in SMALL and m.start()) else w.capitalize()
    return re.sub(r"[a-z0-9']+", word, text.lower())


class SourceError(Exception):
    """The source did not answer. Never read this as "nothing found"."""


async def fetch(method: str, url: str, *, source: str, text: bool = False, **kw):
    """The source's answer as JSON, or as text for a file that is not JSON."""
    headers = {"User-Agent": AGENT, "Accept": "*/*" if text else "application/json", **kw.pop("headers", {})}
    last = ""
    for _ in range(2):
        try:
            async with httpx.AsyncClient(timeout=25, follow_redirects=True) as c:
                r = await c.request(method, url, headers=headers, **kw)
        except httpx.HTTPError as e:
            last = type(e).__name__
            continue
        if r.status_code == 429:
            last = "it is asked too often"
            await asyncio.sleep(2)
            continue
        if r.status_code >= 500:
            last = f"HTTP {r.status_code}"
            continue
        if r.status_code >= 400:
            raise SourceError(f"{source} refused the request (HTTP {r.status_code}).")
        if text:
            return r.text
        try:
            return r.json()
        except ValueError:
            raise SourceError(f"{source} answered with something that is not JSON.") from None
    raise SourceError(f"{source} did not answer ({last}). Try again in a minute.")


async def matching_lines(url: str, *, source: str, needle: bytes = b""):
    """A large text file read as it arrives, never held whole: its first line, then each line with the needle in it.

    A download cut short raises, so half a file is never read as "nothing found"."""
    left, first = b"", True
    try:
        async with httpx.AsyncClient(timeout=25, follow_redirects=True) as c, \
                c.stream("GET", url, headers={"User-Agent": AGENT}) as r:
            if r.status_code >= 400:
                raise SourceError(f"{source} refused the request (HTTP {r.status_code}).")
            async for chunk in r.aiter_bytes(1 << 18):
                block, cut, left = (left + chunk).rpartition(b"\n")
                if not cut or not (first or needle in block):
                    continue
                for line in block.split(b"\n"):
                    if first or needle in line:
                        yield line.decode("utf-8", "replace").rstrip("\r")
                    first = False
    except httpx.HTTPError as e:
        raise SourceError(f"{source} did not answer ({type(e).__name__}). Try again in a minute.") from None
    if left and (first or needle in left):
        yield left.decode("utf-8", "replace").rstrip("\r")


def state_of(state: str | None) -> str | None:
    if not state or not state.strip():
        return None
    s = state.strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", s):
        raise ValueError("state is a two-letter code, such as TX.")
    return s


def npi_of(npi: str | None) -> str | None:
    if not npi or not npi.strip():
        return None
    d = re.sub(r"\D", "", npi)
    if len(d) != 10:
        raise ValueError("An NPI has ten digits, such as 1003000126.")
    return d


def number(text) -> float | None:
    """A number, or None where the source left the cell empty. Never 0 for "not given"."""
    try:
        return float(str(text).replace(",", ""))
    except ValueError:
        return None


def whole(text) -> int | None:
    n = number(text)
    return None if n is None else round(n)


def like(text: str) -> str:
    """A typed word as it goes into a "contains" search: its own wildcards taken out."""
    return re.sub(r"[%_\\]", " ", text).strip()

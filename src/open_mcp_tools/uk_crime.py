"""Crimes recorded by the police within a mile of a postcode in England or Wales, from data.police.uk."""
from collections import Counter

from mcp.server.fastmcp import FastMCP

from . import uk
from .http import SourceError, fetch

API = "https://data.police.uk/api"
SOURCE = "data.police.uk"
ATTRIBUTION = "Contains public sector information from data.police.uk, licensed under the Open Government Licence v3.0. " + uk.ATTRIBUTION

server = FastMCP("uk-crime")


def months_back(latest: str, n: int) -> list[str]:
    """The n months ending with the latest one, newest first: 2026-10, 2026-09, …"""
    y, m = map(int, latest.split("-")[:2])
    at = y * 12 + m - 1
    return [f"{(at - i) // 12}-{(at - i) % 12 + 1:02d}" for i in range(n)]


def rows_of(months: list[Counter], names: dict[str, str]) -> list[dict]:
    """One row for each kind of crime, most common first. `months` is newest first."""
    total = sum(months, Counter())
    every = sum(total.values())
    return [{"crime": names.get(k, k.replace("-", " ").capitalize()), "last_month": months[0][k], "total": n,
             "share": f"{100 * n / every:.0f}%"} for k, n in total.most_common()]


@server.tool()
async def crime_near(postcode: str, months: int = 3) -> dict:
    """Crimes the police recorded within a mile of a postcode in England or Wales, by kind, over the latest months published."""
    months = max(1, min(months, 6))
    p = await uk.place_of(postcode, ("England", "Wales"), "This tool covers England and Wales.")
    last = (await fetch("GET", f"{API}/crime-last-updated", source=SOURCE))["date"]
    asked = months_back(last, months)
    kinds = await fetch("GET", f"{API}/crime-categories", source=SOURCE, params={"date": asked[0]})
    # The site limits how fast it is asked, so the months are asked one after another.
    got = [await fetch("GET", f"{API}/crimes-street/all-crime", source=SOURCE,
                       params={"lat": p.latitude, "lng": p.longitude, "date": m}) for m in asked]
    counts = [Counter(c["category"] for c in month) for month in got]
    # A month with nothing in a two-mile-wide circle is a month the force has not sent, unless the place is empty.
    # Neither is "no crime", so an answer with a missing month is refused, not summed.
    empty = [m for m, c in zip(asked, counts) if not c]
    if empty:
        raise SourceError(f"data.police.uk has no crimes within a mile of {p.postcode} for {', '.join(sorted(empty))}. "
                          f"{p.force} may not have sent its figures, so this is not a count of zero. "
                          "The site lists missing months at https://data.police.uk/changelog/")
    rows = rows_of(counts, {k["url"]: k["name"] for k in kinds})
    every = sum(r["total"] for r in rows)
    span = uk.month_name(asked[0]) if months == 1 else f"{uk.month_name(asked[-1])} to {uk.month_name(asked[0])}"
    return {
        "rows": rows, "count": len(rows), "source": "data.police.uk", "attribution": ATTRIBUTION,
        "summary": f"The police recorded {every:,} crimes within a mile of {p.postcode} in {span}. "
                   f"The most common was {rows[0]['crime'].lower()}, {rows[0]['share']} of them. "
                   "This is a count, not a rate, so a busy centre shows more than a quiet street.",
    }


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

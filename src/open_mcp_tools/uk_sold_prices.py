"""What homes sold for in England and Wales, from HM Land Registry's Price Paid Data."""
import datetime
import re
from statistics import median

from mcp.server.fastmcp import FastMCP

from . import land_registry
from .http import titled

ATTRIBUTION = (
    "Contains HM Land Registry data © Crown copyright and database right 2021. "
    "This data is licensed under the Open Government Licence v3.0."
)
POSTCODE = re.compile(r"^([A-Z]{1,2}[0-9][A-Z0-9]?) ?([0-9][A-Z]{2})$")
TYPES = {"D": "Detached", "S": "Semi-detached", "T": "Terraced", "F": "Flat"}
KINDS = {name.lower(): letter for letter, name in TYPES.items()}
TENURES = {"F": "Freehold", "L": "Leasehold"}

server = FastMCP("uk-sold-prices")


def postcode_of(text: str) -> str:
    m = POSTCODE.match(re.sub(r"\s+", " ", text.strip().upper()))
    if not m:
        raise ValueError(f"{text!r} is not a full UK postcode. Type one such as BS3 4DN.")
    return f"{m[1]} {m[2]}"


def row_of(sale: dict) -> dict:
    parts = [sale["saon"], sale["paon"], sale["street"]]
    return {
        "date": sale["date"],
        "price_gbp": sale["price"],
        "address": ", ".join(titled(p) for p in parts if p),
        "town": titled(sale["town"]),
        "type": TYPES[sale["type"]],
        "tenure": TENURES.get(sale["tenure"]),
        "new_build": sale["new_build"],
    }


@server.tool()
async def sold_prices(postcode: str, type: str | None = None, since: int | None = None, limit: int = 50) -> dict:
    """Every recorded home sale at a full postcode in England or Wales, newest first."""
    pc = postcode_of(postcode)
    if type and type not in KINDS:
        raise ValueError(f"type is one of {', '.join(KINDS)}.")
    if since and not 1995 <= since <= 2100:
        raise ValueError("since is a year from 1995 on.")
    limit = max(1, min(limit, 200))
    got = await land_registry.ask("uk-sold-prices", postcode=pc)
    # Homes only: Land Registry's terms let addresses be shown in a residential price service, so the copy leaves out
    # the sales it files as "other" (shops, offices, land).
    rows = [row_of(r) for r in got["rows"]
            if (not type or r["type"] == KINDS[type]) and (not since or r["date"] >= f"{since}-01-01")][:limit]
    out = {"rows": rows, "count": len(rows), "attribution": ATTRIBUTION,
           "source": f"HM Land Registry Price Paid Data, published {datetime.date.fromisoformat(got['published']):%-d %B %Y}"}
    if rows:
        out["summary"] = (
            f"{len(rows)}{' or more' if len(rows) == limit else ''} recorded home sale{'' if len(rows) == 1 else 's'} at {pc}, "
            f"{rows[-1]['date'][:4]} to {rows[0]['date'][:4]}. Median £{median(r['price_gbp'] for r in rows):,.0f}. "
            f"Latest £{rows[0]['price_gbp']:,} on {rows[0]['date']}."
        )
    else:
        out["summary"] = f"HM Land Registry has no home sale on record at {pc} for this search. It covers England and Wales from 1995."
    return out


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

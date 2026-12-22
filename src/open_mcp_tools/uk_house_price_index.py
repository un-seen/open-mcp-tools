"""The average house price in a UK area, month by month, from the UK House Price Index."""
import datetime
import re

from mcp.server.fastmcp import FastMCP

from . import uk
from .http import fetch
from .uk_sold_prices import ENDPOINT, POSTCODE

ATTRIBUTION = ("Contains HM Land Registry data © Crown copyright and database right 2026. "
               "This data is licensed under the Open Government Licence v3.0.")
PREFIX = """PREFIX ukhpi: <http://landregistry.data.gov.uk/def/ukhpi/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
"""
KINDS = {"average": "averagePrice", "change": "percentageAnnualChange", "detached": "averagePriceDetached",
         "semi": "averagePriceSemiDetached", "terraced": "averagePriceTerraced", "flat": "averagePriceFlatMaisonette"}

server = FastMCP("uk-house-price-index")


async def ask(query: str) -> list[dict]:
    got = await fetch("GET", ENDPOINT, source="HM Land Registry", params={"query": PREFIX + query},
                      headers={"Accept": "application/sparql-results+json"})
    return [{k: v["value"] for k, v in b.items()} for b in got["results"]["bindings"]]


def words(name: str) -> frozenset[str]:
    """What tells one area from another: "Bristol, City of" and "City of Bristol" are the same place."""
    return frozenset(re.findall(r"[a-z]+", name.lower().replace("&", " and "))) - {"city", "of", "the", "and", "county", "council"}


def area_of(name: str, areas: dict[str, str]) -> tuple[str, str]:
    """The area a person means, as its name and address. `areas` is every area in the index."""
    want = words(name)
    if not want:
        raise ValueError("Type a council area, a county, a region, a country or a postcode.")
    same = [a for a in areas if words(a) == want]
    exact = [a for a in same if a.lower() == name.strip().lower()]
    if len(exact or same) == 1:
        found = (exact or same)[0]
        return found, areas[found]
    near = sorted(same or [a for a in areas if want & words(a)])[:6]
    raise ValueError(f"The index has no single area called {name.strip()!r}. "
                     + (f"Did you mean {', '.join(near)}?" if near else "It uses council areas, counties, regions and countries, or type a postcode."))


def change_of(n: float) -> str:
    return "0.0%" if abs(n) < 0.05 else f"{n:+.1f}%"


def row_of(b: dict) -> dict:
    gbp = lambda k: round(float(b[k])) if k in b else None
    return {"month": b["m"][:7], "average_gbp": gbp("average"),
            "year_change": change_of(float(b["change"])) if "change" in b else None,
            "detached_gbp": gbp("detached"), "semi_gbp": gbp("semi"), "terraced_gbp": gbp("terraced"), "flat_gbp": gbp("flat")}


@server.tool()
async def house_prices(area: str, months: int = 24) -> dict:
    """The average house price in a UK area each month, with the change over a year and the average by type of home."""
    months = max(1, min(months, 360))
    if POSTCODE.match(re.sub(r"\s+", " ", area.strip().upper())):
        area = (await uk.place_of(area, ("England", "Wales", "Scotland"),
                                  "Type the council area's name for Northern Ireland.")).council
    # The areas change when councils merge, so they are read from a recent month. The index runs about two months behind.
    recent = (datetime.date.today() - datetime.timedelta(days=120)).strftime("%Y-%m")
    listed = await ask(f'SELECT DISTINCT ?r ?l WHERE {{ ?s ukhpi:refMonth "{recent}"^^xsd:gYearMonth ; ukhpi:refRegion ?r . '
                       '?r rdfs:label ?l FILTER(lang(?l) = "en" || lang(?l) = "") }')
    name, address = area_of(area, {b["l"]: b["r"] for b in listed})
    rest = " ".join(f"OPTIONAL {{ ?s ukhpi:{p} ?{k} }}" for k, p in KINDS.items() if k != "average")
    # The address comes from the index's own list, never from what was typed.
    rows = [row_of(b) for b in await ask(
        f"SELECT ?m {' '.join('?' + k for k in KINDS)} WHERE {{ ?s ukhpi:refRegion <{address}> ; ukhpi:refMonth ?m ; "
        f"ukhpi:averagePrice ?average . {rest} }} ORDER BY DESC(?m) LIMIT {months}")]
    new = rows[0]
    said = f"The average house price in {name} was £{new['average_gbp']:,} in {uk.month_name(new['month'])}"
    turn = {"+": "up", "-": "down"}.get((new["year_change"] or "")[:1])
    said += f", {turn} {new['year_change'][1:]} over a year." if turn else "."
    return {"rows": rows, "count": len(rows), "source": "UK House Price Index, HM Land Registry", "attribution": ATTRIBUTION,
            "summary": f"{said} The latest months are first estimates and are revised as more sales are registered."}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

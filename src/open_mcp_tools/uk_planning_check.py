"""Conservation areas, Article 4 directions and listed buildings at a postcode in England, from planning.data.gov.uk."""
import asyncio

from mcp.server.fastmcp import FastMCP

from . import uk
from .http import fetch, titled

ENDPOINT = "https://www.planning.data.gov.uk/entity.json"
ATTRIBUTION = ("Planning data © Crown copyright and database right 2026, © Historic England. Licensed under the Open "
               "Government Licence v3.0. " + uk.ATTRIBUTION)
NEAR = 100
# In the order a buyer or builder needs them.
KINDS = {
    "conservation-area": "Conservation area",
    "article-4-direction-area": "Article 4 direction",
    "listed-building": "Listed building",
    "scheduled-monument": "Scheduled monument",
    "tree-preservation-zone": "Tree preservation zone",
    "green-belt": "Green belt",
    "national-park": "National park",
    "area-of-outstanding-natural-beauty": "National landscape",
    "site-of-special-scientific-interest": "Site of special scientific interest",
    "park-and-garden": "Registered park or garden",
    "world-heritage-site": "World heritage site",
}
# Each council supplies these itself, so a council that has supplied none must be named.
FROM_COUNCILS = {"conservation-area": "conservation areas", "article-4-direction-area": "Article 4 directions"}

server = FastMCP("uk-planning-check")


def row_of(e: dict, here: bool) -> dict:
    kind = KINDS[e["dataset"]]
    grade = e.get("listed-building-grade")
    name = (e.get("name") or "").strip()
    return {
        "kind": f"{kind}, Grade {grade}" if grade else kind,
        # Councils' short codes stay capitals: "HMO" is houses in multiple occupation.
        "name": (titled(name) if name.isupper() and " " in name else name) or None,
        "note": (e.get("notes") or "").strip() or None,
        "where": "At the centre" if here else f"Within {NEAR} m",
        "reference": e.get("reference") or None,
        "link": f"https://www.planning.data.gov.uk/entity/{e['entity']}",
    }


async def entities(params: list[tuple[str, str]], limit: int = 100) -> dict:
    # An ended designation is kept in the data with its end date, so only current ones are asked for.
    return await fetch("GET", ENDPOINT, source="planning.data.gov.uk", params=[*params, ("period", "current"), ("limit", limit)])


@server.tool()
async def planning_check(postcode: str) -> dict:
    """Conservation areas, Article 4 directions, listed buildings and other planning limits at or near an English postcode."""
    p = await uk.place_of(postcode, ("England",), "The national planning dataset covers England only.")
    kinds = [("dataset", k) for k in KINDS]
    area = f"statistical-geography:{p.council_code}"
    at, near, *councils = await asyncio.gather(
        entities([("latitude", p.latitude), ("longitude", p.longitude), *kinds]),
        entities([("geometry", uk.circle(p, NEAR)), ("geometry_relation", "intersects"), *kinds]),
        *(entities([("dataset", k), ("geometry_curie", area)], 1) for k in FROM_COUNCILS))
    here = {e["entity"] for e in at["entities"]}
    order = list(KINDS)
    found = sorted({e["entity"]: e for e in [*at["entities"], *near["entities"]]}.values(),
                   key=lambda e: (e["entity"] not in here, order.index(e["dataset"]), e.get("name") or ""))
    rows = [row_of(e, e["entity"] in here) for e in found]
    covers = sum(e["entity"] in here for e in found)
    more = " or more" if near["count"] > len(near["entities"]) else ""
    said = [f"Planning limits that cover the centre of {p.postcode}: {covers or 'none'}. "
            f"Others within {NEAR} metres: {len(found) - covers or 'none'}{more}."]
    missing = [name for name, got in zip(FROM_COUNCILS.values(), councils) if not got["count"]]
    if missing:
        said.append(f"The national dataset holds no {' and no '.join(missing)} anywhere in {p.council}, so ask the council about those.")
    return {"rows": rows, "count": len(rows), "source": "planning.data.gov.uk, Ministry of Housing, Communities and Local Government",
            "attribution": ATTRIBUTION, "summary": " ".join(said)}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

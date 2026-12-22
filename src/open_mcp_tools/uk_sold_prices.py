"""What homes sold for in England and Wales, from HM Land Registry's Price Paid Data.

The query follows one-roof's Land Registry source (MIT, github.com/vedzilla/one-roof).
"""
import re
from statistics import median

from mcp.server.fastmcp import FastMCP

from .http import fetch, titled

ENDPOINT = "https://landregistry.data.gov.uk/landregistry/query"
ATTRIBUTION = (
    "Contains HM Land Registry data © Crown copyright and database right 2021. "
    "This data is licensed under the Open Government Licence v3.0."
)
POSTCODE = re.compile(r"^([A-Z]{1,2}[0-9][A-Z0-9]?) ?([0-9][A-Z]{2})$")
TYPES = {
    "detached": "Detached",
    "semi-detached": "Semi-detached",
    "terraced": "Terraced",
    "flat-maisonette": "Flat",
}
KINDS = {"detached": "detached", "semi-detached": "semi-detached", "terraced": "terraced",
         "flat": "flat-maisonette"}

server = FastMCP("uk-sold-prices")


def postcode_of(text: str) -> str:
    m = POSTCODE.match(re.sub(r"\s+", " ", text.strip().upper()))
    if not m:
        raise ValueError(f"{text!r} is not a full UK postcode. Type one such as BS3 4DN.")
    return f"{m[1]} {m[2]}"


def query_of(postcode: str, kind: str | None, since: int | None, limit: int) -> str:
    # The postcode, kind and year are checked before they reach the query, so none can break out of it.
    # Homes only. Land Registry's terms let addresses be shown in a residential price service, so sales it
    # files as "other" (shops, offices, land) are left out.
    kinds = " ".join(f"lrcommon:{k}" for k in ([KINDS[kind]] if kind else KINDS.values()))
    after = f'FILTER(?date >= "{since}-01-01"^^xsd:date)' if since else ""
    return f"""PREFIX lrppi: <http://landregistry.data.gov.uk/def/ppi/>
PREFIX lrcommon: <http://landregistry.data.gov.uk/def/common/>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT ?amount ?date ?paon ?saon ?street ?town ?type ?new ?estate WHERE {{
  VALUES ?pc {{ "{postcode}"^^xsd:string }}
  ?addr lrcommon:postcode ?pc .
  ?t lrppi:propertyAddress ?addr ; lrppi:pricePaid ?amount ; lrppi:transactionDate ?date .
  VALUES ?type {{ {kinds} }}
  ?t lrppi:propertyType ?type .
  OPTIONAL {{ ?t lrppi:newBuild ?new }}
  OPTIONAL {{ ?t lrppi:estateType ?estate }}
  OPTIONAL {{ ?addr lrcommon:paon ?paon }}
  OPTIONAL {{ ?addr lrcommon:saon ?saon }}
  OPTIONAL {{ ?addr lrcommon:street ?street }}
  OPTIONAL {{ ?addr lrcommon:town ?town }}
  {after}
}} ORDER BY DESC(?date) LIMIT {limit}"""


def row_of(b: dict) -> dict:
    v = {k: x["value"] for k, x in b.items()}
    last = lambda k: v.get(k, "").rsplit("/", 1)[-1]
    parts = [v.get("saon"), v.get("paon"), v.get("street")]
    return {
        "date": v["date"][:10],
        "price_gbp": int(float(v["amount"])),
        "address": ", ".join(titled(p) for p in parts if p),
        "town": titled(v.get("town")),
        "type": TYPES.get(last("type")),
        "tenure": last("estate").capitalize() or None,
        "new_build": v.get("new") == "true",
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
    got = await fetch("GET", ENDPOINT, source="HM Land Registry",
                      params={"query": query_of(pc, type, since, limit)},
                      headers={"Accept": "application/sparql-results+json"})
    rows = [row_of(b) for b in got["results"]["bindings"]]
    out = {"rows": rows, "count": len(rows), "source": "HM Land Registry Price Paid Data", "attribution": ATTRIBUTION}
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

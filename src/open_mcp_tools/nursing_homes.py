"""US nursing homes: ratings, staffing, owner and fines (CMS Care Compare)."""
import re

from mcp.server.fastmcp import FastMCP

from .http import fetch, like, number, state_of, titled, whole

ENDPOINT = "https://data.cms.gov/provider-data/api/1/datastore/query/4pq5-n9py/0"
ATTRIBUTION = "Provider Information, Centers for Medicare & Medicaid Services (Care Compare). Public data."
FIELDS = {
    "name": "provider_name", "city": "citytown", "state": "state", "zip": "zip_code", "rating": "overall_rating",
    "inspection": "health_inspection_rating", "staffing": "staffing_rating", "quality": "qm_rating", "beds": "number_of_certified_beds",
    "nurse_hours": "reported_total_nurse_staffing_hours_per_resident_per_day", "turnover": "total_nursing_staff_turnover",
    "legal_owner": "legal_business_name", "ownership": "ownership_type", "chain": "chain_name", "fines": "number_of_fines",
    "fined": "total_amount_of_fines_in_dollars", "abuse": "abuse_icon", "phone": "telephone_number", "ccn": "cms_certification_number_ccn",
    "read_on": "processing_date"}

server = FastMCP("nursing-homes")


def body_of(name, city, state, zip, limit: int) -> dict:
    c = lambda prop, value, op="=": {"property": prop, "value": value, "operator": op}
    conditions = []
    if name and like(name):
        said = f"%{like(name)}%"
        # A home is often known by its chain or its legal owner, so a name is looked for in all three.
        conditions.append({"groupOperator": "or", "conditions": [
            c(p, said, "like") for p in ("provider_name", "chain_name", "legal_business_name")]})
    if city and like(city):
        conditions.append(c("citytown", like(city), "like"))
    if state_of(state):
        conditions.append(c("state", state_of(state)))
    if zip and zip.strip():
        if not re.fullmatch(r"\d{5}", zip.strip()[:5]):
            raise ValueError("A ZIP code has five digits, such as 78701.")
        conditions.append(c("zip_code", zip.strip()[:5]))
    if not conditions:
        raise ValueError("Give a nursing home or chain name, or a city, state or ZIP code.")
    return {"conditions": conditions, "properties": list(FIELDS.values()), "limit": limit, "schema": False,
            "sorts": [{"property": "overall_rating", "order": "desc"}, {"property": "provider_name", "order": "asc"}]}


def row_of(r: dict) -> dict:
    g = {k: (r.get(v) or "").strip() or None for k, v in FIELDS.items()}
    p = g["phone"] or ""
    return {
        **g, "name": titled(g["name"]), "city": titled(g["city"]), "legal_owner": titled(g["legal_owner"]), "chain": titled(g["chain"]),
        **{k: whole(g[k]) for k in ("rating", "inspection", "staffing", "quality", "beds", "fines")},
        "nurse_hours": None if number(g["nurse_hours"]) is None else round(number(g["nurse_hours"]), 2),
        "turnover": number(g["turnover"]), "fined": number(g["fined"]), "abuse": g["abuse"] == "Y",
        "phone": f"{p[:3]}-{p[3:6]}-{p[6:]}" if len(p) == 10 else g["phone"],
    }


@server.tool()
async def find_nursing_homes(name: str | None = None, city: str | None = None, state: str | None = None,
                             zip: str | None = None, limit: int = 50) -> dict:
    """US nursing homes by name, chain, owner or place, best rated first."""
    limit = max(1, min(limit, 200))
    got = await fetch("POST", ENDPOINT, source="CMS Care Compare", json=body_of(name, city, state, zip, limit))
    rows = [row_of(r) for r in got["results"]]
    n = int(got.get("count") or len(rows))
    said = f"{n:,} nursing {'home matches' if n == 1 else 'homes match'} this search"
    said += f"; the {len(rows)} best rated are shown." if n > len(rows) else "."
    return {"rows": rows, "count": n, "source": "CMS Care Compare", "attribution": ATTRIBUTION,
            "summary": said if rows else "No Medicare or Medicaid nursing home matches this search."}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

"""US hospitals by beds, with owner type and star rating (CMS)."""
from mcp.server.fastmcp import FastMCP

from .http import fetch, like, state_of, titled, whole

BEDS = "https://data.cms.gov/data-api/v1/dataset/8ba0f9b4-9493-4aa0-9f82-44ea9468d1b5/data"
STARS = "https://data.cms.gov/provider-data/api/1/datastore/query/xubh-q36u/0"
ATTRIBUTION = "Provider of Services file and Hospital General Information, Centers for Medicare & Medicaid Services. Public data."
COLUMNS = "PRVDR_NUM,FAC_NAME,ST_ADR,CITY_NAME,STATE_CD,ZIP_CD,PHNE_NUM,BED_CNT,PGM_TRMNTN_CD"

server = FastMCP("hospital-lookup")


def key_of(text: str | None) -> str:
    return " ".join(like(text or "").lower().replace(".", "").replace("-", " ").split())


def row_of(r: dict, stars: dict) -> dict:
    s, p = stars.get(r["PRVDR_NUM"], {}), r.get("PHNE_NUM") or ""
    return {
        "name": titled(r["FAC_NAME"]), "beds": whole(r["BED_CNT"]),
        "city": titled(r["CITY_NAME"]), "state": r["STATE_CD"], "type": s.get("hospital_type"), "ownership": s.get("hospital_ownership"),
        "rating": whole(s.get("hospital_overall_rating")), "emergency": {"Yes": True, "No": False}.get(s.get("emergency_services")),
        "address": titled(" ".join(r["ST_ADR"].split())), "zip": r["ZIP_CD"] or None, "phone": f"{p[:3]}-{p[3:6]}-{p[6:]}" if len(p) == 10 else None,
        "ccn": r["PRVDR_NUM"],
    }


@server.tool()
async def find_hospitals(state: str, city: str | None = None, name: str | None = None, limit: int = 50) -> dict:
    """Hospitals in a US state, most beds first, optionally in one city or by name."""
    state = state_of(state)
    if not state:
        raise ValueError("Give a state, such as TX.")
    limit = max(1, min(limit, 200))
    listed, size = [], 2000
    while True:
        page = await fetch("GET", BEDS, source="The CMS hospital file", params={
            "filter[PRVDR_CTGRY_CD]": "01", "filter[STATE_CD]": state, "filter[PGM_TRMNTN_CD]": "00",
            "column": COLUMNS, "size": size, "offset": len(listed)})
        listed += page
        if len(page) < size:
            break
    got = await fetch("POST", STARS, source="CMS Care Compare", json={
        "conditions": [{"property": "state", "value": state, "operator": "="}], "limit": 1000, "schema": False,
        "properties": ["facility_id", "hospital_type", "hospital_ownership", "hospital_overall_rating", "emergency_services"]})
    stars = {r["facility_id"]: r for r in got["results"]}
    # A certification number ending in a letter is a federal hospital's (VA, military): CMS does not keep those records up.
    listed = [r for r in listed if r["PRVDR_NUM"].isdigit()]
    rows = [row_of(r, stars) for r in listed if key_of(city) in ("", key_of(r["CITY_NAME"])) and key_of(name) in key_of(r["FAC_NAME"])]
    rows.sort(key=lambda r: (-(r["beds"] or 0), r["name"] or ""))
    n = len(rows)
    where = f"{city.strip()}, {state}" if city and city.strip() else state
    said = f"{n:,} Medicare-certified {'hospital' if n == 1 else 'hospitals'} in {where}" + (f" with “{name.strip()}” in the name" if name and name.strip() else "")
    if n and rows[0]["beds"]:
        said += f". The largest by beds is {rows[0]['name']} in {rows[0]['city']}, with {rows[0]['beds']:,} beds across its campuses" if n > 1 else f", with {rows[0]['beds']:,} beds"
    return {"rows": rows[:limit], "count": n, "source": "CMS Provider of Services file", "attribution": ATTRIBUTION,
            "summary": said + "." if n else f"No Medicare-certified hospital matches this search in {where}."}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

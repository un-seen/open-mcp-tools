"""US federal contracts, and who won them, from USAspending.gov."""
import re
from datetime import date, timedelta

from mcp.server.fastmcp import FastMCP

from .http import fetch

ENDPOINT = "https://api.usaspending.gov/api/v2/search/spending_by_award/"
ATTRIBUTION = "USAspending.gov, US Department of the Treasury. Public data."
FIELDS = ["Award ID", "Recipient Name", "Award Amount", "Awarding Agency", "Awarding Sub Agency",
          "Start Date", "End Date", "Description", "generated_internal_id"]

server = FastMCP("federal-contracts")


def body_of(company, keyword, state, since, limit, today: date) -> dict:
    if not (company or keyword):
        raise ValueError("Give a company, or a keyword for what was bought, such as cybersecurity.")
    for name, v in (("company", company), ("keyword", keyword)):
        if v and len(v.strip()) < 3:
            raise ValueError(f"{name} needs at least three letters.")
    if since and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", since):
        raise ValueError("since is a date, such as 2026-01-31.")
    start = since or (today - timedelta(days=365)).isoformat()
    if start < "2007-10-01":
        raise ValueError("USAspending starts on 2007-10-01.")
    f: dict = {"award_type_codes": ["A", "B", "C", "D"],
               "time_period": [{"start_date": start, "end_date": today.isoformat()}]}
    if company:
        f["recipient_search_text"] = [company.strip()]
    if keyword:
        f["keywords"] = [keyword.strip()]
    if state:
        if not re.fullmatch(r"[A-Za-z]{2}", state.strip()):
            raise ValueError("state is a two-letter code, such as VA.")
        f["recipient_locations"] = [{"country": "USA", "state": state.strip().upper()}]
    return {"filters": f, "fields": FIELDS, "limit": limit, "page": 1, "sort": "Award Amount", "order": "desc"}


def row_of(r: dict) -> dict:
    return {
        "company": r.get("Recipient Name"),
        "amount_usd": round(r.get("Award Amount") or 0),
        "agency": r.get("Awarding Agency"),
        "office": r.get("Awarding Sub Agency"),
        "start": r.get("Start Date"),
        "end": r.get("End Date"),
        "description": (r.get("Description") or "").strip()[:300] or None,
        "award_id": r.get("Award ID"),
        "url": f"https://www.usaspending.gov/award/{r['generated_internal_id']}" if r.get("generated_internal_id") else None,
    }


@server.tool()
async def find_contracts(company: str | None = None, keyword: str | None = None, state: str | None = None,
                         since: str | None = None, limit: int = 50) -> dict:
    """US federal contracts by winning company or by what was bought, largest first."""
    limit = max(1, min(limit, 100))
    body = body_of(company, keyword, state, since, limit, date.today())
    got = await fetch("POST", ENDPOINT, source="USAspending.gov", json=body)
    rows = [row_of(r) for r in got.get("results", [])]
    start = body["filters"]["time_period"][0]["start_date"]
    more = bool(got.get("page_metadata", {}).get("hasNext"))
    n = len({r["company"] for r in rows})
    return {
        "rows": rows, "count": len(rows), "source": "USAspending.gov", "attribution": ATTRIBUTION,
        "summary": (f"{'The largest ' if more else ''}{len(rows)} contracts with activity since {start}, "
                    f"held by {n} compan{'y' if n == 1 else 'ies'}. Amounts are the total obligated so far.")
        if rows else f"No federal contract with activity since {start} matches this search.",
    }


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

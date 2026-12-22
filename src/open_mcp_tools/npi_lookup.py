"""US healthcare providers from the National Provider Identifier registry (NPPES)."""
import re

from mcp.server.fastmcp import FastMCP

from .http import fetch, titled

ENDPOINT = "https://npiregistry.cms.hhs.gov/api/"
ATTRIBUTION = "National Plan and Provider Enumeration System (NPPES), Centers for Medicare & Medicaid Services. Public data."

server = FastMCP("npi-lookup")


def phone_of(p: str | None) -> str | None:
    d = re.sub(r"\D", "", p or "")
    return f"{d[:3]}-{d[3:6]}-{d[6:10]}" if len(d) >= 10 else None


def row_of(r: dict) -> dict:
    b = r.get("basic", {})
    org = r.get("enumeration_type") == "NPI-2"
    name = b.get("organization_name") if org else " ".join(
        x for x in (b.get("first_name"), b.get("last_name")) if x and x != "--")
    cred = None if org else (b.get("credential") or "").replace(".", "") or None
    # The practice address only: a mailing address can be someone's home.
    at = next((a for a in r.get("addresses", []) if a.get("address_purpose") == "LOCATION"), {})
    tax = r.get("taxonomies", [])
    main_tax = next((t for t in tax if t.get("primary")), tax[0] if tax else {})
    return {
        "npi": str(r.get("number")),
        "name": titled(name),
        "credential": cred,
        "kind": "Organization" if org else "Individual",
        "specialty": main_tax.get("desc"),
        "address": titled(" ".join(x for x in (at.get("address_1"), at.get("address_2")) if x)),
        "city": titled(at.get("city")),
        "state": at.get("state"),
        "zip": (at.get("postal_code") or "")[:5] or None,
        "phone": phone_of(at.get("telephone_number")),
        "active": b.get("status") == "A",
        "updated": b.get("last_updated"),
    }


def params_of(npi, name, specialty, city, state, zip, limit) -> list[dict]:
    """The registry searches people and organizations by different fields, so a name is asked both ways."""
    base = {"version": "2.1", "limit": limit}
    if npi:
        d = re.sub(r"\D", "", npi)
        if len(d) != 10:
            raise ValueError("An NPI has ten digits, such as 1003000126.")
        return [{**base, "number": d}]
    if not (name or specialty):
        raise ValueError("Give an NPI, a name, or a specialty with a city, state or ZIP code.")
    if state and not re.fullmatch(r"[A-Za-z]{2}", state.strip()):
        raise ValueError("state is a two-letter code, such as TX.")
    where = {k: v for k, v in (("city", city), ("state", state and state.strip().upper()), ("postal_code", zip)) if v}
    if specialty and not name and not where:
        raise ValueError("Add a city, state or ZIP code to a specialty search.")
    if specialty:
        base["taxonomy_description"] = specialty
    if not name:
        return [{**base, **where}]
    words = name.split()
    asks = [{**base, **where, "organization_name": name + "*"}]
    person = {"last_name": words[-1]} if len(words) == 1 else {"first_name": words[0], "last_name": words[-1]}
    return [{**base, **where, **person}, *asks]


@server.tool()
async def find_providers(npi: str | None = None, name: str | None = None, specialty: str | None = None,
                         city: str | None = None, state: str | None = None, zip: str | None = None,
                         limit: int = 50) -> dict:
    """US doctors, dentists, clinics and other providers by NPI, name, or specialty and place."""
    limit = max(1, min(limit, 200))
    rows, seen = [], set()
    for p in params_of(npi, name, specialty, city, state, zip, limit):
        got = await fetch("GET", ENDPOINT, source="The NPI registry", params=p)
        if got.get("Errors"):
            raise ValueError("The NPI registry: " + "; ".join(e.get("description", "") for e in got["Errors"]))
        for r in got.get("results", []):
            if r.get("number") not in seen:
                seen.add(r.get("number"))
                rows.append(row_of(r))
    more = len(rows) >= limit
    rows = rows[:limit]
    found = "1 provider matches" if len(rows) == 1 else f"{len(rows)}{' or more' if more else ''} providers match"
    return {
        "rows": rows, "count": len(rows), "source": "NPI registry (NPPES)", "attribution": ATTRIBUTION,
        "summary": f"{found} this search." if rows else "No provider in the NPI registry matches this search.",
    }


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

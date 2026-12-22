"""What drug and device companies paid US clinicians and hospitals (CMS Open Payments)."""
from mcp.server.fastmcp import FastMCP

from .http import fetch, like, npi_of, number, state_of, titled

BASE = "https://openpaymentsdata.cms.gov/api/1/datastore/query"
PEOPLE = f"{BASE}/d0a405f0-c18e-5ddd-b7c0-da4c688d2e99"
TOTALS = f"{BASE}/895260f5-1ce9-4e7d-9cb2-90564322eed2/0"
BY_COMPANY = f"{BASE}/e49defac-4013-408d-b36f-665fc0ad51b2/0"
COMPANIES = f"{BASE}/d5762bed-26ca-4035-91c9-9d67297dc77c/0"
ATTRIBUTION = "Open Payments, Centers for Medicare & Medicaid Services. Public data."
P = "covered_recipient_profile_"

server = FastMCP("doctor-payments")


def where(prop: str, value: str, operator: str = "=") -> dict:
    return {"property": prop, "value": value, "operator": operator}


def by_name(name: str | None, state: str | None) -> list[dict]:
    words = like(name or "").upper().split()
    if len(words) < 2:
        raise ValueError("Give an NPI, or a first and last name.")
    out = [where(P + "last_name", words[-1]), where(P + "first_name", words[0] + "%", "like")]
    return out + ([where(P + "state", state)] if state else [])


def total_of(r: dict) -> float:
    return round(sum(number(r.get(k)) or 0 for k in ("general_total_payment", "research_total_payment", "invested_total_amount")), 2)


def person_of(r: dict) -> dict:
    return {
        "doctor": titled(" ".join(x for x in (r[P + "first_name"], r[P + "last_name"]) if x)),
        "npi": r.get("covered_recipient_npi") or None,
        "specialty": (r.get(P + "primary_specialty") or "").split("|")[-1] or None,
        "city": titled(r.get(P + "city")),
        "state": r.get(P + "state") or None,
    }


async def company_years(company: str, limit: int) -> dict:
    """What a company reported each year, newest first."""
    if len(like(company)) < 3:
        raise ValueError("Give at least three letters of the company's name.")
    got = await fetch("POST", COMPANIES, source="Open Payments", json={
        "conditions": [where("amgpo_making_payment_name", f"%{like(company)}%", "like")], "limit": 500, "schema": False})
    kinds = ("general", "research", "investment")
    rows = [{"company": r["amgpo_making_payment_name"], "kind": "All payments", "year": r["program_year"],
             "payments": sum(int(number(r.get(k)) or 0) for k in ("trans_general", "trans_research", "trans_invested")),
             "total": round(sum(number(r.get(f"total_amount_{k}")) or 0 for k in kinds), 2)}
            for r in got["results"] if r["program_year"].isdigit()]
    rows.sort(key=lambda r: (r["year"], r["total"]), reverse=True)
    names, base = {r["company"] for r in rows}, {"source": "Open Payments", "attribution": ATTRIBUTION}
    if not rows:
        return {**base, "rows": [], "count": 0, "summary": f"No company named {company.strip()} reports to Open Payments."}
    newest = rows[0]["year"]
    paid, first = sum(r["total"] for r in rows if r["year"] == newest), min(r["year"] for r in rows)
    who = f"{len(names)} companies with {company.strip()} in the name" if len(names) > 1 else rows[0]["company"]
    return {**base, "rows": rows[:limit], "count": len(rows),
            "summary": f"{who} reported ${paid:,.0f} in payments to clinicians and teaching hospitals for {newest}, "
                       f"and ${sum(r['total'] for r in rows):,.0f} since {first}."}


@server.tool()
async def find_payments(name: str | None = None, npi: str | None = None, state: str | None = None,
                        company: str | None = None, limit: int = 50) -> dict:
    """What companies paid a US doctor, by NPI or by first and last name; or what one company paid each year."""
    npi, state = npi_of(npi), state_of(state)
    limit = max(1, min(limit, 200))
    if company and company.strip():
        if npi or (name and name.strip()):
            raise ValueError("Give a doctor or a company, not both.")
        return await company_years(company, limit)
    fields = [P + "id", "program_year", "covered_recipient_npi", *(P + k for k in ("first_name", "last_name", "city", "state", "primary_specialty")),
              "general_total_payment", "research_total_payment", "invested_total_amount",
              "general_total_transactions", "research_total_transactions", "invested_total_transactions"]
    ask = lambda url, conditions, **more: fetch("POST", url, source="Open Payments", json={
        "conditions": conditions, "limit": 200, "schema": False, "count": False, **more})
    if npi:
        whose = where("covered_recipient_npi", npi)
    else:
        # The totals have no index on names, so the person is found among the profiles first: 4 seconds, not 20.
        named = (await ask(PEOPLE, by_name(name, state), properties=[P + "id"]))["results"]
        whose = named and where(P + "id", [r[P + "id"] for r in named], "in")
    got = (await ask(TOTALS, [whose, where("program_year", "All")], properties=fields))["results"] if whose else []
    people = sorted(got, key=total_of, reverse=True)
    base = {"source": "Open Payments", "attribution": ATTRIBUTION}
    whom = npi and f"NPI {npi}" or " in ".join(x for x in (name.strip(), state) if x)
    if not people:
        return {**base, "rows": [], "count": 0, "summary": f"Open Payments has no reported payment to {whom}."}
    if len(people) > 1:
        rows = [{**person_of(r), "company": "All companies", "kind": "Total",
                 "payments": sum(int(number(r.get(k)) or 0) for k in ("general_total_transactions", "research_total_transactions", "invested_total_transactions")),
                 "total": total_of(r)} for r in people]
        return {**base, "rows": rows[:limit], "count": len(rows),
                "summary": f"{len(rows)}{' or more' if len(rows) >= 200 else ''} clinicians match {whom}. Look one up by NPI to see which companies paid them."}
    who = people[0]
    paid = await ask(BY_COMPANY, [where("recipient_id", who[P + "id"])], limit=500)
    rows = [{**person_of(who), "company": r["amgpo_name"], "kind": r["payment_type"],
             "payments": int(number(r["number_of_transaction"]) or 0), "total": number(r["total_amount"])} for r in paid["results"]]
    rows.sort(key=lambda r: r["total"] or 0, reverse=True)
    n = len({r["company"] for r in rows})
    return {**base, "rows": rows[:limit], "count": len(rows),
            "summary": f"{n} {'company' if n == 1 else 'companies'} reported ${total_of(who):,.2f} in payments to {person_of(who)['doctor']} "
                       "across the years CMS publishes."}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

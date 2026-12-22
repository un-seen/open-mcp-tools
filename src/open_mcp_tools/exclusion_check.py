"""People and businesses excluded from US federal healthcare programs (OIG's LEIE)."""
import csv
import io
import re

from mcp.server.fastmcp import FastMCP

from .http import SourceError, fetch, npi_of, state_of, titled

ENDPOINT = "https://oig.hhs.gov/exclusions/downloadables/UPDATED.csv"
ATTRIBUTION = "List of Excluded Individuals/Entities (LEIE), Office of Inspector General, US Department of Health and Human Services."
# Sections of the Social Security Act, in the words OIG gives them.
REASONS = {
    "1128a1": "Conviction of a program-related crime",
    "1128a2": "Conviction relating to patient abuse or neglect",
    "1128a3": "Felony conviction relating to healthcare fraud",
    "1128a4": "Felony conviction relating to controlled substances",
    "1128b1": "Misdemeanor conviction relating to healthcare fraud",
    "1128b2": "Conviction relating to obstruction of an investigation or audit",
    "1128b3": "Misdemeanor conviction relating to controlled substances",
    "1128b4": "License revoked, suspended or surrendered",
    "1128b5": "Excluded or suspended under a federal or state healthcare program",
    "1128b6": "Excessive charges, or unnecessary or substandard services",
    "1128b7": "Fraud, kickbacks and other prohibited activities",
    "1128b8": "Entity controlled by a sanctioned individual",
    "1128b14": "Default on a health education loan or scholarship",
    "1128b15": "Individual controlling a sanctioned entity",
    "1128b16": "False statement or misrepresentation of a material fact",
}

server = FastMCP("exclusion-check")


def words(text: str | None) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower().replace("'", ""))


def day_of(d: str) -> str | None:
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 and d != "00000000" else None


def row_of(r: dict) -> dict:
    code = r["EXCLTYPE"].strip()
    business = r["BUSNAME"].strip()
    # The file also gives a date of birth and a street address. Neither is passed on: the address can be a home.
    return {
        "name": titled(business or " ".join(x for x in (r["FIRSTNAME"], r["MIDNAME"], r["LASTNAME"]) if x.strip())),
        "kind": "Business" if business else "Person",
        "field": titled(r["SPECIALTY"].strip() or r["GENERAL"].strip()),
        "npi": r["NPI"] if r["NPI"].strip("0 ") else None,
        "city": titled(r["CITY"].strip()),
        "state": r["STATE"].strip() or None,
        "excluded_on": day_of(r["EXCLDATE"].strip()),
        "reason": REASONS.get(code, f"Section {code}"),
        "waiver": bool(r["WAIVERDATE"].strip("0 ")),
    }


def matches(r: dict, asked: list[str], npi: str | None, state: str | None) -> bool:
    if npi and r["NPI"].strip() != npi:
        return False
    if state and r["STATE"].strip() != state:
        return False
    if not asked:
        return True
    if r["BUSNAME"].strip():
        have = words(r["BUSNAME"])
        return all(any(h.startswith(a) for h in have) for a in asked)
    first, middle, last = words(r["FIRSTNAME"]), words(r["MIDNAME"]), words(r["LASTNAME"])
    if len(asked) == 1:
        return asked[0] in last
    # A person is matched on the whole last name, and on the start of a first name: Rob finds Robert.
    given = [a for a in asked if a not in last]
    return any(a in last for a in asked) and bool(given) and any(f.startswith(given[0]) for f in first) \
        and all(any(h.startswith(a) for h in first + middle) for a in given)


@server.tool()
async def check_exclusions(name: str | None = None, npi: str | None = None, state: str | None = None,
                           limit: int = 50) -> dict:
    """Whether a person or business is on the OIG exclusion list, by name or NPI."""
    asked, npi, state = words(name), npi_of(npi), state_of(state)
    if not (asked or npi):
        raise ValueError("Give a name or an NPI.")
    if asked and not npi and sum(map(len, asked)) < 3:
        raise ValueError("Give at least three letters of the name.")
    limit = max(1, min(limit, 200))
    people = list(csv.DictReader(io.StringIO(await fetch("GET", ENDPOINT, source="The OIG exclusion list", text=True))))
    # The list has had more than 80,000 entries for years. A short file is a broken download, not a clean result.
    if len(people) < 50_000 or not {"LASTNAME", "BUSNAME", "NPI", "EXCLTYPE", "EXCLDATE"} <= people[0].keys():
        raise SourceError("The OIG exclusion list did not arrive whole. Try again in a minute.")
    found = [row_of(r) for r in people if matches(r, asked, npi, state)]
    found.sort(key=lambda r: r["excluded_on"] or "", reverse=True)
    n, rows = len(found), found[:limit]
    whom = " and ".join(x for x in (name and name.strip(), npi and f"NPI {npi}", state) if x)
    if n:
        said = f"{n:,} {'entry' if n == 1 else 'entries'} on the exclusion list {'matches' if n == 1 else 'match'} {whom}. " \
               "A name can belong to more than one person: confirm the match on OIG's site before acting on it."
    else:
        said = f"No entry matches {whom} among the {len(people):,} on the current exclusion list."
        if npi:
            said += " Most entries have no NPI, so check the name as well."
    return {"rows": rows, "count": n, "source": "OIG exclusion list (LEIE)", "attribution": ATTRIBUTION, "summary": said}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

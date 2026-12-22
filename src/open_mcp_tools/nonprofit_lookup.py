"""US tax-exempt organizations: 501(c)(3) status, revenue and assets (IRS Business Master File)."""
import asyncio
import csv
import heapq
import re

from mcp.server.fastmcp import FastMCP

from .http import SourceError, matching_lines, number, state_of, titled

BASE = "https://www.irs.gov/pub/irs-soi/"
# The whole country in four files; each state also has its own, which is much quicker.
REGIONS = ("eo1", "eo2", "eo3", "eo4")
STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA "
             "RI SC SD TN TX UT VT VA WA WV WI WY PR".split())
ATTRIBUTION = "Exempt Organizations Business Master File, Internal Revenue Service. Public data."
CAUSES = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", (
    "Arts and culture", "Education", "Environment", "Animals", "Health care", "Mental health", "Diseases and disorders", "Medical research",
    "Crime and legal", "Employment", "Food and agriculture", "Housing", "Public safety and disaster relief", "Sports and recreation",
    "Youth development", "Human services", "International", "Civil rights", "Community improvement", "Philanthropy and grantmaking",
    "Science", "Social science", "Public benefit", "Religion", "Mutual benefit", "Unclassified")))
KINDS = {"02": "Private foundation", "03": "Private foundation", "04": "Private foundation", "10": "Church", "11": "School",
         "12": "Hospital or medical research"}

server = FastMCP("nonprofit-lookup")


def words(text: str | None) -> list[str]:
    return re.findall(r"[A-Z0-9]+", (text or "").upper().replace("'", "").replace("’", ""))


def ein_of(ein: str | None) -> str | None:
    if not ein or not ein.strip():
        return None
    d = re.sub(r"\D", "", ein)
    if len(d) != 9:
        raise ValueError("An EIN has nine digits, such as 74-2762542.")
    return d


def month_of(d: str) -> str | None:
    return f"{d[:4]}-{d[4:6]}" if re.fullmatch(r"[12]\d{3}(0[1-9]|1[0-2])", d) else None


def row_of(r: dict) -> dict:
    section = r["SUBSECTION"].lstrip("0")
    # The file also has a street address and an "in care of" name. A small charity's are often a person's own, so neither is passed on.
    return {
        "name": titled(r["NAME"].strip()), "ein": f"{r['EIN'][:2]}-{r['EIN'][2:]}",
        "status": "4947(a)(1) trust" if section == "92" else f"501(c)({section})" if section else None,
        "deductible": {"1": True, "2": False}.get(r["DEDUCTIBILITY"]),
        "kind": KINDS.get(r["FOUNDATION"], "Public charity") if section == "3" else None,
        "cause": CAUSES.get(r["NTEE_CD"][:1]), "city": titled(r["CITY"].strip()), "state": r["STATE"] or None,
        "revenue": number(r["REVENUE_AMT"]), "assets": number(r["ASSET_AMT"]) if r["REVENUE_AMT"] else None,
        "year_end": month_of(r["TAX_PERIOD"]), "exempt_since": month_of(r["RULING"]),
    }


def matches(r: dict, asked: list[str], ein: str | None, city: list[str], state: str | None) -> bool:
    if (ein and r["EIN"] != ein) or (state and r["STATE"] != state) or (city and words(r["CITY"]) != city):
        return False
    have = words(r["NAME"]) + words(r["SORT_NAME"])
    return all(any(h.startswith(a) for h in have) for a in asked)


async def search(file: str, needle: bytes, test, limit: int) -> tuple[int, list]:
    """How many in one file match, and the largest of them by revenue."""
    n, best, head = 0, [], None
    async for line in matching_lines(f"{BASE}{file}.csv", source="The IRS nonprofit file", needle=needle):
        cells = next(csv.reader([line]), [])
        if head is None:
            head = cells
            if not {"EIN", "NAME", "SUBSECTION", "REVENUE_AMT", "SORT_NAME"} <= set(head):
                raise SourceError("The IRS nonprofit file did not arrive as expected. Try again in a minute.")
            continue
        if len(cells) != len(head) or not test(r := dict(zip(head, cells))):
            continue
        n += 1
        size = number(r["REVENUE_AMT"])
        item = (float("-inf") if size is None else size, r["EIN"], r)
        heapq.heappush(best, item) if len(best) < limit else heapq.heappushpop(best, item)
    if head is None:
        raise SourceError("The IRS nonprofit file arrived empty. Try again in a minute.")
    return n, best


@server.tool()
async def find_nonprofits(name: str | None = None, ein: str | None = None, state: str | None = None, city: str | None = None,
                          limit: int = 50) -> dict:
    """US tax-exempt organizations by name, EIN or place, with 501(c) status, largest revenue first."""
    asked, ein, state, town = words(name), ein_of(ein), state_of(state), words(city)
    if state and state not in STATES:
        raise ValueError("Give a US state, DC or PR as two letters, such as TX.")
    if town and not state:
        raise ValueError("Give the state as well as the city.")
    if not (ein or asked or state):
        raise ValueError("Give a name, an EIN or a state.")
    if asked and not (ein or state) and sum(map(len, asked)) < 4:
        raise ValueError("Give more of the name, or a state.")
    limit = max(1, min(limit, 200))
    needle = (ein or max(asked, key=len, default="") or max(town, key=len, default="")).encode()
    test = lambda r: matches(r, asked, ein, town, state)  # noqa: E731
    files = [f"eo_{state.lower()}"] if state else REGIONS
    found = await asyncio.gather(*(search(f, needle, test, limit) for f in files))
    n = sum(c for c, _ in found)
    best = sorted((x for _, b in found for x in b), key=lambda x: (-x[0], x[1]))[:limit]
    rows = [row_of(r) for _, _, r in best]
    base = {"rows": rows, "count": n, "source": "IRS Business Master File", "attribution": ATTRIBUTION}
    where = " in ".join(x for x in (name and name.strip(), ", ".join(x for x in (city and city.strip(), state) if x)) if x)
    if not n:
        whom = f"EIN {ein[:2]}-{ein[2:]}" if ein else where
        return {**base, "summary": f"No organization on the IRS list of tax-exempt organizations matches {whom}. "
                                   "It may have lost its exemption. Churches, branches of a larger group and "
                                   "government bodies can be exempt without being on the list."}
    if n == 1:
        r = rows[0]
        said = f"{r['name']} (EIN {r['ein']}) is on the IRS list as a {r['status'] or 'tax-exempt'} organization"
        said += "" if r["deductible"] is None else ", and gifts to it are tax-deductible" if r["deductible"] else ", and gifts to it are not tax-deductible"
        said += "."
    else:
        said = f"{n:,} tax-exempt organizations match {where or 'this search'}"
        said += f"; the {len(rows)} with the most revenue are shown." if n > len(rows) else ", largest revenue first."
    return {**base, "summary": said}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

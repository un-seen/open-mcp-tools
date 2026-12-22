"""What a VIN says about a vehicle, and the recalls for that model (NHTSA)."""
import asyncio
import re

from mcp.server.fastmcp import FastMCP

from .http import fetch, titled, whole

DECODE = "https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVINValuesBatch/"
RECALLS = "https://api.nhtsa.gov/recalls/recallsByVehicle"
ATTRIBUTION = "Vehicle API (vPIC) and recalls, National Highway Traffic Safety Administration. Public data."
MOST = 20

server = FastMCP("vin-decoder")


def vins_of(text: str) -> list[str]:
    vins = list(dict.fromkeys(re.findall(r"[A-Z0-9*]+", (text or "").upper())))
    if not vins:
        raise ValueError("Give a VIN, such as 1HGCM82633A004352.")
    if len(vins) > MOST:
        raise ValueError(f"Give up to {MOST} VINs at a time.")
    wrong = [v for v in vins if len(v) != 17]
    if wrong:
        raise ValueError(f"A VIN has 17 characters; {wrong[0]} has {len(wrong[0])}.")
    return vins


def row_of(r: dict) -> dict:
    g = lambda k: (r.get(k) or "").strip() if (r.get(k) or "").strip() not in ("", "Not Applicable") else None
    codes = {c.strip() for c in (r.get("ErrorCode") or "").split(",")}
    engine = " ".join(x for x in (g("DisplacementL") and f"{float(g('DisplacementL')):.1f} L", g("EngineCylinders") and f"{g('EngineCylinders')}-cylinder") if x)
    plant = ", ".join(x for x in (titled(g("PlantCity")), titled(g("PlantState")), titled((g("PlantCountry") or "").split("(")[0].strip())) if x)
    return {
        "vin": r["VIN"], "year": whole(g("ModelYear")), "make": titled(g("Make")), "model": g("Model"), "trim": g("Trim") or g("Series"),
        "body": g("BodyClass"), "engine": engine or None, "fuel": g("FuelTypePrimary"), "transmission": g("TransmissionStyle"),
        "drive": g("DriveType"), "plant": plant or None, "maker": titled(g("Manufacturer")),
        # NHTSA error 1 is the check digit; 0 is a clean VIN.
        "valid": codes == {"0"}, "note": None if codes == {"0"} else g("ErrorText"),
    }


async def recalls_of(make, model, year) -> int | None:
    """Campaigns NHTSA lists for this make, model and year; None when they could not be read."""
    try:
        got = await fetch("GET", RECALLS, source="NHTSA recalls", params={"make": make, "model": model, "modelYear": year})
        return len({r["NHTSACampaignNumber"] for r in got["results"]})
    except Exception:  # noqa: BLE001
        return None


@server.tool()
async def decode_vins(vins: str) -> dict:
    """Year, make, model, engine and plant for up to 20 VINs, with the recalls listed for each model."""
    asked = vins_of(vins)
    got = await fetch("POST", DECODE, source="The NHTSA VIN decoder", data={"format": "json", "data": ";".join(asked)})
    rows = [row_of(r) for r in got["Results"]]
    cars = {(r["make"], r["model"], r["year"]) for r in rows if r["make"] and r["model"] and r["year"]}
    counts = dict(zip(cars, await asyncio.gather(*(recalls_of(*c) for c in cars))))
    for r in rows:
        r["recalls"] = counts.get((r["make"], r["model"], r["year"]))
    if len(rows) == 1:
        r = rows[0]
        car = " ".join(str(x) for x in (r["year"], r["make"], r["model"], r["trim"]) if x)
        said = f"{r['vin']} is a {car}." if car else f"NHTSA could not decode {r['vin']}."
        said += "" if r["valid"] else " This VIN has an error: check it against the vehicle."
        if r["recalls"]:
            said += f" NHTSA lists {r['recalls']} {'recall' if r['recalls'] == 1 else 'recalls'} for this model and year; not every one covers every vehicle."
    else:
        bad = sum(not r["valid"] for r in rows)
        said = f"{len(rows)} VINs decoded" + (f"; {bad} {'has an error' if bad == 1 else 'have errors'}." if bad else ".")
    return {"rows": rows, "count": len(rows), "source": "NHTSA vPIC", "attribution": ATTRIBUTION, "summary": said}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

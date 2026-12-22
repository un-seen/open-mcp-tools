"""A UK postcode as a place: its centre, its council and its police force.

Postcode centres come from the ONS Postcode Directory, through postcodes.io (MIT).
"""
import datetime
import math
from dataclasses import dataclass

from .http import SourceError, fetch
from .uk_sold_prices import postcode_of

ATTRIBUTION = "Postcode centres: contains OS, Royal Mail and National Statistics data © Crown copyright and database right."


@dataclass(frozen=True)
class Place:
    postcode: str
    country: str
    council: str
    council_code: str
    force: str
    latitude: float
    longitude: float
    easting: int
    northing: int


async def place_of(text: str, countries: tuple[str, ...], covers: str) -> Place:
    """Where a postcode is. `countries` are the ones the tool's source covers, and `covers` says so in words."""
    pc = postcode_of(text)
    try:
        p = (await fetch("GET", f"https://api.postcodes.io/postcodes/{pc.replace(' ', '')}", source="postcodes.io"))["result"]
    except SourceError as e:
        if "HTTP 404" in str(e):
            raise ValueError(f"{pc} is not a postcode in use today. Check it and try again.") from None
        raise
    if p["country"] not in countries:
        raise ValueError(f"{pc} is in {p['country']}. {covers}")
    if p["latitude"] is None or p["eastings"] is None:
        raise ValueError(f"The postcode directory has no location for {pc}.")
    return Place(pc, p["country"], council_name(p["admin_district"]), p["codes"]["admin_district"], p["pfa"],
                 p["latitude"], p["longitude"], p["eastings"], p["northings"])


def council_name(name: str) -> str:
    """The directory's "Bristol, City of" as a person writes it: City of Bristol."""
    first, comma, rest = name.partition(", ")
    return f"{rest} {first}" if comma else name


def month_name(month: str) -> str:
    """2026-10 as October 2026."""
    return datetime.date(int(month[:4]), int(month[5:7]), 1).strftime("%B %Y")


def circle(p: Place, metres: float) -> str:
    """A circle around the postcode's centre, as the text a map service reads."""
    up = metres / 111_320
    across = up / math.cos(math.radians(p.latitude))
    at = [(p.longitude + across * math.cos(i * math.pi / 8), p.latitude + up * math.sin(i * math.pi / 8)) for i in range(16)]
    return "POLYGON((" + ",".join(f"{x:.6f} {y:.6f}" for x, y in [*at, at[0]]) + "))"

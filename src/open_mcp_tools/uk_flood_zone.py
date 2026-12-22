"""The flood zone at a postcode in England, from the Environment Agency's Flood Map for Planning."""
import asyncio

from mcp.server.fastmcp import FastMCP

from . import uk
from .http import fetch

# The map service matches a plain bounding-box question against each shape's own bounding box, which puts dry
# places in a flood zone. These filters test the shape itself.
ENDPOINT = "https://environment.data.gov.uk/spatialdata/flood-map-for-planning-flood-zones/wfs"
LAYER = "dataset-04532375-a198-476e-985e-0579a0a11b47:Flood_Zones_2_3_Rivers_and_Sea"
ATTRIBUTION = "© Environment Agency copyright and/or database right. Licensed under the Open Government Licence v3.0. " + uk.ATTRIBUTION
NEAR = 100
MEANING = {
    "Zone 3": "High probability: 1% or more each year from rivers, or 0.5% or more from the sea, before defences are counted",
    "Zone 2": "Medium probability: between 0.1% and 1% each year from rivers, or 0.1% and 0.5% from the sea, before defences are counted",
    "Zone 1": "Low probability: under 0.1% each year from rivers or the sea",
}

server = FastMCP("uk-flood-zone")


def worst(features: list[dict]) -> tuple[str, str | None]:
    """The highest zone among the shapes, and what floods it. No shape means Zone 1."""
    zones = {f["properties"]["flood_zone"] for f in features}
    for code, name in (("FZ3", "Zone 3"), ("FZ2", "Zone 2")):
        if code in zones:
            said = {f["properties"]["flood_source"] for f in features if f["properties"]["flood_zone"] == code}
            river, sea = any("river" in s for s in said), any("sea" in s for s in said)
            return name, "Rivers and sea" if river and sea else "Sea" if sea else "Rivers"
    if zones:
        raise ValueError(f"The Environment Agency answered with a zone this tool does not know: {', '.join(sorted(zones))}.")
    return "Zone 1", None


async def shapes(test: str) -> list[dict]:
    got = await fetch("GET", ENDPOINT, source="The Environment Agency", params={
        "service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": LAYER, "count": 500,
        "outputFormat": "application/json", "propertyName": "flood_zone,flood_source", "cql_filter": test})
    return got["features"]


@server.tool()
async def flood_zone(postcode: str) -> dict:
    """The Environment Agency flood zone at the centre of an English postcode, and the highest within 100 metres."""
    p = await uk.place_of(postcode, ("England",), "The Environment Agency's flood zones cover England only.")
    point = f"POINT({p.easting} {p.northing})"
    here, near = map(worst, await asyncio.gather(
        shapes(f"INTERSECTS(shape,{point})"), shapes(f"DWITHIN(shape,{point},{NEAR},meters)")))
    rows = [{"where": where, "zone": zone, "source": source, "meaning": MEANING[zone]}
            for where, (zone, source) in (("Centre of the postcode", here), (f"Highest within {NEAR} metres", near))]
    said = f"The centre of {p.postcode} is in flood {here[0]}"
    said += (f", and part of the area within {NEAR} metres is in {near[0]}." if near[0] != here[0]
             else f", and nothing within {NEAR} metres is in a higher zone.")
    return {
        "rows": rows, "count": len(rows), "source": "Environment Agency, Flood Map for Planning", "attribution": ATTRIBUTION,
        "summary": f"{said} Flood zones count rivers and the sea, without defences. They leave out surface water.",
    }


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

"""HM Land Registry's two published price files, read from the copy hedwigai keeps.

HM Land Registry puts out both files whole every month. hedwigai copies them when they come out and answers one
postcode or one area at a time, with the figures and addresses as the files give them.
"""
from .http import fetch

COPY = "https://toolkit.hedwigai.com/open-data"


async def ask(path: str, **params) -> dict:
    return await fetch("GET", f"{COPY}/{path}", source="The copy of HM Land Registry's prices", params=params)

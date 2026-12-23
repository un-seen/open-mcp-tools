"""What each tool does with an answer and with a bad question, without the network."""
import asyncio
from datetime import date

import pytest

from open_mcp_tools import federal_contracts as fc
from open_mcp_tools import npi_lookup as npi
from open_mcp_tools import uk_sold_prices as uk
from open_mcp_tools.http import titled


def test_a_postcode_is_read_however_it_is_typed_and_nothing_else_gets_in():
    assert uk.postcode_of(" m20  2ws ") == uk.postcode_of("M202WS") == "M20 2WS"
    for bad in ("M20", "", 'M20 2WS" } #', "12345"):
        with pytest.raises(ValueError):
            uk.postcode_of(bad)


def test_a_sale_reads_as_a_person_writes_it_and_the_filters_hold(monkeypatch):
    sale = {"date": "2025-11-27", "price": 360000, "type": "F", "new_build": False, "tenure": "L",
            "paon": "20", "saon": "FLAT 1", "street": "LAPWING LANE", "town": "MANCHESTER"}
    old = sale | {"date": "1999-01-04", "type": "T", "tenure": "U"}

    async def ask(path, **params):
        assert (path, params) == ("uk-sold-prices", {"postcode": "M20 2WS"})
        return {"rows": [sale, old], "published": "2026-11-27"}
    monkeypatch.setattr(uk.land_registry, "ask", ask)
    got = lambda **k: asyncio.run(uk.sold_prices("m202ws", **k))
    assert got()["rows"][0] == {"date": "2025-11-27", "price_gbp": 360000, "address": "Flat 1, 20, Lapwing Lane",
                                "town": "Manchester", "type": "Flat", "tenure": "Leasehold", "new_build": False}
    assert got()["source"].endswith("published 27 November 2026") and got()["rows"][1]["tenure"] is None
    assert [got(type="terraced")["count"], got(since=2000)["count"], got(limit=1)["count"]] == [1, 1, 1]
    assert got(type="detached")["rows"] == []


def test_register_capitals_read_as_a_person_writes_them():
    assert titled("200 1ST ST SW") == "200 1st St SW"
    assert titled("360 DENTAL CARE PLLC") == "360 Dental Care PLLC"
    assert titled("THE UNIVERSITY OF TEXAS AT AUSTIN") == "The University of Texas at Austin"
    assert titled(None) is None


def test_a_mailing_address_is_never_shown():
    r = {"number": "1", "enumeration_type": "NPI-1", "basic": {"first_name": "ANN", "last_name": "LEE", "status": "A"},
         "addresses": [{"address_purpose": "MAILING", "address_1": "1 HOME LN", "city": "X", "state": "TX"}]}
    row = npi.row_of(r)
    assert row["address"] is None and row["name"] == "Ann Lee"


def test_a_name_is_asked_as_a_person_and_as_an_organization():
    person, org = npi.params_of(None, "Mayo Clinic", None, None, "mn", None, 5)
    assert person["last_name"] == "Clinic" and org["organization_name"] == "Mayo Clinic*" and org["state"] == "MN"


@pytest.mark.parametrize("given", [
    dict(npi="123"), dict(), dict(specialty="Dentist"), dict(specialty="Dentist", state="Texas")])
def test_a_provider_question_that_cannot_be_asked_says_why(given):
    a = {k: None for k in ("npi", "name", "specialty", "city", "state", "zip")} | given
    with pytest.raises(ValueError):
        npi.params_of(**a, limit=5)


def test_contracts_default_to_the_last_year():
    b = fc.body_of("Palantir", None, None, None, 5, date(2026, 12, 22))
    assert b["filters"]["time_period"] == [{"start_date": "2025-12-22", "end_date": "2026-12-22"}]
    for bad in (dict(company=None, keyword=None), dict(company="ab", keyword=None)):
        with pytest.raises(ValueError):
            fc.body_of(**bad, state=None, since=None, limit=5, today=date(2026, 12, 22))


def test_a_bounding_box_is_never_read_as_a_flood_zone_and_the_highest_zone_wins():
    from open_mcp_tools import uk_flood_zone as f
    shape = lambda zone, source: {"properties": {"flood_zone": zone, "flood_source": source}}
    assert f.worst([]) == ("Zone 1", None)
    assert f.worst([shape("FZ2", "sea"), shape("FZ3", "river")]) == ("Zone 3", "Rivers")
    assert f.worst([shape("FZ2", "river"), shape("FZ2", "sea")]) == ("Zone 2", "Rivers and sea")
    with pytest.raises(ValueError):
        f.worst([shape("FZ3b", "river")])


def test_months_run_back_over_a_new_year():
    from open_mcp_tools import uk_crime as c
    assert c.months_back("2026-02-01", 3) == ["2026-02", "2026-01", "2025-12"]


def test_an_area_is_found_by_either_way_of_writing_it_and_never_guessed():
    from open_mcp_tools import uk_house_price_index as h
    areas = {"City of Bristol": "b", "Somerset": "s", "North Somerset": "n", "Nottinghamshire": "x", "City of Nottingham": "y"}
    assert h.area_of("Bristol, City of", areas)[1] == h.area_of("bristol", areas)[1] == "b"
    assert h.area_of("Somerset", areas)[1] == "s"
    assert h.area_of("Nottingham", areas)[1] == "y"
    with pytest.raises(ValueError, match="North Somerset"):
        h.area_of("South Somerset", areas)
    with pytest.raises(ValueError):
        h.area_of("City of", areas)


def test_a_council_reads_as_a_person_writes_it():
    from open_mcp_tools import uk
    assert uk.council_name("Bristol, City of") == "City of Bristol"
    assert uk.council_name("York") == "York"

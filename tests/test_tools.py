"""What each tool does with an answer and with a bad question, without the network."""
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


def test_only_homes_are_asked_for():
    q = uk.query_of("M20 2WS", None, None, 50)
    assert "flat-maisonette" in q and "otherPropertyType" not in q
    assert "flat-maisonette" not in uk.query_of("M20 2WS", "detached", None, 50)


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

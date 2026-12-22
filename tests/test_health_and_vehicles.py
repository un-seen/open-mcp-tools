"""The exclusion list, payments, nursing home, hospital and VIN tools, without the network."""
import asyncio

import pytest

from open_mcp_tools import doctor_payments as pay
from open_mcp_tools import exclusion_check as oig
from open_mcp_tools import hospital_lookup as hosp
from open_mcp_tools import nursing_homes as nh
from open_mcp_tools import vin_decoder as vin
from open_mcp_tools.http import SourceError, npi_of, number, state_of

PERSON = dict(LASTNAME="SMITH", FIRSTNAME="ROBERT", MIDNAME="CLAY", BUSNAME="", GENERAL="IND- LIC HC SERV PRO", SPECIALTY="SURGERY", UPIN="",
              NPI="0000000000", DOB="19500101", ADDRESS="1 HOME LN", CITY="PENSACOLA", STATE="FL", ZIP="32501", EXCLTYPE="1128a3",
              EXCLDATE="20230920", REINDATE="00000000", WAIVERDATE="00000000", WVRSTATE="")
SHOP = {**PERSON, "LASTNAME": "", "FIRSTNAME": "", "MIDNAME": "", "BUSNAME": "101 FIRST CARE PHARMACY INC", "NPI": "1972902351", "STATE": "NY"}


def answers(monkeypatch, module, *given):
    """The module's requests answered in turn, and what it asked."""
    asked, left = [], list(given)

    async def fetch(method, url, **kw):
        asked.append(kw)
        return left.pop(0)
    monkeypatch.setattr(module, "fetch", fetch)
    return asked


def test_a_birth_date_and_a_home_address_are_never_passed_on():
    row = oig.row_of(PERSON)
    assert "1950" not in str(row) and "HOME" not in str(row).upper()
    assert row["npi"] is None and row["excluded_on"] == "2023-09-20" and row["reason"].startswith("Felony conviction")


@pytest.mark.parametrize("name,hit", [("Robert Smith", True), ("Rob Smith", True), ("Smith, Robert", True), ("smith", True),
                                      ("Robert Clay Smith", True), ("Robert Smithson", False), ("Roberta Smith", False),
                                      ("Ann Smith", False), ("Robert Dale Smith", False), ("Smi", False)])
def test_who_a_name_matches(name, hit):
    assert oig.matches(PERSON, oig.words(name), None, None) is hit


def test_a_business_is_matched_on_its_words_and_an_npi_exactly():
    assert oig.matches(SHOP, oig.words("First Care"), None, None) and not oig.matches(SHOP, oig.words("Second Care"), None, None)
    assert oig.matches(SHOP, [], "1972902351", None) and not oig.matches(SHOP, [], "1972902351", "TX")


def test_a_list_cut_short_is_an_error_and_not_a_clean_result(monkeypatch):
    answers(monkeypatch, oig, "LASTNAME,FIRSTNAME,BUSNAME,NPI,EXCLTYPE,EXCLDATE\nSMITH,BOB,,,,\n")
    with pytest.raises(SourceError):
        asyncio.run(oig.check_exclusions(name="Jane Roe"))


def test_an_empty_cell_is_not_a_zero():
    assert number("") is None and number(None) is None and number("0.00") == 0 and number("1,807") == 1807


def test_shared_checks_say_what_is_wrong():
    assert npi_of(" 1003000126 ") == "1003000126" and npi_of("") is None and state_of("tx") == "TX"
    for ask in (lambda: npi_of("123"), lambda: state_of("Texas"), lambda: pay.by_name("Smith", None), lambda: nh.body_of("", "", "", "", 5),
                lambda: nh.body_of("%", "", "", "", 5), lambda: vin.vins_of(""), lambda: vin.vins_of("1HGCM82633A00435")):
        with pytest.raises(ValueError):
            ask()


def person(id, **more):
    return {pay.P + "id": id, pay.P + "first_name": "JOHN", pay.P + "last_name": "SMITH", "general_total_payment": "10.5",
            "research_total_payment": "0.0", "invested_total_amount": "", "general_total_transactions": "2", **more}


def test_two_doctors_of_one_name_are_listed_and_never_added_up(monkeypatch):
    answers(monkeypatch, pay, {"results": [{pay.P + "id": "1"}, {pay.P + "id": "2"}]}, {"results": [person("1"), person("2")]})
    got = asyncio.run(pay.find_payments(name="John Smith"))
    assert got["count"] == 2 and {r["company"] for r in got["rows"]} == {"All companies"} and "Look one up by NPI" in got["summary"]


def test_nobody_of_that_name_asks_nothing_more(monkeypatch):
    asked = answers(monkeypatch, pay, {"results": []})
    assert asyncio.run(pay.find_payments(name="Jane Roe"))["count"] == 0 and len(asked) == 1


def test_a_company_is_added_up_by_year_and_a_total_row_is_not_counted_twice(monkeypatch):
    year = lambda y, n: {"amgpo_making_payment_name": "ACME", "program_year": y, "total_amount_general": n, "total_amount_research": "5", "trans_general": "2"}
    answers(monkeypatch, pay, {"results": [year("2024", "10"), year("2025", "20"), year("All", "30")]})
    got = asyncio.run(pay.find_payments(company="Acme"))
    assert [(r["year"], r["total"]) for r in got["rows"]] == [("2025", 25), ("2024", 15)] and "$40 since 2024" in got["summary"]
    with pytest.raises(ValueError):
        asyncio.run(pay.find_payments(company="Acme", name="John Smith"))


def test_a_nursing_home_is_found_by_its_chain_and_owner():
    either = nh.body_of("genesis", None, "nh", None, 5)["conditions"][0]
    assert {c["property"] for c in either["conditions"]} == {"provider_name", "chain_name", "legal_business_name"}


def test_hospitals_are_ranked_by_beds_and_federal_records_left_out(monkeypatch):
    bed = lambda n, ccn, beds: dict(PRVDR_NUM=ccn, FAC_NAME=n, ST_ADR="1  MAIN ST", CITY_NAME="ST. PAUL", STATE_CD="MN", ZIP_CD="55101", PHNE_NUM="", BED_CNT=beds)
    answers(monkeypatch, hosp, [bed("SMALL", "240001", "10"), bed("BIG", "240002", "900"), bed("VA HOSP", "24001F", "999"), bed("NONE", "240003", "")],
            {"results": [{"facility_id": "240002", "hospital_overall_rating": "Not Available", "emergency_services": "Yes"}]})
    got = asyncio.run(hosp.find_hospitals("mn", city="st paul"))
    assert [r["name"] for r in got["rows"]] == ["Big", "Small", "None"]
    assert got["rows"][0]["rating"] is None and got["rows"][0]["emergency"] is True and got["rows"][2]["beds"] is None


def test_vins_are_read_from_any_list_once_each():
    a, b = "1HGCM82633A004352", "5YJ3E1EA7KF317000"
    assert vin.vins_of(f"{a.lower()},\n{b} ; {a}") == [a, b]


def test_a_vin_with_an_error_is_marked():
    row = vin.row_of({"VIN": "X" * 17, "ErrorCode": "1,400", "ErrorText": "1 - Check Digit", "BodyClass": "Not Applicable", "Make": "HONDA"})
    assert row["valid"] is False and row["note"] and row["body"] is None and row["engine"] is None


def test_recalls_that_could_not_be_read_are_unknown_and_not_none_listed(monkeypatch):
    async def refuse(*a, **k):
        raise SourceError("no")
    monkeypatch.setattr(vin, "fetch", refuse)
    assert asyncio.run(vin.recalls_of("Honda", "Accord", 2003)) is None

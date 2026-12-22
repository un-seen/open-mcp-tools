"""The nonprofit tool, without the network."""
import asyncio

import httpx
import pytest

from open_mcp_tools import http
from open_mcp_tools import nonprofit_lookup as np
from open_mcp_tools.http import SourceError

REAL = httpx.AsyncClient
HEAD = ("EIN,NAME,ICO,STREET,CITY,STATE,ZIP,GROUP,SUBSECTION,AFFILIATION,CLASSIFICATION,RULING,DEDUCTIBILITY,FOUNDATION,ACTIVITY,ORGANIZATION,"
        "STATUS,TAX_PERIOD,ASSET_CD,INCOME_CD,FILING_REQ_CD,PF_FILING_REQ_CD,ACCT_PD,ASSET_AMT,INCOME_AMT,REVENUE_AMT,NTEE_CD,SORT_NAME")


def line(ein, name, city="AUSTIN", revenue="", section="03", sort=""):
    return (f"{ein},{name},% JANE ROE,1 HOME LN,{city},TX,78704-2646,0000,{section},3,1000,199608,1,15,994603000,1,01,202509,7,8,01,0,09,"
            f"{'5' if revenue else '0'},0,{revenue},S50Z,{sort}")


def served(monkeypatch, *lines, status=200, breaks=False):
    """The IRS answering with these lines, in chunks that cut them anywhere."""
    body, asked = "\r\n".join((HEAD, *lines)).encode(), []

    class Cut(httpx.AsyncByteStream):
        async def __aiter__(self):
            for i in range(0, len(body), 37):
                yield body[i:i + 37]
            if breaks:
                raise httpx.RemoteProtocolError("cut short")

    def answer(request):
        asked.append(request.url.path)
        return httpx.Response(status, stream=Cut())
    monkeypatch.setattr(http.httpx, "AsyncClient", lambda **kw: REAL(transport=httpx.MockTransport(answer), **kw))
    return asked


def find(**kw):
    return asyncio.run(np.find_nonprofits(**kw))


def test_one_state_is_one_file_and_the_country_is_four(monkeypatch):
    asked = served(monkeypatch, line("742762542", "FEEDING TEXAS"))
    find(name="feeding", state="tx")
    assert asked == ["/pub/irs-soi/eo_tx.csv"]
    find(ein="74-2762542")
    assert len(asked) == 5


def test_an_organization_is_read_whole_and_no_person_or_street_is_passed_on(monkeypatch):
    served(monkeypatch, line("742762542", "FEEDING TEXAS", revenue="44565033"))
    got = find(name="Feeding Texas", state="TX")
    row = got["rows"][0]
    assert row["ein"] == "74-2762542" and row["status"] == "501(c)(3)" and row["deductible"] is True and row["kind"] == "Public charity"
    assert row["revenue"] == 44565033 and row["year_end"] == "2025-09" and row["exempt_since"] == "1996-08"
    assert "ROE" not in str(got).upper() and "HOME" not in str(got).upper() and "tax-deductible" in got["summary"]


def test_the_largest_come_first_and_an_unknown_revenue_last_and_empty(monkeypatch):
    served(monkeypatch, line("100000001", "FOOD A"), line("100000002", "FOOD B", revenue="5"), line("100000003", "FOOD C", revenue="900"),
           line("100000004", "FOOD D", revenue="-3"))
    got = find(name="food", state="TX", limit=3)
    assert [r["name"] for r in got["rows"]] == ["Food C", "Food B", "Food D"] and got["count"] == 4 and "the 3 with" in got["summary"]
    last = find(name="food", state="TX")["rows"][-1]
    assert last["revenue"] is None and last["assets"] is None


def test_a_name_is_matched_on_every_word_and_on_its_other_name(monkeypatch):
    served(monkeypatch, line("100000001", "ST JUDE CHILDRENS HOSPITAL"), line("100000002", "TEXAS HOLDINGS", sort="ST JUDE FUND"), line("100000003", "ST PAUL"))
    assert find(name="St. Jude", state="TX")["count"] == 2
    assert find(name="St. Jude Children's", state="TX")["count"] == 1


def test_a_city_is_matched_whole(monkeypatch):
    served(monkeypatch, line("100000001", "A", city="AUSTIN"), line("100000002", "B", city="PORT AUSTIN"), line("100000003", "AUSTIN CLUB", city="WACO"))
    assert [r["name"] for r in find(city="austin", state="TX")["rows"]] == ["A"]


def test_a_download_cut_short_or_refused_is_an_error_and_not_nothing_found(monkeypatch):
    for bad in ({"breaks": True}, {"status": 403}):
        served(monkeypatch, line("100000001", "A"), **bad)
        with pytest.raises(SourceError):
            find(name="zebra", state="TX")


def test_nothing_found_says_who_can_be_missing(monkeypatch):
    served(monkeypatch, line("100000001", "A"))
    got = find(ein="999999999")
    assert got["count"] == 0 and "Churches" in got["summary"] and "99-9999999" in got["summary"]


@pytest.mark.parametrize("ask", [{}, {"ein": "123"}, {"city": "Austin"}, {"name": "abc"}, {"state": "ZZ"}, {"state": "Texas"}, {"name": "!!"}])
def test_a_question_too_wide_or_wrong_is_refused_before_asking(monkeypatch, ask):
    asked = served(monkeypatch)
    with pytest.raises(ValueError):
        find(**ask)
    assert asked == []

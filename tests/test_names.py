"""What an employer is called: its own spelling where a site tells it, and one company under two spellings."""
import asyncio
import re

import httpx
import pytest

from shikra import bank, db, sync
from shikra.sources import posting
from shikra.filters import clean_title, sentence
from shikra.textutil import company_id, company_name, html_to_text


@pytest.mark.parametrize(
    ("said", "shown"),
    [("unanet", "Unanet"), ("interview-kickstart", "Interview Kickstart"), ("BJAK Jobs", "BJAK"), ("Energy Exemplar ", "Energy Exemplar"), ("Acme - Careers", "Acme"), ("G2i Inc. Jobs", "G2i Inc."), ("eBay", "eBay"), ("cigus GmbH", "Cigus GmbH"), ("iScale Solutions", "iScale Solutions"), ("Careers", "Careers"), ("Jobs", "Jobs"), ("", "")],
)
def test_a_name_fit_to_be_shown(said, shown):
    assert company_name(said) == shown


@pytest.mark.parametrize(
    ("said", "shown"),
    [("front-end developer  intern", "Front-end developer intern"), ("c++ engineer", "C++ engineer"), ("iOS Developer", "iOS Developer"), ("eAxle engineer", "eAxle engineer"), ("Data Analyst | Remote", "Data Analyst Remote"), ("", "")],
)
def test_a_title_starts_with_a_capital(said, shown):
    assert clean_title(said) == shown


def test_two_spellings_are_one_company():
    assert company_id("alphasenseindia") == company_id("AlphaSense India Private Limited") and company_id("Atlan") != company_id("Atlassian")
    assert company_id("couchbaseinc") == company_id("Couchbase, Inc.") and company_id("Zinc") == "zinc"


ASHBY = {"data": {"jobPosting": {"id": "x", "title": "Engineer", "locationName": "Remote", "descriptionHtml": "<p>" + "Work on things. " * 40 + "</p>", "applicationForm": {"sections": []}, "surveyForms": []}}}
GREENHOUSE = {"title": "Engineer", "company_name": "Motive", "location": {"name": "Remote"}, "content": "Work on things. " * 40, "questions": []}


def site(request: httpx.Request) -> httpx.Response:
    at = str(request.url)
    asked.append(at)
    if "graphql" in at:
        return httpx.Response(200, json=ASHBY)
    if "boards-api" in at:
        return httpx.Response(200, json=GREENHOUSE)
    return httpx.Response(200, text="<html><title>BJAK Jobs</title></html>") if "bjakcareer" in at else httpx.Response(404)


asked: list[str] = []
NUMBER = "dbb8cec5-f9b8-46af-bbbe-9638c5646638"


@pytest.mark.parametrize(
    ("address", "known", "shown"),
    [
        (f"https://jobs.ashbyhq.com/bjakcareer/{NUMBER}", "bjakcareer", "BJAK"),
        (f"https://jobs.ashbyhq.com/bjakcareer/{NUMBER}", "BJAK Malaysia", "BJAK Malaysia"),  # the index knew better than a code: nothing is asked
        (f"https://jobs.ashbyhq.com/quiet-co/{NUMBER}", "quiet-co", "quiet-co"),
        ("https://job-boards.greenhouse.io/gomotive/jobs/123456", "gomotive", "Motive"),
    ],
)
def test_the_employers_own_spelling_wins(address, known, shown, monkeypatch):
    monkeypatch.setattr(posting, "_names", {})
    asked.clear()

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(site)) as client:
            return [await posting.read(address, client, known) for _ in range(2)]

    first, again = asyncio.run(go())
    assert (first.state, first.company, again.company) == ("open", shown, shown)
    assert sum(bool(re.search(r"ashbyhq.com/[\w-]+$", a)) for a in asked) <= 1  # the list of jobs is asked for its name once


def test_names_stored_before_are_put_right_once():
    row = {"id": "old-name", "url": "https://jobs.lever.co/still-water/1", "site": "lever", "source": "Index", "title": "engineer for tests", "company": "still-water", "first_seen": "2026-01-01", "last_seen": "2026-01-01", "dupe_key": "still water|engineer|",
           "description": "This is a remote position.<\\/p>\n\nWork location:<\\/b> Remote (India)<\\/p>"}
    db.insert("jobs", row)
    db.put("names", None)
    sync.renew()
    now = db.one("SELECT title, company, dupe_key, description FROM jobs WHERE id='old-name'")
    assert now["description"] == "This is a remote position.\n\nWork location: Remote (India)"
    assert (now["title"], now["company"], now["dupe_key"]) == ("Engineer for tests", "Still Water", "stillwater|engineer for tests|")
    db.execute("DELETE FROM jobs WHERE id='old-name'")


def test_text_out_of_a_page():
    assert html_to_text("<p>Fun &amp;nbsp; work<\\/p><ul><li>Python<\\/li><\\/ul>") == "Fun work\n\n• Python"
    long = "We hire " + "people who like long sentences and " * 12 + "work from India only"
    quote = sentence(long, re.search("India", long))
    assert len(quote) <= 240 and long.split(quote)[0].endswith(" ")  # it begins with a whole word


def test_work_and_studies_are_read_whichever_comes_first():
    me = bank.person()
    assert me["experience"][0] == {"company": "Example Telecom", "dates": "Jun 2025 – Jul 2025", "title": "Security Intern", "place": "New Delhi, India"}
    assert (me["degree"], me["field"], me["graduation"]) == ("Bachelor of Technology", "Computer Science Engineering", "2027-05")

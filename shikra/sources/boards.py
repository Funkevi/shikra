"""Company boards read straight from their applicant system, and the remote job boards. From the author's job-hunter.

The big index has most of these too, some hours later. These are read directly because they are the companies you chose.
"""
from __future__ import annotations

import asyncio
import json
import time
import xml.etree.ElementTree as ET

import httpx

from .. import config, db, secrets
from ..textutil import html_to_text, tidy, to_iso
from .base import Fetcher, Found, gather


def companies() -> dict:
    """The list that comes with Shikra, with your own additions and removals over it."""
    listed = json.loads(config.COMPANIES_FILE.read_text(encoding="utf-8"))
    mine = config.read_json(config.DATA / "companies.json", {})
    for system, names in mine.items():
        if isinstance(names, dict) and isinstance(listed.get(system), dict):
            listed[system].update(names)
            listed[system] = {k: v for k, v in listed[system].items() if v}
    return listed


# ------------------------------------------------------------------ company boards
async def greenhouse(f: Fetcher) -> list[Found]:
    async def one(board: str, name: str) -> list[Found]:
        try:
            jobs = (await f.json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", params={"content": "true"})).get("jobs", [])
        except (httpx.HTTPError, ValueError) as error:
            f.failed(f"Greenhouse/{name}", error)
            return []
        out = []
        for j in jobs:
            offices = ", ".join(o.get("name") or "" for o in j.get("offices") or [])
            # The board's own address is kept, not the company page it may point to: it names the board, which the form needs.
            item = Found("Greenhouse", f"https://job-boards.greenhouse.io/{board}/jobs/{j['id']}", j.get("title", ""), name, (j.get("location") or {}).get("name", "") or offices, None, None, offices,
                         to_iso(j.get("first_published") or j.get("updated_at")))  # fmt: skip
            if f.keep(item):
                item.description = html_to_text(j.get("content"))
                out.append(item)
        return out

    return await gather(one(b, n) for b, n in companies().get("greenhouse", {}).items())


async def lever(f: Fetcher) -> list[Found]:
    async def one(board: str, name: str, eu: str = "") -> list[Found]:
        try:
            jobs = await f.json(f"https://api.{eu}lever.co/v0/postings/{board}", params={"mode": "json"})
        except (httpx.HTTPError, ValueError) as error:
            f.failed(f"Lever/{name}", error)
            return []
        out = []
        for j in jobs:
            where = j.get("categories") or {}
            item = Found("Lever", j.get("hostedUrl", ""), j.get("text", ""), name, where.get("location") or "", j.get("country"), j.get("workplaceType") == "remote" or None,
                         ", ".join(where.get("allLocations") or []), to_iso(j.get("createdAt")))  # fmt: skip
            if f.keep(item):
                blocks = [f"\n{b.get('text', '')}:\n{html_to_text(b.get('content'))}" for b in j.get("lists") or []]
                item.description = tidy("\n".join([j.get("descriptionPlain") or "", *blocks, j.get("additionalPlain") or ""]))
                out.append(item)
        return out

    listed = companies()
    return await gather([one(b, n) for b, n in listed.get("lever", {}).items()] + [one(b, n, "eu.") for b, n in listed.get("lever_eu", {}).items()])


async def ashby(f: Fetcher) -> list[Found]:
    async def one(board: str, name: str) -> list[Found]:
        try:
            jobs = (await f.json(f"https://api.ashbyhq.com/posting-api/job-board/{board}")).get("jobs", [])
        except (httpx.HTTPError, ValueError) as error:
            f.failed(f"Ashby/{name}", error)
            return []
        out = []
        for j in jobs:
            if j.get("isListed") is False:
                continue
            more = ", ".join(s.get("location", "") for s in j.get("secondaryLocations") or [] if isinstance(s, dict))
            item = Found("Ashby", j.get("jobUrl") or "", j.get("title", ""), name, j.get("location") or "", None, bool(j.get("isRemote")) or None, more, to_iso(j.get("publishedAt")))
            if item.url and f.keep(item):
                item.description = html_to_text(j.get("descriptionHtml")) or tidy(j.get("descriptionPlain") or "")
                out.append(item)
        return out

    return await gather(one(b, n) for b, n in companies().get("ashby", {}).items())


async def smartrecruiters(f: Fetcher) -> list[Found]:
    async def one(board: str, name: str) -> list[Found]:
        out: list[Found] = []
        try:
            for offset in range(0, 1000, 100):
                page = (await f.json(f"https://api.smartrecruiters.com/v1/companies/{board}/postings", params={"limit": 100, "offset": offset, "country": "in"})).get("content", [])
                for j in page:
                    where = j.get("location") or {}
                    item = Found("SmartRecruiters", f"https://jobs.smartrecruiters.com/{board}/{j['id']}", j.get("name", ""), name, where.get("fullLocation") or where.get("city") or "",
                                 (where.get("country") or "").upper() or None, where.get("remote") or None, "", to_iso(j.get("releasedDate")))  # fmt: skip
                    if f.keep(item):
                        out.append(item)
                if len(page) < 100:
                    break
        except (httpx.HTTPError, ValueError) as error:
            f.failed(f"SmartRecruiters/{name}", error)
        return out

    return await gather(one(b, n) for b, n in companies().get("smartrecruiters", {}).items())


# ------------------------------------------------------------------ remote job boards
async def remoteok(f: Fetcher) -> list[Found]:
    out = []
    try:
        for j in await f.json("https://remoteok.com/api"):
            if isinstance(j, dict) and "position" in j:
                item = Found("RemoteOK", j.get("url") or "", j["position"], j.get("company", ""), j.get("location") or "Remote", None, True, "", to_iso(j.get("date") or j.get("epoch")))
                if f.keep(item):
                    item.description = html_to_text(j.get("description"))
                    out.append(item)
    except (httpx.HTTPError, ValueError) as error:
        f.failed("RemoteOK", error)
    return out


async def remotive(f: Fetcher) -> list[Found]:
    out = []
    try:
        for j in (await f.json("https://remotive.com/api/remote-jobs")).get("jobs", []):
            item = Found("Remotive", j.get("url", ""), j.get("title", ""), j.get("company_name", ""), j.get("candidate_required_location") or "Remote", None, True, "", to_iso(j.get("publication_date")))
            if f.keep(item):
                item.description = html_to_text(j.get("description"))
                out.append(item)
    except (httpx.HTTPError, ValueError) as error:
        f.failed("Remotive", error)
    return out


async def weworkremotely(f: Fetcher) -> list[Found]:
    async def one(feed: str) -> list[Found]:
        out = []
        try:
            for item in ET.fromstring(await f.text(f"https://weworkremotely.com/categories/{feed}.rss")).iter("item"):
                said = item.findtext("title") or ""
                company, _, title = said.partition(":")
                found = Found("WeWorkRemotely", item.findtext("link") or "", (title or said).strip(), company.strip() if title else "", item.findtext("region") or "Anywhere in the World", None, True, "",
                              to_iso(item.findtext("pubDate")))  # fmt: skip
                if f.keep(found):
                    found.description = html_to_text(item.findtext("description"))
                    out.append(found)
        except (httpx.HTTPError, ET.ParseError) as error:
            f.failed(f"WeWorkRemotely/{feed}", error)
        return out

    return await gather(one(x) for x in ("remote-programming-jobs", "remote-back-end-programming-jobs", "remote-front-end-programming-jobs", "remote-full-stack-programming-jobs", "remote-devops-sysadmin-jobs"))


async def himalayas(f: Fetcher) -> list[Found]:
    out = []
    try:
        for offset in range(0, 200, 20):
            jobs = (await f.json("https://himalayas.app/jobs/api", params={"limit": 20, "offset": offset})).get("jobs", [])
            for j in jobs:
                item = Found("Himalayas", j.get("applicationLink") or j.get("guid", ""), j.get("title", ""), j.get("companyName", ""), ", ".join(j.get("locationRestrictions") or []) or "Worldwide", None, True, "",
                             to_iso(j.get("pubDate")))  # fmt: skip
                if f.keep(item):
                    item.description = html_to_text(j.get("description"))
                    out.append(item)
            if len(jobs) < 20:
                break
    except (httpx.HTTPError, ValueError) as error:
        f.failed("Himalayas", error)
    return out


async def jobicy(f: Fetcher) -> list[Found]:
    out = []
    for tag in ("python", "machine-learning", "devops", "security", "dev"):
        try:
            for j in (await f.json("https://jobicy.com/api/v2/remote-jobs", params={"count": 50, "tag": tag})).get("jobs", []):
                item = Found("Jobicy", j.get("url", ""), html_to_text(j.get("jobTitle", "")), j.get("companyName", ""), j.get("jobGeo") or "Anywhere", None, True, "", to_iso(j.get("pubDate")))
                if f.keep(item):
                    item.description = html_to_text(j.get("jobDescription"))
                    out.append(item)
        except (httpx.HTTPError, ValueError) as error:
            f.failed(f"Jobicy/{tag}", error)
        await asyncio.sleep(1)  # it refuses requests that come together
    return out


# ------------------------------------------------------------------ sources that need a free key
QUERIES = {"Software": ["software engineer fresher", "software developer intern"], "AI / ML": ["machine learning intern", "ai engineer fresher"], "Data": ["data analyst fresher"], "DevOps / Cloud": ["devops engineer fresher"],
           "Security": ["cyber security intern", "soc analyst fresher"], "QA / Testing": ["qa engineer fresher"]}  # fmt: skip


def _queries() -> list[str]:
    return [q for role in config.settings()["search"]["roles"] for q in QUERIES.get(role, [])]


async def adzuna(f: Fetcher) -> list[Found]:
    app, key = secrets.get("adzuna_id"), secrets.get("adzuna_key")
    if not (app and key):
        return []

    async def one(q: str) -> list[Found]:
        try:
            page = await f.json("https://api.adzuna.com/v1/api/jobs/in/search/1", params={"app_id": app, "app_key": key, "what": q, "results_per_page": 50, "max_days_old": 21})
        except (httpx.HTTPError, ValueError) as error:
            f.failed(f"Adzuna/{q}", error)
            return []
        found = [Found("Adzuna", j.get("redirect_url", ""), html_to_text(j.get("title")), (j.get("company") or {}).get("display_name", ""), (j.get("location") or {}).get("display_name", ""), "IN", None, "", to_iso(j.get("created")))
                 for j in page.get("results", [])]  # fmt: skip
        return [item for item in found if f.keep(item)]

    return await gather(one(q) for q in _queries())


async def jsearch(f: Fetcher) -> list[Found]:
    key = secrets.get("rapidapi")
    if not key or time.time() - (db.get("jsearch_at") or 0) < 20 * 3600:  # the free plan is a few hundred requests a month
        return []
    db.put("jsearch_at", time.time())

    async def one(q: str) -> list[Found]:
        try:
            page = await f.json("https://jsearch.p.rapidapi.com/search", params={"query": f"{q} in India", "page": 1, "num_pages": 1, "country": "in", "date_posted": "week"},
                                headers={"X-RapidAPI-Key": key, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"})  # fmt: skip
        except (httpx.HTTPError, ValueError) as error:
            f.failed(f"JSearch/{q}", error)
            return []
        out = []
        for j in page.get("data", []):
            item = Found("JSearch", j.get("job_apply_link") or "", j.get("job_title", ""), j.get("employer_name", ""), ", ".join(x for x in (j.get("job_city"), j.get("job_state")) if x), j.get("job_country"),
                         bool(j.get("job_is_remote")) or None, "", to_iso(j.get("job_posted_at_datetime_utc")))  # fmt: skip
            if f.keep(item):
                item.description = tidy(j.get("job_description") or "")
                out.append(item)
        return out

    return await gather(one(q) for q in _queries())


GROUPS = {
    "boards": {"Greenhouse": greenhouse, "Lever": lever, "Ashby": ashby, "SmartRecruiters": smartrecruiters},
    "remote_boards": {"RemoteOK": remoteok, "Remotive": remotive, "WeWorkRemotely": weworkremotely, "Himalayas": himalayas, "Jobicy": jobicy},
    "adzuna": {"Adzuna": adzuna},
    "jsearch": {"JSearch": jsearch},
}

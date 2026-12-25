"""Reading one posting at the employer's own page: its text, whether it is still open, and the questions its form asks.

Which answer means "closed" on each site follows the measurements in AIHawk's liveness.py (MIT). Only a clear sign counts: a
timeout, a wall or an unknown page is "unclear", never closed.
"""
from __future__ import annotations

import asyncio
import html
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import unquote, urlsplit

import httpx
from bs4 import BeautifulSoup

from .. import forms
from ..apply import BY_HAND
from ..textutil import company_id, company_name, html_to_text, tidy, to_iso
from .base import site_of

ENOUGH = 350  # fewer letters than this is a page that draws itself with a script, not a description
# Sites that answered a program with a check for humans. They are left alone for the rest of the run: getting past such a
# check is not this program's business. The index has their text, and you can open the page yourself.
WALLED: set[str] = set()  # hosts, since each employer has its own


class Walled(Exception):
    pass


def _wall(answer: httpx.Response) -> bool:
    return answer.headers.get("cf-mitigated") == "challenge" or answer.status_code in (403, 429, 503) and bool(re.search(r"captcha|challenge-platform|datadome|are you (?:a )?human", answer.text[:20000], re.I))


@dataclass
class Posting:
    url: str
    site: str
    state: str = "unclear"  # open | closed | unclear | by_hand
    title: str = ""
    company: str = ""
    location: str = ""
    remote: bool | None = None
    posted_at: str | None = None
    text: str = ""
    html: str = ""
    apply_url: str = ""
    questions: list[forms.Question] | None = None
    why: str = ""
    facts: dict[str, Any] = field(default_factory=dict)


async def read(url: str, client: httpx.AsyncClient, company: str = "", questions: bool = True) -> Posting:
    site = site_of(url)
    if site in BY_HAND:
        return Posting(url, site, "by_hand", why="This site does not allow programs. Open it yourself and paste the description.")
    host = urlsplit(url).hostname or ""
    if host in WALLED:
        return Posting(url, site, "unclear", why="this site only opens for people, so it was not checked")
    # Every reader says what the employer calls itself where its site tells, and otherwise what was known already.
    reader = {"greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby, "smartrecruiters": _smart, "workday": _workday, "workable": _workable, "oracle": _oracle, "bamboohr": _bamboo, "zoho": _zoho}.get(site)
    try:
        found = await reader(url, client, company, questions) if reader else None
        return found or await _any_page(url, client, site, company)
    except httpx.HTTPStatusError as error:
        code = error.response.status_code
        if _wall(error.response):
            WALLED.add(host)
            return Posting(url, site, "unclear", why="this site only opens for people, so it was not checked")
        return Posting(url, site, "closed" if code in (404, 410) else "unclear", why=f"the page answered {code}")
    except (httpx.HTTPError, ValueError, KeyError, asyncio.TimeoutError) as error:
        return Posting(url, site, "unclear", why=f"{type(error).__name__}: {str(error)[:120]}")


_names: dict[str, str] = {}


async def _board_name(client: httpx.AsyncClient, address: str, code: str, known: str) -> str:
    """What an employer's list of jobs calls itself, asked once, when all that is known is the code in its address: 'BJAK' for bjakcareer."""
    if known and company_id(known) != company_id(code):
        return known
    if address not in _names:
        _names[address] = ""
        try:
            page = await client.get(address)
            title = re.search(r"<title[^>]*>([^<]{2,90})</title>", page.text) if page.status_code == 200 else None
            _names[address] = company_name(html.unescape(title.group(1))) if title else ""
        except httpx.HTTPError:
            pass
    return _names[address] or known or company_name(code)


async def _json(client: httpx.AsyncClient, url: str, **kw: Any) -> Any:
    answer = await client.get(url, **kw)
    answer.raise_for_status()
    return answer.json()


# ------------------------------------------------------------------ Greenhouse
def _gh_parts(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    found = re.match(r"^/(?:embed/)?([^/]+)/jobs/(\d+)", parts.path)
    if found and "greenhouse.io" in (parts.hostname or ""):
        return found.group(1), found.group(2)
    board = re.search(r"[?&]for=([\w-]+)", url)
    number = re.search(r"[?&](?:gh_jid|token)=(\d+)", url)
    return (board.group(1) if board else ""), (number.group(1) if number else "")


async def _gh_board(url: str, number: str, client: httpx.AsyncClient, company: str) -> str:
    """The board behind a company's own page: what the page names, else the company's name, each checked against the job."""
    guesses: list[str] = []
    try:
        page = (await client.get(url)).text
        guesses += re.findall(r"greenhouse\.io/(?:embed/job_(?:board|app)(?:/js)?\?for=|v1/boards/)([\w-]+)", page)
        guesses += [g for g in re.findall(r"(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/([\w-]+)", page) if g not in ("embed", "v1")]
    except httpx.HTTPError:
        pass
    host = (urlsplit(url).hostname or "").split(".")
    guesses += [re.sub(r"[^a-z0-9]", "", company.lower()), host[-2] if len(host) > 1 else ""]
    for board in dict.fromkeys(g for g in guesses if g):
        answer = await client.get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{number}")
        if answer.status_code == 200:
            return board
    return ""


async def _greenhouse(url: str, client: httpx.AsyncClient, company: str, questions: bool) -> Posting | None:
    board, number = _gh_parts(url)
    if not number:
        return None
    board = board or await _gh_board(url, number, client, company)
    if not board:
        return None
    api = "https://boards-api.eu.greenhouse.io" if ".eu.greenhouse.io" in url else "https://boards-api.greenhouse.io"
    answer = await client.get(f"{api}/v1/boards/{board}/jobs/{number}", params={"questions": "true"} if questions else None)
    if answer.status_code == 404:
        return Posting(url, "greenhouse", "closed", why="the employer's board no longer lists it")
    answer.raise_for_status()
    job = answer.json()
    form = f"https://job-boards.{'eu.' if '.eu.' in api else ''}greenhouse.io/embed/job_app?for={board}&token={number}"
    return Posting(url, "greenhouse", "open", job.get("title", ""), company_name(job.get("company_name") or "") or company, (job.get("location") or {}).get("name", ""), None,
                   to_iso(job.get("first_published") or job.get("updated_at")), html_to_text(job.get("content")), job.get("content") or "", form, forms.greenhouse(job) if questions else None,
                   facts={"board": board, "deadline": job.get("application_deadline")})  # fmt: skip


# ------------------------------------------------------------------ Lever
async def _lever(url: str, client: httpx.AsyncClient, company: str, questions: bool) -> Posting | None:
    found = re.match(r"^/([^/]+)/([0-9a-f-]{36})", urlsplit(url).path)
    if not found:
        return None
    eu = ".eu." if ".eu." in url else "."
    name, number = found.groups()
    answer = await client.get(f"https://api{eu}lever.co/v0/postings/{name}/{number}")
    if answer.status_code == 404:
        return Posting(url, "lever", "closed", why="the employer's board no longer lists it")
    answer.raise_for_status()
    job = answer.json()
    parts = [job.get("descriptionPlain") or html_to_text(job.get("description"))]
    parts += [f"\n{block.get('text', '')}:\n{html_to_text(block.get('content'))}" for block in job.get("lists") or []]
    parts.append(job.get("additionalPlain") or "")
    raw = " ".join([job.get("description") or "", *(b.get("content") or "" for b in job.get("lists") or []), job.get("additional") or ""])
    form = f"https://jobs{eu}lever.co/{name}/{number}/apply"
    asked = None
    if questions:
        page = await client.get(form)
        asked = forms.lever(page.text) if page.status_code == 200 else None
    where = job.get("categories") or {}
    return Posting(url, "lever", "open", job.get("text", ""), await _board_name(client, f"https://jobs{eu}lever.co/{name}", name, company), where.get("location") or ", ".join(where.get("allLocations") or []), job.get("workplaceType") == "remote" or None,
                   to_iso(job.get("createdAt")), tidy("\n".join(parts)), raw, form, asked or None, facts={"commitment": where.get("commitment")})  # fmt: skip


# ------------------------------------------------------------------ Ashby
ASHBY_QUERY = """query ApiJobPosting($organizationHostedJobsPageName: String!, $jobPostingId: String!) {
  jobPosting(organizationHostedJobsPageName: $organizationHostedJobsPageName, jobPostingId: $jobPostingId) {
    id title locationName workplaceType employmentType descriptionHtml publishedDate compensationTierSummary
    applicationForm { sections { title fieldEntries { id field descriptionHtml isRequired isHidden } } }
    surveyForms { sections { title fieldEntries { id field descriptionHtml isRequired isHidden } } }
  }
}"""


async def _ashby(url: str, client: httpx.AsyncClient, company: str, questions: bool) -> Posting | None:
    found = re.match(r"^/([^/]+)/([0-9a-f-]{36})", urlsplit(url).path)
    if not found:
        return None
    name, number = unquote(found.group(1)), found.group(2)
    answer = await client.post(
        "https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobPosting",
        json={"operationName": "ApiJobPosting", "variables": {"organizationHostedJobsPageName": name, "jobPostingId": number}, "query": ASHBY_QUERY},
    )
    answer.raise_for_status()
    said = answer.json()
    if said.get("errors"):
        raise ValueError(str(said["errors"])[:160])
    job = (said.get("data") or {}).get("jobPosting")
    if not job:
        return Posting(url, "ashby", "closed", why="the employer's board no longer lists it")
    called = await _board_name(client, f"https://jobs.ashbyhq.com/{found.group(1)}", name, company)
    return Posting(url, "ashby", "open", job.get("title", ""), called, job.get("locationName") or "", (job.get("workplaceType") or "").lower() == "remote" or None,
                   to_iso(job.get("publishedDate")), html_to_text(job.get("descriptionHtml")), job.get("descriptionHtml") or "", f"https://jobs.ashbyhq.com/{found.group(1)}/{number}/application",
                   forms.ashby(job) if questions else None, facts={"pay": job.get("compensationTierSummary"), "commitment": job.get("employmentType")})  # fmt: skip


# ------------------------------------------------------------------ SmartRecruiters
async def _smart(url: str, client: httpx.AsyncClient, company: str, questions: bool) -> Posting | None:
    found = re.match(r"^/([^/]+)/(\d{10,}|[0-9a-f-]{36})", urlsplit(url).path)
    if not found:
        return None
    answer = await client.get(f"https://api.smartrecruiters.com/v1/companies/{found.group(1)}/postings/{found.group(2)}")
    if answer.status_code == 404:
        return Posting(url, "smartrecruiters", "closed", why="the employer's board no longer lists it")
    answer.raise_for_status()
    job = answer.json()
    parts = (job.get("jobAd") or {}).get("sections") or {}
    raw = "".join(f"<h3>{p.get('title', '')}:</h3>{p.get('text', '')}" for p in parts.values() if isinstance(p, dict) and p.get("text"))
    place = job.get("location") or {}
    return Posting(url, "smartrecruiters", "open" if job.get("active", True) else "closed", job.get("name", ""), (job.get("company") or {}).get("name") or company,
                   place.get("fullLocation") or ", ".join(p for p in (place.get("city"), place.get("country")) if p), place.get("remote") or None, to_iso(job.get("releasedDate")), html_to_text(raw), raw,
                   job.get("applyUrl") or url, facts={"commitment": (job.get("typeOfEmployment") or {}).get("label")})  # fmt: skip


# ------------------------------------------------------------------ Workday
async def _workday(url: str, client: httpx.AsyncClient, company: str, questions: bool) -> Posting | None:
    parts = urlsplit(url)
    host = parts.hostname or ""
    if host.endswith(".myworkdayjobs.com"):
        found = re.match(r"^/(?:[a-z]{2}-[A-Z]{2}/)?([^/]+)/(?:job|details)/(.+?)(?:/apply.*)?$", parts.path)
        tenant = host.split(".")[0]
    else:  # wd1.myworkdaysite.com/recruiting/tenant/site/job/...
        found = re.match(r"^/(?:[a-z]{2}-[A-Z]{2}/)?recruiting/[^/]+/([^/]+)/(?:job|details)/(.+?)(?:/apply.*)?$", parts.path)
        named = re.search(r"/recruiting/([^/]+)/", parts.path)
        tenant = named.group(1) if named else ""
    if not found or not tenant:
        return None
    answer = await client.get(f"https://{host}/wday/cxs/{tenant}/{found.group(1)}/job/{found.group(2)}", headers={"Accept": "application/json"})
    if answer.status_code == 403 and "S22" in answer.text or answer.status_code == 404:
        return Posting(url, "workday", "closed", why="the employer's site says it is gone")
    answer.raise_for_status()
    body = answer.json()
    job = body.get("jobPostingInfo") or {}
    if not job:
        return None
    places = [job.get("location") or "", *(job.get("additionalLocations") or [])]
    return Posting(url, "workday", "open" if job.get("canApply", True) else "closed", job.get("title", ""), (body.get("hiringOrganization") or {}).get("name") or company, "; ".join(p for p in places if p),
                   "remote" in str(job.get("remoteType") or "").lower() or None, to_iso(job.get("startDate")), html_to_text(job.get("jobDescription")), job.get("jobDescription") or "",
                   (job.get("externalUrl") or url).rstrip("/") + "/apply", facts={"commitment": job.get("timeType"), "country": (job.get("country") or {}).get("descriptor"), "deadline": job.get("endDate")})  # fmt: skip


# ------------------------------------------------------------------ Workable
async def _workable(url: str, client: httpx.AsyncClient, company: str, questions: bool) -> Posting | None:
    found = re.search(r"/([\w-]+)/j/([0-9A-F]{8,12})", urlsplit(url).path)
    if not found:  # apply.workable.com/j/CODE sends you on to the address with the company in it
        moved = await client.get(url)
        if urlsplit(str(moved.url)).path.rstrip("/") == "/oops":
            return Posting(url, "workable", "closed", why="the employer's board no longer lists it")
        found = re.search(r"/([\w-]+)/j/([0-9A-F]{8,12})", moved.url.path)
        if not found:
            return None
    name, code = found.groups()
    company = company or name.replace("-", " ").title()
    answer = await client.get(f"https://apply.workable.com/api/v2/accounts/{name}/jobs/{code}")
    if answer.status_code in (404, 410):
        return Posting(url, "workable", "closed", why="the employer's board no longer lists it")
    answer.raise_for_status()
    job = answer.json()
    raw = "".join(f"<h3>{title}:</h3>{job.get(key) or ''}" for title, key in (("Description", "description"), ("Requirements", "requirements"), ("Benefits", "benefits")))
    asked = None
    if questions:
        form = await client.get(f"https://apply.workable.com/api/v1/jobs/{code}/form")
        asked = forms.workable(form.json()) if form.status_code == 200 else None
    place = job.get("location") or {}
    return Posting(url, "workable", "open" if job.get("state", "published") == "published" else "closed", job.get("title", ""), company, ", ".join(p for p in (place.get("city"), place.get("country")) if p),
                   job.get("remote"), to_iso(job.get("published")), html_to_text(raw), raw, f"https://apply.workable.com/{name}/j/{code}/apply/", asked)  # fmt: skip


# ------------------------------------------------------------------ Oracle
async def _oracle(url: str, client: httpx.AsyncClient, company: str, questions: bool) -> Posting | None:
    found = re.search(r"/sites/([^/]+)/(?:requisitions/preview|job|jobs/preview)/(\d+)", urlsplit(url).path)
    if not found:
        return None
    host = urlsplit(url).hostname
    site, number = found.groups()
    body = await _json(client, f'https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder=ById;Id="{number}",siteNumber={site}')
    items = body.get("items") or []
    if not items:
        return Posting(url, "oracle", "closed", why="the employer's site no longer lists it")
    job = items[0]
    raw = "".join(f"<h3>{t}:</h3>{job.get(k) or ''}" for t, k in (("Description", "ExternalDescriptionStr"), ("Responsibilities", "ExternalResponsibilitiesStr"), ("Qualifications", "ExternalQualificationsStr")))
    return Posting(url, "oracle", "open", job.get("Title", ""), company, job.get("PrimaryLocation") or "", None, to_iso(job.get("ExternalPostedStartDate")), html_to_text(raw), raw, url,
                   facts={"deadline": job.get("ExternalPostedEndDate")})  # fmt: skip


# ------------------------------------------------------------------ BambooHR
async def _bamboo(url: str, client: httpx.AsyncClient, company: str, questions: bool) -> Posting | None:
    found = re.match(r"^/careers/(\d+)", urlsplit(url).path)
    if not found:
        return None
    answer = await client.get(f"https://{urlsplit(url).hostname}/careers/{found.group(1)}/detail", follow_redirects=False)
    if answer.status_code in (301, 302, 404):
        return Posting(url, "bamboohr", "closed", why="the employer's board no longer lists it")
    answer.raise_for_status()
    job = ((answer.json().get("result") or {}).get("jobOpening")) or {}
    if not job:
        return None
    place = job.get("location") or {}
    return Posting(url, "bamboohr", "open" if job.get("jobOpeningStatus", "Open") == "Open" else "closed", job.get("jobOpeningName", ""), company, ", ".join(p for p in (place.get("city"), place.get("state")) if p),
                   None, to_iso(job.get("datePosted")), html_to_text(job.get("description")), job.get("description") or "", url)  # fmt: skip


# ------------------------------------------------------------------ Zoho Recruit
async def _zoho(url: str, client: httpx.AsyncClient, company: str, questions: bool) -> Posting | None:
    """The page draws itself from a list in one of its scripts, written with every quote as \\x22."""
    answer = await client.get(url)
    answer.raise_for_status()
    number = re.search(r"/(\d{12,})", urlsplit(url).path)
    if not number:
        return None
    page = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), answer.text)
    at = page.find(f'"id":"{number.group(1)}"')
    start = page.rfind("[{", 0, at) if at >= 0 else -1
    if start < 0:
        return None
    # The script's own escapes (a slash and a dash carry a backslash) come off, and one level of JSON's comes back.
    block = page[start : start + 600_000].replace("\\-", "-").replace("\\\\", "\\")
    jobs, _ = json.JSONDecoder(strict=False).raw_decode(block)
    job = next((j for j in jobs if str(j.get("id")) == number.group(1)), None)
    if not job:
        return Posting(url, "zoho", "closed", why="the employer's board no longer lists it")
    raw = job.get("Job_Description") or ""
    return Posting(url, "zoho", "open", job.get("Posting_Title") or job.get("Job_Opening_Name") or "", company, ", ".join(p for p in (job.get("City"), job.get("State"), job.get("Country")) if p),
                   job.get("Remote_Job") or None, to_iso(job.get("Date_Opened")), html_to_text(raw), raw, url, facts={"commitment": job.get("Job_Type"), "years": job.get("Work_Experience")})  # fmt: skip


# ------------------------------------------------------------------ any other page
GONE = re.compile(
    r"(?:job|position|posting|vacancy|role|opening|requisition)[^.\n]{0,40}(?:no longer (?:available|open|accepting|active)|has (?:been (?:filled|closed|removed)|expired|closed)|is (?:closed|expired|not available))|"
    r"no longer accepting applications|applications? (?:are|is) (?:now )?closed|this job has expired|job not found|page (?:you(?:'re| are) looking for )?(?:could not be|not) found",
    re.I,
)


def job_data(soup: BeautifulSoup) -> dict | None:
    """The JobPosting most career sites write into their page for search engines."""
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "", strict=False)
        except ValueError:
            continue
        todo = [data]
        while todo:
            item = todo.pop()
            if isinstance(item, list):
                todo += item
            elif isinstance(item, dict):
                kind = item.get("@type")
                if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
                    return item
                todo += [v for k, v in item.items() if k in ("@graph", "mainEntity", "itemListElement") and isinstance(v, (list, dict))]
    return None


def _place(data: dict) -> str:
    places = data.get("jobLocation") or []
    out = []
    for place in places if isinstance(places, list) else [places]:
        address = place.get("address") if isinstance(place, dict) else None
        if isinstance(address, dict):
            country = address.get("addressCountry")
            country = country.get("name") if isinstance(country, dict) else country
            out.append(", ".join(str(p) for p in (address.get("addressLocality"), address.get("addressRegion"), country) if p))
        elif isinstance(address, str):
            out.append(address)
    return "; ".join(dict.fromkeys(p for p in out if p))


async def _any_page(url: str, client: httpx.AsyncClient, site: str, company: str = "") -> Posting:
    answer = await client.get(url)
    if answer.status_code in (404, 410):
        return Posting(url, site, "closed", why=f"the page answered {answer.status_code}")
    answer.raise_for_status()
    soup = BeautifulSoup(answer.text, "html.parser")
    data = job_data(soup)
    if data:
        until = to_iso(data.get("validThrough"))
        over = bool(until) and until < datetime.now(timezone.utc).isoformat()
        org = data.get("hiringOrganization")
        text = html_to_text(str(data.get("description") or ""))
        return Posting(url, site, "closed" if over else "open", str(data.get("title") or ""), company or company_name(str((org.get("name") if isinstance(org, dict) else org) or "")), _place(data),
                       str(data.get("jobLocationType") or "").upper() == "TELECOMMUTE" or None, to_iso(data.get("datePosted")), text, str(data.get("description") or ""), url,
                       why="its closing date has passed" if over else "", facts={"deadline": until, "commitment": data.get("employmentType")})  # fmt: skip
    for gone in soup(["script", "style", "noscript", "template", "svg", "nav", "header", "footer", "form"]):
        gone.decompose()
    body = soup.find("main") or soup.find("article") or soup.body or soup
    text = html_to_text(str(body))
    title = (soup.find("h1") or soup.find("title"))
    if GONE.search(text[:3000]) and len(text) < 3000:
        return Posting(url, site, "closed", why="the page says the job is closed")
    if len(text) < ENOUGH:
        return Posting(url, site, "unclear", title.get_text(strip=True) if title else "", why="the page only shows itself in a browser")
    return Posting(url, site, "open", title.get_text(" ", strip=True)[:160] if title else "", company, "", None, None, text[:30000], str(body)[:200000], url, facts={"whole_page": True})

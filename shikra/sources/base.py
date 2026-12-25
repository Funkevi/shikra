"""What every source shares: the record it gives back, and polite requests."""
from __future__ import annotations

import asyncio
import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from .. import config


@dataclass
class Found:
    """One posting as a source gives it."""

    source: str
    url: str
    title: str
    company: str = ""
    location: str = ""
    country: str | None = None
    remote: bool | None = None
    extra_places: str = ""
    posted_at: str | None = None
    description: str = ""  # plain text; empty when the source gives none
    origin: str = ""  # where its text can be had when its own site gives none


# The parts of an address that say who sent you and not which job it is.
TRACKING = re.compile(r"^(?:utm_.*|gh_src|source|src|ref|refid|trk.*|lever-.*|jobboardsource|jr_id|from|iis|iisn|mode|fbclid|gclid|domain|codes?|p?origin)$", re.I)
SITES: list[tuple[str, str]] = [
    ("greenhouse", "greenhouse.io"), ("lever", "lever.co"), ("ashby", "ashbyhq.com"), ("smartrecruiters", "smartrecruiters.com"), ("workday", "myworkdayjobs.com"),
    ("workday", "myworkdaysite.com"), ("workable", "workable.com"), ("oracle", "oraclecloud.com"), ("icims", "icims.com"), ("bamboohr", "bamboohr.com"), ("jazzhr", "applytojob.com"),
    ("recruitee", "recruitee.com"), ("teamtailor", "teamtailor.com"), ("breezy", "breezy.hr"), ("zoho", "zohorecruit"), ("keka", "keka.com"), ("darwinbox", "darwinbox"),
    ("manatal", "careers-page.com"), ("successfactors", "successfactors"), ("eightfold", "eightfold.ai"), ("trakstar", "trakstar.com"), ("freshteam", "freshteam.com"),
    ("linkedin", "linkedin.com"), ("naukri", "naukri.com"), ("indeed", "indeed.com"), ("internshala", "internshala.com"), ("unstop", "unstop.com"), ("foundit", "foundit.in"),
    ("wellfound", "wellfound.com"), ("glassdoor", "glassdoor"), ("instahyre", "instahyre.com"),
]  # fmt: skip


def site_of(url: str) -> str:
    """The applicant system behind an address. A company page that carries a Greenhouse job number is Greenhouse."""
    host = (urlsplit(url).hostname or "").lower()
    for name, part in SITES:
        if part in host:
            return name
    return "greenhouse" if re.search(r"[?&]gh_jid=\d+", url) else "other"


def page_of(url: str) -> str:
    """Where a posting opens today. Darwinbox moved its postings, and sends the old addresses to the front page."""
    return re.sub(r"(darwinbox\.(?:com|in)/ms)/candidate/careers/(\w+)/?$", r"\1/candidatev2/main/careers/jobDetails/\2", url)


def clean_url(url: str) -> str:
    parts = urlsplit((url or "").strip())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=False) if not TRACKING.match(k)]
    path = re.sub(r"/(?:apply|application)/?$", "", parts.path)
    return urlunsplit((parts.scheme.lower() or "https", parts.netloc.lower(), path.rstrip("/") or "/", urlencode(query), ""))


def job_id(url: str) -> str:
    """The same posting has the same id however its link was shared."""
    clean = clean_url(url)
    greenhouse = re.search(r"(?:gh_jid=|greenhouse\.io/[^/]+/jobs/|[?&]token=)(\d{5,})", url)
    key = f"greenhouse:{greenhouse.group(1)}" if greenhouse else re.sub(r"^https?://(?:www\.)?", "", clean).lower()
    # Workday serves one job under several languages.
    key = re.sub(r"(myworkdayjobs\.com)/[a-z]{2}-[a-z]{2}/", r"\1/", key)
    return hashlib.sha1(key.encode()).hexdigest()[:16]


@dataclass
class Fetcher:
    """Requests with a few at a time, one more try on a hiccup, and the errors kept to show on the Sources page."""

    client: httpx.AsyncClient
    keep: Callable[[Found], bool]  # a cheap look at title and place, before a source spends a request on the text
    errors: list[str] = field(default_factory=list)
    gate: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(10))

    async def ask(self, method: str, url: str, **kw: Any) -> httpx.Response:
        for attempt in (0, 1):
            try:
                async with self.gate:
                    answer = await self.client.request(method, url, **kw)
                if answer.status_code >= 500 and not attempt:
                    await asyncio.sleep(1.5)
                    continue
                answer.raise_for_status()
                return answer
            except httpx.TransportError:
                if attempt:
                    raise
                await asyncio.sleep(1.5)
        raise RuntimeError("unreachable")

    async def json(self, url: str, **kw: Any) -> Any:
        return (await self.ask("GET", url, **kw)).json()

    async def post(self, url: str, payload: Any, **kw: Any) -> Any:
        return (await self.ask("POST", url, json=payload, **kw)).json()

    async def text(self, url: str, **kw: Any) -> str:
        return (await self.ask("GET", url, **kw)).text

    def failed(self, where: str, error: Exception) -> None:
        said = f"HTTP {error.response.status_code}" if isinstance(error, httpx.HTTPStatusError) else (str(error)[:140] or type(error).__name__)
        self.errors.append(f"{where}: {said}")


def client(**kw: Any) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=kw.pop("timeout", 25), follow_redirects=True, headers={"User-Agent": config.USER_AGENT, "Accept": "application/json, text/html, */*"}, **kw)


async def gather(coros) -> list[Found]:
    return [item for part in await asyncio.gather(*coros) for item in (part or [])]

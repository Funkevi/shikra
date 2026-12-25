"""Finding jobs: ask every source, keep what could suit you, read the best of them, score them all.

A title is cheap and a description costs a request to somebody's site, so titles are judged first and descriptions are read
in order of promise, a limited number each run. The rest wait with their titles, and are read when you open them.
"""
from __future__ import annotations

import asyncio
import re
import time
from collections import defaultdict
from typing import Any
from urllib.parse import urlsplit

from . import config, db, filters, guard, score
from .sources import boards, index, posting
from .sources.base import Fetcher, Found, client, clean_url, job_id, site_of
from .tasks import Task
from .textutil import company_id, company_name, days_since, fix_mojibake, html_to_text, now_iso, title_key

READS = 260  # descriptions read in one run
STORE = 2500  # jobs kept that are not read yet
RECHECK = 40  # good jobs looked at again, to see whether they are still open

_FIRST = {"greenhouse": 0, "lever": 0, "ashby": 0, "smartrecruiters": 1, "workable": 1, "oracle": 1, "bamboohr": 1, "zoho": 1, "workday": 2, "other": 2, "linkedin": 5, "naukri": 5, "indeed": 5}


def keeper(settings: dict[str, Any]):
    """The cheap test on a title and a place, before anything is spent on a job."""
    search = settings["search"]
    wanted = set(search["roles"])
    companies = {company_id(c) for c in search["skip_companies"] if c.strip()}
    words = [w.strip().lower() for w in search["skip_words"] if w.strip()]

    def keep(item: Found) -> bool:
        title = filters.clean_title(fix_mojibake(item.title))
        if not title or len(title) > 160 or not wanted & set(filters.roles(title)):
            return False
        if companies and company_id(item.company) in companies:
            return False
        if any(w in title.lower() for w in words):
            return False
        level = filters.level(title, "")
        if level.name == "Senior" or level.name not in {*search["levels"], "Not stated"} or (level.min_years or 0) > search["max_years"]:
            return False
        where = filters.region(item.location, item.country, item.remote, item.extra_places, search["country"])
        return where == search["country"] or (where == "Remote" and search["remote"])

    return keep


def dupe_key(company: str, title: str, location: str) -> str:
    """One job on two sites. The place counts, since one title in two cities is two jobs."""
    if not company:
        return ""
    city = re.split(r"[,;|/(]", location or "")[0].strip().lower()
    city = {"bangalore": "bengaluru", "gurugram": "gurgaon"}.get(city, city)
    return f"{company_id(company)}|{title_key(re.sub(r'[(\[].*?[)\]]', '', title))}|{city}"


def renew() -> None:
    """Names and keys that an older version stored, once."""
    if db.get("names") == 4:
        return
    rows = [(company_name(r["company"]), filters.clean_title(r["title"]), r["location"], r["id"]) for r in db.query("SELECT id, company, title, location FROM jobs")]
    torn = db.query("SELECT id, description AS said FROM jobs WHERE description LIKE '%<\\/%' OR description LIKE '%&nbsp;%'")
    with db.connect() as conn:
        conn.executemany("UPDATE jobs SET company=?, title=?, dupe_key=? WHERE id=?", [(name, title, dupe_key(name, title, place), key) for name, title, place, key in rows])
        conn.executemany("UPDATE jobs SET description=? WHERE id=?", [(html_to_text(r["said"]), r["id"]) for r in torn])
    db.put("names", 4)


def _merge(found: list[Found], settings: dict[str, Any]) -> list[dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    by_dupe: dict[str, str] = {}
    country = settings["search"]["country"]
    for item in sorted(found, key=lambda f: (_FIRST.get(site_of(f.url), 2), not f.description)):
        if not item.url.startswith("http"):
            continue
        key = job_id(item.url)
        title = filters.clean_title(fix_mojibake(item.title))
        dupe = dupe_key(item.company, title, item.location)
        twin = key if key in out else by_dupe.get(dupe) if dupe else None
        if twin:
            have = out[twin]
            if not have["description"] and item.description:
                have["description"] = guard.clean(item.description)
            have["origin"] = have["origin"] or item.origin
            have["posted_at"] = min(filter(None, (have["posted_at"], item.posted_at)), default=None)
            continue
        out[key] = {
            "id": key, "url": item.url if "gh_jid" in item.url else clean_url(item.url), "site": site_of(item.url), "source": item.source, "company": company_name(fix_mojibake(item.company)), "title": title,
            "location": fix_mojibake(item.location).strip(" ,;"), "region": filters.region(item.location, item.country, item.remote, item.extra_places, country) or "", "roles": filters.roles(title), "posted_at": item.posted_at,
            "description": guard.clean(item.description), "dupe_key": dupe, "origin": item.origin,
        }  # fmt: skip
        if dupe:
            by_dupe[dupe] = key
    return list(out.values())


def _store(jobs: list[dict[str, Any]], me: score.Me, settings: dict[str, Any]) -> tuple[int, int]:
    """New ones in, known ones refreshed. Of the unread only the most promising are kept."""
    now = now_iso()
    known = {r["id"]: r for r in db.query("SELECT id, description, read_state, status FROM jobs")}
    dupes = {r["dupe_key"] for r in db.query("SELECT DISTINCT dupe_key FROM jobs WHERE dupe_key<>''")}
    fresh, seen = [], []
    for job in jobs:
        old = known.get(job["id"])
        if old:
            seen.append((now, job["description"] or old["description"], "read" if job["description"] and old["read_state"] == "title" else old["read_state"], job["id"]))
            continue
        if job["dupe_key"] in dupes:
            continue
        judged = score.fit(job, me, settings)
        read = bool(job["description"])
        fresh.append({**job, "level": judged["level"], "min_years": judged["min_years"], "skills": judged["skills"], "score": judged["score"], "verdict": judged["verdict"], "fit": judged["fit"], "roles": judged["roles"],
                      "first_seen": now, "last_seen": now, "read_state": "read" if read else "title", "read_at": now if read else None})  # fmt: skip
    room = max(0, STORE - sum(r["read_state"] == "title" and r["status"] == "new" for r in known.values()))
    unread = sorted((j for j in fresh if j["read_state"] == "title"), key=_promise, reverse=True)[:room]
    fresh = [j for j in fresh if j["read_state"] == "read"] + unread
    if fresh:
        columns = list(fresh[0])
        with db.connect() as conn:
            conn.executemany(f"INSERT OR IGNORE INTO jobs ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})", [db._pack(j) for j in fresh])
    with db.connect() as conn:
        conn.executemany("UPDATE jobs SET last_seen=?, description=?, read_state=? WHERE id=?", seen)
    return len(fresh), len(seen)


def _promise(job: dict[str, Any]) -> float:
    """How soon a description is worth reading: roles for starters first, then the score of the title, then the easy sites."""
    starters = 40 if job["level"] in ("Intern", "Fresher") else 0
    return starters + (job["score"] or 0) - 3 * _FIRST.get(job["site"], 2) - min(20, (days_since(job["posted_at"]) or 10) / 2)


async def read_many(ids: list[str], me: score.Me, settings: dict[str, Any], step=lambda done, of: None, questions: bool = False) -> dict[str, int]:
    """Reads postings at the employers' own pages, two at a time from any one site."""
    counts: dict[str, int] = defaultdict(int)
    hosts: dict[str, asyncio.Semaphore] = defaultdict(lambda: asyncio.Semaphore(3))
    everyone = asyncio.Semaphore(14)
    done = 0
    async with client() as http:

        async def one(key: str) -> None:
            nonlocal done
            job = db.one("SELECT * FROM jobs WHERE id=?", (key,))
            if job:
                host = urlsplit(job["url"]).hostname or ""
                async with everyone, hosts[host]:
                    try:
                        found = await asyncio.wait_for(posting.read(job["url"], http, job["company"], questions), 45)
                    except asyncio.TimeoutError:
                        found = posting.Posting(job["url"], job["site"], "unclear", why="the site took too long")
                counts[apply_reading(job, found, me, settings)] += 1
            done += 1
            step(done, len(ids))

        await asyncio.gather(*(one(key) for key in ids))
    return dict(counts)


def apply_reading(job: dict[str, Any], found: posting.Posting, me: score.Me, settings: dict[str, Any]) -> str:
    """Puts what a page said into the job's record and scores it again."""
    now = now_iso()
    if found.state == "closed":
        db.update("jobs", job["id"], {"read_state": "closed", "read_at": now})
        return "closed"
    text = guard.clean(guard.visible(found.html) if found.html and ("style" in found.html or "hidden" in found.html) else found.text) or found.text
    if len(text) < posting.ENOUGH // 2:
        db.update("jobs", job["id"], {"read_state": "read" if job["description"] else "unreadable" if found.state != "open" else "title", "read_at": now})
        return "unreadable"
    job = {**job, "description": text}
    if found.location and not job["location"]:
        job["location"] = found.location
    job["company"] = found.company or job["company"]  # the employer's own spelling, where its site gives one
    job["posted_at"] = job["posted_at"] or found.posted_at
    where = filters.region(found.location, None, found.remote, "", settings["search"]["country"]) if found.location else None
    job["region"] = job["region"] or where or ""
    judged = score.fit(job, me, settings)
    # What only the page's own code shows: words hidden from readers.
    for note in guard.look("", found.html, job["company"], page=bool(found.facts.get("whole_page"))):
        judged["fit"]["warnings"].append({"kind": "guard", "text": note.text, "quote": note.quote})
    values = {"description": text, "location": job["location"], "company": job["company"], "posted_at": job["posted_at"], "region": job["region"], "read_state": "read", "read_at": now, "level": judged["level"],
              "min_years": judged["min_years"], "skills": judged["skills"], "score": judged["score"], "verdict": judged["verdict"], "fit": judged["fit"], "dupe_key": dupe_key(job["company"], job["title"], job["location"]) or job["dupe_key"]}  # fmt: skip
    if found.questions is not None:
        values.update(form=[q.as_dict() for q in found.questions], form_at=now)
    db.update("jobs", job["id"], values)
    return "read"


def read_from_index(me: score.Me, settings: dict[str, Any], most: int = 80) -> int:
    """The text of good-looking jobs whose own site turned the program away, from the index they came from."""
    rows = db.query("SELECT * FROM jobs WHERE read_state IN ('title', 'unreadable') AND read_at IS NOT NULL AND origin<>'' AND description='' AND status='new'")
    rows = sorted(rows, key=_promise, reverse=True)[:most]
    by_file: dict[str, list[str]] = defaultdict(list)
    for job in rows:
        by_file[job["origin"]].append(job["url"])
    if not by_file:
        return 0
    texts = index.descriptions(by_file)
    done = 0
    for job in rows:
        text = texts.get(job["url"])
        if text and len(text) > posting.ENOUGH:
            found = posting.Posting(job["url"], job["site"], "open", text=guard.visible(text) if "<" in text else text, html=text if "<" in text else "")
            done += apply_reading(job, found, me, settings) == "read"
    return done


def rescore(me: score.Me | None = None) -> int:
    """All open jobs again, after a change to your settings, profile or projects."""
    me = me or score.Me()
    settings = config.settings()
    rows = db.query("SELECT * FROM jobs WHERE read_state<>'closed' AND status IN ('new', 'saved')")
    done = []
    for job in rows:
        hidden = [w for w in (job["fit"] or {}).get("warnings", []) if w.get("kind") == "guard" and "cannot see" in w["text"]]
        judged = score.fit({**job, "roles": filters.roles(job["title"])}, me, settings)
        judged["fit"]["warnings"] += hidden
        done.append(db._pack({"id": job["id"], "score": judged["score"], "verdict": judged["verdict"], "fit": judged["fit"], "skills": judged["skills"], "level": judged["level"], "min_years": judged["min_years"], "roles": judged["roles"]}))
    with db.connect() as conn:
        conn.executemany("UPDATE jobs SET score=:score, verdict=:verdict, fit=:fit, skills=:skills, level=:level, min_years=:min_years, roles=:roles WHERE id=:id", done)
    return len(done)


async def _boards(settings: dict[str, Any], keep, task: Task) -> tuple[list[Found], list[dict[str, Any]]]:
    report: list[dict[str, Any]] = []
    async with client() as http:

        async def one(name: str, work) -> list[Found]:
            fetcher, clock = Fetcher(http, keep), time.time()
            try:
                found = await asyncio.wait_for(work(fetcher), 100)
            except asyncio.TimeoutError:
                fetcher.errors.append(f"{name}: took too long")
                found = []
            except Exception as error:  # noqa: BLE001  one broken site must not stop the others
                fetcher.failed(name, error)
                found = []
            report.append({"source": name, "found": len(found), "seconds": round(time.time() - clock, 1), "errors": fetcher.errors[:12]})
            return found

        chosen = [(name, work) for group, members in boards.GROUPS.items() if settings["sources"].get(group) for name, work in members.items()]
        parts = await asyncio.gather(*(one(name, work) for name, work in chosen))
    return [item for part in parts for item in part], report


async def _find(settings: dict[str, Any], task: Task, full: bool) -> tuple[list[Found], list[dict[str, Any]]]:
    keep = keeper(settings)
    search = settings["search"]

    def from_index() -> tuple[list[Found], dict]:
        return index.fetch(keep, search["country"], search["remote"], search["days"], full, lambda done, of: task.stage("Reading the index of five million postings", done, of))

    async def big() -> tuple[list[Found], list[dict[str, Any]]]:
        if not settings["sources"]["index"]:
            return [], []
        clock = time.time()
        try:
            found, how = await asyncio.to_thread(from_index)
            return found, [{"source": "Index", "found": len(found), "seconds": round(time.time() - clock, 1), "errors": how["errors"], "part": len(how["errors"]) < how["files"], "note": f"{how['why'].capitalize()}: {how['read']:,} postings for {search['country']} and remote, of {how['total'] or 0:,}"}]
        except Exception as error:  # noqa: BLE001
            return [], [{"source": "Index", "found": 0, "seconds": round(time.time() - clock, 1), "errors": [str(error)[:200]]}]

    (one, first), (two, second) = await asyncio.gather(big(), _boards(settings, keep, task))
    return one + two, first + second


def run(task: Task, full: bool = False, reads: int = READS) -> dict[str, Any]:
    renew()
    settings = config.settings()
    walls = {host: at for host, at in (db.get("walled_hosts") or {}).items() if at > _ago(7)}  # asked again after a week
    posting.WALLED = set(walls)
    task.stage("Asking the sources")
    found, report = asyncio.run(_find(settings, task, full))
    task.stage("Removing doubles and scoring titles")
    me = score.Me()
    jobs = _merge(found, settings)
    added, seen = _store(jobs, me, settings)
    # Unread ones by promise, then the good ones not looked at for three days.
    waiting = db.query("SELECT id, level, score, site, posted_at FROM jobs WHERE read_state='title' AND read_at IS NULL AND status='new'")
    queue = [j["id"] for j in sorted(waiting, key=_promise, reverse=True)[:reads]]
    old = db.query("SELECT id FROM jobs WHERE read_state='read' AND status IN ('new','saved') AND verdict IN ('strong','good') AND read_at < ? ORDER BY score DESC LIMIT ?", (_ago(3), RECHECK))
    task.stage("Reading descriptions at the employers' own pages", 0, len(queue) + len(old))
    counts = asyncio.run(read_many(queue + [o["id"] for o in old], me, settings, task.step))
    task.stage("Reading the rest from the index")
    counts["from_index"] = read_from_index(me, settings)
    db.put("walled_hosts", {host: walls.get(host) or now_iso() for host in posting.WALLED})
    result = {"at": now_iso(), "found": len(found), "kept": len(jobs), "new": added, "seen": seen, "read": counts, "sources": sorted(report, key=lambda r: -r["found"])}
    db.put("last_sync", result)
    db.put("syncs", [*(db.get("syncs") or []), {k: result[k] for k in ("at", "found", "new", "read")}][-60:])
    return result


def missed(last: dict[str, Any]) -> str:
    """Said on the first page when the last search could not read the index, or only part of it: most jobs come from there."""
    index_ = next((s for s in last.get("sources", []) if s["source"] == "Index" and s["errors"]), None)
    return f"The last search {'read only part of' if index_.get('part') else 'could not read'} the open index, where most jobs come from." if index_ else ""


def _ago(days: float) -> str:
    from datetime import datetime, timedelta, timezone

    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")

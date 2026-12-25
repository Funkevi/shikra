"""Everything the three apps can ask for. The web and desktop apps reach all of it; a paired phone reaches what is marked `phone`."""
from __future__ import annotations

import asyncio
import re
import threading
from collections import Counter
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import __version__, ai, answers, bank, config, cv, db, factcheck, filters, github, letter, prepare, profile, projects, score, secrets, skills, sync, tasks, work
from .apply import way
from .sources import posting
from .sources.base import client, clean_url, job_id, page_of, site_of
from .textutil import company_id, days_since, now_iso

local, phone = APIRouter(prefix="/api"), APIRouter(prefix="/api")
OPEN_STATES = ("prepared", "filled", "stopped", "unconfirmed")
STATUSES = ("new", "saved", "hidden", "applied", "interview", "offer", "rejected")


def route(method: str, path: str, on_phone: bool = False):
    def wrap(f):
        local.add_api_route(path, f, methods=[method])
        if on_phone:
            phone.add_api_route(path, f, methods=[method])
        return f

    return wrap


def no(text: str, code: int = 400) -> HTTPException:
    return HTTPException(code, text)


# ------------------------------------------------------------------ how things stand
_tally: dict[str, Any] = {"key": None, "value": {}}


def catch(app) -> None:
    """What went wrong, in words, for the panel and the phone alike."""
    from fastapi.responses import JSONResponse

    @app.exception_handler(prepare.NotPossible)
    async def not_possible(_, error: Exception):
        return JSONResponse({"detail": str(error)}, 409)

    @app.exception_handler(Exception)
    async def failed(request, error: Exception):
        import traceback

        with (config.DATA / "errors.log").open("a", encoding="utf-8") as log:
            log.write(f"{now_iso()} {request.method} {request.url.path}\n{''.join(traceback.format_exception(error))}\n")
        return JSONResponse({"detail": "Something went wrong here. The details are in errors.log in the data folder."}, 500)


def _applications() -> dict[str, int]:
    """How many applications wait for you, are ready, or are out. Counted again only when one changed. `shut` are filled, and their window is closed."""
    key = db.WRITTEN["applications"], _in_window(), db.one("SELECT COUNT(*) AS n, MAX(updated_at) AS at, (SELECT MAX(form_at) FROM jobs) AS asked, (SELECT COUNT(*) FROM jobs WHERE status IN ('applied','interview','offer','rejected')) AS s FROM applications")
    if _tally["key"] != key:
        out = {"waiting": 0, "ready": 0, "fill": 0, "shut": 0, "stopped": 0, "unconfirmed": 0, "sent": 0, "questions": 0}
        for app, job in _latest():
            if app["state"] == "submitted":
                out["sent"] += 1
            elif app["state"] == "filled":
                out["shut"] += not app["open"]
            elif app["state"] in ("stopped", "unconfirmed"):
                out[app["state"]] += 1
            elif app["state"] == "prepared":
                stands = prepare.readiness(app, job)
                out["waiting" if stands["waits"] or not stands["cv"] else "ready" if stands["ready"] and way(job["site"]) == "send" else "fill"] += 1
        out["questions"] = len(_questions())
        _tally.update(key=key, value=out)
    return _tally["value"]


def _in_window() -> tuple[int | None, list[int]]:
    """The application that is being filled or sent right now, and those whose form is open in front of you."""
    engine = work.loaded()
    stands = engine.state() if engine else {"now": None, "open": []}
    return (stands["now"] or {}).get("id"), [o["id"] for o in stands["open"]]


def _latest() -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """The newest application of each job, with its job."""
    live, open_ = _in_window()
    apps = db.query("SELECT * FROM applications WHERE id IN (SELECT MAX(id) FROM applications WHERE state<>'practice' GROUP BY job_id) ORDER BY updated_at DESC")
    jobs = {j["id"]: j for j in db.query(f"SELECT id, title, company, location, region, url, site, score, verdict, status, form, read_state, posted_at FROM jobs WHERE id IN ({','.join('?' * len(apps))})", [a["job_id"] for a in apps])}
    for a in apps:
        a["open"] = a["id"] in open_
        if a["id"] == live and a["state"] == "unconfirmed":
            a["state"] = "sending"  # Submit was pressed a moment ago, so it is too early to wonder
    return [(a, jobs[a["job_id"]]) for a in apps if a["job_id"] in jobs]


_facts: dict[str, Any] = {"latex": None, "chrome": None}


def _chrome() -> bool:
    if _facts["chrome"] is None:
        import os
        import shutil

        homes = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        _facts["chrome"] = any((Path(h) / "Google/Chrome/Application/chrome.exe").is_file() for h in homes if h) or bool(shutil.which("google-chrome") or shutil.which("chrome")) or Path("/Applications/Google Chrome.app").exists()
    return _facts["chrome"]


def _setup() -> list[dict[str, Any]]:
    """What is needed before the first application, and whether it is there."""
    if _facts["latex"] is None:
        _facts["latex"] = cv.has_latex()
    found, stored, missing = bank.cvs(), github.stored(), profile.missing()
    drafts = sum(d["state"] == "draft" for d in bank.drafts().values())
    return [
        {"key": "cv", "title": "Your CV", "done": bool(found), "words": f"{len(found)} LaTeX CV{'s' if len(found) != 1 else ''} found" if found else "Choose the folder with your LaTeX CV", "to": "settings"},
        {"key": "github", "title": "Your GitHub", "done": bool(stored.get("repos")), "words": f"{len(stored.get('repos') or {})} projects read from {stored.get('user', '')}" if stored.get("repos") else "Connect it, so that your best projects can be chosen for each job", "to": "projects"},
        {"key": "profile", "title": "Facts that forms ask for", "done": not missing, "words": "All there" if not missing else f"{len(missing)} still empty: {', '.join(missing[:3])}{'…' if len(missing) > 3 else ''}", "to": "you"},
        {"key": "drafts", "title": "Project descriptions to check", "done": not drafts, "words": "None waiting" if not drafts else f"{drafts} written from your READMEs. They are used on a CV once you approve them", "to": "projects"},
        {"key": "latex", "title": "LaTeX", "done": _facts["latex"], "words": "Found" if _facts["latex"] else "Install MiKTeX or TeX Live, so that CVs can be made", "to": "settings"},
        {"key": "chrome", "title": "Google Chrome", "done": _chrome(), "words": "Found" if _chrome() else "Install it, so that forms can be filled", "to": "settings"},
        {"key": "search", "title": "First search", "done": bool(db.get("last_sync")), "words": "Done" if db.get("last_sync") else "Takes about two minutes and downloads 100 to 200 MB. Later ones need a few MB", "to": "jobs"},
    ]


# How many different jobs there are of each kind. One job in several cities counts once: the key without its last part, the city.
COUNTS = """SELECT COUNT(DISTINCT CASE WHEN read_state='read' AND verdict IN ('strong','good') THEN k END) AS fit, COUNT(DISTINCT CASE WHEN read_state='read' AND verdict='strong' THEN k END) AS strong,
    COUNT(DISTINCT CASE WHEN read_state='read' AND verdict='stretch' THEN k END) AS stretch, COUNT(DISTINCT CASE WHEN read_state IN ('title','unreadable') AND verdict IN ('strong','good') THEN k END) AS unread
    FROM (SELECT read_state, verdict, COALESCE(NULLIF(rtrim(dupe_key, replace(dupe_key, '|', '')), ''), id) AS k FROM jobs WHERE status='new')"""


@route("GET", "/state", True)
def state() -> dict[str, Any]:
    """Asked for every second or two, so it stays cheap."""
    jobs = db.one(COUNTS)
    last = db.get("last_sync") or {}
    engine = work.loaded()
    return {
        "version": __version__, "tasks": tasks.everything(), "engine": engine.state() if engine else {"now": None, "line": [], "open": [], "problem": ""}, "applications": _applications(),
        "jobs": jobs,
        "today": {"sent": len(prepare.sent_today()), "cap": config.settings()["apply"]["daily_cap"]}, "last_search": last.get("at"), "missed": sync.missed(last), "found": last.get("found", 0), "new": last.get("new", 0), "auto": config.settings()["apply"]["auto"], "person": profile.load().get("first_name", ""), "demo": config.DEMO_MARK.exists(), "ai": ai.on(),
    }  # fmt: skip


@route("GET", "/setup", True)
def setup() -> list[dict[str, Any]]:
    return _setup()


@route("GET", "/stats", True)
def stats() -> dict[str, Any]:
    """What became of your applications."""
    sent = db.query("SELECT a.submitted_at, j.status, j.site, j.company, j.score FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.state='submitted'")
    weeks = [0] * 8
    for s in sent:
        age = int((days_since(s["submitted_at"]) or 0) // 7)
        if age < 8:
            weeks[7 - age] += 1
    outcome = {k: sum(s["status"] == k for s in sent) for k in ("applied", "interview", "offer", "rejected")}
    return {"sent": len(sent), "weeks": weeks, "outcome": outcome, "searches": (db.get("syncs") or [])[-14:], "sources": (db.get("last_sync") or {}).get("sources", []), "read": (db.get("last_sync") or {}).get("read", {})}


# ------------------------------------------------------------------ jobs
CARD = "id, title, company, location, region, level, roles, score, verdict, posted_at, first_seen, status, site, read_state, dupe_key"


@route("GET", "/jobs", True)
def jobs(show: str = "fit", q: str = "", role: str = "", level: str = "", place: str = "", how: str = "", days: int = 0, sort: str = "score", page: int = 1, size: int = 40) -> dict[str, Any]:
    """The list, best first. One job in several cities is one row."""
    where = {"fit": "status='new' AND read_state='read' AND verdict IN ('strong','good')", "stretch": "status='new' AND read_state='read' AND verdict='stretch'", "unread": "status='new' AND read_state IN ('title','unreadable') AND verdict IN ('strong','good')",
             "saved": "status='saved'", "hidden": "status='hidden'", "weak": "status='new' AND read_state='read' AND verdict='skip'", "closed": "read_state='closed'"}.get(show)  # fmt: skip
    if not where:
        raise no(f"unknown list: {show}")
    rows = db.query(f"SELECT {CARD} FROM jobs WHERE {where}")
    if q:
        parts = q.lower().split()
        rows = [r for r in rows if all(p in f"{r['title']} {r['company']} {r['location']}".lower() for p in parts)]
    rows = [r for r in rows if (not role or role in r["roles"]) and (not level or r["level"] == level) and (not place or r["region"] == place or place.lower() in r["location"].lower()) and (not how or way(r["site"]) == how) and (not days or (days_since(r["posted_at"] or r["first_seen"]) or 0) <= days)]
    newest = lambda r: r["posted_at"] or r["first_seen"]  # noqa: E731
    rows.sort(key=newest, reverse=True)
    if sort == "score":
        rows.sort(key=lambda r: -(r["score"] or 0))
    groups: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = r["dupe_key"].rsplit("|", 1)[0] or r["id"]
        if key in groups:
            groups[key]["also"].append({"id": r["id"], "location": r["location"]})
        else:
            groups[key] = {**{k: v for k, v in r.items() if k != "dupe_key"}, "way": way(r["site"]), "also": []}
    listed = list(groups.values())
    part = listed[(page - 1) * size : page * size]
    started = {a["job_id"]: a for a in db.query(f"SELECT job_id, state, MAX(id) AS id FROM applications WHERE state<>'practice' AND job_id IN ({','.join('?' * len(part))}) GROUP BY job_id", [p["id"] for p in part])}
    for p in part:
        p["app"] = {"id": started[p["id"]]["id"], "state": started[p["id"]]["state"]} if p["id"] in started else None
    return {"total": len(listed), "page": page, "pages": max(1, -(-len(listed) // size)), "items": part, "roles": sorted({x for r in rows for x in r["roles"]}), "levels": sorted({r["level"] for r in rows})}


def _job(key: str) -> dict[str, Any]:
    job = db.one("SELECT * FROM jobs WHERE id=?", (key,))
    if not job:
        raise no("That job is not here any more.", 404)
    return job


def _app_view(app: dict[str, Any], job: dict[str, Any]) -> dict[str, Any]:
    made = {k: v for k, v in app["cv"].items() if k not in ("file", "tex", "key")}
    helps = ai.on() and app["state"] != "submitted"
    ban = ai.forbids(job, app["answers"]) if helps else ""
    return {**{k: app[k] for k in ("id", "job_id", "state", "why", "letter", "created_at", "updated_at", "submitted_at")}, "answers": app["answers"], "cv": {**made, "there": bool(app["cv"].get("file")) and Path(app["cv"]["file"]).is_file()},
            "evidence": app["evidence"], "readiness": prepare.readiness(app, job), "way": way(job["site"]), "draftable": len(ai.open_questions(app["answers"])) if helps and not ban else 0, "no_ai": ban}  # fmt: skip


@route("GET", "/jobs/{key}", True)
def job(key: str) -> dict[str, Any]:
    j = _job(key)
    app = prepare.latest(key)
    trial = db.one("SELECT * FROM applications WHERE job_id=? AND state='practice' ORDER BY id DESC LIMIT 1", (key,))
    out = {k: j[k] for k in ("id", "url", "site", "source", "company", "title", "location", "region", "roles", "level", "min_years", "posted_at", "first_seen", "description", "read_state", "read_at", "score", "verdict", "fit", "status", "notes")} | {"url": page_of(j["url"])}
    others = [r for r in db.query("SELECT id, title, location, score, dupe_key FROM jobs WHERE dupe_key<>'' AND id<>? AND read_state<>'closed'", (key,)) if j["dupe_key"] and r["dupe_key"].rsplit("|", 1)[0] == j["dupe_key"].rsplit("|", 1)[0]]
    return {**out, "way": way(j["site"]), "asks": len(j["form"]) if j["form"] is not None else None, "app": _app_view(app, j) if app else None, "practice": _app_view(trial, j) if trial else None,
            "sent_before": [{"title": s["title"], "at": s["at"], "sure": s["state"] == "submitted"} for s in prepare.sent_before(j) if s["job_id"] != key], "also": [{k: o[k] for k in ("id", "location")} for o in others[:12]]}  # fmt: skip


class Status(BaseModel):
    status: str


@route("POST", "/jobs/{key}/status", True)
def set_status(key: str, body: Status) -> dict[str, Any]:
    if body.status not in STATUSES:
        raise no(f"unknown status: {body.status}")
    _job(key)
    db.update("jobs", key, {"status": body.status})
    return {"ok": True}


class Notes(BaseModel):
    notes: str


@route("PUT", "/jobs/{key}/notes", True)
def set_notes(key: str, body: Notes) -> dict[str, Any]:
    _job(key)
    db.update("jobs", key, {"notes": body.notes[:4000]})
    return {"ok": True}


@route("POST", "/jobs/{key}/read", True)
def read_job(key: str) -> dict[str, Any]:
    """Reads the posting now, for one that was only known by its title."""
    prepare.reread(_job(key))
    return job(key)


class Link(BaseModel):
    url: str


@route("POST", "/jobs/add", True)
def add_job(body: Link) -> dict[str, Any]:
    """A posting you found yourself, by its address."""
    url = body.url.strip()
    if not re.match(r"https?://[^\s/]+\.[^\s/]+", url):
        raise no("Paste the address of a posting, starting with https://")
    site, key = site_of(url), job_id(url)
    if way(site) == "hand":
        raise no("Shikra does not read this site, because it forbids programs. Look for the button that leads to the company's own page, and paste that address.")
    have = db.one("SELECT id FROM jobs WHERE id=?", (key,))
    if not have:

        async def look():
            async with client() as http:
                return await asyncio.wait_for(posting.read(url, http, "", True), 60)

        try:
            found = asyncio.run(look())
        except asyncio.TimeoutError:
            raise no("The site took too long to answer. Try again in a minute.") from None
        if found.state == "closed":
            raise no("That posting is closed.")
        if not found.title and len(found.text) < posting.ENOUGH:
            raise no(f"The posting could not be read{': ' + found.why if found.why else ''}. Is it the page of one job?")
        db.insert("jobs", {"id": key, "url": clean_url(url), "site": site, "source": "You", "title": filters.clean_title(found.title) or "Untitled posting", "company": found.company, "location": found.location, "first_seen": now_iso(), "last_seen": now_iso(), "status": "saved"})
        sync.apply_reading(_job(key), found, score.Me(), config.settings())
    return {"id": key, "new": not have}


# ------------------------------------------------------------------ preparing and applying
class Prepare(BaseModel):
    ids: list[str] = []
    best: int = 0
    again: bool = False
    pinned: list[str] | None = None


@route("POST", "/prepare", True)
def prepare_jobs(body: Prepare) -> dict[str, Any]:
    ids = body.ids or [j["id"] for j in work.best(min(body.best, 25))]
    if not ids:
        raise no("There is no job left that fits and that you have not started on.")
    return {"waiting": work.prepare_these(ids, body.again, body.pinned), "ids": ids}


@route("GET", "/jobs/{key}/projects")
def job_projects(key: str) -> dict[str, Any]:
    """Which projects would be shown for this job, and why."""
    said = projects.pick(_job(key))
    slim = lambda p: {k: p.get(k) for k in ("repo", "title", "why", "shows", "words", "url")}  # noqa: E731
    return {"chosen": [slim(p) for p in said["chosen"]], "others": [slim(p) for p in said["others"]][:30], "uncovered": said["uncovered"]}


@route("GET", "/applications", True)
def applications() -> list[dict[str, Any]]:
    out = []
    for app, j in _latest():
        ready = prepare.readiness(app, j)
        out.append({"id": app["id"], "job_id": j["id"], "title": j["title"], "company": j["company"], "location": j["location"], "score": j["score"], "verdict": j["verdict"], "site": j["site"], "way": way(j["site"]), "status": j["status"], "state": app["state"], "why": app["why"],
                    "open": app["open"], "updated_at": app["updated_at"], "submitted_at": app["submitted_at"], "ready": ready["ready"], "known": ready["known"], "waits": len(ready["waits"]), "closed": j["read_state"] == "closed", "words": app["evidence"].get("words", "")})  # fmt: skip
    return out


def _app(app_id: int) -> tuple[dict[str, Any], dict[str, Any]]:
    app = db.one("SELECT * FROM applications WHERE id=?", (app_id,))
    if not app:
        raise no("That application is not here any more.", 404)
    return app, _job(app["job_id"])


@route("GET", "/applications/{app_id}", True)
def application(app_id: int) -> dict[str, Any]:
    app, j = _app(app_id)
    return {**_app_view(app, j), "title": j["title"], "company": j["company"], "url": page_of(j["url"])}


class Said(BaseModel):
    id: str
    value: Any = ""
    keep: bool = True  # used for the same question elsewhere
    everywhere: bool | None = None  # None: judged by the question


class Answers(BaseModel):
    answers: list[Said]


# A question that asks for nothing but one of your facts. Its answer fills that fact, if it was empty, and so every other form.
PLAIN_FACTS = {"city": "city", "state": "state", "country": "country", "nationality": "citizenship", "adult": "over_18", "notice": "notice_days", "cgpa": "cgpa", "pincode": "pincode"}


def _into_profile(row: dict[str, Any], value: Any) -> bool:
    key = PLAIN_FACTS.get(row.get("intent", ""))
    if not key or key not in profile.KEYS or not isinstance(value, str) or profile.load().get(key):
        return False
    if key in ("city", "state"):
        value = value.split(",")[0].strip()
    if key == "notice_days":
        value = re.sub(r"\s*days?$", "", value, flags=re.I)
    try:
        profile.save({key: value})
    except ValueError:  # a range, or a choice in other words: it is kept as an answer
        return False
    return True


def _put_answer(app: dict[str, Any], j: dict[str, Any], said: Said) -> bool:
    """Writes one answer into the application. True when it filled one of your facts, so that other forms can use it too."""
    row = next((a for a in app["answers"] if a["id"] == said.id), None)
    if not row:
        raise no(f"This form has no question {said.id}")
    value = said.value
    if row["options"] and value not in ("", None, []):
        wrong = [v for v in (value if isinstance(value, list) else [value]) if v not in row["options"]]
        if wrong:
            raise no(f"“{wrong[0]}” is not one of the choices of “{row['label'][:80]}”")
    if isinstance(value, str):
        value = value.strip()
    empty = value in ("", None, [])
    row.update(value=value, state="needs" if empty and row["required"] else "skip" if empty else "saved", source="" if empty else "you", yours=not empty)
    if said.keep and not empty and _into_profile(row, value):
        return True
    if said.keep and not empty and row["kind"] not in ("tick", "file"):
        everywhere = said.everywhere if said.everywhere is not None else not answers.about_company(row["label"], j["company"])
        answers.remember(row["label"], value, j["company"], everywhere)
    return False


@route("PUT", "/applications/{app_id}/answers", True)
def set_answers(app_id: int, body: Answers) -> dict[str, Any]:
    app, j = _app(app_id)
    if app["state"] == "submitted":
        raise no("This application is sent, so its answers stay as they are.")
    new_fact = any([_put_answer(app, j, said) for said in body.answers])
    db.update("applications", app_id, {"answers": app["answers"], "updated_at": now_iso()})
    if new_fact:
        _refresh()
    return application(app_id)


class Letter(BaseModel):
    letter: str


@route("PUT", "/applications/{app_id}/letter", True)
def set_letter(app_id: int, body: Letter) -> dict[str, Any]:
    app, _ = _app(app_id)
    for row in app["answers"]:
        if row["value"] == "letter" or row.get("intent") == "cover_letter":
            row.update(value="letter" if body.letter.strip() else "", state="saved" if body.letter.strip() else "skip", source="you", yours=bool(body.letter.strip()))
    db.update("applications", app_id, {"letter": body.letter.strip()[:8000], "answers": app["answers"], "updated_at": now_iso()})
    return application(app_id)


@route("POST", "/applications/{app_id}/draft", True)
def draft(app_id: int) -> dict[str, Any]:
    """Claude writes drafts for the open questions that ask for words."""
    done = ai.write_answers(app_id)
    return {**application(app_id), "written": done["written"]}


class By(BaseModel):
    claude: bool = False


@route("POST", "/applications/{app_id}/letter", True)
def write_letter(app_id: int, body: By = By()) -> dict[str, Any]:  # noqa: B008
    app, j = _app(app_id)
    if body.claude:
        note = ai.write_letter(app_id)
        return {**application(app_id), "letter_note": note}
    db.update("applications", app_id, {"letter": letter.write(j, app["cv"] if app["cv"].get("projects") else None), "updated_at": now_iso()})
    return application(app_id)


class Go(BaseModel):
    mode: str


@route("POST", "/applications/{app_id}/go", True)
def go(app_id: int, body: Go) -> dict[str, Any]:
    from .apply.engine import Refused

    try:
        work.engine().ask(app_id, body.mode)
    except Refused as error:
        raise no(str(error), 409) from None
    return work.engine().state()


class Many(BaseModel):
    ids: list[int]


@route("POST", "/send", True)
def send_many(body: Many) -> dict[str, Any]:
    """Sends the applications you ticked, one after another."""
    from .apply.engine import Refused

    asked, refused = [], []
    for app_id in body.ids:
        try:
            work.engine().ask(app_id, "send")
            asked.append(app_id)
        except Refused as error:
            refused.append({"id": app_id, "why": str(error)})
    return {"asked": asked, "refused": refused}


@route("POST", "/applications/{app_id}/refill", True)
def refill(app_id: int) -> dict[str, Any]:
    from .apply.engine import Refused

    try:
        work.engine().refill(app_id)
    except Refused as error:
        raise no(str(error), 409) from None
    return {"ok": True}


@route("POST", "/applications/{app_id}/close", True)
def close(app_id: int) -> dict[str, Any]:
    work.engine().close(app_id)
    return {"ok": True}


@route("POST", "/halt", True)
def halt() -> dict[str, Any]:
    work.engine().halt()
    return {"ok": True}


class Mark(BaseModel):
    state: str


@route("POST", "/applications/{app_id}/mark", True)
def mark(app_id: int, body: Mark) -> dict[str, Any]:
    """You sent it yourself, or it did not go out after all."""
    app, j = _app(app_id)
    now = now_iso()
    if body.state == "submitted":
        db.update("applications", app_id, {"state": "submitted", "submitted_at": app["submitted_at"] or (app["updated_at"] if app["state"] == "unconfirmed" else now), "updated_at": now, "why": "", "evidence": {**app["evidence"], "by": app["evidence"].get("by") or "your word"}})
        db.update("jobs", j["id"], {"status": "applied"})
    elif body.state == "prepared":
        db.update("applications", app_id, {"state": "prepared", "submitted_at": None, "updated_at": now, "why": ""})
        db.update("jobs", j["id"], {"status": "saved"})
    else:
        raise no(f"unknown state: {body.state}")
    return application(app_id)


@route("DELETE", "/applications/{app_id}", True)
def drop(app_id: int) -> dict[str, Any]:
    app, _ = _app(app_id)
    if app["state"] == "submitted":
        raise no("A sent application is kept, so that you never apply twice.")
    if app["state"] == "unconfirmed":
        raise no("Open it and say first whether it was sent, so that you never apply twice.")
    db.execute("DELETE FROM applications WHERE id=?", (app_id,))
    return {"ok": True}


def _cv_file(app_id: int) -> Path:
    app, _ = _app(app_id)
    path = Path(app["cv"].get("file") or "-")
    if not path.is_file():
        raise no("There is no CV for it yet.", 404)
    return path


@route("GET", "/applications/{app_id}/cv.pdf", True)
def cv_pdf(app_id: int) -> FileResponse:
    path = _cv_file(app_id)
    return FileResponse(path, media_type="application/pdf", filename=path.name, content_disposition_type="inline")


_drawing = threading.Lock()  # the PDF library draws one page at a time


@route("GET", "/applications/{app_id}/cv.png", True)
def cv_picture(app_id: int) -> FileResponse:
    """The first page as a picture, for places that cannot show a PDF."""
    path = _cv_file(app_id)
    picture = path.with_suffix(".png")
    if not picture.is_file() or picture.stat().st_mtime < path.stat().st_mtime:
        import pypdfium2

        with _drawing:
            document = pypdfium2.PdfDocument(path)
            document[0].render(scale=2.2).to_pil().save(picture)
            document.close()
    return FileResponse(picture, media_type="image/png")


@route("GET", "/applications/{app_id}/evidence/{name}", True)
def evidence(app_id: int, name: str) -> FileResponse:
    path = config.EVIDENCE_DIR / str(app_id) / name
    if not re.fullmatch(r"[\w-]+\.png", name) or not path.is_file():
        raise no("That picture is not here.", 404)
    return FileResponse(path, media_type="image/png")


# ------------------------------------------------------------------ questions, once for every form
def _questions() -> list[dict[str, Any]]:
    """What your prepared applications still ask you. The same question of several companies is one."""
    out: dict[str, dict[str, Any]] = {}
    for app, j in _latest():
        if app["state"] not in OPEN_STATES or app["state"] == "unconfirmed" or j["read_state"] == "closed":
            continue
        for a in app["answers"]:
            if not a["required"] or a["state"] not in ("needs", "draft", "consent"):
                continue
            own = answers.about_company(a["label"], j["company"]) or a["state"] == "consent"
            key = f"{answers.key_of(a['label'], j['company'])}|{a['kind']}|{'/'.join(sorted(a['options']))}{'|' + company_id(j['company']) if own else ''}"
            entry = out.setdefault(key, {"key": key, "label": a["label"], "kind": a["kind"], "options": a["options"], "state": a["state"], "value": a["value"], "source": a["source"], "help": a.get("help", ""), "own": own, "asked": []})
            entry["asked"].append({"app": app["id"], "id": a["id"], "job": j["id"], "title": j["title"], "company": j["company"]})
    order = {"needs": 0, "draft": 1, "consent": 2}
    return sorted(out.values(), key=lambda q: (order[q["state"]], -len(q["asked"])))


@route("GET", "/questions", True)
def questions() -> list[dict[str, Any]]:
    return _questions()


class Reply(BaseModel):
    key: str
    value: Any
    keep: bool = True


@route("POST", "/questions", True)
def reply(body: Reply) -> dict[str, Any]:
    """One answer for every form that asks this."""
    entry = next((q for q in _questions() if q["key"] == body.key), None)
    if not entry:
        raise no("That question is answered already.")
    new_fact = False
    for place in entry["asked"]:
        app, j = _app(place["app"])
        new_fact |= _put_answer(app, j, Said(id=place["id"], value=body.value, keep=body.keep, everywhere=not entry["own"]))
        db.update("applications", app["id"], {"answers": app["answers"], "updated_at": now_iso()})
    if new_fact:
        _refresh()
    return {"left": len(_questions())}


@route("GET", "/answers", True)
def saved_answers() -> list[dict[str, Any]]:
    return db.query("SELECT * FROM answers ORDER BY updated_at DESC")


class Kept(BaseModel):
    key: str
    company: str = ""
    answer: str = ""


@route("PUT", "/answers", True)
def change_answer(body: Kept) -> dict[str, Any]:
    if not db.execute("UPDATE answers SET answer=?, state='yours', updated_at=? WHERE key=? AND company=?", (body.answer, now_iso(), body.key, body.company)):
        raise no("That answer is not here any more.", 404)
    return {"ok": True}


@route("POST", "/answers/forget", True)
def forget(body: Kept) -> dict[str, Any]:
    db.execute("DELETE FROM answers WHERE key=? AND company=?", (body.key, body.company))
    return {"ok": True}


# ------------------------------------------------------------------ projects
@route("GET", "/projects", True)
def my_projects() -> dict[str, Any]:
    stored = github.stored()
    chosen = config.settings()["github"]
    hidden = {h.lower() for h in chosen["hide"]}
    words = bank.wordings(stored.get("user", ""))
    drafts = bank.drafts()
    out, repos = [], github.repos(True)
    common = Counter(name for r in repos for name, seen in r["skills"].items() if seen["level"] == 3)
    for r in repos:
        versions = words.get(r["name"].lower(), [])
        # What its code shows first, and of that what few of your projects show: it says most about this one.
        shown = sorted(r["skills"].items(), key=lambda s: (-s[1]["level"], s[0] in skills.GENERIC, common[s[0]], s[0]))
        out.append({"name": r["name"], "title": r["title"], "description": r["description"], "url": r["url"], "private": r["private"], "stars": r["stars"], "pushed_at": r["pushed_at"], "quality": r["quality"], "quality_why": r["quality_why"], "hidden": r["name"].lower() in hidden,
                    "skills": [{"name": n, "level": s["level"], "where": s["where"][:3]} for n, s in shown], "versions": [{"title": v.name, "bullets": [bank.tex.plain(b) for b in v.bullets], "from": v.source} for v in versions if v.source not in ("draft", "approved")],
                    "draft": {**drafts[r["name"]], "problems": _problems(drafts[r["name"]], r)} if r["name"] in drafts else None})  # fmt: skip
    return {"user": stored.get("user", ""), "way": stored.get("way", ""), "synced_at": stored.get("synced_at"), "items": out, "skipped": stored.get("skipped", []), "private": chosen["include_private"]}


def _problems(draft: dict[str, Any], repo: dict[str, Any]) -> list[str]:
    """What a description says that neither the README nor your CVs do."""
    source = f"{repo['title']}\n{repo['description']}\n{repo['readme']}\n" + "\n".join(repo["skills"])
    return list(dict.fromkeys([*factcheck.look(draft["title"], source, set(repo["skills"]), title=True), *(p for b in draft["bullets"] for p in factcheck.look(b, source, set(repo["skills"])))]))


@route("GET", "/github")
def github_link() -> dict[str, Any]:
    return github.connection()


class Account(BaseModel):
    account: str


@route("PUT", "/github")
def set_github(body: Account) -> dict[str, Any]:
    """Whose projects to use, given as an ID or a link. They are read at once, and forms get the link."""
    if tasks.look("github").get("state") == "running":
        raise no("Your projects are being read right now. Change the account when that is done.", 409)
    try:
        found = github.look_up(github.name_in(body.account))
    except (ValueError, github.NotConnected) as error:
        raise no(str(error)) from None
    config.update_settings({"github": {"user": found["user"]}})
    link = f"https://github.com/{found['user']}"
    if (profile.load().get("github") or "").rstrip("/").lower() != link.lower():
        profile.save({"github": link})
        _refresh()
    sync_projects(Again())
    return {**found, "link": link}


class Again(BaseModel):
    again: bool = False


@route("POST", "/projects/sync")
def sync_projects(body: Again) -> dict[str, Any]:
    def go_(task: tasks.Task) -> dict[str, Any]:
        task.stage("Reading your repositories")
        done = github.sync(task.step, body.again)
        task.stage("Scoring jobs again")
        sync.rescore()
        return {"projects": done["total"]}

    if not tasks.start("github", go_):
        raise no("It is being read already.", 409)
    return {"ok": True}


class Project(BaseModel):
    hidden: bool


@route("PUT", "/projects/{repo}")
def hide_project(repo: str, body: Project) -> dict[str, Any]:
    now = [h for h in config.settings()["github"]["hide"] if h.lower() != repo.lower()]
    config.update_settings({"github": {"hide": [*now, repo] if body.hidden else now}})
    return {"ok": True}


class Draft(BaseModel):
    title: str
    bullets: list[str]
    approve: bool = False


@route("PUT", "/projects/{repo}/words")
def project_words(repo: str, body: Draft) -> dict[str, Any]:
    known = {r["name"]: r for r in github.repos(True)}
    if repo not in known:
        raise no("That project is not on your GitHub.", 404)
    if not body.title.strip() or not any(b.strip() for b in body.bullets):
        raise no("Give it a title and at least one line.")
    kept = bank.save_draft(repo, body.title, body.bullets, "approved" if body.approve else "draft", "you")
    return {**kept, "problems": _problems(kept, known[repo])}


@route("DELETE", "/projects/{repo}/words")
def drop_words(repo: str) -> dict[str, Any]:
    bank.drop_draft(repo)
    return {"ok": True}


# ------------------------------------------------------------------ you
@route("GET", "/profile")
def me() -> dict[str, Any]:
    known, claimed = profile.load(), set(bank.claimed_skills())
    mine, never = known.get("extra_skills", []), known.get("not_my_skills", [])
    shown = github.skills_shown(3)
    maybe = [{"name": n, "projects": s["projects"][:4]} for n, s in shown.items() if n not in claimed and n not in mine and n not in never and n not in projects.skills.GENERIC]
    return {"groups": profile.form(), "missing": profile.missing(), "headline": profile.headline(known), "skills": {"claimed": sorted(claimed), "extra": mine, "never": never, "maybe": sorted(maybe, key=lambda m: -len(m["projects"]))[:40]}}


class Facts(BaseModel):
    change: dict[str, Any]


@route("PUT", "/profile")
def set_me(body: Facts) -> dict[str, Any]:
    try:
        profile.save(body.change)
    except ValueError as error:
        raise no(str(error)) from None
    if {"extra_skills", "not_my_skills", "graduation", "city", "total_years"} & set(body.change):
        tasks.start("rescore", lambda task: {"jobs": sync.rescore()}, again=True)
    if not set(body.change) <= profile.LISTS:
        _refresh()
    return me()


def _refresh() -> None:
    """Fills what a new fact now answers in the applications that wait. What you wrote stays."""

    def go_(task: tasks.Task) -> dict[str, Any]:
        task.stage("Filling in what this answers")
        done = 0
        known = profile.load()
        for app, _ in _latest():
            if app["state"] not in ("prepared", "filled", "stopped") or not any(a["state"] in ("needs", "draft") for a in app["answers"]):
                continue
            j = _job(app["job_id"])
            asked = [answers.Question(**{k: a.get(k, d) for k, d in (("id", ""), ("label", ""), ("kind", "text"), ("required", False), ("options", []), ("help", ""), ("part", ""))}) for a in app["answers"]]
            j.update(letter=app["letter"], chosen_projects=[{"repo": p["repo"], "url": f"{known.get('github', '')}/{p['repo']}"} for p in app["cv"].get("projects", [])])
            fresh = [a.as_dict() for a in answers.prepare(j, asked, known)]
            for old, new in zip(app["answers"], fresh):
                new.update({k: v for k, v in old.items() if k not in new})
                prepare.keep(old, new)
            now = [old if old.get("yours") else new for old, new in zip(app["answers"], fresh)]
            if now != app["answers"]:
                db.update("applications", app["id"], {"answers": now, "updated_at": now_iso()})
                done += 1
        return {"applications": done}

    tasks.start("refresh", go_, again=True)


# ------------------------------------------------------------------ settings and searching
@route("GET", "/settings")
def settings() -> dict[str, Any]:
    from .filters import ROLES

    return {"settings": config.settings(), "github": config.settings()["github"]["user"] or github.stored().get("user", ""), "keys": {n: bool(secrets.get(n)) for n in sorted(secrets.NAMES)}, "roles": list(ROLES), "levels": ["Intern", "Fresher", "Junior", "Not stated"], "models": ai.MODELS, "cvs": [{"path": str(c.path), "name": bank.label(c.path), "projects": len(c.projects)} for c in bank.cvs()], "data": str(config.DATA)}


class Change(BaseModel):
    change: dict[str, Any]


@route("PUT", "/settings")
def set_settings(body: Change) -> dict[str, Any]:
    try:
        config.update_settings(body.change)
    except ValueError as error:
        raise no(str(error)) from None
    if {"search", "github", "cv"} & set(body.change):
        tasks.start("rescore", lambda task: {"jobs": sync.rescore()}, again=True)
    return settings()


class Key(BaseModel):
    name: str
    value: str = ""


@route("PUT", "/keys")
def set_key(body: Key) -> dict[str, Any]:
    try:
        secrets.put(body.name, body.value)
    except ValueError:
        raise no(f"unknown key: {body.name}") from None
    return {"set": bool(secrets.get(body.name))}


@route("POST", "/ai/check")
def check_ai() -> dict[str, str]:
    return ai.check()


class Folder(BaseModel):
    folder: str


@route("POST", "/cvs/find")
def find_cvs(body: Folder) -> dict[str, Any]:
    folder = Path(body.folder.strip().strip('"'))
    if not folder.exists():
        raise no("That folder is not there.")
    found = [folder] if folder.is_file() else bank.find_cvs(folder)
    if not found:
        raise no("No LaTeX CV was found there. Shikra needs the .tex file, because it writes CVs in your own layout.")
    return {"found": [str(p) for p in found]}


class Search(BaseModel):
    full: bool = False


@route("POST", "/search", True)
def search(body: Search) -> dict[str, Any]:
    if not work.search(body.full):
        raise no("A search is running already.", 409)
    return {"ok": True}


@route("POST", "/auto", True)
def auto() -> dict[str, Any]:
    if not config.settings()["apply"]["auto"]:
        raise no("Applying on its own is switched off in the settings.")
    if not tasks.start("auto", work.autopilot):
        raise no("It is running already.", 409)
    return {"ok": True}

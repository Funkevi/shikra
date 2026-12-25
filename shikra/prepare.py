"""Everything an application needs before a browser is opened: the posting read afresh, the CV, the letter, every answer."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from . import answers, config, cv, db, letter, profile, score, sync
from .forms import Question
from .sources import posting
from .sources.base import client
from .textutil import company_id, days_since, now_iso


PERHAPS = "This one may have gone through already. Check your email, then say on its page whether it was sent."


class NotPossible(Exception):
    """Said in words the panel can show."""


async def _read(job: dict[str, Any]) -> posting.Posting:
    async with client() as http:
        return await asyncio.wait_for(posting.read(job["url"], http, job["company"], True), 60)


def reread(job: dict[str, Any], me: score.Me | None = None) -> dict[str, Any]:
    """The posting as it stands now, with its questions."""
    try:
        found = asyncio.run(_read(job))
    except asyncio.TimeoutError:
        return job
    if found.state == "by_hand":
        return job
    sync.apply_reading(job, found, me or score.Me(), config.settings())
    return db.one("SELECT * FROM jobs WHERE id=?", (job["id"],))


def latest(job_id: str) -> dict[str, Any] | None:
    return db.one("SELECT * FROM applications WHERE job_id=? AND state<>'practice' ORDER BY id DESC LIMIT 1", (job_id,))


def sent_before(job: dict[str, Any], days: int = 90) -> list[dict[str, Any]]:
    """Applications already sent to this company lately, and those that may have been."""
    rows = db.query("SELECT a.id, a.state, COALESCE(a.submitted_at, a.updated_at) AS at, j.title, j.company, j.id AS job_id FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.state IN ('submitted', 'unconfirmed') ORDER BY a.id DESC")
    who = company_id(job["company"])
    return [r for r in rows if who and company_id(r["company"]) == who and (days_since(r["at"]) or 0) <= days]


def sent_today(perhaps: bool = False) -> set[int]:
    """The applications that went out since midnight here. With `perhaps` also those of which the site never said so, for the limits."""
    midnight = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat(timespec="seconds")
    return {r["id"] for r in db.query("SELECT id FROM applications WHERE state='submitted' AND submitted_at>=? OR ? AND state='unconfirmed' AND updated_at>=?", (midnight, perhaps, midnight))}


def prepare(job_id: str, again: bool = False, pinned: list[str] | None = None, say=lambda text: None) -> dict[str, Any]:
    """Makes or refreshes the application for a job. What you changed in it by hand stays."""
    job = db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not job:
        raise NotPossible("That job is not here any more.")
    say("Reading the posting")
    if again or job["read_state"] in ("title", "unreadable") or not job["form_at"] or (days_since(job["form_at"]) or 0) > 1:
        job = reread(job)
    if job["read_state"] == "closed":
        raise NotPossible("The posting is closed.")
    old = latest(job_id)
    if old and old["state"] == "submitted":
        raise NotPossible("You have already applied to this job.")
    if old and old["state"] == "unconfirmed":
        raise NotPossible(PERHAPS)
    if pinned is None:
        pinned = (old or {}).get("cv", {}).get("pinned") or []
    say("Choosing projects and making the CV")
    try:
        made = cv.make(job, pinned)
        made["pinned"] = pinned
        problem = ""
    except cv.CannotMake as error:
        made, problem = {"file": "", "projects": [], "pinned": pinned, "problem": str(error)}, str(error)
    me = profile.load()
    asked = [Question(**q) for q in job["form"] or []]
    wants_letter = any(answers.intent(q, job["company"]) == "cover_letter" and q.required for q in asked)
    words = (old or {}).get("letter") or (letter.write(job, made if made.get("file") else None) if wants_letter else "")
    say("Answering the questions")
    whole = {**job, "letter": words, "chosen_projects": [{"repo": p["repo"], "url": f"{me.get('github', '')}/{p['repo']}"} for p in made["projects"]]}
    items = [a.as_dict() for a in answers.prepare(whole, asked, me)]
    before = {(a["id"], a["label"]): a for a in (old or {}).get("answers", [])}
    for item in items:
        if (item["id"], item["label"]) in before:
            keep(before[item["id"], item["label"]], item)
    values = {"job_id": job_id, "updated_at": now_iso(), "state": "prepared", "why": problem, "cv": made, "answers": items, "letter": words}
    if old and old["state"] in ("prepared", "filled", "stopped"):
        db.update("applications", old["id"], values)
        app_id = old["id"]
    else:
        app_id = db.insert("applications", {**values, "created_at": now_iso()})
    return db.one("SELECT * FROM applications WHERE id=?", (app_id,))


def keep(old: dict[str, Any], new: dict[str, Any]) -> None:
    """What you wrote stays when an answer is worked out afresh, and so does a draft that no fact has replaced."""
    if old.get("yours"):
        new.update(value=old["value"], state="saved", source="you", yours=True)
    elif old.get("by") and old["state"] == "draft" and new["state"] in ("needs", "draft"):
        new.update(value=old["value"], state="draft", source=old["source"])
    else:
        return
    if old.get("by"):
        new["by"] = old["by"]


def readiness(app: dict[str, Any], job: dict[str, Any]) -> dict[str, Any]:
    """Whether it can be sent without you: every required answer from your facts or from you, and a CV."""
    rows = app["answers"]
    waits = [a for a in rows if a["required"] and a["state"] in ("needs", "draft", "consent")]
    return {
        "known": job["form"] is not None, "ready": bool(app["cv"].get("file")) and job["form"] is not None and not waits, "waits": [{"id": a["id"], "label": a["label"], "state": a["state"]} for a in waits],
        "count": answers.tally(rows), "cv": bool(app["cv"].get("file")),
    }  # fmt: skip

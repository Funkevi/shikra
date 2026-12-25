"""The long jobs behind the buttons: searching, preparing applications in a row, and applying on its own when you switched that on."""
from __future__ import annotations

import sys
import threading
import time
from typing import Any

from . import config, db, github, prepare, sync, tasks
from .apply import way
from .textutil import company_id, days_since

_line: list[dict[str, Any]] = []
_guard = threading.Lock()


def engine():
    """The browser engine, loaded when it is first needed: Playwright takes a moment to start."""
    from .apply.engine import ENGINE

    return ENGINE


def loaded():
    """The browser engine if anything has needed it so far. While its module is still loading, it is not there yet."""
    return getattr(sys.modules.get("shikra.apply.engine"), "ENGINE", None)


# ------------------------------------------------------------------ preparing
def prepare_these(jobs: list[str], again: bool = False, pinned: list[str] | None = None) -> int:
    """Puts jobs in the line to be prepared. Returns how many are waiting now."""
    with _guard:
        waiting = {x["id"] for x in _line}
        _line.extend({"id": j, "again": again, "pinned": pinned} for j in jobs if j not in waiting)
        count = len(_line)
    tasks.start("prepare", _prepare)
    return count


def _prepare(task: tasks.Task) -> dict[str, Any]:
    done, failed, made = 0, [], []
    while True:
        with _guard:
            if not _line:
                break
            entry = _line.pop(0)
            left = len(_line)
        job = db.one("SELECT title, company FROM jobs WHERE id=?", (entry["id"],)) or {"title": "", "company": ""}
        name = f"{job['title']}, {job['company']}" if job["company"] else job["title"]
        task.state["job"] = entry["id"]
        task.stage(name, done, done + left + 1)
        try:
            app = prepare.prepare(entry["id"], entry["again"], entry["pinned"], lambda text: task.state.update(words=text))
            made.append(app["id"])
        except prepare.NotPossible as error:
            failed.append({"id": entry["id"], "name": name, "why": str(error)})
        except Exception as error:  # noqa: BLE001  one bad posting does not stop the others
            failed.append({"id": entry["id"], "name": name, "why": f"{type(error).__name__}: {error}"[:200]})
        done += 1
        task.step(done, done + left)
    task.state["job"] = ""
    return {"made": made, "failed": failed}


def best(count: int, least: int | None = None, ways: tuple[str, ...] = ("send", "fill")) -> list[dict[str, Any]]:
    """The best open jobs that you have not started on, no more of one company than you allow."""
    limits = config.settings()["apply"]
    least = limits["min_score"] if least is None else least
    started = {r["job_id"] for r in db.query("SELECT job_id FROM applications WHERE state<>'practice'")}
    rows = db.query("SELECT id, title, company, site, score, fit, dupe_key FROM jobs WHERE status IN ('new','saved') AND read_state='read' AND verdict IN ('strong','good') AND score>=? ORDER BY score DESC", (least,))
    out, per, seen = [], {}, set()
    for job in rows:
        who = company_id(job["company"]) or job["id"]
        same = job["dupe_key"].rsplit("|", 1)[0] or job["id"]
        if job["id"] in started or same in seen or way(job["site"]) not in ways or per.get(who, 0) >= limits["per_company"] or any(w.get("kind") == "guard" for w in job["fit"].get("warnings", [])):
            continue
        if len(prepare.sent_before(job)) + per.get(who, 0) >= limits["per_company"]:
            continue
        per[who] = per.get(who, 0) + 1
        seen.add(same)
        out.append(job)
        if len(out) >= count:
            break
    return out


# ------------------------------------------------------------------ searching
def search(full: bool = False) -> bool:
    def work(task: tasks.Task) -> dict[str, Any]:
        if (days_since(github.stored().get("synced_at")) or 99) > 1:
            task.stage("Reading what changed on GitHub")
            try:
                github.sync()
            except Exception as error:  # noqa: BLE001  the search is good without it
                task.note(f"GitHub was not read: {error}"[:200])
        result = sync.run(task, full)
        if config.settings()["apply"]["auto"]:
            tasks.start("auto", autopilot)
        return result

    return tasks.start("search", work)


def autopilot(task: tasks.Task) -> dict[str, Any]:
    """Applies on its own, only where you switched it on: strong fits, on sites with a plain form, when every required answer comes from your facts."""
    from .apply.engine import Refused

    limits = config.settings()["apply"]
    if not limits["auto"]:
        return {"sent": 0, "why": "switched off"}
    engine_ = engine()
    room = limits["daily_cap"] - _sent_today()
    asked, waiting, failed = 0, 0, []
    for job in best(max(room, 0) * 3, limits["auto_score"], ("send",)):
        if asked >= room:
            break
        task.stage(f"Preparing {job['title']}, {job['company']}", asked, room)
        try:
            app = prepare.prepare(job["id"])
            fresh = db.one("SELECT * FROM jobs WHERE id=?", (job["id"],))
            if fresh["score"] < limits["auto_score"] or not prepare.readiness(app, fresh)["ready"]:
                waiting += 1
                continue
            engine_.ask(app["id"], "send")
            asked += 1
        except (prepare.NotPossible, Refused) as error:
            failed.append(f"{job['title']}, {job['company']}: {error}")
    return {"sent": asked, "waiting": waiting, "failed": failed}


def _sent_today() -> int:
    from datetime import datetime, timezone

    midnight = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat(timespec="seconds")
    return db.one("SELECT COUNT(*) AS n FROM applications WHERE state='submitted' AND submitted_at>=?", (midnight,))["n"]


def sent_today() -> int:
    return _sent_today()


def keep_time() -> None:
    """Searches again every few hours while Shikra is open, if you asked for that."""

    def body() -> None:
        while True:
            time.sleep(60)
            try:
                every = config.settings()["search"]["every_hours"]
                last = (db.get("last_sync") or {}).get("at")
                if every and last and (days_since(last) or 0) * 24 >= every:
                    search()
            except Exception:  # noqa: BLE001  the clock never stops for one bad minute
                continue

    threading.Thread(target=body, name="shikra-clock", daemon=True).start()

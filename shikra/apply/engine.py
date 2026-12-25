"""The browser and its queue: one window, one thread, one form at a time.

Everything that touches the browser happens in this thread. The panel puts work in the queue and reads the state.
"""
from __future__ import annotations

import os
import queue
import threading
import time
import traceback
from typing import Any

from playwright.sync_api import Browser, BrowserContext, Error, sync_playwright

from .. import config, db, prepare
from ..textutil import company_id, now_iso
from . import page as pages
from . import run, way

HEADLESS = os.environ.get("SHIKRA_HEADLESS") == "1"  # for tests
ON_CONTEXT = None  # tests put their own pages behind every address here
KEEP_LOOKING = 60 * 60  # seconds a filled form is watched for your own Submit


def _count(n: int) -> str:
    return f"{n} application{'s' if n != 1 else ''}"


def _state(app_id: int) -> str | None:
    """As it is written down now. You may have said something about it since its form was filled."""
    return (db.one("SELECT state FROM applications WHERE id=?", (app_id,)) or {}).get("state")


class Refused(Exception):
    """A limit you set, or a state that does not allow it. Said in words the panel can show."""


class Engine:
    def __init__(self) -> None:
        self._work: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._open: dict[int, tuple[run.Application, float]] = {}  # filled forms that wait for you, and since when
        self._line: list[dict[str, Any]] = []  # what is waiting its turn
        self._now: dict[str, Any] | None = None
        self._live: run.Application | None = None
        self._stop_line = False
        self.problem = ""

    # -------------------------------------------------------------- what the panel calls
    def ask(self, app_id: int, mode: str) -> None:
        """Puts an application in the line. Refuses what your limits or its state do not allow."""
        if mode not in ("practice", "fill", "send"):
            raise Refused(f"unknown way to apply: {mode}")
        if mode != "practice" and config.DEMO_MARK.exists():
            raise Refused("This folder belongs to a made-up applicant, so only practice runs are possible. No company should get an application from someone who does not exist.")
        app = db.one("SELECT * FROM applications WHERE id=?", (app_id,))
        if not app:
            raise Refused("That application is not here any more.")
        job = db.one("SELECT * FROM jobs WHERE id=?", (app["job_id"],))
        if app["state"] == "submitted" and mode != "practice":
            raise Refused("You have already applied to this job.")
        if app["state"] == "unconfirmed" and mode != "practice":
            raise Refused(prepare.PERHAPS)
        if any(x["id"] == app_id for x in self._line) or (self._now or {}).get("id") == app_id:
            raise Refused("It is in the line already.")
        if way(job["site"]) == "hand":
            raise Refused("This site forbids programs, and accounts there get banned for it. Open it yourself: your answers are ready to copy.")
        if not app["cv"].get("file"):
            raise Refused("There is no CV for it yet.")
        if mode == "send":
            ready = prepare.readiness(app, job)
            if way(job["site"]) != "send":
                raise Refused("Shikra does not press Submit on this site, because its form has several steps or needs an account. Use “Fill it for me”.")
            if not ready["ready"]:
                raise Refused(f"{len(ready['waits'])} required answers still wait for you." if ready["known"] else "Its questions are not known yet, so it cannot be sent without you.")
            self._limits(job)
        with self._lock:
            self._line.append({"id": app_id, "job_id": job["id"], "title": job["title"], "company": job["company"], "mode": mode})
        self._stop_line = False
        self._work.put(("apply", app_id))
        self._start()

    def _limits(self, job: dict[str, Any]) -> None:
        """Counts what is on its way too, and what may have gone through."""
        limits, who = config.settings()["apply"], company_id(job["company"])
        going = {x["id"]: company_id(x["company"]) for x in (*self._line, *filter(None, [self._now])) if x["mode"] == "send"}
        if len(prepare.sent_today(perhaps=True) | going.keys()) >= limits["daily_cap"]:
            raise Refused(f"That would be more than {_count(limits['daily_cap'])} today, the limit in your settings.")
        if who and len({a["id"] for a in prepare.sent_before(job)} | {i for i, company in going.items() if company == who}) >= limits["per_company"]:
            raise Refused(f"That would be more than {_count(limits['per_company'])} to {job['company']} in 90 days, the limit in your settings.")

    def refill(self, app_id: int) -> None:
        """Fills the page that is open now: the next step of a long form, or one you had to open yourself."""
        if app_id not in self._open:
            raise Refused("Its window is not open any more.")
        if _state(app_id) == "unconfirmed":
            raise Refused(prepare.PERHAPS)
        self._work.put(("refill", app_id))

    def close(self, app_id: int) -> None:
        self._work.put(("close", app_id))

    def halt(self) -> None:
        """Empties the line. What is being filled right now is finished first."""
        self._stop_line = True
        with self._lock:
            self._line.clear()

    def state(self) -> dict[str, Any]:
        with self._lock:  # at once, or the one that leaves the line right now would be in neither
            now, live, line = self._now, self._live, list(self._line)
        return {
            "now": {**now, "step": live.step if live else "opening", "words": live.words if live else "Starting the browser"} if now else None,
            "line": line, "open": [{"id": i, "title": a.job["title"], "company": a.job["company"], "step": a.step, "words": a.words} for i, (a, _) in list(self._open.items())], "problem": self.problem,
        }  # fmt: skip

    def shut(self, wait: float = 8) -> None:
        if self._thread and self._thread.is_alive():
            self._work.put(("end", None))
            self._thread.join(wait)

    # -------------------------------------------------------------- the browser's own thread
    def _start(self) -> None:
        with self._lock:
            if not (self._thread and self._thread.is_alive()):
                self._thread = threading.Thread(target=self._loop, name="shikra-browser", daemon=True)
                self._thread.start()

    def _loop(self) -> None:
        self.problem = ""
        try:
            with sync_playwright() as pw:
                self._pw = pw
                self._yours: BrowserContext | None = None
                idle = time.time()
                while True:
                    try:
                        what, app_id = self._work.get(timeout=0.8 if self._open else 1.5)
                    except queue.Empty:
                        self._watch()
                        if self._open:
                            idle = time.time()
                        elif time.time() - idle > 600:  # nothing to do for ten minutes: the browser can go
                            break
                        continue
                    idle = time.time()
                    if what == "end":
                        break
                    if what == "apply":
                        self._apply(app_id)
                    elif what == "refill":
                        self._again(app_id)
                    elif what == "close":
                        self._shut_page(app_id)
                if self._yours:
                    self._yours.close()
        except Exception as error:  # noqa: BLE001  the browser is gone or was never there
            self.problem = "Chrome could not be started. Is Google Chrome installed?" if "Executable doesn't exist" in str(error) or "channel" in str(error) else f"The browser stopped: {str(error).splitlines()[0][:160]}"
            with (config.DATA / "errors.log").open("a", encoding="utf-8") as log:
                log.write(f"{now_iso()} browser\n{traceback.format_exc()}\n")
        finally:
            self._now = self._live = None
            self._open.clear()

    def _practice_window(self, browser: Browser) -> BrowserContext:
        """Fresh each time: no sign-ins, nothing remembered."""
        context = browser.new_context(service_workers="block", viewport={"width": 1200, "height": 900})
        if ON_CONTEXT:
            ON_CONTEXT(context)
        return context

    def _window(self) -> BrowserContext:
        """Your own Chrome window for Shikra, with its own profile, so that a sign-in is kept for the next time."""
        if self._yours:
            try:
                self._yours.pages  # noqa: B018  raises when the window was closed
                self._yours.cookies("https://example.com")
                return self._yours
            except Error:
                self._yours = None
        channel = config.settings()["apply"]["browser"]
        self._yours = self._pw.chromium.launch_persistent_context(
            str(config.BROWSER_DIR), channel=channel, headless=HEADLESS, no_viewport=not HEADLESS, viewport={"width": 1200, "height": 1000} if HEADLESS else None,
            args=["--no-first-run", "--no-default-browser-check", "--window-size=1180,980"], downloads_path=str(config.TMP_DIR), service_workers="allow")  # fmt: skip
        if ON_CONTEXT:
            ON_CONTEXT(self._yours)
        self._yours.on("close", lambda *_: setattr(self, "_yours", None))
        return self._yours

    def _apply(self, app_id: int) -> None:
        with self._lock:
            entry = next((x for x in self._line if x["id"] == app_id), None)
            if not entry or self._stop_line:
                return
            self._line.remove(entry)
            self._now = entry
        record, practice, browser = db.one("SELECT * FROM applications WHERE id=?", (app_id,)), entry["mode"] == "practice", None
        if practice:  # a practice run is a record of its own, so the real one stays as it was
            record = db.one("SELECT * FROM applications WHERE id=?", (db.insert("applications", {k: record[k] for k in ("job_id", "cv", "answers", "letter")} | {"created_at": now_iso(), "updated_at": now_iso(), "state": "practice", "evidence": {}}),))
        app = self._live = run.Application(record, entry["mode"])
        try:
            if practice:
                browser = self._pw.chromium.launch(channel=config.settings()["apply"]["browser"], headless=HEADLESS)
            result = app.complete(lambda: self._practice_window(browser) if practice else self._window())
            shot = app.picture("filled")
            self._finish(app, entry["mode"], result, shot)
        except run.Stop as stop:
            app.say("stopped", str(stop))
            app.keep(stop.state if not practice else "practice", str(stop), filled=app.picture("stopped") if app.page and not app.page.is_closed() else "")
            if not practice and stop.state != "closed" and app.page and not app.page.is_closed():
                app.say("yours", str(stop))
                self._open[app.id] = (app, time.time())
        except Error as error:
            if app.record["state"] not in ("unconfirmed", "submitted"):  # else Submit was pressed already, and that stays so
                app.keep("stopped" if not practice else "practice", f"The page stopped answering: {str(error).splitlines()[0][:140]}")
        finally:
            if browser:
                if not HEADLESS and app.page and not app.page.is_closed():
                    app.say("filled", "Practice run finished. This window closes by itself.")
                    try:
                        app.page.wait_for_timeout(6000)
                    except Error:
                        pass
                try:
                    browser.close()
                except Error:
                    pass
            self._now = self._live = None

    def _finish(self, app: run.Application, mode: str, result: dict[str, Any], shot: str) -> None:
        left, drafts = result["left"], result["drafts"]
        what = f"{result['in']} of {result['of']} boxes filled."
        if left:
            what += f" {len(left)} required {'boxes wait' if len(left) > 1 else 'box waits'} for you."
        if mode == "practice":
            app.say("filled", what)
            app.keep("practice", what, filled=shot)
            return
        if mode == "send" and result["of"] and not left and not drafts:
            state, words = app.send()
            app.say(state, words)
            app.keep(state, "" if state == "submitted" else words, filled=shot, sent=app.picture("sent"), words=words if state == "submitted" else "")
            if state == "submitted":
                app.page.close()
            else:
                self._open[app.id] = (app, time.time())
            return
        why = what + (f" {len(drafts)} draft{'s' if len(drafts) > 1 else ''} to read." if drafts else "") + (" Read it over in the window, press Next there, then “Fill this page” here for the next page." if pages.goes_on(app.page) else " Read it over in the window and press Submit there.")
        app.say("yours", why)
        app.keep("filled", why, filled=shot)
        self._open[app.id] = (app, time.time())
        try:
            app.page.bring_to_front()
        except Error:
            pass

    def _again(self, app_id: int) -> None:
        if app_id not in self._open:
            return
        app, _ = self._open[app_id]
        self._live, self._now = app, {"id": app.id, "job_id": app.job["id"], "title": app.job["title"], "company": app.job["company"], "mode": "fill"}
        try:
            pages_open = [p for p in app.page.context.pages if not p.is_closed()]
            if app.page.is_closed() and pages_open:
                app.page = pages_open[-1]
            reading = app._wait(5)
            result = app.fill(reading)
            self._finish(app, "fill", result, app.picture("filled"))
        except (run.Stop, Error) as error:
            app.say("yours", str(error).splitlines()[0][:200])
        finally:
            self._now = self._live = None

    def _watch(self) -> None:
        """Did you press Submit yourself? Then the site says so, and it is written down with a picture."""
        for app_id, (app, since) in list(self._open.items()):
            state = _state(app_id)
            if state in ("submitted", None):  # you said so yourself, or threw it away
                self._open.pop(app_id, None)
                continue
            pressed = state == "unconfirmed"  # by Shikra, and without the site's word it stays so
            try:
                if app.page.is_closed():
                    self._open.pop(app_id, None)
                    if not pressed:
                        app.keep("filled", "Its window was closed before the site said that it arrived.")
                    continue
                app.page.wait_for_timeout(50)
                said = app.arrived()
                if said:
                    app.say("submitted", said)
                    app.keep("submitted", "", sent=app.picture("sent"), words=said, by="" if pressed else "you")
                    self._open.pop(app_id, None)
                elif time.time() - since > KEEP_LOOKING:
                    self._open.pop(app_id, None)
            except Error:
                self._open.pop(app_id, None)

    def _shut_page(self, app_id: int) -> None:
        app, _ = self._open.pop(app_id, (None, 0))
        if app and app.page and not app.page.is_closed():
            app.page.close()


ENGINE = Engine()

"""One application, from an open page to a sent form, in the way you chose.

practice  fills the form while nothing can leave the page, to see how it would go
fill      fills the form in a window and leaves it to you to read it over and press Submit
send      presses Submit too, for applications you approved, and only when every required box has an answer from your facts

It is only called sent when the site says so. Whatever this program cannot answer, or a person must do, stops it.
"""
from __future__ import annotations

import re
import shutil
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlsplit
from xml.sax.saxutils import escape

from playwright.sync_api import BrowserContext, Error, Page, Response, Route
from playwright.sync_api import TimeoutError as TooLong

from .. import answers, config, db, profile
from ..forms import Question, tidy_label
from ..sources.base import page_of
from ..textutil import now_iso
from . import page as pages

ORANGE, BLUE = "#d97706", "#2563eb"
PRESSED = "Submit was pressed, and the site has not said that it arrived. Check your email."
# An upload that is answered here moves no progress bar, and some pages wait for a full one before they show the file.
ARRIVED = """(() => { const send = XMLHttpRequest.prototype.send; XMLHttpRequest.prototype.send = function (...sent) {
  this.addEventListener('readystatechange', () => { if (this.readyState === 4 && this.getResponseHeader('etag') === '"practice"') this.upload.dispatchEvent(new ProgressEvent('progress', { lengthComputable: true, loaded: 1, total: 1 })); });
  return send.apply(this, sent); }; })()"""
# The first line of a button counts: the next ones tell of a new window. One that would send a form with boxes in it is never pressed here.
BUTTON = """words => { const want = new RegExp(words, 'i'); const all = root => [...root.querySelectorAll('*')].flatMap(e => e.shadowRoot ? [e, ...all(e.shadowRoot)] : [e]);
  return all(document).find(e => e.matches('a,button,[role=button],[role=menuitem],input[type=button],input[type=submit]') && !e.hasAttribute('data-shikra-pressed') && e.getClientRects().length
    && !(e.type === 'submit' && e.form && [...e.form.elements].some(b => b.matches('input:not([type=hidden],[type=submit],[type=button]),select,textarea') && b.getClientRects().length))
    && getComputedStyle(e).visibility !== 'hidden' && want.test((e.innerText || e.value || '').trim().split('\\n')[0].slice(0, 80))) || null; }"""
GONE = "the page drew it anew"
PLACES = {"city", "country", "state", "city_state"}
START = re.compile(r"^\W*(?:apply(?: now| here| online| manually| (?:for|to) (?:(?:this|the) )?(?:job|position|role|opening))?(?: online| now)?|i'?m interested|start (?:your )?application|apply to (?:this )?(?:job|position))\W*$", re.I)


class Stop(Exception):
    """The program cannot go on alone. The words are for you."""

    def __init__(self, why: str, state: str = "stopped"):
        super().__init__(why)
        self.state = state


def address(job: dict[str, Any]) -> str:
    """The page with the form on it, where the site keeps one."""
    url, site = page_of(job["url"]), job["site"]
    bare = url.split("?")[0].rstrip("/")
    if site == "lever" and not bare.endswith("/apply"):
        return bare + "/apply"
    if site == "ashby" and not bare.endswith("/application"):
        return bare + "/application"
    if site == "workable" and "/j/" in bare and not bare.endswith("/apply"):
        return bare + "/apply/"
    return url


def _random(name: str) -> bool:
    """Whether a page made this name up, and will make up another the next time it draws itself."""
    end = re.search(r"[A-Za-z0-9]{10,}$", name)
    return bool(re.fullmatch(r"[:_«]r[0-9a-z]+[:_»]", name) or end and not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-", name) and len(re.findall(r"(?=[a-z][A-Z]|\d[A-Za-z]|[A-Za-z]\d)", end[0])) > 3)


def _owner(url: str) -> str:
    """The last two parts of an address's host."""
    return ".".join((urlsplit(url).hostname or "").split(".")[-2:])


class Reader:
    """Lets a page load, and once `on`, lets nothing out: no form, no file, no socket, and no address with your details in it."""

    def __init__(self, context: BrowserContext, me: dict[str, Any] | None = None):
        self.on = False
        number = "".join(c for c in str((me or {}).get("phone", "")) if c.isdigit())[-10:]
        self.private = [p.lower() for p in ((me or {}).get("email", ""), (me or {}).get("last_name", ""), number) if len(p) > 3]
        self.stopped: list[str] = []
        self.files = 0  # how many of them were about a file
        context.add_init_script(ARRIVED)
        context.route("**/*", self._each)
        context.route_web_socket(re.compile(".*"), lambda socket: socket.close() if self.on else socket.connect_to_server())

    def _lookup(self, request: Any) -> bool:
        """A list that fills as you type asks its site for rows. That may go out while it says nothing about you."""
        body = (request.post_data or "")[:4000].lower() if re.search(r"autocomplete|typeahead|geo_?location|suggest", request.url, re.I) else ""
        return 0 < len(body) < 4000 and not any(p in body for p in self.private)

    def _about_a_file(self, request: Any) -> bool:
        """An upload, or the question for a place to put one."""
        body = (request.post_data_buffer or b"")[:200_000]
        if body:
            return bool(re.search(rb'filename="[^"]|%PDF-|JVBERi0|\.pdf\b', body))
        return request.headers.get("content-type", "").startswith(("multipart/", "application/pdf", "application/octet-stream"))

    def _store(self, request: Any) -> dict[str, Any] | None:
        """What a file store would say to an upload. The file stays here, and the page carries on as if it had arrived."""
        host = urlsplit(request.url).hostname or ""
        if request.method not in ("POST", "PUT") or not re.search(r"\bs3\b[\w.-]*\.amazonaws\.com$|^storage\.googleapis\.com$|\.blob\.core\.windows\.net$", host):
            return None
        sent = (request.post_data_buffer or b"")[:20_000]
        key = re.search(rb'name="key"\r?\n\r?\n([^\r\n]+)', sent)
        head = {"access-control-allow-origin": request.headers.get("origin", "*"), "access-control-allow-credentials": "true", "access-control-expose-headers": "etag, location", "etag": '"practice"', "location": request.url}
        if re.search(rb'name="success_action_status"\r?\n\r?\n201', sent):
            named = key.group(1).decode("utf-8", "replace") if key else ""
            return {"status": 201, "headers": {**head, "content-type": "application/xml"}, "body": f"<PostResponse><Location>{escape(request.url + named)}</Location><Key>{escape(named)}</Key><ETag>practice</ETag></PostResponse>"}
        return {"status": 200 if request.method == "PUT" else 204, "headers": head}

    def _each(self, route: Route) -> None:
        request = route.request
        try:
            stored = self._store(request) if self.on else None
            if stored:
                self.stopped.append(f"upload to {urlsplit(request.url).hostname}")
                route.fulfill(**stored)
            elif self.on and (request.method not in ("GET", "HEAD", "OPTIONS") and not self._lookup(request) or any(p in unquote(request.url).lower() for p in self.private)):
                self.stopped.append(f"{request.method} {urlsplit(request.url).hostname}")
                self.files += self._about_a_file(request)
                route.abort()
            else:
                route.fallback()  # on to the site itself, or to the pages of a test
        except Error:
            pass


class Application:
    """The state of one application while its page is open."""

    def __init__(self, record: dict[str, Any], mode: str):
        self.id, self.mode = record["id"], mode
        self.record = record
        self.job = {**db.one("SELECT * FROM jobs WHERE id=?", (record["job_id"],))}
        self.job["chosen_projects"] = [{"repo": p["repo"], "url": f"{profile.load().get('github', '')}/{p['repo']}"} for p in record["cv"].get("projects", [])]
        self.job["letter"] = record["letter"]
        self.me = profile.load()
        self.page: Page | None = None
        self.net: Reader | None = None  # in a practice run
        self.slow: list[str] = []  # what the site refused because it was asked too often
        self.filled: list[dict[str, Any]] = []
        self.step, self.words = "waiting", ""
        self.before = ""
        self.folder = config.EVIDENCE_DIR / str(self.id)

    # -------------------------------------------------------------- getting to the form
    def complete(self, window: Callable[[], BrowserContext]) -> dict[str, Any]:
        """Opens the form and fills it. A page that breaks down in the browser gets one more try.

        In a practice run each try has a fresh browser with nothing of the last one in it, because the page has to load before the net is drawn shut."""
        for last in (False, True):
            context = window()
            if self.mode == "practice":
                self.net = Reader(context, self.me)
            try:
                reading = self.open(context)
                if self.net:
                    self.net.on = True
                return self.fill(reading)
            except Error as error:
                if "crash" not in str(error).lower():
                    raise
                self.page.close()
                if last:
                    raise Stop("The page broke down in the browser twice. Apply in your own browser: the CV and the answers are ready here.") from None
                self.say("opening", "The page broke down in the browser. Opening it once more")
                if self.net:
                    context.close()
                self.page, self.before = None, ""
        raise AssertionError

    def open(self, context: BrowserContext) -> pages.Reading:
        self.page = context.new_page()
        self.page.on("response", self._refused)
        self.page.set_default_timeout(6000)
        self.say("opening", "Opening the form")
        try:
            answer = self.page.goto(address(self.job), wait_until="domcontentloaded", timeout=45_000)
        except Error as error:
            raise Stop(f"The page did not open: {str(error).splitlines()[0][:120]}") from None
        code = answer.status if answer else 200
        if code in (404, 410):
            raise Stop("The posting is gone.", "closed")
        reading = self._wait()
        gone = bool(pages.CLOSED.search(reading.text[:4000]))  # some say so only for a moment
        if pages.decline_cookies(self.page):
            reading = self._wait()  # some pages load again after that
        if not reading.form:
            for _ in range(3):  # some sites put the form behind a button, or behind a button and a menu
                if reading.form or reading.password or not self._press_apply():
                    break
                reading = self._wait()
                if reading.form:
                    break
        if not reading.form:
            low = reading.text[:4000]
            if code == 429 or self.slow or re.search(r"too many requests", low, re.I):
                raise Stop("The site asks to slow down. Try this one again in an hour.")
            if reading.wants_account:
                raise Stop("This site wants an account of yours. Sign in or sign up in the window, go to the form, then press “Fill this page”.")
            if pages.turned_away(reading) or pages.human_check(self.page):
                raise Stop("The site wants to see a person first. Pass its check in the window, then press “Fill this page”. If it keeps asking, apply in your own browser: the CV and the answers are ready here.")
            if reading.asks_email:
                raise Stop("This site asks for your email first, and may send a code to it. Do that in the window, go on to the form, then press “Fill this page”.")
            if gone or pages.CLOSED.search(low):
                raise Stop("The posting is closed.", "closed")
            raise Stop("No form was found on the page. Go to it in the window, then press “Fill this page”.")
        return reading

    def _refused(self, answer: Response) -> None:
        try:
            if answer.status == 429 and answer.request.resource_type in ("document", "xhr", "fetch") and _owner(answer.url) == _owner(self.page.url if self.page else ""):
                self.slow.append(answer.url)
        except Error:
            pass

    def _wait(self, seconds: float = 14) -> pages.Reading:
        """Until the form stands still: the same number of boxes twice in a row."""
        last = -1
        for turn in range(int(seconds * 2)):
            reading = pages.read(self.page)
            if reading.form and len(reading.boxes) == last:
                return reading
            last = len(reading.boxes)
            if not reading.form and turn > 3 and reading.text:  # it has had two seconds: no form is coming by itself
                if self._apply_button() or turn > 7 and (reading.wants_account or reading.asks_email or pages.CLOSED.search(reading.text[:3000]) or re.search(r"too many requests", reading.text[:2000], re.I)):
                    return reading
            self.page.wait_for_timeout(500)
        return reading

    def _apply_button(self):
        """The first button or link that leads to the form and was not pressed yet."""
        for frame in self.page.frames:
            try:
                spot = frame.evaluate_handle(BUTTON, START.pattern).as_element()
            except Error:
                continue
            if spot:
                return spot
        return None

    def _press_apply(self) -> bool:
        spot = self._apply_button()
        if not spot:
            return False
        before, seen = self.page.url, len(self.page.locator("a:visible, button:visible, input:visible").all())
        leads = spot.evaluate("e => { e.setAttribute('data-shikra-pressed', ''); return e.tagName === 'A' && /^https?:/.test(e.href) && !e.getAttribute('href').startsWith('#') ? e.href : ''; }")
        try:
            with self.page.context.expect_page(timeout=2500) as opened:
                spot.click(timeout=3000)
            new = opened.value  # the form opened in a tab of its own
            self.page.close()
            self.page = new
            new.on("response", self._refused)
            new.wait_for_load_state("domcontentloaded")
            return True
        except Error:
            pass  # it opened on the same page, or not at all
        try:
            if leads and leads != before and self.page.url == before and len(self.page.locator("a:visible, button:visible, input:visible").all()) == seen:
                self.page.goto(leads, wait_until="domcontentloaded", timeout=45_000)
        except Error:
            pass
        return True

    # -------------------------------------------------------------- filling it
    def fill(self, reading: pages.Reading) -> dict[str, Any]:
        """Fills every box there is an answer for, and says what is left. Boxes that appear on the way, or that the page empties again, are filled too."""
        self.say("filling", "Filling the form")
        if not self.before:
            self.before = reading.text
        rows: dict[str, dict[str, Any]] = {}
        tried: dict[str, int] = {}
        try:
            self.page.wait_for_load_state("networkidle", timeout=3000)  # a page can show its boxes before its scripts listen to them
        except Error:
            pass
        if pages.decline_cookies(self.page):  # one that came late, and lies over the form
            reading = self._wait()
        if not reading.boxes:
            raise Stop("The form went away again. Go to it in the window, then press “Fill this page”.")
        for turn in range(9):
            todo = []
            for sign, box in self._signs(reading.boxes):
                row = rows.get(sign)
                again = row and row["in"] and tried[sign] < 3 and box.how not in ("file", "buttons") and not box.many and not pages.holds(box, row["value"])
                if (box.shown or box.how == "file") and not box.off and (row is None or again):
                    todo.append((sign, box))
            if not todo:
                break
            files, rest = [t for t in todo if t[1].how == "file"], [t for t in todo if t[1].how != "file"]
            todo = files or rest if turn < 3 else rest or files  # files first: some sites fill other boxes from the CV, or draw the whole form anew. But they may not use up every turn
            for _, box in todo:
                if box.how == "combo" and not box.options:
                    known = self._published(box)
                    box.options = known if known is not None else pages.options_of(box)
            for (sign, _), row in zip(todo, self._round([box for _, box in todo])):
                tried[sign] = tried.get(sign, 0) + 1
                if row["note"] != GONE or tried[sign] > 2:
                    rows[sign] = row
            self.page.wait_for_timeout(1500 if files else 400)
            reading = pages.read(self.page)
        now = dict(self._signs(reading.boxes))
        for sign, box in now.items():
            if sign not in rows and not box.off and (box.shown or box.how == "file"):  # a page that never stood still. What was not reached must not pass for done
                q = box.question()
                rows[sign] = {"id": q.id, "label": q.label, "kind": q.kind, "required": q.required, "options": q.options[:60], "value": "", "state": "needs", "source": "", "intent": "", "in": False, "note": "the page kept changing, so this one was not reached"}
        for sign, row in list(rows.items()):
            box = now.get(sign)
            if box is None and row["kind"] != "file":
                del rows[sign]  # the page took the question away, as an address does when its country changes
            elif box is not None and row["in"] and box.how not in ("file", "buttons") and not pages.holds(box, row["value"]):
                row.update({"in": False, "note": "the page emptied it again"})
            elif box is not None and row["in"] and box.how == "file" and row["note"] == "":
                file = self._file(row["value"])
                if file and not any(pages.file_names(box, file.name)) and not pages.TAKEN.search(pages.about(box)):
                    row.update(self._attach(box, file))  # it was there, and the page drew itself anew without it
        place = {sign: i for i, sign in enumerate(now)}
        self.filled = [row for _, row in sorted(rows.items(), key=lambda r: place.get(r[0], 0))]
        return self._result(self.filled, reading)

    def _signs(self, boxes: list[pages.Box]) -> list[tuple[str, pages.Box]]:
        """A name for each box that stays the same when the page draws itself again: its kind, its words, and which of that name it is."""
        seen: dict[str, int] = {}
        named = []
        for box in boxes:
            words = f"file|{next((w for w in (box.id, box.name) if w and not _random(w)), box.label)}" if box.how == "file" else f"{box.how}|{tidy_label(box.label)[:120]}{'' if box.shown else '|hidden'}"
            seen[words] = seen.get(words, 0) + 1
            named.append((f"{words}|{seen[words]}", box))
        return named

    def _published(self, box: pages.Box) -> list[str] | None:
        """The choices of a closed list, when the site publishes its questions."""
        for q in self.job.get("form") or []:
            if q["options"] and (q["id"] in (box.id, box.name, box.key) or tidy_label(q["label"]) == tidy_label(box.label)):
                return q["options"]
        return None

    def _yours(self) -> list[dict[str, Any]]:
        return [a for a in self.record["answers"] if a.get("yours")]

    def _round(self, boxes: list[pages.Box]) -> list[dict[str, Any]]:
        """Answers these boxes and fills them. One row for each, in the same order."""
        questions = [b.question() for b in boxes]
        for q, b in zip(questions, boxes):  # the site's own words for a question are better than those read off the page
            known = next((k for k in self.job.get("form") or [] if k["id"] in (b.id, b.name, b.key) or (not b.key and tidy_label(k["label"]) == q.label)), None)
            if known:
                q.id, q.label, q.part, q.required = known["id"], known["label"], known["part"], q.required or known["required"]
                q.kind = "number" if known["kind"] == "number" and q.kind == "text" else q.kind
        items = answers.prepare(self.job, questions, self.me)
        yours = {a["id"]: a for a in self._yours()} | {f"{a['label']}": a for a in self._yours()}
        rows = []
        for box, item, question in zip(boxes, items, questions):
            mine = yours.get(item.id) or yours.get(item.label)
            if mine and mine.get("value") not in ("", None, []):
                item.value, item.state, item.source = mine["value"], "saved", "you"
            row = {"id": item.id, "label": item.label, "kind": item.kind, "required": item.required or box.required, "options": item.options[:60], "value": item.value, "state": item.state, "source": item.source, "intent": item.intent, "in": False, "note": ""}
            rows.append(row)
            if item.value in ("", None, []) or item.state in ("needs", "skip", "consent"):
                continue
            if item.state == "draft" and self.mode == "send":
                continue  # nothing goes out that you have not seen
            value = self._value(item, box)
            if value is None:
                row["note"] = "there is no file for it"
                continue
            hints = [self.me.get("state", ""), self.me.get("country", "")] if item.intent in PLACES else [self.me.get("country", "")] if box.code else []
            if hints and box.how == "combo" and not box.options:
                value = self.me.get("city") or value if item.intent != "country" else value
            if box.how == "input" and box.type == "" and item.intent == "city" and "location" in box.key:
                hints = hints or [self.me.get("country", "")]
            if box.how != "file" and not box.at(0 if box.how in ("radio", "checks", "buttons") else None).count():
                row["note"] = GONE
                continue
            if box.how == "file":
                row.update(self._attach(box, Path(value)))
                continue
            wrong = pages.put(box, value, hints)
            if wrong and box.how == "input" and item.kind == "text":
                number, sure = self._number(question)
                if number and pages.put(box, number, []) == "":
                    row["value"], wrong = number, ""
                    if not sure:
                        row.update(state="draft", source=f"It takes only a number, and does not say of what. In full: {value}.")
            if wrong and item.intent == "school" and pages.put(box, "Other", []) == "":
                row["value"], wrong = "Other", ""
                row["note"] = "its list does not have your college"
            row.update({"in": not wrong, "note": wrong or row["note"]})
            if box.how == "input" and item.intent in PLACES:
                self._take_suggestion(box, str(value))
        return rows

    def _number(self, q: Question) -> tuple[str, bool]:
        """The same answer as a bare number, for a box that takes nothing else, and whether its unit is plain. Nought is nought in every unit."""
        item = answers.prepare(self.job, [replace(q, kind="number")], self.me)[0]
        value = str(item.value)
        if item.state != "fact" or not re.fullmatch(r"\d+(?:\.\d+)?", value):
            return "", False
        return value, float(value) == 0 or bool(re.search(r"\b(?:years?|yrs?|months?|monthly|days?|lpa|lakhs?|lacs?|per annum|annual(?:ly)?|yearly)\b", q.label, re.I))

    def _take_suggestion(self, box: pages.Box, value: str) -> None:
        """A place box that only accepts a row of its own list, though it looks like a plain box."""
        self.page.wait_for_timeout(900)
        rows = box.frame.locator(".dropdown-location:visible, .pac-item:visible, [role=option]:visible")
        try:
            said = [r.strip() for r in rows.all_inner_texts()]
            hit = pages._best(said, value, [self.me.get("state", ""), self.me.get("country", "")])
            if hit is not None:
                rows.nth(hit).click(timeout=1500)
        except Error:
            pass

    def _attach(self, box: pages.Box, file: Path) -> dict[str, Any]:
        """Gives a file to an upload. What goes wrong there costs this one answer, and not the whole form."""
        try:
            return self._give(box, file)
        except Error as error:
            if self.page.is_closed() or "crash" in str(error).lower():
                raise
            return {"in": False, "note": "the page does not show the file"}

    def _give(self, box: pages.Box, file: Path) -> dict[str, Any]:
        """Waits until the page shows the file. One whose script was not ready yet loses the first, so it gets another try."""
        held, first, now, at, slow = self.net.files if self.net else 0, pages.about(box), "", pages.place(box), len(self.slow)
        for turn, pause in enumerate((0, 1500, 3000)):
            self.page.wait_for_timeout(pause)
            if not box.at().count() and not pages.redrawn(box, at):
                break
            before = now = pages.about(box)
            others = pages.file_names(box, file.name)[1]
            if not ((turn == 1 or pages.folded(box)) and self._press_attach(box, file)) and not pages.give(box, file):
                continue
            began = time.monotonic()
            while time.monotonic() - began < (30 if pages.BUSY.search(now) and not pages.BUSY.search(before) else 4):
                self.page.wait_for_timeout(120)
                whole, cut = pages.file_names(box, file.name)
                if whole or cut > others or not box.at().count() and not pages.redrawn(box, at):
                    return {"in": True, "note": ""}  # when the box itself is gone, the page has moved on with it
                if self.net and self.net.files > held:
                    return {"in": True, "note": "the upload was held back, since nothing may leave the page in a practice run"}
                now = pages.about(box)
                if pages.NOT_TAKEN.search(now) and not pages.NOT_TAKEN.search(before):
                    break
            if now != before and not pages.NOT_TAKEN.search(now):  # it says something new, and not the name
                return {"in": True, "note": ""} if pages.TAKEN.search(now) and not pages.TAKEN.search(before) else {"in": False, "note": "the page does not show the file"}
        if len(self.slow) > slow:
            return {"in": False, "note": "the site asks to slow down and did not take the file: try again in an hour"}
        return {"in": False, "note": "the page could not take the file" if pages.NOT_TAKEN.search(now) and not pages.NOT_TAKEN.search(first) else "the page does not show the file"}

    def _press_attach(self, box: pages.Box, file: Path) -> bool:
        """Presses the page's own button for an upload, and gives it the file if it asks. Some pages only open the place for it then."""
        button = pages.attach_button(box)
        if not button:
            return False
        try:
            with self.page.expect_file_chooser(timeout=1500) as asked:
                button.click(timeout=1500)
            asked.value.set_files(str(file))
            return True
        except Error:
            return False

    def _file(self, value: Any) -> Path | None:
        if value == "cv":
            path = self.record["cv"].get("file", "")
            return Path(path) if path and Path(path).is_file() else None
        if value == "letter" and self.record["letter"]:
            from ..letter import as_pdf

            return as_pdf(self.record["letter"], self.folder, self.me)
        return None

    def _value(self, item: answers.Answer, box: pages.Box) -> Any:
        if box.how == "file":
            return self._file(item.value)
        if item.value == "letter":
            return self.record["letter"] or None
        if item.value == "cv":
            return None
        return item.value

    def _result(self, rows: list[dict[str, Any]], now: pages.Reading) -> dict[str, Any]:
        """What is in, what waits for you, and what the page itself says is wrong."""
        left = [r for r in rows if not r["in"] and (r["required"] or r["kind"] == "file" and r["value"] == "cv")]  # it never goes out without the CV, even where the site would let it
        unread = [r for r in rows if r["in"] and r["state"] == "draft"]
        for box in now.boxes:
            row = next((r for r in rows if r["id"] in (box.id, box.name, box.key) or r["label"] == tidy_label(box.label)), None)
            if row and row in left:
                pages.mark(box, ORANGE, "Shikra: this one is yours to answer")
            elif row and row in unread:
                pages.mark(box, BLUE, "Shikra: a draft. Read it before you send")
        return {"left": left, "drafts": unread, "in": sum(r["in"] for r in rows), "of": len(rows)}

    # -------------------------------------------------------------- sending it, and proof
    def picture(self, name: str) -> str:
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / f"{name}.png"
        if name == "filled":  # how far down the form begins, so that the picture opens there and not at the posting's first line
            try:
                spot = self.page.locator("[data-shikra]").first
                top = spot.evaluate("e => (e.getBoundingClientRect().top + scrollY) / document.documentElement.scrollHeight") if spot.count() else 0
                self.record["evidence"]["form_at"] = round(max(0.0, min(0.95, top)), 3)
            except Error:
                pass
        try:
            self.page.screenshot(path=path, full_page=True, timeout=15_000)
        except Error:
            try:
                self.page.screenshot(path=path, timeout=8000)
            except Error:
                return ""
        return path.name

    def send(self) -> tuple[str, str]:
        """Presses Submit once, and waits for the site's own word."""
        self.say("sending", "Pressing Submit")
        waits = pages.human_check(self.page)
        if waits:
            raise Stop(f"{waits}. Do that in the window, then press Submit there.", "filled")
        button = pages.send_button(self.page, self.job["site"])
        if not button:
            raise Stop("The Submit button was not found. Press it yourself in the window.", "filled")
        if button.is_disabled():
            raise Stop("The site keeps its Submit button locked, so something is still missing. Look the form over in the window.", "filled")
        self.keep("unconfirmed", PRESSED)  # from here on only the site's word can say otherwise, or yours, even if Shikra is closed in this moment
        try:
            button.click(timeout=8000, no_wait_after=True)  # else it waits for the site's answer too, and a slow one makes a press that went through look like none
        except TooLong as late:
            if "performing click action" not in str(late):
                raise Stop("The Submit button could not be pressed, as if something lay over it. Press it yourself in the window.", "filled") from None
        except Error:
            pass  # the page went away under it, so it may have gone through
        try:
            return self.wait_for_word()
        except Error:
            return "unconfirmed", PRESSED

    def wait_for_word(self, seconds: int = 30) -> tuple[str, str]:
        for turn in range(seconds * 2):
            self.page.wait_for_timeout(500)
            said = pages.went_through(self.page, self.job["site"], self.before)
            if said:
                return "submitted", said
            if turn in (6, 16, 30):
                waits = pages.human_check(self.page)
                if waits:
                    raise Stop(f"{waits}. Do that in the window, and press Submit again if it asks.", "filled")
                now = pages.read(self.page)
                wrong = [e for e in now.errors if e not in self.before]
                if wrong and now.form:
                    raise Stop(f"The site did not take it: {'; '.join(wrong[:3])[:240]}")
        return "unconfirmed", "The site never said that it arrived. Check your email, or look at the page."

    def arrived(self) -> str:
        """Looked at now and then while the form is open in front of you: did you send it?"""
        try:
            return pages.went_through(self.page, self.job["site"], self.before)
        except Error:
            return ""

    # -------------------------------------------------------------- telling
    def say(self, step: str, words: str) -> None:
        self.step, self.words = step, words

    def keep(self, state: str, why: str = "", **evidence: Any) -> None:
        """Writes down how it stands."""
        now = now_iso()
        proof = {**self.record["evidence"], "url": self.page.url if self.page and not self.page.is_closed() else self.record["evidence"].get("url", ""), **{k: v for k, v in evidence.items() if v}}
        kept = {a["id"]: a for a in self.record["answers"]}
        for row in self.filled:  # what the page asked, over what was prepared
            kept[row["id"]] = {**kept.get(row["id"], {}), **row}
        values: dict[str, Any] = {"state": state, "why": why, "updated_at": now, "evidence": proof, "answers": list(kept.values())}
        if state == "submitted":
            values["submitted_at"] = now
            db.update("jobs", self.job["id"], {"status": "applied"})
        if state == "closed":
            values["state"] = "stopped"
            db.update("jobs", self.job["id"], {"read_state": "closed", "read_at": now})
        db.update("applications", self.id, values)
        self.record.update(values)


def clear_evidence(app_id: int) -> None:
    shutil.rmtree(config.EVIDENCE_DIR / str(app_id), ignore_errors=True)

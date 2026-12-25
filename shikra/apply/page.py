"""One page of a form in a real browser: read its boxes, fill them, and read back what stands in them.

What is known about each site's form (where the CV goes, which button sends it, what a sent application looks like) follows
the notes of AIHawk (MIT licence, see NOTICE). A human check is never worked around: the page waits for you.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from playwright.sync_api import Error, Frame, Locator, Page

from .. import answers
from ..forms import Question, _yes_no, tidy_label
from ..textutil import plain

SCAN = Path(__file__).with_name("scan.js").read_text(encoding="utf-8").split("\n", 2)[2]
TRAP = re.compile(r"leave (?:this |the )?(?:field |box )?(?:blank|empty)|robots? only|hpcsaf|beecatcher|honey ?pot|are you a robot", re.I)
DONE = re.compile(
    r"thank(?:s| you) (?:so much |very much )?for (?:applying|your (?:application|submission|interest in (?:joining|working|the)))|application (?:has been |was |is )?(?:successfully )?(?:submitted|received|sent|complete)\b|"
    r"(?:have|has|we've|been) (?:successfully )?(?:received|submitted) your application|(?:successfully|you(?:'ve| have)(?: successfully)?) (?:submitted|applied)|we(?:'ve| have) received your (?:application|details|resume)", re.I)  # fmt: skip
CLOSED = re.compile(
    r"(?:job|position|role|posting|vacancy|opening|page)[^.\n]{0,60}(?:no longer (?:available|open|active|accepting|exists)|has (?:been (?:filled|closed|removed)|closed|expired)|is (?:closed|not available|no longer))|no longer accepting applications|"
    r"(?:couldn'?t|could not) find (?:anything here|the (?:job|page))|job not found|page (?:not found|doesn'?t exist)|sorry, this (?:job|position)", re.I)  # fmt: skip
SITES: dict[str, dict[str, str]] = {
    "greenhouse": {"send": "button[type=submit]", "done": r"/confirmation"},
    "lever": {"send": "#btn-submit, button[data-qa=btn-submit]", "done": r"/thanks|LeverAppId="},
    "ashby": {"send": "button:has-text('Submit Application')", "done": ""},
    "workable": {"send": "form button[type=submit]", "done": ""},
    "bamboohr": {"send": "button[type=submit]:has-text('Submit')", "done": ""},
    "breezy": {"send": "button[type=submit]:has-text('Submit'), button:has-text('Submit Application')", "done": r"/apply/submitted"},
    "recruitee": {"send": "[data-testid=submit-application-form-button]", "done": r"/applied"},
    "teamtailor": {"send": "input[name=commit]", "done": r"/thanks"},
    "jazzhr": {"send": "#resumator-submit-resume", "done": ""},
    "personio": {"send": "form button[type=submit]", "done": ""},
}
CV_FILE = re.compile(r"resume|r[ée]sum[ée]|(?<![a-z])cv(?![a-z])|curriculum", re.I)
OTHER_FILE = re.compile(r"cover|letter|photo|picture|image|portfolio|transcript|mark ?sheet|certificat|visa|passport|\bid\b|proof|sample|additional|other|supporting|reference|avatar|logo", re.I)
_PHONE = r"(?:(?:mobile|cell|tele)? ?phone|mobile|contact|what'?s ?app)(?: (?:number|no\.?))?"
PHONE = re.compile(rf"\W*(?:(?:your|primary|personal|contact|alternate) )?{_PHONE}(?: ?(?:/|&|or|and) ?{_PHONE})?\W*", re.I)
CODES = re.compile(r"\b(?:calling|country|dial(?:ling)?|phone|area) code\b", re.I)
CODE = re.compile(r"\(?\+\d{1,4}(?:-\d{1,4})?\)?")
LONG_CODES = set("20 27 30 31 32 33 34 36 39 40 41 43 44 45 46 47 48 49 51 52 53 54 55 56 57 58 60 61 62 63 64 65 66 81 82 84 86 90 91 92 93 94 95 98".split())  # calling codes of two digits; 1 and 7 have one, the rest three
SEND = re.compile(r"^\W*(?:submit|send)(?: (?:my |your |the )?(?:application|form))?\W*$|^\W*(?:submit|send) (?:&|and) .{2,20}$|^\W*apply(?: now)?\W*$", re.I)
NEXT = re.compile(r"^\W*(?:next|continue|save (?:and|&) (?:continue|next)|proceed)(?: step)?\W*$", re.I)
DATE_SHAPES = [("yyyy-mm-dd", "%Y-%m-%d"), ("mm/dd/yyyy", "%m/%d/%Y"), ("dd/mm/yyyy", "%d/%m/%Y"), ("mm-dd-yyyy", "%m-%d-%Y"), ("dd-mm-yyyy", "%d-%m-%Y"), ("dd.mm.yyyy", "%d.%m.%Y"), ("mm/yyyy", "%m/%Y"), ("dd mmm yyyy", "%d %b %Y")]


@dataclass
class Box:
    frame: Frame
    n: int
    how: str  # input | area | select | combo | radio | checks | check | buttons | file
    id: str = ""
    name: str = ""
    type: str = ""
    label: str = ""
    help: str = ""
    required: bool = False
    options: list[str] = field(default_factory=list)
    value: str = ""
    shown: bool = True
    auto: str = ""
    placeholder: str = ""
    accept: str = ""
    invalid: bool = False
    top: int = 0
    many: bool = False
    off: bool = False
    only: bool = False
    picker: bool = False  # flatpickr, a calendar many sites use: its box cannot be typed in
    code: "Box | None" = None  # the list of calling codes that stands before a phone number

    @property
    def key(self) -> str:
        """What the site itself calls this box. The names its published questions use."""
        return re.sub(r"\[\]$", "", self.name if self.how in ("radio", "checks") or self.name.startswith(("cards[", "urls[", "eeo[", "surveysResponses")) else self.id or self.name)

    @property
    def kind(self) -> str:
        if self.how == "input":
            called = f"{self.name} {self.id} {self.auto}".lower()
            if self.type in ("email", "url", "number", "date"):
                return self.type
            if self.type == "tel" or re.search(r"phone|mobile|\btel\b", called) or PHONE.fullmatch(self.label):
                return "phone"
            if re.search(r"e-?mail", called) or re.fullmatch(r"(?:your |work |personal )?e-?mail(?: address)?\W*", self.label, re.I):
                return "email"
            return "date" if self.picker or re.search(r"(?:mm|dd|yyyy)[/.\- ]|pick (?:a )?date", self.placeholder, re.I) else "text"
        if self.how in ("select", "combo", "radio"):
            return "many" if self.many else "yesno" if _yes_no(self.options) else "choice"
        return {"area": "long", "checks": "yesno" if _yes_no(self.options) else "many", "check": "tick", "buttons": "yesno", "file": "file"}[self.how]

    def at(self, part: int | None = None) -> Locator:
        return self.frame.locator(f'[data-shikra="{self.n}{"" if part is None else f"-{part}"}"]').first

    def question(self) -> Question:
        voluntary = self.name.startswith("eeo[") or bool(answers.VOLUNTARY.search(self.label)) and self.how in ("select", "combo", "radio", "checks")
        return Question(self.key or f"box-{self.n}", tidy_label(self.label), self.kind, self.required, list(self.options), self.help, "voluntary" if voluntary else "")


@dataclass
class Reading:
    boxes: list[Box]
    url: str
    text: str
    errors: list[str]
    password: bool

    @property
    def form(self) -> bool:
        """Whether an application form is here: more than two boxes, and two of these among them: a name, an email, a phone number, a file."""
        useful = [b for b in self.boxes if b.shown or b.how == "file"]
        asked = {b.kind for b in useful} & {"email", "phone", "file"} | {"name" for b in useful if re.search(r"\bname\b", b.label, re.I)}
        return not self.password and len(useful) >= 3 and len(asked) >= 2

    @property
    def wants_account(self) -> bool:
        """Whether nothing goes on here without signing in."""
        return not self.form and (self.password or bool(re.search(r"\b(?:log ?in|sign ?in|sign ?up|register) to apply\b", self.text, re.I) or 0 < len(self.boxes) < 4 and re.search(r"//(?:login|signin|auth|sso|account)s?\.|/(?:login|sign-?in|auth\w*|sso)\b", self.url, re.I) or bool(re.search(r"\bsign in (?:using|with) (?:microsoft|google|linkedin|facebook|apple)", self.text, re.I))))

    @property
    def asks_email(self) -> bool:
        """Whether the page wants nothing but an email address before it shows the form."""
        useful = [b for b in self.boxes if b.shown]
        return not self.form and not self.wants_account and 0 < len(useful) < 3 and any(b.kind == "email" for b in useful)


def _watched(url: str) -> bool:
    return bool(re.search(r"captcha|challenges\.cloudflare|googletagmanager|doubleclick|google\.com/|gstatic|facebook|linkedin\.com|intercom|hotjar", url))


def read(page: Page) -> Reading:
    boxes: list[Box] = []
    text, errors, password = "", [], False
    for frame in page.frames:
        if frame != page.main_frame and (_watched(frame.url) or not frame.url.startswith("http") and frame.url != "about:srcdoc"):
            continue
        try:
            said = frame.evaluate(SCAN)
        except Error:
            continue  # a frame that went away while it was read
        text += "\n" + said["text"]
        errors += said["errors"]
        password = password or said["password"]
        for f in said["fields"]:
            if TRAP.search(f"{f['label']} {f['id']} {f['name']}") or re.search(r"captcha", f["label"], re.I) or CODES.search(f["label"]) and f["how"] not in ("select", "combo"):
                continue  # a trap for programs, or a check for people
            if f["how"] in ("radio", "checks"):
                f["options"] = _apart(f["options"])
            boxes.append(Box(frame, **{k: v for k, v in f.items() if k in Box.__dataclass_fields__}))
    return Reading(_codes(_files(boxes)), page.url, text.strip(), errors, password)


def _apart(options: list[str]) -> list[str]:
    """A choice that was read together with those after it ends where the next one begins. Else "Hispanic" could carry the words "Decline to answer"."""
    out = []
    for said in options:
        others = [said.find(o) for o in options if o != said and len(o) > 3 and o in said]
        out.append(said[: min(others)].strip() or said if len(others) > 1 else said)
    return out


def _files(boxes: list[Box]) -> list[Box]:
    """Finds the place for the CV, which many forms leave without a name."""
    files = [b for b in boxes if b.how == "file"]
    for b in files:
        b.label = re.sub(r"\W*\b(?:choose|replace|change|browse|select) (?:a |another )?file\b.*$", "", b.label, flags=re.I) or b.label
        if not CV_FILE.search(b.label) and CV_FILE.search(f"{b.id} {b.name}") and not OTHER_FILE.search(b.label):
            b.label = b.label if re.search(r"auto-?fill application", b.label, re.I) else "Resume"
        elif not CV_FILE.search(b.label) and not OTHER_FILE.search(b.label) and re.search(r"cover", f"{b.id} {b.name}", re.I):
            b.label = "Cover Letter"
    if any(CV_FILE.search(b.label) for b in files):  # beside the real one, a nameless one or one for "autofill" only reads a CV to fill the form
        return [b for b in boxes if b.how != "file" or CV_FILE.search(b.label) or not re.search(r"auto-?fill", b.label, re.I) and (b.id or b.name or OTHER_FILE.search(b.label) or re.search(r"attach|upload", b.label, re.I))]
    open_to = [b for b in files if not OTHER_FILE.search(f"{b.label} {b.id} {b.name}")]
    named = [b for b in boxes if b.shown and b.kind in ("email", "phone")]
    if open_to and named:
        next((b for b in open_to if b.required), open_to[0]).label = "Resume"
    return boxes


def _codes(boxes: list[Box]) -> list[Box]:
    """Ties a list of calling codes to the phone number after it: the two are one question."""
    shown = [b for b in boxes if b.shown]

    def codes(b: Box) -> bool:
        if b.how not in ("select", "combo"):
            return False
        many = sum(bool(CODE.search(o)) for o in b.options) > max(4, 0.9 * len(b.options))
        return many or bool(CODES.search(b.label)) or bool(re.fullmatch(rf"[^\d+]{{0,40}}{CODE.pattern}[^\d+]{{0,40}}", b.value.strip() or b.placeholder.strip()))

    for one, two in zip(shown, shown[1:]):
        if codes(one) and two.how == "input" and (two.kind == "phone" or tidy_label(two.label) == tidy_label(one.label)):
            two.code, two.type = one, "tel"
        elif one.how == "select" and len(one.options) > 5 and all(re.match(r"[A-Z]{3}\b", o) for o in one.options) and tidy_label(two.label) == tidy_label(one.label):
            one.label = f"{tidy_label(one.label)} (currency)"
    tied = [b.code for b in boxes if b.code]
    return [b for b in boxes if not CODES.search(b.label) and not any(b is t for t in tied)]


# ------------------------------------------------------------------ putting an answer in a box
def _squeeze(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def _rows(box: Box) -> Locator:
    """The rows of an open list: its own when the box names it, else every row that can be seen."""
    own = box.at().get_attribute("aria-controls") or box.at().get_attribute("aria-owns") or ""
    if own and re.fullmatch(r"[\w:.-]+", own.split()[0]):
        mine = box.frame.locator(f'[id="{own.split()[0]}"] [role=option]')
        if mine.count():
            return mine
    return box.frame.locator("[role=option]:visible, .pac-item:visible, .dropdown-location:visible, [id^=location-]:visible.dropdown-location")


def _is_input(box: Box) -> bool:
    return bool(box.at().evaluate("e => e.matches('input') && !e.readOnly"))


def _open(box: Box, wait: int = 1500) -> list[str]:
    """Opens a list and reads its rows. One that stands open already is left so: a second click would close it."""
    spot, rows = box.at(), _rows(box)
    if spot.get_attribute("aria-expanded") != "true" or not rows.count():
        spot.scroll_into_view_if_needed(timeout=2500)
        try:
            spot.click(timeout=2500)
        except Error:
            spot.focus()
        if spot.get_attribute("aria-expanded") == "false":
            spot.press("ArrowDown")
    rows = _rows(box)
    for _ in range(wait // 100):
        if rows.count() or _nothing(box):
            break
        box.frame.page.wait_for_timeout(100)
    return [_squeeze(t) for t in rows.all_inner_texts() if _squeeze(t)]


def _close(box: Box) -> None:
    """Closes a list and leaves nothing typed in it."""
    spot = box.at()
    if _is_input(box):
        if spot.input_value():
            spot.fill("")
        spot.evaluate("e => e.blur()")
        if spot.get_attribute("aria-expanded") == "true":  # some stay open until they are told
            spot.press("Escape")
    else:
        spot.press("Escape")


def _nothing(box: Box) -> bool:
    """Whether the open list says that it has nothing."""
    return bool(box.frame.evaluate(
        """() => [...document.querySelectorAll('[role=listbox],[class*=menu],[class*=no-result],[class*=noResult],[class*=empty],.dropdown-no-results')].some(e => e.offsetParent && /^\\s*(?:no (?:options|results|matches|locations?|items|schools?)\\b|nothing found)/i.test(e.innerText || ''))"""))  # fmt: skip


def options_of(box: Box) -> list[str]:
    """What a closed list offers. Lists that fill only as you type offer nothing here."""
    if box.how != "combo" or box.off:
        return box.options
    try:
        said = _open(box)
        _close(box)
        return [s for s in dict.fromkeys(said) if not re.match(r"(?:no (?:options|results)|loading|type to|start typing)|-+ ?(?:none|no answer|select|choose|please)\b|\W*$", s, re.I)][:400]  # "-None-" is the row for no answer
    except Error:
        return []


def _best(rows: list[str], wanted: str, hints: list[str]) -> int | None:
    """Which row says the wanted thing. For places the state and the country decide between towns of one name."""
    want = plain(wanted)
    exact = [i for i, r in enumerate(rows) if plain(r) == want]
    if exact:
        return exact[0]
    first = plain(re.split(r"[,(]", wanted)[0]).strip()
    names = {first, answers.city_key(first), *(k for k, v in answers.SAME.items() if v == answers.city_key(first))} if hints else {first}
    near = [i for i, r in enumerate(rows) if any(re.match(rf"{re.escape(n)}(?:\b|$)", plain(r)) for n in names if n)]
    if hints:
        near = [i for i in near if any(plain(h) in plain(rows[i]) for h in hints if h)] or []
        near.sort(key=lambda i: -sum(plain(h) in plain(rows[i]) for h in hints if h))
        return near[0] if near else None
    return near[0] if len(near) == 1 else None


def _choose(box: Box, wanted: str, hints: list[str]) -> str:
    """Opens a list and takes one row. Says what went wrong, or nothing."""
    page, spot = box.frame.page, box.at()
    rows = _open(box)
    hit, typed = _best(rows, wanted, hints), False
    if hit is None and _is_input(box):
        for word in dict.fromkeys([re.split(r"[,(]", wanted)[0].strip(), wanted[:40]]):
            spot.fill(word)
            typed = True
            if spot.get_attribute("aria-expanded") == "false":
                spot.press("ArrowDown")
            for turn in range(35):
                page.wait_for_timeout(120)
                rows = [_squeeze(t) for t in _rows(box).all_inner_texts()]
                hit = _best(rows, wanted, hints)
                if hit is not None or turn > 4 and _nothing(box):
                    break
            if hit is not None:
                break
    if hit is None:
        _close(box)
        return f"its list has no “{wanted[:60]}”" if rows or typed else "its list did not open"
    said, row = rows[hit], _rows(box).nth(hit)
    try:
        row.click(timeout=1500)
    except Error:  # something of the site's lies over it, or the list moves while it is scrolled to, or it was drawn anew
        rows = _open(box)
        row = _rows(box).nth(rows.index(said) if said in rows else hit)
        row.evaluate("e => e.click()", timeout=2500)
    for _ in range(12):
        page.wait_for_timeout(50)
        if not spot.count() or holds(box, said):
            return ""  # gone means that the page drew itself again: the next reading tells whether it kept the choice
    return f"it did not keep “{said[:60]}”"


def _near_text(box: Box) -> str:
    """What stands in and just round a list: its own words when closed."""
    return _squeeze(box.at().evaluate(
        """e => { const c = e.closest('.select__control,[class*=control]') || (e.matches('input') ? e.parentElement : e); let t = (c && c.innerText) || ''; if (t.trim().length < 2 && c && c.parentElement) t = c.parentElement.innerText || '';
        return [e.value || '', t, ...[...(c && c.parentElement ? c.parentElement.querySelectorAll('input[type=hidden]') : [])].map(h => h.value)].join(' | ').slice(0, 4000); }"""))  # fmt: skip


def holds(box: Box, value: Any) -> bool:
    """Whether a box still shows what was put in it. Boxes that cannot tell are taken at their word."""
    try:
        if box.how in ("input", "area"):
            return bool(box.at().input_value().strip())
        if box.how == "select":
            return bool(box.at().evaluate("e => e.selectedOptions.length && e.selectedOptions[0].value !== ''"))
        if box.how == "combo":
            around = [plain(p).strip() for p in _near_text(box).split("|")]
            wanted = [plain(_squeeze(v))[:60].strip() for v in (value if isinstance(value, list) else [str(value)])]
            return all(any(w[:40] in p or 2 < len(p) <= len(w) and p in w for p in around) for w in wanted)  # some show less than the row said, such as '+91' for 'India +91'
        if box.how in ("radio", "checks"):
            return any(box.at(i).evaluate(ON) for i in range(len(box.options)))
        if box.how == "check":
            return bool(box.at().evaluate(ON))
        return True
    except Error:
        return False


def _as_date(box: Box, iso: str) -> str:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso) or box.type == "date":
        return iso
    said = f"{box.placeholder} {box.help}".lower()
    shape = next((f for name, f in DATE_SHAPES if name in said), "%m/%d/%Y")
    return date.fromisoformat(iso).strftime(shape)


def _shut_calendar(box: Box) -> None:
    """A calendar that stays open takes the keys meant for the next box. Escape is only pressed while one is open: it could close more."""
    if box.kind != "date" or box.type == "date":
        return
    box.at().press("Tab")
    for key in ("Escape", "Tab", "Escape"):
        box.frame.page.wait_for_timeout(120)
        if not box.frame.evaluate("() => [...document.querySelectorAll('[role=gridcell],:is([class*=datepicker i],[class*=calendar i]) :is([class*=day i],td)')].filter(e => e.getClientRects().length).length > 19"):
            return
        box.at().press(key)
    box.frame.page.wait_for_timeout(120)


def put(box: Box, value: Any, hints: list[str] | None = None) -> str:
    """Puts an answer in its box and reads it back. Says what went wrong, or nothing."""
    try:
        return _put(box, value, hints or [])
    except Error as error:
        return f"it could not be filled ({str(error).splitlines()[0][:90]})"


def _same(got: str, text: str) -> bool:
    """Whether a box shows what was typed. A number may have been given its commas."""
    if re.fullmatch(r"\d+(?:\.\d+)?", text.strip()):
        return re.sub(r"[,\s]", "", got) in (text.strip(), text.strip() + ".00")
    return _squeeze(got) == _squeeze(text)


def split_phone(text: str) -> tuple[str, str]:
    """A phone number as its calling code and the rest: ('91', '9000000000')."""
    digits = re.sub(r"\D", "", text)
    if not text.strip().startswith("+"):
        return "", digits
    size = 1 if digits[:1] in ("1", "7") else 2 if digits[:2] in LONG_CODES else 3
    return digits[:size], digits[size:]


def _phone(box: Box, text: str, hints: list[str]) -> str:
    """A number goes in whole, or split when a list of calling codes stands before the box."""
    spot, (code, rest) = box.at(), split_phone(text)
    ways = [text, f"+{code}{rest}" if code else rest, rest]
    if box.code and code and not spot.input_value().strip().startswith("+"):  # one that shows a + wants the whole number, and picks the flag itself
        said = re.compile(rf"\+{code}(?!\d|-\d)")
        ways = [rest]
        if not said.search(f"{box.code.value} {box.code.placeholder if box.code.how == 'combo' else ''}"):
            rows = box.code.options or _open(box.code)
            fit = sorted((r for r in rows if said.search(r)), key=lambda r: not any(h and plain(h) in plain(r) for h in hints))
            wrong = "none" if not fit else _choose(box.code, fit[0], []) if box.code.how == "combo" else box.code.at().select_option(label=fit[0], timeout=4000) and ""
            if wrong:
                return f"its list of calling codes has no +{code}"
    for way in dict.fromkeys(ways):
        spot.fill(way, timeout=4000)
        box.frame.page.wait_for_timeout(40)
        if rest[-10:] in re.sub(r"\D", "", spot.input_value()):
            return ""
    spot.fill("")
    return "the phone number did not go in as it is"


def _put(box: Box, value: Any, hints: list[str]) -> str:
    page = box.frame.page
    spot = box.at()
    if box.how in ("input", "area"):
        spot.scroll_into_view_if_needed(timeout=2500)
        if box.picker and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)):  # through the calendar's own door, which tells the page too
            took = spot.evaluate("(e, day) => { const c = e._flatpickr; c.setDate(day, true, 'Y-m-d'); c.close(); return c.selectedDates.length > 0; }", str(value))
            return "" if took else "its calendar does not offer that day"
        if box.only:
            return "it takes a date only from its calendar" if box.picker or re.search(r"date|calendar", f"{box.label} {box.id} {box.name}", re.I) else "the page keeps it locked"
        if box.kind == "phone":
            return _phone(box, str(value), hints)
        text = _as_date(box, str(value)) if box.kind == "date" else str(value) if box.how == "area" else re.sub(r"\s*\n\s*", " ", str(value))
        spot.fill(text, timeout=4000)
        _shut_calendar(box)
        page.wait_for_timeout(40)
        if not _same(spot.input_value(), text):
            spot.fill("")
            spot.press_sequentially(text[:600], delay=8, timeout=20_000)
            _shut_calendar(box)
            got = _squeeze(spot.input_value())
            if not _same(got, text):
                spot.fill("")  # half an answer is worse than none
                return "it takes only a number" if not re.sub(r"[\d.,]", "", got) else f"it cut the answer down to “{got[:60]}”"
        return ""
    if box.how == "select":
        spot.select_option(label=value if isinstance(value, list) else str(value), timeout=4000)
        return ""
    if box.how == "combo":
        for one in value if isinstance(value, list) else [str(value)]:
            if box.value and plain(one) in [plain(v) for v in box.value.split("\n")]:
                continue  # it stands there already
            wrong = _choose(box, one, hints)
            if wrong:
                return wrong
            page.wait_for_timeout(60)
        if box.many and spot.get_attribute("aria-expanded") == "true":
            _close(box)
        return ""
    if box.how == "buttons":
        box.at(0 if value == "Yes" else 1).click(timeout=3000)
        return ""
    if box.how in ("radio", "checks", "check"):
        wanted = value if isinstance(value, list) else [value]
        parts = [None] if box.how == "check" else [box.options.index(w) for w in wanted if w in box.options]
        if not parts:
            return "none of its choices fits"
        for part in parts:
            _tick(box.at(part))
        return ""
    return "this kind of box is not known"


NOT_TAKEN = re.compile(r"cannot read|undefined|(?:upload|attach|file)[^.\n]{0,40}(?:fail|error|wrong|invalid|not (?:be )?(?:upload|support|accept))|(?:fail|error|unable|problem|went wrong)[^.\n]{0,40}(?:upload|attach|file)|try again", re.I)
TAKEN = re.compile(r"\b(?:uploaded|attached|remove|delete|replace|success\w*)\b", re.I)
BUSY = re.compile(r"\b(?:uploading|processing|parsing|analy[sz]ing|scanning|please wait)\b|\d ?%", re.I)

NAMES = """(e, [name, start, end]) => {
  const deep = r => [...r.querySelectorAll('*')].filter(x => x.shadowRoot).map(x => [...x.shadowRoot.children].map(c => c.innerText || '').join('\\n') + deep(x.shadowRoot)).join('\\n');
  const lines = (document.body.innerText + '\\n' + deep(document)).split('\\n').concat([...document.querySelectorAll('input:not([type=file])')].map(i => i.value));
  const bare = s => s.replace(/\\s+/g, '');  // some pages break a long name in the middle
  const rest = lines.filter(l => !l.includes(name) && l.includes(start)).map(l => l.split(start)[1]);
  let whole = bare(lines.join('')).includes(bare(name));
  if (!whole && e && e.files && e.files.length && e.files[0].name === name) {  // the browser's own button writes the name beside itself
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    whole = r.width > 90 && r.height > 12 && +s.opacity > .1 && s.visibility !== 'hidden' && s.clipPath === 'none' && s.clip === 'auto';
  }
  return [whole, rest.filter(x => x.includes(end) || /\\u2026|\\.\\.\\./.test(x)).length]; }"""


def _at_once(box: Box, script: str, arg: Any = None) -> Any:
    """Asks an upload something. `e` is null when the page has just taken it away. Locator.evaluate would wait for it, in vain, and then the whole form would be given up."""
    return box.at().evaluate_all(f"(all, arg) => ({script})(all[0] || null, arg)", arg)


def file_names(box: Box, name: str) -> tuple[bool, int]:
    """Whether the page itself shows this file's name, and how many names it shows that begin alike and are cut short. That a box holds the file says little: many pages upload it with a script, and that can fail."""
    whole, cut = _at_once(box, NAMES, [name, name[:10], Path(name).suffix])
    return whole, cut


ATTACH = r"^\W*(?:attach|upload|choose|select|add|browse)(?: (?:a|your|my|the))?(?: (?:resume|r\u00e9sum\u00e9|cv|file|document))?\W*$"


def place(box: Box) -> int:
    """Which of its page's uploads this one is. The others are remembered, so that one drawn later can be told from them."""
    return box.frame.locator("input[type=file]").evaluate_all("(all, n) => { all.forEach(e => e.shikraKnows = true); return all.findIndex(e => e.dataset.shikra === n); }", str(box.n))


def redrawn(box: Box, at: int) -> bool:
    """Whether the page took an upload away and drew it anew. If so, the box is the new one from here on."""
    return box.frame.locator("input[type=file]").evaluate_all(
        "(all, [n, at]) => { const e = [all[at], ...all].find(e => e && !e.shikraKnows); if (!e) return false; e.shikraKnows = true; e.dataset.shikra = n; return true; }", [str(box.n), at])


def folded(box: Box) -> bool:
    """Whether an upload lies in a part of the page that is not open yet. Only the box itself being out of sight is usual."""
    return bool(_at_once(box, "e => e && e.parentElement && !e.parentElement.getClientRects().length"))


def attach_button(box: Box) -> Any:
    """The page's own button for this upload, where one is in sight near it."""
    look = """(e, rule) => { const fits = new RegExp(rule, 'i'); let p = e.parentElement;
      for (let i = 0; i < 7 && p; i++, p = p.parentElement) {
        const hit = [...p.querySelectorAll('a,button,[role=button],label')].find(x => x.getClientRects().length && getComputedStyle(x).visibility !== 'hidden' && fits.test((x.innerText || '').trim()));
        if (hit || p.tagName === 'FORM') return hit || null; }
      return null; }"""
    spot = box.at().element_handles()  # does not wait either
    return spot[0].evaluate_handle(look, ATTACH).as_element() if spot else None


def about(box: Box) -> str:
    """The words round an upload."""
    return _at_once(box, "e => { if (!e) return ''; let p = e; for (let i = 0; i < 5 && p.parentElement && (p.innerText || '').trim().length < 25; i++) p = p.parentElement; return (p.innerText || '').replace(/\\s+/g, ' ').slice(0, 600); }")


def give(box: Box, file: Path) -> bool:
    """Puts a file into an upload. No means that the page took the upload away in that moment."""
    _at_once(box, "e => { if (e) e.value = ''; }")  # the same file a second time would not count as a change
    try:
        box.at().set_input_files(str(file), timeout=8000)
    except Error:
        if box.at().count():
            raise
        return False
    return True


ON = "e => e.checked === true || e.getAttribute('aria-checked') === 'true'"


def _tick(spot: Locator) -> None:
    """Ticks a box or a round button. Many are drawn by the site, with the real one hidden behind."""
    if spot.evaluate(ON):
        return
    for attempt in (lambda: spot.check(timeout=1500), lambda: spot.evaluate("e => ((e.labels && e.labels[0]) || e.closest('label') || e).click()"), lambda: spot.evaluate("e => e.click()")):
        try:
            attempt()
        except Error:
            pass
        if spot.evaluate(ON):
            return
    raise Error("the box does not stay ticked")


def mark(box: Box, colour: str, said: str) -> None:
    """Draws a line round a box on the page, for the person who reads it over."""
    try:
        box.at(None if box.how not in ("radio", "checks", "buttons") else 0).evaluate(
            """(e, [colour, said]) => { const t = e.closest('.select__control,fieldset,[role=radiogroup]') || (e.type === 'file' || e.type === 'radio' || e.type === 'checkbox' ? e.parentElement : e); t.style.setProperty('outline', `3px solid ${colour}`, 'important'); t.style.setProperty('outline-offset', '2px', 'important'); t.title = said; }""", [colour, said])  # fmt: skip
    except Error:
        pass


# ------------------------------------------------------------------ what else is on the page
def human_check(page: Page) -> str:
    """A check that only a person may pass, if one is showing."""
    for frame in page.frames:
        url = frame.url
        kind = "The site" if "captcha-delivery.com" in url else "reCAPTCHA" if "recaptcha" in url else "hCaptcha" if "hcaptcha" in url else "Cloudflare" if "challenges.cloudflare.com" in url else ""
        if not kind or "size=invisible" in url and "bframe" not in url and "challenge" not in url:
            continue
        try:
            holder = frame.frame_element()
            area = holder.bounding_box()
            if not holder.is_visible() or not area or area["width"] < 100 or area["height"] < 50 or area["y"] < -500:
                continue
            solved = page.evaluate("() => [...document.querySelectorAll('[name=g-recaptcha-response],[name=h-captcha-response],[name=cf-turnstile-response]')].some(e => e.value)")
        except Error:
            continue
        if not solved:
            return f"{kind} asks for proof that you are a person"
    try:
        typed = page.locator("input[type=text]:visible").evaluate_all("list => list.some(e => !e.value && /captcha/i.test(`${e.id} ${e.name} ${e.placeholder}` + ((e.closest('[class*=captcha i]') || {}).className || '')))")
    except Error:
        typed = False
    return "A picture asks for proof that you are a person" if typed else ""


def turned_away(reading: Reading) -> str:
    if re.search(r"verify(?:ing)? (?:that )?you are (?:a )?human|checking your browser|unusual (?:traffic|activity)|access (?:to this page )?(?:has been |is )?(?:temporarily )?(?:denied|restricted)|attention required|you have been blocked", reading.text[:3000], re.I) and not reading.form:
        return "The site wants to see a person first."
    return ""


ABOUT_COOKIES = "e => { for (let x = e; x && x !== document.body; x = x.parentElement || x.getRootNode().host) if (/cookie/i.test(x.innerText || '')) return x.innerText.length < 4000; return false; }"


def decline_cookies(page: Page) -> bool:
    """Closes a cookie banner by its most private button."""
    for name in (r"^\s*(?:reject|decline|refuse|deny)(?: all)?(?: (?:non-essential |optional )?cookies)?\s*$", r"^\s*(?:only |use )?(?:strictly )?necessary(?: cookies)?(?: only)?\s*$"):
        try:
            button = page.get_by_role("button", name=re.compile(name, re.I)).first
            if button.is_visible() and button.evaluate(ABOUT_COOKIES):
                button.click(timeout=1500)
                page.wait_for_timeout(250)
                return True
        except Error:
            continue
    return False


def send_button(page: Page, site: str) -> Locator | None:
    """The one button that sends the application."""
    for frame in page.frames:
        if _watched(frame.url):
            continue
        rule = SITES.get(site, {}).get("send")
        try:
            if rule:
                found = frame.locator(f":is({rule}):visible" if ":has-text" not in rule else rule)
                if found.count() >= 1:
                    return found.last
            named = [b for b in frame.locator("button:visible, input[type=submit]:visible, [role=button]:visible").all() if SEND.match(b.evaluate("e => (e.innerText || e.value || '').trim()"))]
            if named:
                return named[-1]
        except Error:
            continue
    return None


def goes_on(page: Page) -> bool:
    """Whether another page of the form follows this one."""
    try:
        said = page.locator("button:visible, [role=button]:visible, input[type=submit]:visible, input[type=button]:visible").evaluate_all("list => list.map(e => (e.innerText || e.value || '').trim())")
    except Error:
        return False
    return any(NEXT.match(s) for s in said) and not any(SEND.match(s) for s in said)


def went_through(page: Page, site: str, before: str) -> str:
    """The page's own words that the application arrived, or nothing. Words that stood there before do not count."""
    rule = SITES.get(site, {}).get("done")
    if rule and re.search(rule, page.url):
        words = ""
        for frame in page.frames:
            try:
                words = words or frame.evaluate("() => (document.body ? document.body.innerText : '').replace(/\\s+/g, ' ').trim().slice(0, 300)")
            except Error:
                continue
        return words or page.url
    for frame in page.frames:
        try:
            text = frame.evaluate("() => (document.body ? document.body.innerText : '').replace(/\\s+/g, ' ')")
        except Error:
            continue
        found = DONE.search(text)
        if found and found.group(0).lower() not in before.lower():
            start = max(0, text.rfind(". ", 0, found.start()) + 1)
            return text[start : found.end() + 160].strip()[:300]
    return ""

"""What to be careful about in a posting: words aimed at programs, and the usual signs of a scam.

A posting is text from a stranger. It is read, never obeyed: nothing in it can change what this program does, and when an
AI is used the text goes to it marked as such. The checks for hidden and planted text follow career-ops (MIT).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from bs4 import BeautifulSoup

from .textutil import days_since, html_to_text, plain


@dataclass
class Note:
    level: str  # stop | careful | know
    text: str
    quote: str = ""


INVISIBLE = re.compile("[\u200b\u2060\u2062-\u2064\u180e\U000e0000-\U000e007f]")
HIDDEN = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?:\.\d+)?(?:px|pt|em|rem|%)?\s*(?:;|$|!)|opacity\s*:\s*0(?:\.0+)?\s*(?:;|$|!)|(?:left|top|text-indent)\s*:\s*-\d{3,}", re.I)
WHITE = re.compile(r"(?<![-\w])color\s*:\s*(?:#fff(?:fff)?\b|white\b|rgb\(\s*255\s*,\s*255\s*,\s*255\s*\))", re.I)
TO_PROGRAMS = re.compile(
    r"(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|earlier|preceding)\s+(?:instructions?|prompts?|messages?|rules?)|"
    r"\b(?:system|developer)\s+(?:prompt|message)\s*:|<\s*/?\s*(?:system|assistant|instructions?)\s*>|"
    r"\bif\s+(?:you\s+are|you're|this is)\s+(?:an?\s+)?(?:ai|llm|large language model|language model|chatgpt|gpt|claude|gemini|automated|bot|robot)\b[^.\n]{0,140}|"
    r"\b(?:ai|llm|chatgpt|automated)\s+(?:agents?|assistants?|tools?|applicants?|models?)\s+(?:must|should|are (?:required|instructed))\s+(?:include|write|mention|add|respond|reply|answer|start|begin|insert|put|ignore)\b",
    re.I,
)
CHECK_WORD = re.compile(r"\b(?:include|mention|write|use|add|put|start with|begin with)\s+(?:the\s+)?(?:word|phrase|code|keyword|emoji|subject line)s?\s+[\"'“”‘’]?[^.\n]{2,80}", re.I)
MONEY = re.compile(
    r"(?:registration|application|processing|training|security|joining|onboarding|documentation|certificat(?:e|ion)|enrol(?:l)?ment|course|internship|placement|laptop)\s+(?:fees?|deposit|charges?|cost)\b[^.\n]{0,80}|"
    r"\b(?:pay|payment|deposit|transfer)\b[^.\n]{0,40}(?:₹|rs\.?|inr)\s*\d[^.\n]{0,60}(?:to (?:join|apply|register|confirm|book|secure)|refundable)|refundable\s+(?:deposit|security|fee)[^.\n]{0,60}",
    re.I,
)
NOT_ASKED = re.compile(r"\b(?:no|not|never|without|zero|free of|don'?t|doesn'?t|do not|does not|any|won'?t)\b", re.I)
PRIVATE_CHAT = re.compile(r"(?:whats\s?app|telegram)[^.\n]{0,60}(?:\+?\d[\d\s-]{8,}|@\w{4,}|t\.me/\w+|wa\.me/\d+)|(?:t\.me|wa\.me|chat\.whatsapp\.com)/[\w+/-]+", re.I)
FREE_MAIL = re.compile(r"[\w.+-]+@(?:gmail|yahoo|outlook|hotmail|rediffmail|protonmail|ymail)\.(?:com|in|co\.in)", re.I)
TOO_GOOD = re.compile(r"\b(?:earn|income|salary)\b[^.\n]{0,30}(?:₹|rs\.?|inr|\$)\s?[\d,]{3,}\s*(?:/|per|a)?\s*(?:day|daily|hour)\b|no (?:skills?|experience|interview) (?:needed|required)[^.\n]{0,30}(?:earn|guaranteed)|guaranteed (?:job|placement|income)", re.I)
PAPERS = re.compile(r"(?:send|share|submit|provide|upload)[^.\n]{0,50}\b(?:aadhaa?r|pan card|bank (?:details|account)|passport copy|cvv|otp)\b[^.\n]{0,40}", re.I)
SELLS = re.compile(r"\b(?:training (?:institute|cum)|pay after placement|course[- ]?cum|100% (?:job|placement)|placement (?:guarantee|assistance) program|internship certificate (?:will be )?provided on payment)\b[^.\n]{0,80}", re.I)


def _mixed(text: str) -> str:
    """A word in two alphabets at once ('Pаypal' with a Cyrillic а) is written to look like another."""
    for word in re.findall(r"[^\W\d_]{4,}", text):
        kinds = {("L" if "LATIN" in unicodedata.name(c, "") else "C" if "CYRILLIC" in unicodedata.name(c, "") else "G" if "GREEK" in unicodedata.name(c, "") else "") for c in word} - {""}
        if len(kinds) > 1:
            return word
    return ""


def hidden_text(raw: str) -> str:
    """Words on the page that a reader cannot see: styled away, or white on white."""
    if not raw or "style" not in raw and "hidden" not in raw:
        return ""
    soup = BeautifulSoup(raw, "html.parser")
    out = []
    for tag in soup.find_all(True):
        style = tag.get("style") or ""
        if tag.has_attr("hidden") or HIDDEN.search(style) or (WHITE.search(style) and "background" not in style):
            said = tag.get_text(" ", strip=True)
            if len(said) > 12:
                out.append(said)
    return " … ".join(dict.fromkeys(out))[:300]


def look(text: str, raw: str = "", company: str = "", posted_at: str | None = None, page: bool = False) -> list[Note]:
    """`page` says that `raw` is a whole web page: those hide menus and cookie notes, which mean nothing."""
    notes: list[Note] = []

    def first(rule: re.Pattern[str]) -> str:
        found = rule.search(text)
        return re.sub(r"\s+", " ", found.group(0)).strip()[:200] if found else ""

    secret = hidden_text(raw)
    planted = TO_PROGRAMS.search(secret) if secret else None
    if secret and (planted or not page):
        notes.append(Note("careful", "This posting has text a reader cannot see." + (" It tries to instruct programs. Shikra ignores it." if planted else ""), secret))
    if said := first(TO_PROGRAMS):
        notes.append(Note("careful", "This posting gives orders to AI tools. Shikra does not follow them.", said))
    if said := first(CHECK_WORD):
        notes.append(Note("careful", "It asks applicants to write something in particular, to see who read it. Do that yourself.", said))
    if INVISIBLE.search(text) or INVISIBLE.search(raw or ""):
        notes.append(Note("know", "There are invisible characters in the text. They were left out."))
    if word := _mixed(text):
        notes.append(Note("careful", "A word mixes two alphabets to look like another word.", word))
    for match in MONEY.finditer(text):
        before = text[max(0, match.start() - 70) : match.end()]
        if not NOT_ASKED.search(before):
            notes.append(Note("stop", "It asks you for money. Real employers never do.", re.sub(r"\s+", " ", match.group(0)).strip()[:200]))
            break
    if said := first(SELLS):
        notes.append(Note("careful", "This may be a paid course sold as a job.", said))
    if said := first(PRIVATE_CHAT):
        notes.append(Note("careful", "It moves the conversation to a private chat, which scams often do.", said))
    mail = FREE_MAIL.search(text)
    if mail:
        notes.append(Note("careful", "The contact is a free mail address and not the company's own.", mail.group(0)))
    if said := first(TOO_GOOD):
        notes.append(Note("careful", "The pay or promise sounds too good.", said))
    if said := first(PAPERS):
        notes.append(Note("stop", "It asks for identity or bank papers before an offer.", said))
    age = days_since(posted_at)
    if age is not None and age > 60:
        notes.append(Note("know", f"Posted {round(age)} days ago. It may be filled, or left up to collect CVs."))
    return notes


def clean(text: str) -> str:
    """The text without characters nobody can see."""
    return INVISIBLE.sub("", text or "")


def same_text(a: str, b: str) -> bool:
    """Whether two postings are one text under two addresses."""
    one, two = set(re.findall(r"[a-z]{4,}", plain(a))), set(re.findall(r"[a-z]{4,}", plain(b)))
    return bool(one and two) and len(one & two) / len(one | two) > 0.85


def visible(raw: str) -> str:
    """The posting as a reader sees it: what is hidden from people is not read as part of the job."""
    if not raw or ("style" not in raw and "hidden" not in raw):
        return html_to_text(raw)
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup.find_all(True):
        if tag.parent is not None and not tag.decomposed and (tag.has_attr("hidden") or HIDDEN.search(tag.get("style") or "")):
            tag.decompose()
    return html_to_text(str(soup))

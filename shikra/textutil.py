"""Text helpers: HTML to readable text, dates, and names that compare equal."""
from __future__ import annotations

import html
import re
import unicodedata
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

BLOCKS = ["p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "tr", "section"]


def html_to_text(raw: str | None) -> str:
    if not raw:
        return ""
    if "&lt;" in raw:
        raw = html.unescape(raw)
    if "<\\/" in raw:  # taken out of a script, where every slash is escaped
        raw = raw.replace("\\/", "/")
    if "<" not in raw:
        return tidy(html.unescape(raw))
    soup = BeautifulSoup(raw, "html.parser")
    for gone in soup(["script", "style", "noscript", "template", "svg"]):
        gone.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for li in soup.find_all("li"):
        li.insert_before("\n• ")
    for block in soup.find_all(BLOCKS):
        block.insert_before("\n")
        block.insert_after("\n")
    return tidy(html.unescape(soup.get_text()))


def tidy(text: str) -> str:
    text = (text or "").replace("\xa0", " ").replace("\r", "")
    text = re.sub(r"[ \t]+", " ", text)
    lines = [line.strip() for line in text.split("\n")]
    # A bullet whose words are in a block of their own ends up on the next line.
    joined: list[str] = []
    for line in lines:
        if joined and joined[-1] == "•" and line:
            joined[-1] = "• " + line
        elif joined and joined[-1] == "•" and not line:
            continue
        else:
            joined.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(joined)).strip()


def fix_mojibake(text: str) -> str:
    """UTF-8 that was read as Windows-1252, as some boards publish it: 'â€“' is '–'."""
    if text and ("â€" in text or "Ã" in text):
        try:
            return text.encode("cp1252").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return text.replace("â€“", "–").replace("â€”", "—").replace("â€™", "’")
    return text


def to_iso(value) -> str | None:
    """The date formats job sites use, as ISO in UTC. None when it is no date."""
    if value in (None, "", 0):
        return None
    try:
        if isinstance(value, datetime):
            when = value
        elif isinstance(value, (int, float)):
            when = datetime.fromtimestamp(value / 1000 if value > 1e11 else value, tz=timezone.utc)
        else:
            text = str(value).strip()
            if text.isdigit():
                return to_iso(int(text))
            try:
                when = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                when = parsedate_to_datetime(text)
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return when.astimezone(timezone.utc).isoformat(timespec="seconds")
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def days_since(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        when = datetime.fromisoformat(iso)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (datetime.now(timezone.utc) - when).total_seconds() / 86400)


def plain(text: str) -> str:
    """Lower case, no accents, straight quotes: for comparing, never for showing."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').lower()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", plain(text)).strip("-")


LEGAL = re.compile(
    r"\b(?:pvt|private|ltd|limited|inc|incorporated|llc|llp|corp|corporation|gmbh|plc|co|company|technologies|technology|"
    r"solutions|india|global|group|labs?)\b\.?"
)


def company_key(name: str) -> str:
    """'PayU Payments Private Limited' and 'PayU Payments' are one company."""
    base = re.sub(r"[^a-z0-9 ]+", " ", plain(name))
    short = re.sub(r"\s+", " ", LEGAL.sub(" ", base)).strip()
    return short or re.sub(r"\s+", " ", base).strip()


def company_id(name: str) -> str:
    """The same for 'alphasenseindia', as a job board's address has it, and 'AlphaSense India'."""
    whole = company_key(name).replace(" ", "")
    short = re.sub(r"(?:private|pvt|limited|ltd|incorporated|inc|llc|llp|gmbh|india)+$", "", whole)
    return short if len(short) > 2 else whole


def big_first(words: str) -> str:
    """A line written small starts with a capital like every other: 'software trainee'. 'iOS Developer' stays as it is."""
    first = words.split(" ", 1)[0]
    return words[:1].upper() + words[1:] if first == first.lower() else words


def company_name(name: str) -> str:
    """A name fit to be shown: 'BJAK' for 'BJAK Jobs', 'Interview Kickstart' for a board's 'interview-kickstart'."""
    name = re.sub(r"\s+", " ", name or "").strip()
    name = re.sub(r"\s*(?:[-–|:]\s*)?\b(?:job board|careers?(?: page)?|jobs)$", "", name, flags=re.I).strip() or name
    return " ".join(w[:1].upper() + w[1:] for w in re.split(r"[\s_-]+", name) if w) if name == name.lower() else big_first(name)


def title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9+#]+", " ", plain(title)).strip()

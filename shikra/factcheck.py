"""Does a new sentence say only what its source says?

Every number, tool, name and big word in rewritten text must stand in what it was made from: the project's README, what its
code shows, or your CV. What does not is listed, and text with anything on that list is never used without you.
"""
from __future__ import annotations

import re

from . import skills
from .textutil import plain

NUMBER = re.compile(r"(?<![\w.,-])(\d[\d,]*(?:\.\d+)?)\s?(%|[KkMm](?![A-Za-z])|(?:million|thousand|lakh|crore)\b)?")
WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
TIMES = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "lakh": 1e5, "crore": 1e7}
# Words that make a claim of their own. They may be used when the source uses them too.
CLAIMS = re.compile(
    r"\b(?:production|enterprise|industry|award\w*|published|patent\w*|users?|customers?|clients?|downloads|stars|revenue|led|leading|managed|mentored|team|first|best|fastest|state-of-the-art|world|millions?|thousands|"
    r"real[- ]time|scalable|robust|secure|seamless\w*|cutting-edge|innovative|expert|proven|significant\w*|dramatic\w*|deployed|launched|sole|single-handed\w*|improved|reduced|increased|saved|cut|doubled)\b", re.I)  # fmt: skip
SMALL = set("a an the and or of to in on at for with from by as is are was were be been that this it its into over under than then when which who how what where while each every all any both no not more most less least only also per via".split())


def _numbers(text: str) -> list[tuple[str, float, int]]:
    """Each number, what it is worth, and how many digits stand after its point."""
    out = []
    for m in NUMBER.finditer(text):
        raw, unit = m.group(1), (m.group(2) or "").lower()
        digits = raw.replace(",", "").rstrip(".")
        try:
            value = float(digits)
        except ValueError:
            continue
        out.append((m.group(0).strip(), value * TIMES.get(unit, 1), len(digits.partition(".")[2])))
    return out


def _same(value: float, places: int, sources: list[float]) -> bool:
    """The number itself, the same one rounded, or a share written as a percentage."""
    return any(abs(s - value) < 1e-9 or round(s, places) == round(value, places) or round(s * 100, places) == round(value, places) or (s >= 1000 and abs(s - value) / s < 0.005) for s in sources)


def look(text: str, source: str, shown: set[str] | None = None, title: bool = False) -> list[str]:
    """What the text says that the source does not. An empty list means every checkable part of it is covered.
    In a title every word begins with a capital, so there only words like 'TensorFlow' or 'AWS' count as names."""
    said = text.replace("**", "")
    low = plain(source)
    have = [v for _, v, _ in _numbers(source)] + [WORDS[w] for w in re.findall(r"[a-z]+", low) if w in WORDS]
    found: list[str] = []
    for raw, value, places in _numbers(said):
        if not _same(value, places, have):
            found.append(f"the number {raw}")
    for word in re.findall(r"[a-z]+", plain(said)):
        if word in WORDS and WORDS[word] > 1 and word not in low and not _same(WORDS[word], 0, have):
            found.append(f"the number “{word}”")
    known = skills.with_implied(set(skills.find(source)) | (shown or set()))
    for name in skills.find(said):
        if name not in known:
            found.append(name)
    for sentence in re.split(r"(?<=[.!?;:])\s+", said):
        words = re.findall(r"[A-Za-z][\w.+#/&'-]*", sentence)
        for i, word in enumerate(words):
            bare = word.strip(".'-/&").removesuffix("'s")
            special = bare[1:] != bare[1:].lower() or (i > 0 and bare[:1].isupper() and not title)
            if special and len(bare) > 1 and plain(bare) not in SMALL and plain(bare) not in low and not any(plain(bare) in plain(k) for k in known) and not any(bare in f for f in found):
                parts = [p for p in re.split(r"[/&-]", bare) if p]
                if len(parts) < 2 or any(plain(p) not in low and not any(plain(p) in plain(k) for k in known) for p in parts):
                    found.append(f"“{bare}”")
    for m in CLAIMS.finditer(said):
        stem = re.sub(r"(?:ed|s|ly|ing)$", "", m.group(0).lower())
        if stem not in low and stem.replace("-", " ") not in low:
            found.append(f"the claim “{m.group(0)}”")
    return list(dict.fromkeys(found))

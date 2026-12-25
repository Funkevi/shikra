"""A CV for one job, made out of the CVs you wrote.

The closest of your CVs is the base. Its projects are replaced by the ones that suit the job, each in the wording of yours that
says most of what the job asks for, and in the skills list what the job names comes first. Nothing goes in that neither your
CVs nor you have said: a skill only your code shows is suggested, not added.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from . import bank, config, filters, github, profile, projects, skills, tex
from .textutil import now_iso, plain

_lock = threading.Lock()
LINE = re.compile(r"^(\s*\\textbf\{([^{}]*):\s*\}\s*)(.*?)(\s*(?:\\\\(?:\[[^\]]*\])?)?\s*)$")
TAGLINE = re.compile(r"(\{\\color\{[^}]*\}\s*)((?:[^{}]|\{[^{}]*\})*?\|(?:[^{}]|\{[^{}]*\})*)\}")
BAR = re.compile(r"\s*\\,\s*\|\s*\\,\s*|\s*\|\s*")
MARGIN = 2.0  # points left free, so that a rounding does not push a line to the next page


class CannotMake(Exception):
    """Said in words the panel can show."""


# ------------------------------------------------------------------ which CV, and which of its words
def closest(job: dict[str, Any]) -> bank.Cv:
    """The CV whose skills and title are nearest to the job. Its projects do not count, since they are chosen anew."""
    every = bank.cvs()
    if not every:
        raise CannotMake("No CV is set. Choose your LaTeX CV files in Settings.")
    wanted = job.get("skills") or {}
    total = sum(wanted.values()) or 1.0
    roles = set(job.get("roles") or filters.roles(job["title"]))

    def value(cv: bank.Cv) -> float:
        said = skills.with_implied(skills.find(tex.plain(cv.body("skills") + "\n" + cv.body("experience"))))
        kinds = {r for part in [bank.label(cv.path), *cv.tagline.split("|")] for r in filters.roles(part)}
        return sum(w for name, w in wanted.items() if name in said) / total + (0.25 + 0.1 / len(kinds) if kinds & roles else 0)

    return max(every, key=value)


def _said_elsewhere(name: str, base: bank.Cv) -> str | None:
    """How another of your CVs writes a skill in its skills list. 'RSA-2048' says cryptography, and is written as cryptography."""
    found = [item for cv in bank.cvs() if cv.path != base.path for line in cv.skill_lines for item in line.items if name in skills.find(tex.plain(item))]
    own = set(re.findall(r"[a-z0-9]{3,}", name.lower()))
    near = [item for item in found if plain(tex.plain(item)) == name.lower() or own & set(re.findall(r"[a-z0-9]{3,}", tex.plain(item).lower()))]
    return min(near, key=len) if near else tex.escape(name) if found else None


def skill_lines(base: bank.Cv, job: dict[str, Any], extra: list[str]) -> tuple[str, list[str], list[str]]:
    """The skills section with the job's own words first: (LaTeX, what was moved first, what was added from your other CVs)."""
    wanted = job.get("skills") or {}
    here = base.body("skills")
    named = skills.with_implied(skills.find(tex.plain(here)))
    lines = here.split("\n")
    rows = {i: found for i, line in enumerate(lines) if (found := LINE.match(line)) and found.group(3)}
    items = {i: bank.split_items(found.group(3)) for i, found in rows.items()}
    groups = {i: [skills.GROUP[s] for item in mine for s in skills.find(tex.plain(item))] for i, mine in items.items()}
    added: list[str] = []
    for name, weight in sorted(wanted.items(), key=lambda x: -x[1]):
        if weight < 0.5 or name in named or name in skills.GENERIC or len(added) >= 5:
            continue
        item = _said_elsewhere(name, base) or (tex.escape(name) if name in extra else None)
        if not item:
            continue
        # The line that holds the most of its kind. A skill with no such line has no place on this CV.
        best = max(groups, key=lambda i: groups[i].count(skills.GROUP[name]), default=None)
        if best is None or not groups[best].count(skills.GROUP[name]):
            continue
        items[best].append(item)
        added.append(name)
        named |= skills.with_implied(skills.find(tex.plain(item)))
    first: list[str] = []
    for i, found in rows.items():
        worth = {item: max((wanted.get(s, 0.0) for s in skills.find(tex.plain(item))), default=0.0) for item in items[i]}
        order = sorted(items[i], key=lambda item: -worth[item])
        first += [tex.plain(item) for item in order if worth[item] and items[i].index(item) != order.index(item)]
        lines[i] = found.group(1) + ", ".join(order) + found.group(4)
    return "\n".join(lines), first, added


def _tagline(head: str, job: dict[str, Any]) -> str:
    """'Software Engineer | Cloud & DevOps | AI/ML Engineer', with the part nearest to the job first."""
    roles = set(job.get("roles") or filters.roles(job["title"]))
    found = TAGLINE.search(head)
    if not found:
        return head
    parts = [p.strip() for p in BAR.split(found.group(2)) if p.strip()]
    order = sorted(parts, key=lambda p: not roles & set(filters.roles(tex.plain(p))))
    return head[: found.start()] + found.group(1) + r" \,|\, ".join(order) + "}" + head[found.end() :]


def without_photo(head: str) -> str:
    """The heading without its picture, and without the frame drawn round it."""
    start = head.find(r"\begin{tikzpicture}")
    if start >= 0 and r"\includegraphics" in head[start:]:
        depth, at = 0, start
        for mark in re.finditer(r"\\(begin|end)\{tikzpicture\}", head[start:]):
            depth += 1 if mark.group(1) == "begin" else -1
            if not depth:
                at = start + mark.end()
                break
        return head[:start] + head[at:]
    return re.sub(r"\\includegraphics(?:\[[^\]]*\])?\{[^{}]*\}", "", head)


# ------------------------------------------------------------------ the projects, and how many lines there is room for
def _bullet_worth(bullet: str, wanted: dict[str, float], place: int) -> float:
    said = tex.plain(bullet)
    named = skills.with_implied(skills.find(said))
    total = sum(wanted.values()) or 1.0
    return 0.3 + 3 * sum(w for n, w in wanted.items() if n in named) / total + (0.15 if re.search(r"\d", said) else 0) + (0.5 if place == 0 else 0)


def _block(words: bank.Wording, keep: list[int], mark: str = "") -> str:
    lines = [r"\resumeProjectHeading", f"      {{{words.title}}}{{{words.right}}}", r"      \resumeItemListStart"]
    for i in keep:
        lines.append(f"        \\resumeItem{{{words.bullets[i]}}}" + (rf"\par\typeout{{SHIKRA {mark} {i} \thepage\space\the\pagetotal}}" if mark else ""))
    return "\n".join([*lines, r"      \resumeItemListEnd"])


def layout(heads: list[float], bullets: list[list[float]], worth: list[list[float]], count: int, room: float) -> list[list[int]]:
    """Which bullets of which projects fit in the room, the best first. Every project shown keeps at least two if it has them."""
    n = min(count, len(heads))
    while True:
        keep = [sorted(sorted(range(len(b)), key=lambda i: -worth[p][i])[:2]) for p, b in enumerate(bullets[:n])]
        used = sum(heads[p] + sum(bullets[p][i] for i in keep[p]) for p in range(n))
        if used <= room or n <= 3:
            break
        n -= 1
    more = sorted(((worth[p][i] / (1 + 0.25 * p), p, i) for p in range(n) for i in range(len(bullets[p])) if i not in keep[p]), reverse=True)
    for _, p, i in more:
        if used + bullets[p][i] <= room:
            keep[p] = sorted([*keep[p], i])
            used += bullets[p][i]
    if n == count:  # one more than asked for, when the page would end early
        for p in range(count, len(heads)):
            two = sorted(sorted(range(len(bullets[p])), key=lambda i: -worth[p][i])[:2])
            if len(two) == 2 and used + heads[p] + sum(bullets[p][i] for i in two) <= room and p == len(keep):
                keep.append(two)
                break
    return keep


# ------------------------------------------------------------------ LaTeX
def has_latex() -> bool:
    return shutil.which("pdflatex") is not None


def _run(folder: Path, name: str, times: int = 1) -> str:
    """Runs pdflatex, which may read this folder and start no other program. Gives back what it said."""
    for _ in range(times):
        done = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "-file-line-error", f"{name}.tex"], cwd=folder, capture_output=True, timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        said = done.stdout.decode("utf-8", "replace")
        if done.returncode:
            wrong = re.search(r"^(?:! |.*?\.tex:\d+: )(.+)$", said, re.M)
            raise CannotMake(f"LaTeX could not build the CV: {wrong.group(1)[:200] if wrong else said[-300:]}")
    return said


def _places(said: str) -> tuple[dict[tuple[str, int], float], float, float]:
    """Where on the page each marked line ended: {(project, bullet): height}, the end of the text, the height of a page."""
    room = float(re.search(r"SHIKRA room ([\d.]+)pt", said).group(1))
    at = {(m.group(1), int(m.group(2))): (int(m.group(3)) - 1) * room + float(m.group(4)) for m in re.finditer(r"SHIKRA (\w+) (\d+) (\d+) ([\d.]+)pt", said)}
    return at, at.pop(("end", 0)), room


def make(job: dict[str, Any], pinned: list[str] | None = None, again: bool = False) -> dict[str, Any]:
    """The CV for a job: a PDF of one page, its LaTeX, and an account of what was done. Made once, until something changes."""
    settings, me = config.settings(), profile.load()
    base = closest(job)
    user = github.stored().get("user", "")
    words = {k: [w for w in versions if w.approved] for k, versions in bank.wordings(user).items()}
    words = {k: v for k, v in words.items() if v}
    count = settings["cv"]["projects"]
    chosen = projects.pick(job, count + 2, pinned, only=set(words))["chosen"]
    if not chosen:
        raise CannotMake("None of your projects has words for a CV yet.")
    versions = [projects.best_wording(words[c["repo"].lower()], job, bank.label(base.path)) for c in chosen]
    shown = [w for w in versions if w.bullets]
    chosen = [c for c, w in zip(chosen, versions) if w.bullets]
    folder = config.CV_DIR / job["id"]
    stamp = json.dumps([job.get("skills"), job["title"], job.get("roles"), base.text, [[w.title, w.right, w.bullets] for w in shown], count, settings["cv"]["max_pages"], settings["apply"]["photo_on_cv"], me.get("extra_skills"), me.get("first_name"), me.get("last_name"), 4])
    key = hashlib.sha1(stamp.encode()).hexdigest()
    before = config.read_json(folder / "made.json", {})
    if not again and before.get("key") == key and Path(before.get("file", "")).is_file():
        return before
    with _lock:
        made = _make(job, base, shown, chosen, count, settings, me, folder)
    made["key"] = key
    config.write_json(folder / "made.json", made)
    return made


def _make(job: dict[str, Any], base: bank.Cv, shown: list[bank.Wording], chosen: list[dict[str, Any]], count: int, settings: dict[str, Any], me: dict[str, Any], folder: Path) -> dict[str, Any]:
    clock = time.time()
    if not base.projects:
        raise CannotMake(f"No projects were found in {base.path.name}, so there is nothing to replace.")
    if not has_latex():
        raise CannotMake("LaTeX (pdflatex) is not installed, so no CV can be built. MiKTeX or TeX Live brings it.")
    wanted = job.get("skills") or {}
    begins = base.text.find(r"\begin{document}")
    skill_part = base.section("skills")
    rewritten, first, added = skill_lines(base, job, me.get("extra_skills") or [])
    opening = base.text[:begins]
    head = _tagline(base.text[begins : base.sections[0].start], job)
    if not settings["apply"]["photo_on_cv"]:
        head = without_photo(head)
    start, end = base.projects[0].start, base.projects[-1].end

    def document(blocks: str, measuring: bool = False) -> str:
        middle = base.text[base.sections[0].start : start]
        after = base.text[end:]
        if skill_part and rewritten:
            old = base.text[skill_part.start : skill_part.end]
            middle, after = middle.replace(old, rewritten, 1), after.replace(old, rewritten, 1)
        # Measured on one endless page, so that no page break gets into the numbers.
        marks = "\\makeatletter\\AtBeginDocument{\\typeout{SHIKRA room \\the\\textheight}\\global\\textheight=15000pt\\global\\@colht\\textheight\\global\\@colroom\\textheight\\global\\vsize\\textheight}\\makeatother\n\\AtEndDocument{\\par\\typeout{SHIKRA end 0 \\thepage\\space\\the\\pagetotal}}\n" if measuring else ""
        begin = r"\typeout{SHIKRA start 0 \thepage\space\the\pagetotal}" + "\n    " if measuring else ""
        return opening + marks + head + middle + begin + blocks + after

    work = folder / "work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    for picture in base.path.parent.iterdir():
        if picture.suffix.lower() in (".png", ".jpg", ".jpeg", ".pdf") and picture.name in base.text:
            shutil.copy2(picture, work / picture.name)
    # Once with everything in it, to see how tall each line is. That settles what fits, without trying one CV after another.
    everything = "\n\n    ".join(_block(w, list(range(len(w.bullets))), f"p{i}") for i, w in enumerate(shown))
    (work / "measure.tex").write_text(document(everything, True), encoding="utf-8")
    at, end_at, page = _places(_run(work, "measure"))
    pages = settings["cv"]["max_pages"]
    last = at[("start", 0)]
    heads, heights = [], []
    for i, w in enumerate(shown):
        rows = [at[(f"p{i}", j)] for j in range(len(w.bullets))]
        steps = [b - a for a, b in zip([rows[0], *rows], rows)]
        line = min((s for s in steps[1:] if s > 0), default=11.0)
        steps[0] = line  # the first bullet and its heading are measured together
        heads.append(rows[0] - last - line)
        heights.append(steps)
        last = rows[-1]
    others = end_at - (last - at[("start", 0)])
    worth = [[_bullet_worth(b, wanted, j) for j, b in enumerate(w.bullets)] for w in shown]
    room = pages * page - others - MARGIN
    name = re.sub(r"[^A-Za-z]+", "_", f"{me.get('first_name', '')} {me.get('last_name', '')}".strip()) or "My"
    name += "_Resume"
    for _ in range(4):
        keep = layout(heads, heights, worth, count, room)
        order = sorted(range(len(keep)), key=lambda i: -chosen[i]["alone"])  # what suits the job best comes first
        blocks = "\n\n    ".join(_block(shown[i], keep[i]) for i in order)
        (work / f"{name}.tex").write_text(document(blocks), encoding="utf-8")
        said = _run(work, name, 2)  # twice, for "Page 1 of 1"
        built = int(re.search(r"Output written on .*?\((\d+) page", said.replace("\n", "")).group(1))
        if built <= pages:
            break
        room -= 12  # a line less
    pdf = folder / f"{name}.pdf"
    pdf.unlink(missing_ok=True)
    shutil.move(work / f"{name}.pdf", pdf)
    shutil.copy2(work / f"{name}.tex", folder / f"{name}.tex")
    shutil.rmtree(work, ignore_errors=True)
    used = sum(heads[p] + sum(heights[p][i] for i in k) for p, k in enumerate(keep))
    shows = [{"repo": c["repo"], "title": w.name, "from": w.source, "why": c["why"], "shows": c["shows"], "bullets": [tex.plain(w.bullets[i]) for i in k], "left_out": [tex.plain(b) for i, b in enumerate(w.bullets) if i not in k]} for c, w, k in ((chosen[i], shown[i], keep[i]) for i in order)]
    now = {s["repo"].lower() for s in shows}
    claimed = set(bank.claimed_skills()) | set(me.get("extra_skills") or [])
    shown_in_code = github.skills_shown(3)
    suggested = [{"name": n, "projects": shown_in_code[n]["projects"][:3]} for n, w in sorted(wanted.items(), key=lambda x: -x[1]) if n in shown_in_code and n not in skills.with_implied(claimed) and n not in (me.get("not_my_skills") or []) and n not in skills.GENERIC]
    return {
        "file": str(pdf), "tex": str(folder / f"{name}.tex"), "name": pdf.name, "base": bank.label(base.path), "projects": shows, "dropped": [tex.plain(p.title) for p in base.projects if p.repo.lower() not in now], "skills_first": first, "skills_added": added,
        "suggested": suggested, "pages": built, "full": round(min(1.0, (others + used) / (built * page)), 2), "checks": check(pdf, me, [s["title"] for s in shows], pages), "made_at": now_iso(), "seconds": round(time.time() - clock, 1),
    }  # fmt: skip


def check(pdf: Path, me: dict[str, Any], titles: list[str], pages: int) -> list[dict[str, Any]]:
    """Reads the finished PDF the way a hiring system does, and sees whether what matters comes out."""
    reader = PdfReader(pdf)
    text = " ".join(page.extract_text() or "" for page in reader.pages)
    squeezed = re.sub(r"[^a-z0-9@.+]", "", plain(text))

    def has(what: str) -> bool:
        return re.sub(r"[^a-z0-9@.+]", "", plain(what)) in squeezed

    phone = re.sub(r"\D", "", str(me.get("phone") or ""))[-10:]
    lost = [t for t in titles if not has(re.split(r"\s[–—-]\s", t)[0])]
    return [
        {"ok": len(reader.pages) <= pages, "text": f"{len(reader.pages)} page{'s' if len(reader.pages) > 1 else ''}"},
        {"ok": has(f"{me.get('first_name', '')}{me.get('last_name', '')}") and has(str(me.get("email") or "@")), "text": "Name and email can be read by a program"},
        {"ok": not phone or phone in re.sub(r"\D", "", text), "text": "Phone number can be read by a program"},
        {"ok": not lost, "text": "All project titles can be read by a program" if not lost else f"Not readable by a program: {', '.join(lost)}"},
        {"ok": "??" not in text, "text": "Page numbers are complete"},
    ]

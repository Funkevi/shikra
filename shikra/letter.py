"""A short cover letter from your own facts and sentences. Always a draft: you read it before it goes anywhere."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from . import answers, bank, github, profile, projects, skills, tex


def _list(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _day(book: answers.Book) -> str:
    value = book.have("intern_start" if book.intern else "fulltime_start")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) or date.fromisoformat(value) < date.today():
        return ""
    day = date.fromisoformat(value)
    return f"{day.day} {day:%B %Y}"


def around(job: dict[str, Any], body: str) -> str:
    """A letter's body with its greeting, when you can start, where your code is, and your name."""
    book = answers.Book(job, None)
    start, link = _day(book), book.me.get("github")
    close = " ".join(x for x in (f"I can start on {start}." if start else "", f"My code is at {link}." if link else "") if x)
    name = " ".join(x for x in (book.me.get("first_name"), book.me.get("last_name")) if x)
    return "\n\n".join(x for x in (f"Dear {job.get('company') or 'hiring'} team,", body.strip(), close, f"Regards,\n{name}") if x).strip()


def write(job: dict[str, Any], made: dict[str, Any] | None = None) -> str:
    """Who you are, what they ask for, where you have done it, when you can start."""
    book = answers.Book(job, None)
    me = book.me
    lines, said = [], ""
    if me.get("school") and (me.get("field") or me.get("degree")) and me.get("graduation"):
        year, month = int(me["graduation"][:4]), int(me["graduation"][5:7])
        what = me.get("field") or me["degree"]
        said = f" I study {what} at {me['school']} and graduate in {date(year, month, 1):%B %Y}." if profile.studying(me) else f" I studied {what} at {me['school']}."
    lines.append(f"I am applying for the {job['title']} role.{said}")
    wanted = job.get("skills") or {}
    if made:
        shown = [{"title": p["title"], "shows": p["shows"], "bullets": p["bullets"]} for p in made["projects"]]
    else:
        words = {k: [w for w in v if w.approved and w.bullets] for k, v in bank.wordings(github.stored().get("user", "")).items()}
        words = {k: v for k, v in words.items() if v}
        shown = []
        for c in projects.pick(job, 3, only=set(words))["chosen"]:
            w = projects.best_wording(words[c["repo"].lower()], job)
            shown.append({"title": w.name, "shows": c["shows"], "bullets": [tex.plain(b) for b in w.bullets]})
    lead = [p for p in shown if p["shows"]][:2] or shown[:2]
    asked = [n for n in wanted if n not in skills.GENERIC and any(n in p["shows"] for p in lead)][:4]
    if lead:
        lines += ["", (f"You ask for {_list(asked)}. Two projects show how I have used them:" if len(asked) > 1 and len(lead) > 1 else "The work of mine that is closest to this role:")]
        for p in lead:
            best = max(p["bullets"], key=lambda b: sum(n in skills.with_implied(skills.find(b)) for n in wanted) + 0.1 * bool(re.search(r"\d", b)))
            lines += ["", f"{p['title']}. {best.rstrip('.')}."]
    past = (bank.person().get("experience") or [None])[0]
    if past:
        lines += ["", f"I have also worked as {'an' if past['title'][:1].lower() in 'aeiou' else 'a'} {past['title']} at {past['company']} ({past['dates']})."]
    return around(job, "\n".join(lines))


def as_pdf(text: str, folder, me: dict[str, Any]):
    """The letter as a PDF, for forms that only take a file."""
    from . import cv

    folder.mkdir(parents=True, exist_ok=True)
    name = "_".join(x for x in (me.get("first_name"), me.get("last_name")) if x).replace(" ", "_") or "My"
    body = "\n\n".join(tex.escape(p) if p.strip() else "" for p in text.split("\n"))
    (folder / f"{name}_Cover_Letter.tex").write_text(
        r"\documentclass[11pt,a4paper]{article}\usepackage[margin=2.5cm]{geometry}\usepackage[T1]{fontenc}\usepackage[utf8]{inputenc}\usepackage{lmodern}\setlength{\parindent}{0pt}\setlength{\parskip}{8pt}\pagestyle{empty}\begin{document}"
        + body + r"\end{document}", encoding="utf-8")  # fmt: skip
    cv._run(folder, f"{name}_Cover_Letter")
    for rest in (".aux", ".log", ".tex"):
        (folder / f"{name}_Cover_Letter{rest}").unlink(missing_ok=True)
    return folder / f"{name}_Cover_Letter.pdf"

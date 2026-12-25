"""Your CVs, taken apart: every project you have described, every way you described it, your skills, schools and jobs.

These are your own words, so they can be used without asking. A tailored CV is one of your CVs with the projects, the
wording and the order that suit the job. It never says something you have not said.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import config, skills, tex
from .textutil import now_iso

REPO = re.compile(r"github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?=[/}\s\"')]|$)", re.I)
TITLES = {
    "education": r"education|academic", "skills": r"skills|technolog|tech stack", "experience": r"experience|employment|internship|work history", "projects": r"projects?", "achievements": r"achievement|award|honou?r|certif",
    "activities": r"leadership|activit|volunteer|extracurricular", "summary": r"summary|objective|profile|about",
}  # fmt: skip


@dataclass
class Section:
    kind: str
    name: str
    start: int  # where its body begins, after \section{..}
    end: int


@dataclass
class Project:
    title: str  # LaTeX
    right: str  # LaTeX: the link or the date
    bullets: list[str]  # LaTeX
    repo: str = ""
    start: int = 0
    end: int = 0

    @property
    def words(self) -> str:
        return tex.plain(self.title + "\n" + "\n".join(self.bullets))


@dataclass
class SkillLine:
    label: str
    items: list[str]  # LaTeX


@dataclass
class Cv:
    path: Path
    text: str
    sections: list[Section] = field(default_factory=list)
    projects: list[Project] = field(default_factory=list)
    skill_lines: list[SkillLine] = field(default_factory=list)

    @property
    def id(self) -> str:
        return hashlib.sha1(str(self.path).lower().encode()).hexdigest()[:8]

    def section(self, kind: str) -> Section | None:
        return next((s for s in self.sections if s.kind == kind), None)

    def body(self, kind: str) -> str:
        found = self.section(kind)
        return self.text[found.start : found.end] if found else ""

    @property
    def tagline(self) -> str:
        head = self.text[self.text.find(r"\begin{document}") : self.sections[0].start] if self.sections else ""
        found = re.search(r"\{\\color\{[^}]*\}\s*((?:[^{}]|\{[^{}]*\})*?\|(?:[^{}]|\{[^{}]*\})*)\}", head)
        return tex.plain(found.group(1)) if found else ""


def split_items(line: str) -> list[str]:
    """'Flutter (Android, iOS), HTML' is two items: a comma inside brackets does not separate."""
    out, depth, now = [], 0, ""
    for char in line:
        depth += char in "({"
        depth -= char in ")}"
        if char == "," and depth <= 0:
            out.append(now.strip())
            now = ""
        else:
            now += char
    return [i for i in [*out, now.strip()] if i]


def read_cv(path: Path) -> Cv:
    text = path.read_text(encoding="utf-8")
    cv = Cv(path, text)
    end_all = text.find(r"\end{document}")
    end_all = len(text) if end_all < 0 else end_all
    found = tex.commands(text, "section", 1)
    for i, (_, values, end) in enumerate(found):
        name = tex.plain(values[0])
        kind = next((k for k, rule in TITLES.items() if re.search(rule, name, re.I)), "other")
        cv.sections.append(Section(kind, name, end, found[i + 1][0] if i + 1 < len(found) else end_all))
    projects = cv.section("projects")
    if projects:
        heads = [h for h in tex.commands(text, "resumeProjectHeading", 2) if projects.start <= h[0] < projects.end]
        for i, (start, values, after) in enumerate(heads):
            stop = heads[i + 1][0] if i + 1 < len(heads) else projects.end
            body = text[after:stop]
            last = body.rfind(r"\resumeItemListEnd")
            stop = after + last + len(r"\resumeItemListEnd") if last >= 0 else after
            link = REPO.search(values[1]) or REPO.search(values[0])
            cv.projects.append(Project(values[0].strip(), values[1].strip(), [v[0].strip() for _, v, _ in tex.commands(body, "resumeItem", 1)], link.group(2) if link else "", start, stop))
    for line in re.split(r"\\\\(?:\[[^\]]*\])?|\n", cv.body("skills")):
        said = re.match(r"\s*\\textbf\{([^{}]*):\s*\}\s*(.+?)\s*$", line)
        if said:
            cv.skill_lines.append(SkillLine(said.group(1).strip(), split_items(said.group(2))))
    return cv


def find_cvs(folder: Path) -> list[Path]:
    """The CVs under a folder: LaTeX files with a document and an education or experience section in them."""
    out = []
    for path in sorted(folder.rglob("*.tex")):
        if any(part in {"node_modules", ".git", "build"} for part in path.parts) or path.stat().st_size > 400_000:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if r"\begin{document}" in text and re.search(r"\\section\*?\{[^}]*(?:education|experience|projects)", text, re.I):
            out.append(path)
    return out


def sources() -> list[Path]:
    return [Path(p) for p in config.settings()["cv"]["sources"] if Path(p).is_file()]


def label(path: Path, among: list[Path] | None = None) -> str:
    """'Cybersecurity' for cybersecurity/Asha_Testwala_Cybersecurity_Resume.tex; 'Main' for the one at the top."""
    among = among or sources()
    top = min((len(p.parts) for p in among), default=0)
    if len(path.parts) == top and len(among) > 1:
        return "Main"
    return re.sub(r"[-_]+", " ", path.parent.name).strip().capitalize() if len(path.parts) > top else path.stem.replace("_", " ")


_cache: dict[tuple[str, float], Cv] = {}


def cvs() -> list[Cv]:
    out = []
    for path in sources():
        key = (str(path), path.stat().st_mtime)
        if key not in _cache:
            _cache[key] = read_cv(path)
        out.append(_cache[key])
    return out


# ------------------------------------------------------------------ words for projects no CV has yet
def drafts() -> dict[str, dict[str, Any]]:
    """{repository: {title, bullets, state: draft | approved, by, at}}. Bullets are text with **bold** in it, not LaTeX."""
    return config.read_json(config.BANK_FILE, {"drafts": {}}).get("drafts", {})


def save_draft(repo: str, title: str, bullets: list[str], state: str, by: str) -> dict[str, Any]:
    if state not in ("draft", "approved"):
        raise ValueError(state)
    data = config.read_json(config.BANK_FILE, {"drafts": {}})
    clean = [re.sub(r"\s+", " ", b).strip() for b in bullets if b.strip()]
    data.setdefault("drafts", {})[repo] = {"title": re.sub(r"\s+", " ", title).strip(), "bullets": clean, "state": state, "by": by, "at": now_iso()}
    config.write_json(config.BANK_FILE, data)
    return data["drafts"][repo]


def drop_draft(repo: str) -> None:
    data = config.read_json(config.BANK_FILE, {"drafts": {}})
    data.get("drafts", {}).pop(repo, None)
    config.write_json(config.BANK_FILE, data)


@dataclass
class Wording:
    """One way a project is described, ready for a CV."""

    repo: str
    title: str  # LaTeX
    right: str  # LaTeX
    bullets: list[str]  # LaTeX
    source: str  # the CV it comes from, or 'approved' | 'draft'
    approved: bool = True

    @property
    def words(self) -> str:
        return tex.plain(self.title + "\n" + "\n".join(self.bullets))

    @property
    def name(self) -> str:
        return tex.plain(self.title)


def wordings(user: str = "") -> dict[str, list[Wording]]:
    """Every project that has words for a CV, with each way it has been put. Repository names in lower case are the keys."""
    out: dict[str, list[Wording]] = {}
    for cv in cvs():
        name_of = label(cv.path)
        for p in cv.projects:
            if p.repo and p.bullets:
                have = out.setdefault(p.repo.lower(), [])
                if not any(w.bullets == p.bullets and w.title == p.title for w in have):
                    have.append(Wording(p.repo, p.title, p.right, p.bullets, name_of))
    for repo, d in drafts().items():
        if d["bullets"]:
            link = f"github.com/{user}/{repo}" if user else ""
            right = rf"\href{{https://{tex.escape(link)}}}{{{tex.escape(link)}}}" if link else ""
            out.setdefault(repo.lower(), []).append(Wording(repo, rf"\textbf{{{tex.escape(d['title'])}}}", right, [tex.bold(b) for b in d["bullets"]], d["state"], d["state"] == "approved"))
    return out


# ------------------------------------------------------------------ what the CVs claim
def claimed_skills() -> dict[str, list[str]]:
    """Every skill your CVs name, and which of them do."""
    out: dict[str, list[str]] = {}
    for cv in cvs():
        words, name_of = tex.plain(cv.text[cv.sections[0].start if cv.sections else 0 :]), label(cv.path)
        for name in skills.find(words):
            out.setdefault(name, []).append(name_of)
    return out


MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"


TITLE = re.compile(r"\b(?:intern(?:ship)?|engineer|developer|programmer|analyst|assistant|manager|lead|researcher|consultant|architect|designer|tester|trainee|apprentice|associate|scientist|administrator|specialist|fellow|officer|volunteer|teacher|tutor|freelance(?:r)?|(?:co-?)?founder|director|coordinator|technician|sde|member of technical staff)\b", re.I)


def person() -> dict[str, Any]:
    """The facts a CV states about you: the start of a profile."""
    out: dict[str, Any] = {}
    for cv in cvs():
        head = cv.text[cv.text.find(r"\begin{document}") : cv.sections[0].start] if cv.sections else ""
        shown = tex.plain(head)
        mail = re.search(r"mailto:([^}\s]+@[^}\s]+)", head) or re.search(r"([\w.+-]+@[\w-]+\.[\w.]+)", shown)
        phone = re.search(r"\+?\d[\d\s()-]{8,16}\d", shown)
        name = re.search(r"\\fontsize\{[^}]*\}\{[^}]*\}\\selectfont\s+([^}\\]+)", head) or re.search(r"\\(?:Huge|huge|LARGE)\s*(?:\\\w+\s*)*\{?([A-Z][^}\\]+)", head)
        out.setdefault("full_name", name.group(1).strip() if name else "")
        out.setdefault("email", mail.group(1) if mail else "")
        out.setdefault("phone", re.sub(r"\s+", " ", phone.group(0)) if phone else "")
        for site, rule in (("github", r"https?://(?:www\.)?github\.com/[\w-]+(?=[/}])"), ("linkedin", r"https?://(?:www\.)?linkedin\.com/in/[\w-]+/?")):
            link = re.search(rule, head)
            if link and not out.get(site):
                out[site] = link.group(0).rstrip("/")
        body = cv.body("education")
        school = next(iter(tex.commands(body, "resumeProjectHeading", 2)), None) or next(iter(tex.commands(body, "resumeSubheading", 4)), None)
        if school and not out.get("school"):
            left, right = tex.plain(school[1][0]), "\n".join(tex.plain(v) for v in school[1][1:])
            bits = [b.strip() for b in left.split(",") if b.strip()]
            out["school"] = bits[0]
            degree = re.search(r"((?:Bachelor|Master|B\.?\s?Tech|B\.?E\b|M\.?\s?Tech|B\.?Sc|M\.?Sc|BCA|MCA)[^,\n]*)", left + "\n" + right, re.I)
            if degree:
                full = re.split(rf"\s*[(|–—-]*\s*(?:{MONTH}\b|(?:19|20)\d\d)", degree.group(1), maxsplit=1, flags=re.I)[0].strip()
                parts = re.split(r"\s+in\s+", full, maxsplit=1)
                out["degree"] = parts[0].strip()
                out["field"] = parts[1].strip() if len(parts) > 1 else ""
            dates = list(re.finditer(rf"({MONTH})[.,]?\s*(20\d\d)", right, re.I))
            if dates:  # "Aug 2023 – May 2027": the last one is the end
                month = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"].index(dates[-1].group(1)[:3].lower()) + 1
                out["graduation"] = f"{dates[-1].group(2)}-{month:02d}"
        for _, values, _ in tex.commands(cv.body("experience"), "resumeSubheading", 4):
            company, dates, title, place = (tex.plain(v) for v in values)
            # Some write the employer first, some the job title. The words of a job title tell which is which.
            if TITLE.search(company) and not TITLE.search(title):
                company, title = title, company
            if re.search(r"(?:19|20)\d\d", place) and not re.search(r"(?:19|20)\d\d", dates):
                dates, place = place, dates
            job = {"company": re.sub(r"\s*\(.*\)$", "", company), "dates": dates, "title": title, "place": place}
            if job not in out.setdefault("experience", []):
                out["experience"].append(job)
    return out


def words() -> str:
    """Everything your CVs say, as plain text: what a rewritten sentence is checked against."""
    return "\n".join(tex.plain(cv.text[cv.text.find(r"\begin{document}") :]) for cv in cvs())

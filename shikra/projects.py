"""Which of your projects to show for a job.

Each project is judged on what it proves (skills in its code count fully, claims less), on how much its README talks about
the same things as the job, and on how well it presents itself. They are chosen one after another, each for what it adds:
three projects that all show FastAPI are worth less than three that cover the job between them.
"""
from __future__ import annotations

import re
from typing import Any

from . import bank, config, db, filters, github, match, skills

KINDS = {
    "Security": re.compile(r"security|threat|attack|malware|intrusion|forensic|encrypt|cryptograph|post-quantum|firewall|injection|vulnerab|\bedr\b|\bsoc\b|\bsiem\b|phishing", re.I),
    "AI / ML": re.compile(r"\bai\b|\bml\b(?!-(?:kem|dsa))|machine learning|\bllm|neural|yolo|vision|deep learning|forecast|predict|\bocr\b|\bmodel", re.I),
    "Data": re.compile(r"\bdata|analy[sz]|pipeline|forecast|statistic|satellite|geospatial|survey|\bmaps?\b|metrics", re.I),
    "DevOps / Cloud": re.compile(r"kubernetes|docker|\bhelm\b|ci/cd|monitoring|cloud|terraform|\blinux\b|containers?|runtime|autoscal", re.I),
    "Software": re.compile(r"\bapps?\b|\bweb\b|platform|\bapi\b|full-stack|mobile|flutter|system|\btool|scanner|studio|desktop", re.I),
    "QA / Testing": re.compile(r"\btest", re.I),
}
KIND_WORDS = {"Security": "security work", "AI / ML": "AI and machine learning work", "Data": "data work", "DevOps / Cloud": "DevOps and cloud work", "QA / Testing": "testing work"}  # "software" says nothing about a project
PROOF = {3: 1.0, 2: 0.55, 1: 0.2}
LEAST = 0.25  # an exercise repository is never the best thing to show


def kinds(repo: dict[str, Any], versions: list[bank.Wording] | None = None) -> set[str]:
    """What sort of work a project is, by what it says of itself in a line or two."""
    said = " ".join([repo["title"], repo["description"], *(v.name for v in versions or [])])
    return {name for name, rule in KINDS.items() if rule.search(said)}


def _corpus(readmes: list[str]) -> match.Corpus:
    described = [r["description"] for r in db.query("SELECT description FROM jobs WHERE description<>'' ORDER BY first_seen DESC LIMIT 300")]
    return match.Corpus(readmes + described)


def job_words(title: str, text: str) -> str:
    """The part of a posting that is about the work."""
    parts = filters.split(text)
    body = "\n".join([parts.must, parts.duty, parts.lead, parts.nice]) if parts.found else text
    return f"{title} {title}\n{body}"


def pick(job: dict[str, Any], count: int | None = None, pinned: list[str] | None = None, only: set[str] | None = None) -> dict[str, Any]:
    """The best projects for a job, each with the reason it was chosen, and what none of them shows. `only` limits the choice to some repositories."""
    settings = config.settings()
    count = count or settings["cv"]["projects"]
    user = github.stored().get("user", "")
    words = bank.wordings(user)
    wanted = {name: weight for name, weight in (job.get("skills") or {}).items()}
    pool = [r for r in github.repos() if r["quality"] >= LEAST or r["name"].lower() in words]
    known = {r["name"].lower() for r in pool}
    hidden = {h.lower() for h in settings["github"]["hide"]}
    # A project on a CV that GitHub does not list (renamed, private, another account) can still be shown, from its own words.
    for key, versions in words.items():
        if key not in known and key not in hidden:
            said = " ".join(v.words for v in versions)
            pool.append({"name": versions[0].repo, "title": versions[0].name, "description": "", "url": "", "quality": 0.45, "quality_why": ["described on your CV"], "readme": said, "private": False,
                         "skills": {s: {"level": 2, "where": ["your CV"]} for s in skills.with_implied(skills.find(said))}})  # fmt: skip
    if only is not None:
        pool = [r for r in pool if r["name"].lower() in only]
    if not pool:
        return {"chosen": [], "others": [], "uncovered": list(wanted)}
    corpus = _corpus([r["readme"] for r in pool])
    asked = corpus.vector(job_words(job["title"], job.get("description") or ""))
    likeness = {r["name"]: corpus.alike(asked, corpus.vector(f"{r['title']} {r['description']} {r['description']}\n{r['readme'][:9000]}")) for r in pool}
    top = max(likeness.values()) or 1.0
    # A README that shares little with the job is not made a match by being the least unlike.
    scale = max(top, 0.12)
    total = sum(wanted.values()) or 1.0
    roles = set(job.get("roles") or filters.roles(job["title"]))
    kin = {r["name"]: roles & kinds(r, words.get(r["name"].lower())) for r in pool}

    def gives(repo: dict, covered: dict[str, float]) -> tuple[float, list[str]]:
        extra, shows = 0.0, []
        for name, weight in wanted.items():
            seen = repo["skills"].get(name)
            if seen:
                value = PROOF[seen["level"]]
                already = covered.get(name, 0.0)
                # The second project with a skill still adds a little: it says the first was no accident.
                extra += weight * (max(0.0, value - already) + 0.22 * min(value, already))
                if seen["level"] >= 2:
                    shows.append(name)
        return extra / total, shows

    def worth(repo: dict, cover: float) -> float:
        name = repo["name"]
        return 0.50 * cover + 0.25 * likeness[name] / scale + 0.15 * repo["quality"] + 0.18 * bool(kin[name]) + 0.1 * (name.lower() in words)  # the last: you have described it already

    chosen: list[dict[str, Any]] = []
    covered: dict[str, float] = {}
    left = list(pool)
    forced = [p.lower() for p in pinned or []]
    while left and len(chosen) < count:
        ranked = []
        for repo in left:
            cover, shows = gives(repo, covered)
            ranked.append((repo["name"].lower() in forced, worth(repo, cover), repo, shows))
        ranked.sort(key=lambda x: (x[0], x[1]), reverse=True)
        _, value, repo, shows = ranked[0]
        left.remove(repo)
        for name in wanted:
            seen = repo["skills"].get(name)
            if seen:
                covered[name] = max(covered.get(name, 0.0), PROOF[seen["level"]])
        # Chosen for what it adds to the others, but its place on the page is by what it shows on its own.
        chosen.append({**_entry(repo, value, sorted(shows, key=lambda n: -wanted[n]), likeness[repo["name"]] / scale, words, kin[repo["name"]]), "alone": round(worth(repo, gives(repo, {})[0]), 3)})
    others = []
    for repo in left:
        cover, shows = gives(repo, {})
        value = worth(repo, cover)
        others.append(_entry(repo, value, sorted(shows, key=lambda n: -wanted[n]), likeness[repo["name"]] / scale, words, kin[repo["name"]]))
    others.sort(key=lambda x: -x["value"])
    return {"chosen": chosen, "others": others, "uncovered": [n for n in wanted if covered.get(n, 0.0) < 0.5]}


def _entry(repo: dict, value: float, shows: list[str], alike: float, words: dict[str, list[bank.Wording]], kin: set[str]) -> dict[str, Any]:
    in_code = [n for n in shows if repo["skills"][n]["level"] == 3]
    reasons = []
    if shows:
        reasons.append(f"Shows {len(shows)} skill{'s' if len(shows) > 1 else ''} this job asks for: {', '.join(shows[:7])}.")
    same = [KIND_WORDS[k] for k in sorted(kin) if k in KIND_WORDS]
    if same:
        reasons.append(f"It is {' and '.join(same)}, like this job.")
    elif alike >= 0.6:
        reasons.append("Its README is about the same things.")
    if not reasons:
        reasons.append("It is one of your stronger projects, though this job does not ask for what it shows.")
    versions = words.get(repo["name"].lower(), [])
    ready = [v for v in versions if v.approved]
    return {
        "repo": repo["name"], "title": repo["title"], "url": repo["url"], "description": repo["description"], "value": round(value, 3), "quality": repo["quality"], "alike": round(min(1.0, alike), 2), "shows": shows, "in_code": in_code,
        "proof": {n: repo["skills"][n]["where"][:2] for n in shows}, "why": " ".join(reasons), "words": "cv" if ready else "draft" if versions else "none",
    }  # fmt: skip


def best_wording(versions: list[bank.Wording], job: dict[str, Any], prefer: str = "") -> bank.Wording:
    """Of the ways you have described a project, the one that says most of what this job asks about. `prefer` is the CV the rest comes from."""
    wanted = job.get("skills") or {}
    title = set(re.findall(r"[a-z]{3,}", job["title"].lower()))

    def value(w: bank.Wording) -> float:
        named = skills.with_implied(skills.find(w.words))
        lower = w.words.lower()
        return sum(weight for name, weight in wanted.items() if name in named) + 0.15 * sum(word in lower for word in title) + 0.1 * len(re.findall(r"\d[\d,.]*\s?%|\b\d[\d,.]{2,}\b", w.words)) + (0.2 if w.approved else 0) + (0.6 if prefer and w.source == prefer else 0)

    return max(versions, key=value)

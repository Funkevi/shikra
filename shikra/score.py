"""How well a job fits you, from 0 to 100, with every point explained.

Skills 45, level 20, kind of role 20, place 10, freshness 5. Some things no score can make up for (an age of experience you
do not have, a graduation year that is not yours, a clearance): those end it, and say why. A weak fit is said to be one.
"""
from __future__ import annotations

import re
from typing import Any

from . import bank, config, filters, github, guard, skills
from .textutil import days_since

PART = {"title": 1.3, "must": 1.0, "duty": 0.6, "lead": 0.55, "nice": 0.4}


def wants(title: str, parts: filters.Parts) -> dict[str, float]:
    """The skills a job names, and how much each matters: a must more than a duty, a duty more than a nice-to-have."""
    out: dict[str, float] = {}
    for part, text in (("title", title), ("must", parts.must), ("duty", parts.duty), ("lead", parts.lead), ("nice", parts.nice)):
        for name, times in skills.count(text).items():
            weight = PART[part] * (1.15 if times > 1 else 1.0) * (0.35 if name in skills.GENERIC else 1.0)
            out[name] = max(out.get(name, 0.0), round(weight, 3))
    # "FastAPI" already says "Python": the broader name counts less when only the narrower one was asked for by name.
    return dict(sorted(out.items(), key=lambda x: -x[1]))


class Me:
    """What you can show: the skills your CVs name and the skills your projects prove."""

    def __init__(self) -> None:
        profile = config.read_json(config.PROFILE_FILE, {})
        self.claimed = bank.claimed_skills()
        self.shown = github.skills_shown()
        self.dropped = set(profile.get("not_my_skills") or [])
        self.added = set(profile.get("extra_skills") or [])
        self.strength: dict[str, float] = {}
        for name in skills.ALL:
            on_cv, level = name in self.claimed or name in self.added, self.shown.get(name, {}).get("level", 0)
            if name in self.dropped:
                continue
            if on_cv:
                self.strength[name] = 1.0 if level == 3 else 0.85
            elif level:
                self.strength[name] = 0.75 if level == 3 else 0.5
        for name in list(self.strength):
            for more in skills.with_implied([name]) - {name}:
                if more not in self.dropped:
                    self.strength[more] = max(self.strength.get(more, 0), self.strength[name] * 0.9)
        self.names = set(self.strength)
        graduation = str(profile.get("graduation") or bank.person().get("graduation") or "")
        self.graduation = int(graduation[:4]) if graduation[:4].isdigit() else None
        self.graduates = graduation

    def proof(self, name: str) -> str:
        """Where a skill of yours can be seen."""
        shown = self.shown.get(name)
        if shown and shown["level"] == 3:
            return "in the code of " + ", ".join(shown["projects"][:2])
        if name in self.claimed:
            return "on your CV"
        if name in self.added:
            return "added by you"
        if shown:
            return "named by " + ", ".join(shown["projects"][:2])
        return "follows from what you know"


def fit(job: dict[str, Any], me: Me, chosen: dict[str, Any] | None = None) -> dict[str, Any]:
    """The score of a job record, its parts, and what to know before applying."""
    search = (chosen or config.settings())["search"]
    text = job.get("description") or ""
    parts = filters.split(text)
    asked = wants(job["title"], parts)
    level = filters.level(job["title"], text)
    gates: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    reasons: list[str] = []

    # ---- skills, 45
    have, near, missing = [], [], []
    got = total = 0.0
    for name, weight in asked.items():
        total += weight
        strength = me.strength.get(name, 0.0)
        if strength:
            got += weight * strength
            have.append({"name": name, "weight": weight, "where": me.proof(name)})
            continue
        other = skills.closest(name, me.names)
        if other:
            got += weight * 0.35
            near.append({"name": name, "weight": weight, "close": other})
        else:
            missing.append({"name": name, "weight": weight, "must": weight >= 0.95})
    # With few skills named there is little to go on: the share is pulled towards the middle, not to the top.
    prior = 1.6 if text else 2.2
    skill_points = 45 * (got + prior * 0.55) / (total + prior)

    # ---- level, 20
    years, batch, said_batch = level.min_years, *filters.batches(text)
    if level.name == "Senior":
        level_points = 0.0
        gates.append({"kind": "level", "text": f"It asks for {years}+ years of experience." if years and years > search["max_years"] else "It is a senior role.", "quote": level.quote})
    elif years is not None and years > search["max_years"]:
        level_points = 6.0
        gates.append({"kind": "level", "text": f"It asks for {years} years of experience, and you set the limit at {search['max_years']}.", "quote": level.quote})
    else:
        level_points = {"Intern": 20.0, "Fresher": 19.0, "Junior": 14.0, "Not stated": 11.0}[level.name]
    if re.search(r"\bph\.?\s?d\b", job["title"], re.I):
        gates.append({"kind": "phd", "text": "It is for PhD students.", "quote": job["title"]})
    if level.name == "Not stated" and (seasoned := filters.SEASONED.search(text)):
        level_points = 6.0
        warnings.append({"kind": "level", "text": "It wants real work experience, without saying how many years.", "quote": filters.sentence(text, seasoned)})
    if level.name != "Senior" and level.name not in search["levels"]:
        level_points = min(level_points, 6.0)
        warnings.append({"kind": "level", "text": f"You did not choose {level.name.lower()} roles.", "quote": ""})
    if batch and me.graduation:
        if me.graduation in batch:
            level_points = min(20.0, level_points + 3)
            reasons.append(f"It is open to the {me.graduation} batch.")
        else:
            gates.append({"kind": "batch", "text": f"It is for people graduating in {', '.join(map(str, batch))}. You graduate in {me.graduation}.", "quote": said_batch})

    # ---- role, 20
    kinds = job.get("roles") or filters.roles(job["title"])
    role_points = 20.0 if set(kinds) & set(search["roles"]) else 4.0
    # ---- place, 10
    cities = [c.lower() for c in search["cities"]]
    where = (job.get("location") or "").lower()
    if job.get("region") == "Remote":
        open_to, words = filters.remote_from(text, search["country"]) if text else ("unsaid", "")
        if filters.OPEN_TO_ALL.search(job.get("location") or "") and open_to == "unsaid":
            open_to = "open"
        place_points = {"open": 9.0, "unsaid": 5.0, "unsure": 2.0, "elsewhere": 0.0}[open_to]
        if open_to == "elsewhere":
            gates.append({"kind": "place", "text": f"It is remote, but not from {search['country']}.", "quote": words})
        elif open_to == "unsure":
            warnings.append({"kind": "place", "text": f"It says remote, and reads like a job for people in the US. Check that it is open to {search['country']} first.", "quote": words})
        elif open_to == "unsaid" and text:
            warnings.append({"kind": "place", "text": f"It says remote, but not from where. Check that it is open to {search['country']}.", "quote": ""})
    elif not cities or any(c in where for c in cities) or ("bengaluru" in cities and "bangalore" in where):
        place_points = 10.0
    else:
        place_points = 5.0
    # ---- freshness, 5
    age = days_since(job.get("posted_at"))
    fresh_points = 2.0 if age is None else 5.0 if age <= 3 else 4.0 if age <= 7 else 3.0 if age <= 14 else 1.0 if age <= 30 else 0.0

    for demand in filters.demands(text):
        said = {
            "clearance": "It needs a security clearance.", "citizen": "It is only for citizens of another country.", "phd": "It asks for a PhD.",
            "sponsorship": "It does not sponsor visas. That matters only if the work is outside India.", "bond": "It mentions a service bond. Read its terms before you accept anything.",
            "unpaid": "It is unpaid.", "immediate": "It wants someone who can join at once.", "women_only": "It is a programme for women.",
        }[demand.kind]  # fmt: skip
        if demand.kind == "sponsorship" and job.get("region") == "India":
            continue
        (gates if demand.hard else warnings).append({"kind": demand.kind, "text": said, "quote": demand.quote})
    if level.name in ("Fresher", "Junior", "Not stated") and me.graduates and not (batch and me.graduation in batch):
        left = _months_until(me.graduates)
        if left > 1:
            warnings.append({"kind": "student", "text": f"It looks full-time and you graduate in about {left} months. Say so when you apply.", "quote": ""})
    for note in guard.look(text, "", job.get("company", ""), job.get("posted_at")):
        (gates if note.level == "stop" else warnings).append({"kind": "guard", "text": note.text, "quote": note.quote})

    points = {"skills": skill_points, "level": level_points, "role": role_points, "place": place_points, "fresh": fresh_points}
    score = round(sum(points.values()))
    if gates:
        score = min(score, 40)
    if not text:
        score = min(score, 72)
        warnings.append({"kind": "title", "text": "Only the title is known so far. The score will change when the description is read.", "quote": ""})
    verdict = "skip" if gates or score < 50 else "strong" if score >= 80 else "good" if score >= 66 else "stretch"
    strong = sorted(have, key=lambda x: -x["weight"])
    if strong:
        named, more = [h["name"] for h in strong[:6]], len(strong) - 6
        reasons.insert(0, f"You have {'all' if len(have) == len(asked) > 1 else f'{len(have)} of the'} {len(asked)} skills it names: {', '.join(named)}{f' and {more} more' if more > 0 else ''}.")
    if level.name in ("Intern", "Fresher"):
        reasons.append("It is an internship." if level.name == "Intern" else "It is for people starting out.")
    return {
        "score": score, "verdict": verdict, "level": level.name, "min_years": years, "roles": kinds, "skills": asked,
        "fit": {"points": {k: round(v, 1) for k, v in points.items()}, "have": strong, "near": near, "missing": sorted(missing, key=lambda x: -x["weight"]), "gates": gates, "warnings": warnings, "reasons": reasons,
                "level_quote": level.quote, "batch": batch},
    }  # fmt: skip


def _months_until(when: str) -> int:
    from datetime import date

    try:
        year, month = int(when[:4]), int(when[5:7] or 6)
    except ValueError:
        return 0
    today = date.today()
    return max(0, (year - today.year) * 12 + month - today.month)

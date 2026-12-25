"""The facts about you that forms ask for. Each is asked once, and an empty one is never guessed.

What your CVs state is filled in from them. The rest waits for you: a form that needs it says so before it is filled.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from . import bank, config, github

YES_NO = ["Yes", "No"]

# (key, label, kind, extra). `why` says what a fact is for where that is not plain.
FIELDS: list[tuple[str, list[tuple[str, str, str, dict[str, Any]]]]] = [
    ("You", [
        ("first_name", "First name", "text", {}), ("last_name", "Last name", "text", {}), ("preferred_name", "Name you go by", "text", {"optional": True}), ("email", "Email", "text", {}), ("phone", "Phone, with country code", "text", {}),
        ("city", "City you live in", "text", {}), ("state", "State", "text", {}), ("country", "Country you live in", "text", {}), ("pincode", "PIN code", "text", {"optional": True}),
        ("address", "Postal address", "text", {"optional": True, "why": "Few forms ask. They wait for you if this is empty."}),
    ]),
    ("Links", [
        ("linkedin", "LinkedIn", "url", {}), ("github", "GitHub", "url", {}), ("portfolio", "Portfolio or website", "url", {"optional": True}), ("codeforces", "Codeforces handle and rating", "text", {"optional": True}),
        ("codechef", "CodeChef handle and rating", "text", {"optional": True}), ("leetcode", "LeetCode profile", "text", {"optional": True}),
    ]),
    ("Education", [
        ("school", "College or university", "text", {}), ("degree", "Degree", "text", {}), ("field", "Branch", "text", {}), ("study_start", "Started", "month", {}), ("graduation", "Graduates", "month", {}),
        ("cgpa", "CGPA", "text", {}), ("cgpa_scale", "CGPA is out of", "text", {}), ("twelfth", "Class 12 percentage", "text", {"optional": True}), ("tenth", "Class 10 percentage", "text", {"optional": True}),
        ("backlogs", "Active backlogs", "text", {"optional": True}),
    ]),
    ("Work", [
        ("total_years", "Years of full-time work", "text", {"why": "Internships are listed apart. 0 is a fine answer."}), ("current_company", "Current or last employer", "text", {}), ("current_title", "Current or last title", "text", {}),
    ]),
    ("Right to work", [
        ("citizenship", "Citizenship", "text", {}), ("work_countries", "Countries where you may work without a visa", "text", {"why": "Separated by commas."}),
    ]),
    ("When and where", [
        ("intern_start", "Can start an internship from", "date", {}), ("fulltime_start", "Can start full-time work from", "date", {}), ("notice_days", "Notice period in days", "text", {"why": "0 if you are not working now."}),
        ("relocate", "Willing to relocate", "choice", {"options": YES_NO}), ("office", "Willing to work from an office", "choice", {"options": YES_NO}), ("shifts", "Willing to work night or rotating shifts", "choice", {"options": YES_NO}),
        ("travel", "Willing to travel for work", "choice", {"options": YES_NO, "optional": True}),
    ]),
    ("Pay", [
        ("current_ctc", "Current pay, lakhs a year", "text", {"why": "0 if you are not working now."}), ("expected_ctc", "Expected pay, lakhs a year", "text", {}), ("expected_stipend", "Expected internship stipend, rupees a month", "text", {}),
        ("other_offers", "Offers in hand", "choice", {"options": YES_NO, "optional": True}),
    ]),
    ("Asked now and then", [
        ("over_18", "Are you 18 or older", "choice", {"options": YES_NO}), ("english", "English", "choice", {"options": ["Basic", "Conversational", "Fluent", "Native"]}), ("languages", "Languages you speak", "text", {"optional": True}),
        ("relatives", "Do you have relatives at the companies you apply to", "choice", {"options": YES_NO, "why": "If Yes, those questions are left for you each time."}),
        ("noncompete", "Are you bound by a non-compete or similar agreement", "choice", {"options": YES_NO}), ("convicted", "Any criminal conviction or pending case", "choice", {"options": YES_NO}),
        ("government", "Have you worked for a government", "choice", {"options": YES_NO, "optional": True, "why": "Some employers also count companies a government owns, such as a public railway. Internships count too."}), ("background_check", "Do you agree to background checks after an offer", "choice", {"options": YES_NO, "optional": True}),
        ("ai_recording", "Do you agree to recorded or AI-assisted interviews", "choice", {"options": YES_NO, "optional": True}),
    ]),
    ("Only if you want to say", [
        ("gender", "Gender", "text", {"optional": True, "why": "Empty means every such question is answered with “prefer not to say”."}), ("pronouns", "Pronouns", "text", {"optional": True}), ("disability", "Disability", "choice", {"options": YES_NO, "optional": True}),
    ]),
]  # fmt: skip
KEYS = {key: (label, kind, extra) for _, fields in FIELDS for key, label, kind, extra in fields}
LISTS = {"extra_skills", "not_my_skills"}


def from_cvs() -> dict[str, str]:
    """What your CVs already say."""
    said = bank.person()
    out: dict[str, str] = {k: said[k] for k in ("email", "phone", "github", "linkedin", "school", "degree", "field", "graduation") if said.get(k)}
    names = (said.get("full_name") or "").split()
    if names:
        out["first_name"], out["last_name"] = names[0], " ".join(names[1:])
    jobs = said.get("experience") or []
    if jobs:
        out["current_company"], out["current_title"] = jobs[0]["company"], jobs[0]["title"]
    return out


def load() -> dict[str, Any]:
    """Your facts: what you typed, over what the CVs say."""
    typed = config.read_json(config.PROFILE_FILE, {})
    return {**from_cvs(), **{k: v for k, v in typed.items() if v not in ("", None)}}


def save(change: dict[str, Any]) -> dict[str, Any]:
    typed = config.read_json(config.PROFILE_FILE, {})
    for key, value in change.items():
        if key in LISTS:
            typed[key] = [str(v) for v in value]
            continue
        if key not in KEYS:
            raise ValueError(f"unknown field: {key}")
        kind, extra = KEYS[key][1], KEYS[key][2]
        value = str(value).strip()
        if value and kind == "choice" and value not in extra["options"]:
            raise ValueError(f"{KEYS[key][0]}: choose one of {', '.join(extra['options'])}")
        if value and kind == "month" and not re.fullmatch(r"\d{4}-\d{2}", value):
            raise ValueError(f"{KEYS[key][0]}: use a month, such as 2027-05")
        if value and kind == "date" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError(f"{KEYS[key][0]}: use a date, such as 2027-06-15")
        if value and key == "github":
            try:
                value = f"https://github.com/{github.name_in(value)}"
            except ValueError as error:
                raise ValueError(f"GitHub: {error}") from None
        if value and kind == "url" and not re.match(r"https?://", value):
            value = "https://" + value
        if value and key in ("total_years", "notice_days", "current_ctc", "expected_ctc", "expected_stipend", "cgpa", "cgpa_scale") and not re.fullmatch(r"\d+(?:\.\d+)?", value.replace(",", "")):
            raise ValueError(f"{KEYS[key][0]}: use a number")
        typed[key] = value
    config.write_json(config.PROFILE_FILE, typed)
    return load()


def form() -> list[dict[str, Any]]:
    """The profile as the panel shows it: every field, its value, and where the value comes from."""
    typed, cv = config.read_json(config.PROFILE_FILE, {}), from_cvs()
    out = []
    for name, fields in FIELDS:
        rows = [{"key": k, "label": label, "kind": kind, **extra, "value": typed.get(k) or cv.get(k, ""), "from_cv": not typed.get(k) and k in cv} for k, label, kind, extra in fields]
        out.append({"name": name, "fields": rows})
    return out


def missing() -> list[str]:
    """The facts forms often need that are still empty."""
    have = load()
    return [label for key, (label, _, extra) in KEYS.items() if not extra.get("optional") and not have.get(key)]


def studying(me: dict[str, Any]) -> bool:
    done = str(me.get("graduation") or "")
    return bool(re.fullmatch(r"\d{4}-\d{2}", done)) and done >= date.today().strftime("%Y-%m")


def headline(me: dict[str, Any]) -> str:
    if not me.get("degree") or not me.get("school"):
        return ""
    what = f"{me['degree']} in {me['field']}" if me.get("field") else me["degree"]
    if studying(me):
        year, month = me["graduation"].split("-")
        return f"{what} student at {me['school']}, graduating {date(int(year), int(month), 1):%B %Y}"
    return f"{what}, {me['school']}"

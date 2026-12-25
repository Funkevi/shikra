"""An application form as a list of questions, however the site writes it down.

Greenhouse, Lever, Ashby and Workable publish a job's questions, so what a form will ask, and what you have no answer for,
is known before a browser is opened.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from bs4 import BeautifulSoup

from .textutil import html_to_text

# text | long | email | phone | url | number | date | choice | many | yesno | tick | file
Kind = str


@dataclass
class Question:
    id: str
    label: str
    kind: Kind = "text"
    required: bool = False
    options: list[str] = field(default_factory=list)
    help: str = ""
    part: str = ""  # voluntary: the diversity questions a form asks apart

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def tidy_label(text: str) -> str:
    text = re.sub(r"\s+", " ", html_to_text(text) if "<" in (text or "") else text or "").strip()
    return re.sub(r"(?:\s*(?:[*✱]\s*(?:required)?|\((?:required|optional)\)|:))+\s*$", "", text, flags=re.I).strip()


def _yes_no(options: list[str]) -> bool:
    return len(options) == 2 and {o.strip().lower() for o in options} == {"yes", "no"}


def greenhouse(job: dict) -> list[Question]:
    out: list[Question] = []
    kinds = {"input_text": "text", "textarea": "long", "input_file": "file", "multi_value_single_select": "choice", "multi_value_multi_select": "many", "input_hidden": "hidden"}

    def add(items: list[dict] | None, part: str = "") -> None:
        for q in items or []:
            fields = [f for f in q.get("fields") or [] if f.get("type") != "input_hidden"]
            if not fields:
                continue
            f = fields[0]
            kind = kinds.get(f["type"], "text")
            options = [str(v.get("label", "")).strip() for v in f.get("values") or []]
            name = f.get("name", "")
            if name in ("email", "phone"):
                kind = name
            if kind == "choice" and _yes_no(options):
                kind = "yesno"
            out.append(Question(name, tidy_label(q.get("label", "")), kind, bool(q.get("required")), options, tidy_label(q.get("description") or ""), part))

    add(job.get("questions"))
    if any(q.get("label") == "Location" for q in job.get("location_questions") or []):
        needed = any(q.get("required") for q in job["location_questions"])
        out.append(Question("candidate-location", "Location (City)", "text", needed))
    if "optional" in str(job.get("education") or "") or "required" in str(job.get("education") or ""):
        need = "required" in job["education"]
        out += [Question("school--0", "School", "choice", need), Question("degree--0", "Degree", "choice", need), Question("discipline--0", "Discipline", "choice", need)]
    for block in job.get("compliance") or []:
        add(block.get("questions"), "voluntary")
    extra = job.get("demographic_questions") or {}
    for q in extra.get("questions") or []:
        options = [str(o.get("label", "")).strip() for o in q.get("answer_options") or []]
        out.append(Question(f"demographic_{q.get('id')}", tidy_label(q.get("label", "")), "many" if "multi" in str(q.get("type")) else "choice", bool(q.get("required")), options, "", "voluntary"))
    return out


def lever(page: str) -> list[Question]:
    soup = BeautifulSoup(page, "html.parser")
    out: list[Question] = []
    for box in soup.select("#application-form .application-question, #application-form .application-additional"):
        label = box.select_one(".application-label") or box.select_one("label")
        inputs = [i for i in box.select("input, select, textarea") if i.get("type") not in ("hidden", "submit")]
        if not inputs:
            continue
        words = BeautifulSoup(str(label), "html.parser") if label else None
        for part in words.select("select, input, textarea, .dropdown-container, .resume-upload-label, ul, .loading-indicator") if words else []:
            part.decompose()
        said = words.get_text(" ", strip=True) if words else inputs[0].get("placeholder", "")
        first, name = inputs[0], inputs[0].get("name", "")
        needed = "✱" in said or any(i.has_attr("required") for i in inputs)
        said = said.split("✱")[0].strip() or said
        kind, options = "text", []
        if first.name == "textarea":
            kind = "long"
        elif first.name == "select":
            kind = "choice"
            options = [o.get_text(strip=True) for o in first.select("option") if o.get("value")]
        elif first.get("type") == "radio":
            kind = "choice"
            options = [i.get("value", "") for i in inputs if i.get("type") == "radio"]
        elif first.get("type") == "checkbox":
            options = [i.get("value", "") for i in inputs if i.get("type") == "checkbox"]
            kind = "many" if len(options) > 1 else "tick"
            if kind == "tick" and not label:
                said = box.get_text(" ", strip=True)
        elif first.get("type") == "file":
            kind = "file"
        elif first.get("type") == "email" or name == "email":
            kind = "email"
        elif name == "phone":
            kind = "phone"
        elif name.startswith("urls["):
            kind = "url"
        if kind == "choice" and _yes_no(options):
            kind = "yesno"
        part = "voluntary" if name.startswith(("eeo[", "surveysResponses")) else ""
        out.append(Question(name, tidy_label(said), kind, needed, options, "", part))
    return out


ASHBY_KINDS = {"String": "text", "LongText": "long", "Email": "email", "Phone": "phone", "File": "file", "Boolean": "yesno", "Date": "date", "Number": "number", "ValueSelect": "choice",
               "MultiValueSelect": "many", "Location": "text", "SocialLink": "url", "RichText": "long", "Score": "number", "CompensationRange": "text"}  # fmt: skip


def ashby(posting: dict) -> list[Question]:
    out: list[Question] = []
    forms = [("", posting.get("applicationForm") or {})] + [("voluntary", s) for s in posting.get("surveyForms") or []]
    for part, form in forms:
        for section in form.get("sections") or []:
            for entry in section.get("fieldEntries") or []:
                f = entry.get("field") or {}
                if entry.get("isHidden") or f.get("isHidden"):
                    continue
                options = [str(v.get("label", "")).strip() for v in f.get("selectableValues") or []]
                kind = ASHBY_KINDS.get(f.get("type", ""), "text")
                out.append(Question(f.get("path") or entry.get("id", ""), tidy_label(f.get("title") or ""), kind, bool(entry.get("isRequired")), options, tidy_label(entry.get("descriptionHtml") or ""), part))
    return out


WORKABLE_KINDS = {"text": "text", "paragraph": "long", "email": "email", "phone": "phone", "file": "file", "boolean": "yesno", "date": "date", "number": "number", "dropdown": "choice", "multiple": "many", "group": "group"}


def workable(form: list[dict]) -> list[Question]:
    out: list[Question] = []
    for section in form if isinstance(form, list) else form.get("sections") or []:
        for f in section.get("fields") or []:
            kind = WORKABLE_KINDS.get(f.get("type", ""), "text")
            if kind == "group":
                continue  # past jobs and schools, one block each: filled on the page
            options = [str(o.get("value") or o.get("body") or o.get("name") or "").strip() for o in f.get("options") or []]
            if kind == "many" and f.get("singleOption"):
                kind = "choice"
            out.append(Question(str(f.get("id", "")), tidy_label(f.get("label", "")), kind, bool(f.get("required")), options, tidy_label(f.get("helper") or "")))
    return out

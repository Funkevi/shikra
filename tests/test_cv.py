"""The CV, the letter, the fact check and the choice of projects, for the made-up person."""
import pytest

from shikra import bank, config, cv, db, factcheck, letter, profile, projects, score
from shikra.textutil import now_iso

from .conftest import ME

BACKEND = "We are looking for a backend engineer. You will build REST APIs with Python and FastAPI on PostgreSQL. Requirements: Python, FastAPI, PostgreSQL, Docker. Nice to have: React."
NETWORK = "You will watch our network for attacks. Requirements: Go, NetFlow, Linux, intrusion detection, port scans, network security."


@pytest.fixture(scope="module", autouse=True)
def person(folder):
    config.write_json(config.PROFILE_FILE, ME)


def made_job(key, title, text):
    db.execute("DELETE FROM jobs WHERE id=?", (key,))
    db.insert("jobs", {"id": key, "url": f"https://jobs.test/{key}", "site": "other", "source": "test", "title": title, "company": "Acme", "location": "Bengaluru, India", "region": "India", "first_seen": now_iso(), "last_seen": now_iso(), "description": text, "read_state": "read"})
    job = db.one("SELECT * FROM jobs WHERE id=?", (key,))
    from shikra import skills

    job["skills"] = {name: 1.0 for name in skills.find(text)}
    db.update("jobs", key, {"skills": job["skills"]})
    return db.one("SELECT * FROM jobs WHERE id=?", (key,))


def test_projects_follow_the_job():
    first = lambda title, text: projects.pick(made_job("p1", title, text), 1)["chosen"][0]["repo"].lower()  # noqa: E731
    assert first("Backend Engineer", BACKEND) == "ledgerly"
    assert first("Network Security Engineer", NETWORK) == "portwatch"


def test_every_choice_has_a_reason():
    said = projects.pick(made_job("p2", "Backend Engineer", BACKEND), 3)
    assert len(said["chosen"]) == 3 and all(p["why"] for p in said["chosen"])


def test_a_pinned_project_comes_first():
    said = projects.pick(made_job("p3", "Backend Engineer", BACKEND), 2, ["leafcheck"])
    assert "leafcheck" in [p["repo"].lower() for p in said["chosen"]]


def test_the_reader_finds_what_is_on_a_cv():
    main = next(c for c in bank.cvs() if c.path.name == "main.tex")
    assert [name in p.title for name, p in zip(["Ledgerly", "Portwatch", "Leafcheck"], main.projects, strict=True)] == [True] * 3
    assert len(main.projects[0].bullets) == 3 and len(main.skill_lines) == 3


@pytest.mark.skipif(not cv.has_latex(), reason="needs pdflatex")
def test_a_cv_is_made_from_your_own_words():
    job = made_job("c1", "Backend Engineer", BACKEND)
    made = cv.make(job, again=True)
    assert made["pages"] == 1 and all(c["ok"] for c in made["checks"]), made["checks"]
    assert made["projects"][0]["repo"].lower() == "ledgerly"
    from pypdf import PdfReader

    text = " ".join(page.extract_text() for page in PdfReader(made["file"]).pages)
    assert "Asha Testwala" in text and "Example University" in text and "Expense Tracker" in text
    source = bank.words()
    for project in made["projects"]:
        for bullet in project["bullets"]:
            assert factcheck.look(bullet, source) == [], bullet
    again = cv.make(job)
    assert again["made_at"] == made["made_at"]  # nothing changed, so it is not made twice


@pytest.mark.parametrize("claim, wrong", [
    ("Cut the monthly report from 9 s to 0.8 s", False), ("Cut the monthly report from 9 s to 0.1 s", True), ("Built with FastAPI and PostgreSQL", False), ("Built with Kubernetes and Kafka", True), ("Measured 91% recall on 4 captures", False),
    ("Measured 99% recall", True), ("Used by thousands of customers in production", True),
])  # fmt: skip
def test_fact_check(claim, wrong):
    source = bank.words()
    assert bool(factcheck.look(claim, source)) is wrong, factcheck.look(claim, source)


def test_letter_says_only_what_is_known():
    job = made_job("l1", "Backend Engineer", BACKEND)
    text = letter.write(job, {"projects": [{"repo": "ledgerly", "title": "Ledgerly -- Expense Tracker", "shows": ["Python", "FastAPI"], "bullets": ["Built a FastAPI service"], "why": "", "from": "main"}]})
    assert "Backend Engineer" in text and "Acme" in text and "Example University" in text and "Asha Testwala" in text
    assert 60 < len(text.split()) < 260
    assert not [w for w in ("passionate", "thrilled", "perfect fit", "excited") if w in text.lower()]


def test_a_draft_project_is_not_used_until_you_approve_it():
    config.write_json(config.BANK_FILE, {"projects": {}})
    bank.save_draft("newtool", "Newtool", ["Wrote a small tool in Go"], "draft", "test")
    assert not any(v.approved for v in bank.wordings("example").get("newtool", []))
    bank.save_draft("newtool", "Newtool", ["Wrote a small tool in Go"], "approved", "you")
    assert any(v.approved for v in bank.wordings("example").get("newtool", []))
    bank.drop_draft("newtool")


def test_score_explains_itself():
    job = made_job("s1", "Backend Engineer", BACKEND)
    said = score.fit(job, score.Me(), config.settings())
    assert {h["name"] for h in said["fit"]["have"]} >= {"Python", "FastAPI", "PostgreSQL"} and 0 <= said["score"] <= 100
    assert any("graduate" in w["text"] for w in said["fit"]["warnings"])  # a full-time job before the degree is done

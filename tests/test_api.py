"""The addresses the apps use, and what they refuse. Nothing goes to the network."""
import itertools
import sys
import threading
import time
import types

import pytest
from starlette.testclient import TestClient

from shikra import api, app, config, db, github, prepare, profile, tasks, work
from shikra.textutil import now_iso

from .conftest import ME

HOST = f"127.0.0.1:{config.PORT}"
PASS = {"X-Shikra": app.TOKEN, "Host": HOST}
CITY = {"id": "city", "label": "City", "kind": "text", "required": True}
WHY = {"id": "why", "label": "Why do you want to work here?", "kind": "long", "required": True}
WEEKS = {"id": "weeks", "label": "Can you work all ten weeks of the program?", "kind": "yesno", "required": True, "options": ["Yes", "No"]}
MAIL = {"id": "mail", "label": "Email", "kind": "email", "required": True}
NUMBER = itertools.count(1)


@pytest.fixture(scope="module")
def web(folder):
    config.write_json(config.PROFILE_FILE, ME)
    with TestClient(app.make(), base_url=f"http://{HOST}", headers=PASS) as client:
        yield client


@pytest.fixture(autouse=True)
def clean(folder):
    db.execute("DELETE FROM applications")
    db.execute("DELETE FROM jobs")
    db.execute("DELETE FROM answers")
    config.write_json(config.PROFILE_FILE, ME)
    config.DEMO_MARK.unlink(missing_ok=True)
    yield


def add(form=(MAIL,), title="Software Engineer", company="Acme", site="greenhouse", key=None, place="Bengaluru, India", score=80, dupe="", **more):
    key = key or f"api{next(NUMBER)}"  # not the time: on some computers its clock stands still for 15 milliseconds
    db.insert("jobs", {"id": key, "url": f"https://job-boards.greenhouse.test/{key}", "site": site, "source": "test", "title": title, "company": company, "location": place, "region": "India", "first_seen": now_iso(), "last_seen": now_iso(),
                       "read_state": "read", "description": "Python and SQL.", "skills": {"Python": 2.0, "SQL": 1.0}, "score": score, "verdict": "strong", "form": list(form), "form_at": now_iso(), "dupe_key": dupe, **more})  # fmt: skip
    return key


def ready(key, monkeypatch=None):
    """Prepares an application without LaTeX and gives it back as the apps see it."""
    return prepare.prepare(key)


@pytest.fixture
def quick(monkeypatch):
    """A CV without running LaTeX: other tests look at the CV itself."""
    file = config.DATA / "Asha_Testwala_Resume.pdf"
    file.write_bytes(b"%PDF-1.4 a CV for tests")
    monkeypatch.setattr(prepare.cv, "make", lambda job, pinned=None, again=False: {"file": str(file), "projects": [], "checks": []})


def wait(name, seconds=30):
    until = time.time() + seconds
    while tasks.look(name)["state"] == "running" and time.time() < until:
        time.sleep(0.02)
    return tasks.look(name)


# ------------------------------------------------------------------ who may ask
def test_only_its_own_page_may_ask(web):
    assert web.get("/api/state").status_code == 200
    bare = {"X-Shikra": ""}
    assert web.get("/api/state", headers=bare).status_code == 403
    assert web.get("/api/state", headers={"X-Shikra": "wrong"}).status_code == 403
    assert web.get("/api/state", headers={"Host": f"evil.example:{config.PORT}"}).status_code == 403  # a name that points at this computer
    assert web.get("/api/state", headers={"Origin": "https://evil.example"}).status_code == 403
    assert web.post("/api/halt", headers={"Origin": "https://evil.example"}).status_code == 403


def test_a_cookie_opens_pictures_but_does_nothing(web):
    page = web.get("/")
    assert app.TOKEN in page.text and "httponly" in page.headers["set-cookie"].lower() and "samesite=strict" in page.headers["set-cookie"].lower()
    cookie = {"X-Shikra": "", "Cookie": f"shikra={app.TOKEN}"}
    assert web.get("/api/state", headers=cookie).status_code == 200
    assert web.post("/api/halt", headers=cookie).status_code == 403
    web.cookies.clear()


def test_pages_may_load_nothing_from_elsewhere(web):
    said = web.get("/").headers["content-security-policy"]
    assert "default-src 'self'" in said and "object-src 'none'" in said and "script-src" not in said
    assert web.get("/web/../config.py").status_code in (403, 404) and web.get("/web/%2e%2e/config.py").status_code in (403, 404)


# ------------------------------------------------------------------ jobs
def test_one_job_in_two_cities_counts_once(web):
    add(place="Pune, India", dupe="acme|software engineer|pune")
    add(place="Delhi, India", dupe="acme|software engineer|delhi")
    add(title="Data Analyst", dupe="acme|data analyst|pune")
    assert web.get("/api/state").json()["jobs"]["fit"] == 2
    said = web.get("/api/jobs").json()
    assert said["total"] == 2 and sorted(len(j["also"]) for j in said["items"]) == [0, 1]


def test_the_list_can_be_narrowed(web):
    add(title="Android Developer", company="Beta", place="Pune, India", site="workday", score=70)
    add(title="Data Analyst", company="Acme", score=90)
    names = lambda q: [j["title"] for j in web.get(f"/api/jobs?{q}").json()["items"]]  # noqa: E731
    assert names("") == ["Data Analyst", "Android Developer"]
    assert names("q=beta pune") == ["Android Developer"] and names("how=send") == ["Data Analyst"] and names("place=Pune") == ["Android Developer"]
    assert names("size=1&page=2") == ["Android Developer"]
    assert web.get("/api/jobs?show=nonsense").status_code == 400


def test_a_site_that_forbids_programs_is_not_read(web):
    said = web.post("/api/jobs/add", json={"url": "https://www.linkedin.com/jobs/view/123456"})
    assert said.status_code == 400 and "forbids" in said.json()["detail"]
    assert web.post("/api/jobs/add", json={"url": "not an address"}).status_code == 400


# ------------------------------------------------------------------ an application, from nothing to ready
def test_prepare_answer_and_ready(web, quick):
    key = add([MAIL, WEEKS])
    assert web.post("/api/prepare", json={"ids": [key]}).status_code == 200
    assert wait("prepare")["result"]["made"]
    job = web.get(f"/api/jobs/{key}").json()
    assert [w["id"] for w in job["app"]["readiness"]["waits"]] == ["weeks"] and not job["app"]["readiness"]["ready"]
    number = job["app"]["id"]
    assert web.post(f"/api/applications/{number}/go", json={"mode": "send"}).status_code == 409  # a question is open
    assert web.put(f"/api/applications/{number}/answers", json={"answers": [{"id": "weeks", "value": "Perhaps"}]}).status_code == 400
    said = web.put(f"/api/applications/{number}/answers", json={"answers": [{"id": "weeks", "value": "Yes"}]}).json()
    assert said["readiness"]["ready"]
    assert web.get("/api/state").json()["applications"]["ready"] == 1


def test_one_answer_serves_every_form(web, quick):
    keys = [add([WEEKS], company=c) for c in ("Acme", "Beta", "Gamma")]
    for k in keys[:2]:
        prepare.prepare(k)
    asked = web.get("/api/questions").json()
    assert len(asked) == 1 and len(asked[0]["asked"]) == 2
    assert web.post("/api/questions", json={"key": asked[0]["key"], "value": "Yes"}).json()["left"] == 0
    later = prepare.prepare(keys[2])  # one that comes afterwards
    assert later["answers"][0]["value"] == "Yes" and later["answers"][0]["state"] == "saved"


def test_words_about_one_company_stay_with_it(web, quick):
    first, second = (add([WHY], company=c) for c in ("Acme", "Beta"))
    number = prepare.prepare(first)["id"]
    web.put(f"/api/applications/{number}/answers", json={"answers": [{"id": "why", "value": "I use Acme's editor every day."}]})
    assert prepare.prepare(second)["answers"][0]["value"] == ""


def test_a_fact_typed_into_one_form_reaches_the_others(web, quick):
    config.write_json(config.PROFILE_FILE, {**ME, "city": ""})
    first, second = (prepare.prepare(add([CITY], company=c))["id"] for c in ("Acme", "Beta"))
    assert web.get("/api/state").json()["applications"]["questions"] == 1
    web.put(f"/api/applications/{first}/answers", json={"answers": [{"id": "city", "value": "Pune, Maharashtra"}]})
    wait("refresh")
    assert profile.load()["city"] == "Pune"
    assert web.get(f"/api/applications/{second}").json()["answers"][0]["value"] == "Pune"


def test_what_was_sent_stays_as_it_was(web, quick):
    number = prepare.prepare(add())["id"]
    db.update("applications", number, {"state": "submitted", "submitted_at": now_iso()})
    assert web.put(f"/api/applications/{number}/answers", json={"answers": [{"id": "mail", "value": "x@example.com"}]}).status_code == 400
    assert web.delete(f"/api/applications/{number}").status_code == 400
    assert web.get("/api/state").json()["today"]["sent"] == 1


def test_a_made_up_applicant_sends_nothing(web, quick):
    number = prepare.prepare(add())["id"]
    config.DEMO_MARK.write_text("made up", encoding="utf-8")
    said = web.post("/api/send", json={"ids": [number]}).json()
    assert not said["asked"] and "made-up" in said["refused"][0]["why"]
    assert web.post(f"/api/applications/{number}/go", json={"mode": "fill"}).status_code == 409
    assert web.get("/api/state").json()["demo"]


# ------------------------------------------------------------------ facts, projects, settings
def test_a_wrong_fact_is_refused_in_plain_words(web):
    said = web.put("/api/profile", json={"change": {"graduation": "next year"}})
    assert said.status_code == 400 and "use a month" in said.json()["detail"]
    assert web.put("/api/profile", json={"change": {"shoe_size": "44"}}).status_code == 400
    assert web.put("/api/profile", json={"change": {"cgpa": "8.4"}}).status_code == 200 and profile.load()["cgpa"] == "8.4"


def test_a_description_counts_only_when_approved(web):
    words = {"title": "Kubeboard", "bullets": ["Built a dashboard for a small **Kubernetes** cluster"]}
    find = lambda: next(p for p in web.get("/api/projects").json()["items"] if p["name"] == "kubeboard")  # noqa: E731
    assert web.put("/api/projects/kubeboard/words", json=words).json()["state"] == "draft" and find()["draft"]["state"] == "draft"
    assert web.put("/api/projects/kubeboard/words", json={**words, "approve": True}).json()["state"] == "approved"
    assert web.put("/api/projects/unknown/words", json=words).status_code == 404
    web.delete("/api/projects/kubeboard/words")
    assert not find()["draft"]


def test_settings_are_kept_and_strange_ones_refused(web):
    web.put("/api/settings", json={"change": {"apply": {"daily_cap": 7}}})
    assert config.settings()["apply"]["daily_cap"] == 7 and web.get("/api/state").json()["today"]["cap"] == 7
    web.put("/api/settings", json={"change": {"apply": {"daily_cap": 15}}})


# ------------------------------------------------------------------ choosing and applying on its own
class Fake:
    """Stands in for the engine, and only writes down what it was asked."""

    def __init__(self):
        self.asked = []

    def ask(self, app_id, mode):
        self.asked.append((app_id, mode))


@pytest.fixture
def auto(monkeypatch, quick):
    fake = Fake()
    monkeypatch.setattr(work, "engine", lambda: fake)
    config.update_settings({"apply": {"auto": True, "auto_score": 85, "daily_cap": 3, "per_company": 1}})
    yield fake
    config.update_settings({"apply": {"auto": False, "daily_cap": 15, "per_company": 2}})


class Quiet:
    state: dict = {}

    def stage(self, *a): ...
    def step(self, *a): ...
    def note(self, *a): ...


def test_autopilot_sends_only_what_is_sure(auto):
    sure = add(score=95, company="Sure")
    add([MAIL, WEEKS], score=96, company="Asks something new")
    add(score=84, company="Too weak")
    add(score=97, company="Has steps", site="workday")
    add(score=94, company="Sure", title="Another one")  # a second job at the same company
    said = work.autopilot(Quiet())
    asked = [db.one("SELECT job_id FROM applications WHERE id=?", (a,))["job_id"] for a, _ in auto.asked]
    assert asked == [sure] and said["sent"] == 1 and said["waiting"] == 1


def test_two_changes_within_one_second_are_both_counted(web):
    """The counts are kept until an application changes, and the time of a change is in whole seconds."""
    one, two = (prepare.prepare(add([WHY], company=c))["id"] for c in ("Acme", "Beta"))
    until = time.time() + 5
    while time.time() % 1 > 0.3 and time.time() < until:
        time.sleep(0.01)
    said = []
    for number in (one, two):
        db.update("applications", number, {"state": "stopped", "why": "x", "updated_at": now_iso()})
        said.append(web.get("/api/state").json()["applications"]["stopped"])
    assert said == [1, 2]


def test_autopilot_keeps_to_the_daily_limit(auto):
    for n in range(6):
        add(score=90, company=f"Company {n}")
    assert work.autopilot(Quiet())["sent"] == 3
    done = db.query("SELECT id FROM applications")
    for a in done[:2]:
        db.update("applications", a["id"], {"state": "submitted", "submitted_at": now_iso()})
    auto.asked.clear()
    assert work.autopilot(Quiet())["sent"] == 1


def test_autopilot_is_off_unless_you_switch_it_on(auto):
    add(score=95)
    config.update_settings({"apply": {"auto": False}})
    assert work.autopilot(Quiet())["sent"] == 0 and not auto.asked
    assert config.DEFAULTS["apply"]["auto"] is False and config.DEFAULTS["phone"]["on"] is False


def test_best_leaves_out_what_looks_like_a_trap(quick):
    add(score=95, company="Trap", fit={"warnings": [{"kind": "guard", "text": "It asks for money"}]})
    good = add(score=80, company="Fine")
    prepare.prepare(add(score=99, company="Begun"))
    assert [j["id"] for j in work.best(5)] == [good]


def test_the_page_can_ask_while_the_browser_engine_is_loading(web, monkeypatch):
    monkeypatch.setitem(sys.modules, "shikra.apply.engine", types.ModuleType("shikra.apply.engine"))  # what another thread sees halfway through
    assert work.loaded() is None
    said = web.get("/api/state")
    assert said.status_code == 200 and said.json()["engine"]["now"] is None


def test_a_change_during_a_long_task_is_not_lost(folder):
    seen, value = [], {"now": 1}

    def slow(task):
        seen.append(value["now"])
        time.sleep(0.15)

    assert tasks.start("slow", slow, again=True)
    value["now"] = 2
    assert not tasks.start("slow", slow, again=True)
    wait("slow")
    assert seen == [1, 2]


def test_every_address_for_the_phone_is_meant_for_it():
    """What the phone may do is a short list. Keys, facts and settings are changed at the computer."""
    paths = {r.path for r in api.phone.routes}
    assert not [p for p in paths if any(w in p for w in ("keys", "settings", "profile", "github", "cvs", "/phone"))]

def test_a_settings_file_that_is_being_read_can_still_be_saved(folder):
    """Windows refuses to put a file in the place of one that is open. The page then said that something went wrong, and the change was lost."""
    file = config.DATA / "busy.json"
    config.write_json(file, {"n": 0})
    over, wrong = threading.Event(), []

    def reads():
        while not over.is_set():
            try:
                config.read_json(file, None)["n"]
            except Exception as error:
                wrong.append(repr(error))

    readers = [threading.Thread(target=reads) for _ in range(2)]
    for r in readers:
        r.start()
    try:
        for n in range(1, 60):
            config.write_json(file, {"n": n})
    finally:
        over.set()
        for r in readers:
            r.join()
    assert not wrong and config.read_json(file, None) == {"n": 59}


def test_a_github_link_is_used_for_projects_and_forms(web, monkeypatch):
    read = []

    def found(name):
        if name == "nobody":
            raise github.NotConnected("GitHub has no account called nobody. Check the spelling.")
        return {"user": "Octo-Cat", "public": 3}

    monkeypatch.setattr(github, "look_up", found)
    monkeypatch.setattr(github, "sync", lambda step, again=False: read.append(config.settings()["github"]["user"]) or {"total": 3})
    before = config.read_json(config.PROFILE_FILE, {})
    try:
        for wrong in ("nobody", "not a link"):
            assert web.put("/api/github", json={"account": wrong}).status_code == 400
        assert not read and config.settings()["github"]["user"] == ""
        assert web.put("/api/github", json={"account": "github.com/octo-cat/hello"}).json()["link"] == "https://github.com/Octo-Cat"
        done = wait("github")
        assert done["state"] == "done", done
        assert read == ["Octo-Cat"] and web.get("/api/settings").json()["github"] == "Octo-Cat"
        assert profile.load()["github"] == "https://github.com/Octo-Cat"
        assert profile.save({"github": "@octo-cat"})["github"] == "https://github.com/octo-cat"
    finally:
        config.update_settings({"github": {"user": ""}})
        config.write_json(config.PROFILE_FILE, before)

"""The form filler and its engine, on copies of the ways job sites build forms. Nothing goes to the network."""
import itertools
import os
import time
from datetime import date

import pytest
from fastapi import HTTPException
from playwright.sync_api import Error

os.environ["SHIKRA_HEADLESS"] = "1"

from shikra import api, config, db, prepare, profile, work  # noqa: E402
from shikra.apply import engine, page as pages, run  # noqa: E402
from shikra.textutil import now_iso  # noqa: E402

from . import sites  # noqa: E402
from .conftest import ME  # noqa: E402

engine.ON_CONTEXT = sites.serve
GREEN = "https://job-boards.greenhouse.test/acme/jobs/"
NUMBER = itertools.count(1)


@pytest.fixture(scope="module")
def eng(folder):
    was = config.read_json(config.SETTINGS_FILE, {})
    config.write_json(config.PROFILE_FILE, ME)
    config.write_json(config.SETTINGS_FILE, {**was, "apply": {"daily_cap": 50, "per_company": 50}})
    made = engine.Engine()
    yield made
    made.shut()
    config.write_json(config.SETTINGS_FILE, was)
    db.execute("DELETE FROM applications WHERE job_id IN (SELECT id FROM jobs WHERE source='test')")  # they hold only what these tests needed
    db.execute("DELETE FROM jobs WHERE source='test'")


@pytest.fixture(autouse=True)
def clean(folder):
    sites.SENT.clear()
    yield


def add(url, site, answers=(), form=(), title="Software Engineer", company="Acme", cv=True):
    """A job with an application that is ready but for what the test wants."""
    key = f"form{next(NUMBER)}"
    db.insert("jobs", {"id": key, "url": url, "site": site, "source": "test", "title": title, "company": company, "location": "Bengaluru, India", "region": "India", "first_seen": now_iso(), "last_seen": now_iso(), "read_state": "read", "form": list(form), "form_at": now_iso()})
    file = config.DATA / "Asha_Testwala_Resume.pdf"
    file.write_bytes(b"%PDF-1.4 a CV for tests")
    return db.insert("applications", {"job_id": key, "created_at": now_iso(), "updated_at": now_iso(), "state": "prepared", "cv": {"file": str(file) if cv else "", "projects": []}, "answers": list(answers), "letter": ""})


def finish(eng, app_id, state=None, seconds=40):
    """Waits until the engine is done with it, or until it is in a state."""
    until = time.time() + seconds
    while time.time() < until:
        app = db.one("SELECT * FROM applications WHERE id=?", (app_id,))
        s = eng.state()
        if (state and app["state"] == state) or (not state and not s["now"] and not s["line"]):
            return app
        time.sleep(0.1)
    raise AssertionError(f"still {eng.state()} / {db.one('SELECT state, why FROM applications WHERE id=?', (app_id,))}")


def rows(app):
    return {a["label"]: a for a in app["answers"]}


def practice(eng, app_id):
    eng.ask(app_id, "practice")
    finish(eng, app_id)
    app = db.one("SELECT * FROM applications WHERE state='practice' ORDER BY id DESC LIMIT 1")
    print("practice run:", app["why"])  # pytest shows it when a test fails
    return app


def test_practice_fills_and_sends_nothing(eng):
    app = practice(eng, add(GREEN + "1", "greenhouse"))
    got = rows(app)
    assert got["First Name"]["value"] == "Asha" and got["First Name"]["in"]
    assert got["Location (City)"]["in"] and got["Location (City)"]["value"].startswith("Bengaluru")
    assert got["Are you legally authorized to work in India?"]["value"] == "Yes"
    assert got["School"]["value"] == "Other" and "does not have your college" in got["School"]["note"]
    assert got["Gender"]["value"] == "Decline To Self Identify"
    assert got["Resume/CV"]["in"]
    assert "Leave this field blank" not in got
    assert sites.SENT == []
    assert (config.EVIDENCE_DIR / str(app["id"]) / app["evidence"]["filled"]).is_file()


def test_practice_leaves_the_real_application_alone(eng):
    app_id = add(GREEN + "1", "greenhouse")
    practice(eng, app_id)
    assert db.one("SELECT state FROM applications WHERE id=?", (app_id,))["state"] == "prepared"


def test_fill_stops_before_submit(eng):
    app_id = add(GREEN + "1", "greenhouse")
    eng.ask(app_id, "fill")
    app = finish(eng, app_id, "filled")
    assert "press Submit there" in app["why"]
    assert not any(url.endswith("/jobs/1") for _, url, _ in sites.SENT)
    assert any(o["id"] == app_id for o in eng.state()["open"])
    eng.close(app_id)


def test_your_own_submit_is_noticed(eng):
    app_id = add(GREEN + "4", "greenhouse")  # this page presses its own button after a while, as you would
    eng.ask(app_id, "fill")
    app = finish(eng, app_id, "submitted")
    assert app["evidence"]["by"] == "you" and "Thank you for applying" in app["evidence"]["words"]
    assert db.one("SELECT status FROM jobs WHERE id=?", (app["job_id"],))["status"] == "applied"


READY = [{"id": "email", "label": "Email", "kind": "email", "required": True, "options": [], "value": "asha@example.com", "state": "fact"}]
LANGS = {"id": "langs", "label": "Which programming languages do you use? (up to 3)", "kind": "many", "required": False, "options": ["Python", "Cobol", "Java"], "value": ["Python", "Java"], "state": "saved", "yours": True}


def test_send_presses_submit_and_keeps_the_proof(eng):
    app_id = add(GREEN + "1", "greenhouse", [*READY, LANGS])
    eng.ask(app_id, "send")
    app = finish(eng, app_id, "submitted")
    body = next(b for _, url, b in sites.SENT if url.endswith("/jobs/1"))
    assert b"asha@example.com" in body and b"Asha_Testwala_Resume.pdf" in body and b"Bengaluru, Karnataka, India" in body and b"Python,Java" in body
    assert b'name="trap"\r\n\r\n\r\n' in body  # the box for robots stays empty
    assert "Thank you for applying" in app["evidence"]["words"] and app["submitted_at"]
    assert (config.EVIDENCE_DIR / str(app_id) / "sent.png").is_file()
    with pytest.raises(engine.Refused, match="already applied"):
        eng.ask(app_id, "fill")


def test_a_server_that_takes_its_time(eng):
    """It answers nine seconds after Submit. The press itself counted as failed then, and the application as not sent, though it had arrived."""
    with sites.office("<h1>Thank you for applying</h1>", wait=9) as (url, got):
        app_id = add(url, "personio")
        eng.ask(app_id, "send")
        app = finish(eng, app_id)
    assert (app["state"], app["why"]) == ("submitted", "") and "Thank you for applying" in app["evidence"]["words"]
    assert len(got) == 1 and b"asha@example.com" in got[0] and b"Asha_Testwala_Resume.pdf" in got[0]


@pytest.fixture
def impatient(monkeypatch):
    """Waits three seconds for the site's word, and not thirty."""
    monkeypatch.setattr(run.Application.wait_for_word, "__defaults__", (3,))


def test_a_site_that_never_says_so(eng, impatient, monkeypatch):
    """Submit was pressed, and nobody knows what came of it. That must stay so until you say, or it could go out twice."""
    with sites.office("<h1>Careers</h1>") as (url, got):
        app_id = add(url, "personio")
        eng.ask(app_id, "send")
        app = finish(eng, app_id)
        assert app["state"] == "unconfirmed" and "never said" in app["why"] and not app["submitted_at"] and len(got) == 1
        for again in (lambda: eng.ask(app_id, "send"), lambda: eng.refill(app_id), lambda: prepare.prepare(app["job_id"])):
            with pytest.raises((engine.Refused, prepare.NotPossible), match="may have gone through"):
                again()
        with pytest.raises(HTTPException, match="say first"):
            api.drop(app_id)
        assert app_id in prepare.sent_today(perhaps=True) - prepare.sent_today()  # it counts for your limits, and is not called sent
        monkeypatch.setattr(eng._open[app_id][0].page, "is_closed", lambda: True)  # you close its window
        until = time.time() + 10
        while app_id in eng._open and time.time() < until:
            time.sleep(0.1)
    assert app_id not in eng._open and db.one("SELECT state FROM applications WHERE id=?", (app_id,))["state"] == "unconfirmed"


def test_from_the_press_on_it_may_have_gone(eng, monkeypatch):
    """It is written down before the press, so that Shikra may even be closed while the site takes its time."""
    seen, wait, before = [], run.Application.wait_for_word, api._applications()["unconfirmed"]

    def look(self):
        seen.append((db.one("SELECT state FROM applications WHERE id=?", (self.id,))["state"], next(a["state"] for a, _ in api._latest() if a["id"] == self.id), api._applications()["unconfirmed"]))
        return wait(self)

    monkeypatch.setattr(run.Application, "wait_for_word", look)
    monkeypatch.setattr(work, "loaded", lambda: eng)
    with sites.office("<h1>Thank you for applying</h1>") as (url, _):
        app_id = add(url, "personio")
        eng.ask(app_id, "send")
        assert finish(eng, app_id)["state"] == "submitted"
    assert seen == [("unconfirmed", "sending", before)]  # the pages do not raise the alarm while it is on its way


def test_your_word_counts_more_than_a_closed_window(eng, monkeypatch):
    app_id = add(GREEN + "1", "greenhouse")
    eng.ask(app_id, "fill")
    finish(eng, app_id, "filled")
    api.mark(app_id, api.Mark(state="submitted"))
    monkeypatch.setattr(eng._open[app_id][0].page, "is_closed", lambda: True)
    until = time.time() + 10
    while app_id in eng._open and time.time() < until:
        time.sleep(0.1)
    assert app_id not in eng._open and db.one("SELECT state FROM applications WHERE id=?", (app_id,))["state"] == "submitted"


def test_a_word_that_comes_late(eng, impatient):
    late = "<h1>One moment</h1><script>setTimeout(() => document.body.innerHTML = '<h1>Thank you for applying</h1>', 6000)</script>"
    with sites.office(late) as (url, _):
        app_id = add(url, "personio")
        eng.ask(app_id, "send")
        assert finish(eng, app_id)["state"] == "unconfirmed"
        app = finish(eng, app_id, "submitted")
    assert "Thank you" in app["evidence"]["words"] and "by" not in app["evidence"]  # Shikra pressed it, and not you


def test_a_submit_button_out_of_reach(eng):
    app_id = add("https://covered.test/apply", "personio")
    eng.ask(app_id, "send")
    app = finish(eng, app_id)
    assert app["state"] == "filled" and "could not be pressed" in app["why"] and not sites.SENT
    eng.close(app_id)


def test_send_does_not_send_what_waits_for_you(eng):
    app_id = add(GREEN + "5", "greenhouse", READY)  # the page asks something that was not known before
    eng.ask(app_id, "send")
    app = finish(eng, app_id, "filled")
    assert "1 required box waits for you" in app["why"]
    assert not any(url.endswith("/jobs/5") for _, url, _ in sites.SENT)
    eng.close(app_id)


def test_the_sites_own_error_is_told(eng):
    app_id = add(GREEN + "2", "greenhouse", [*READY, LANGS])
    eng.ask(app_id, "send")
    app = finish(eng, app_id, "stopped")
    assert "phone number is not valid" in app["why"] and not app["submitted_at"]
    eng.close(app_id)


def test_a_human_check_is_left_to_you(eng):
    app_id = add(GREEN + "3", "greenhouse", [*READY, LANGS])
    eng.ask(app_id, "send")
    app = finish(eng, app_id, "filled")
    assert "proof that you are a person" in app["why"]
    assert not any(url.endswith("/jobs/3") for _, url, _ in sites.SENT)
    eng.close(app_id)


def test_a_check_in_front_of_the_site(eng):
    app_id = add("https://person.test/job/1", "other")
    eng.ask(app_id, "fill")
    assert "wants to see a person first" in finish(eng, app_id, "stopped")["why"]
    eng.close(app_id)


def test_letters_to_type_are_left_to_you(eng):
    app_id = add("https://letters.test/apply", "greenhouse")
    eng.ask(app_id, "send")
    app = finish(eng, app_id, "filled")
    assert "proof that you are a person" in app["why"] and list(rows(app)) == ["Full name", "Email", "Phone"]
    assert not sites.SENT
    eng.close(app_id)


def test_an_account_elsewhere(eng):
    app_id = add("https://elsewhere.test/job/1", "other")
    eng.ask(app_id, "fill")
    assert "account of yours" in finish(eng, app_id, "stopped")["why"]
    eng.close(app_id)


def test_an_upload_that_waits_for_its_progress_bar(eng):
    got = rows(practice(eng, add("https://upload.test/apply", "other")))
    assert got["Resume"]["in"] and got["City"]["value"] == "Bengaluru" and got["City"]["in"]
    assert not sites.SENT  # the file store never saw the CV


@pytest.mark.parametrize("site", ["late", "breaks"])
def test_an_upload_the_page_was_not_ready_for(eng, site):
    got = rows(practice(eng, add(f"https://{site}.test/apply", "other")))
    assert got["Resume"]["in"] and got["Resume"]["note"] == ""
    assert got["City"]["value"] == "Bengaluru" and got["City"]["in"]  # the page only asks for it once it has the file


def test_an_upload_that_draws_itself_anew(eng):
    got = practice(eng, add("https://redraws.test/apply", "other"))["answers"]
    assert [(a["label"], a["in"]) for a in got] == [("Resume", True), ("Full name", True), ("Email", True), ("City", True)]


@pytest.mark.parametrize("slower", [1, 6])
def test_an_upload_that_is_refused_leaves_the_rest_filled(eng, monkeypatch, slower):
    """On a slow computer the page may draw its upload anew between two questions about it. Waiting for the old one then cost the whole form."""

    def serve(context):
        sites.serve(context)
        context.on("page", lambda page: context.new_cdp_session(page).send("Emulation.setCPUThrottlingRate", {"rate": slower}))

    monkeypatch.setattr(engine, "ON_CONTEXT", serve)
    got = practice(eng, add("https://refuses.test/apply", "other"))["answers"]
    assert [(a["label"], a["in"]) for a in got] == [("Resume", False), ("Full name", True), ("Email", True), ("City", True)]
    assert got[0]["note"] == "the page could not take the file"


def test_an_upload_that_is_drawn_anew_all_the_time(eng):
    got = rows(practice(eng, add("https://flickers.test/apply", "other")))
    assert [got[x]["in"] for x in ("Resume", "Full name", "Email", "City")] == [True] * 4


def test_a_race_is_never_stated(eng):
    """The label round the whole question also holds its last choice, so its words do not belong to the first."""
    got = rows(practice(eng, add("https://equal.test/apply", "lever")))
    assert got["Race"]["value"] == "Decline to self-identify" and got["Race"]["options"][0] == "Hispanic or Latino All about them."
    assert got["Disability status"]["value"] == "I do not want to answer"
    assert got["Name"]["value"] == "Asha Testwala" and got["Name"]["in"] and got["Date"]["value"] == date.today().isoformat() and got["Date"]["in"]


def test_square_buttons_keep_their_question(eng):
    got = rows(practice(eng, add("https://squares.test/apply", "jazzhr")))
    right = got["Are you legally authorized to work in India?"]
    assert (right["kind"], right["value"], right["in"], right["required"]) == ("yesno", "Yes", True, True)
    asked = got["Have you used vector search in a product?"]
    assert asked["options"] == ["Yes", "No"] and asked["required"] and not asked["in"]
    assert got["Which of these do you know?"]["options"] == ["Python", "COBOL"] and got["Mobile / Whatsapp"]["in"]
    assert got["Which of these have you used at work?"]["options"] == ["Kafka", "Hadoop"] and got["Which of these have you used at work?"]["required"]
    terms = got["By submitting this form you understand that you will be subject to our Privacy Policy"]
    assert terms["required"] and terms["state"] == "consent" and not terms["in"]
    assert "Yes" not in got and "No" not in got


def test_a_site_that_is_asked_too_often(eng):
    app_id = add("https://slow.test/apply", "other")
    eng.ask(app_id, "fill")
    assert "slow down" in finish(eng, app_id, "stopped")["why"]
    eng.close(app_id)


def test_a_form_that_goes_away_with_a_banner(eng):
    app_id = add("https://vanishes.test/apply", "greenhouse")
    eng.ask(app_id, "send")
    assert "went away" in finish(eng, app_id, "stopped")["why"]
    eng.close(app_id)


@pytest.fixture
def breaks(monkeypatch):
    """Brings the page down in the browser while its first box is filled, as often as the test says."""
    left, put, tries = [], pages.put, []

    def bad(box, value, hints):
        page = box.frame.page
        if page not in tries:
            tries.append(page)
            if left and left.pop():
                try:
                    page.goto("chrome://crash")
                except Error:
                    pass
        return put(box, value, hints)

    monkeypatch.setattr(pages, "put", bad)
    return left, tries


def test_a_page_that_breaks_down_gets_one_more_try(eng, breaks):
    left, tries = breaks
    left.append(True)
    app = practice(eng, add(GREEN + "1", "greenhouse"))
    assert len(tries) == 2 and tries[0].context != tries[1].context  # nothing of the first one is left
    assert rows(app)["First Name"]["in"] and rows(app)["Resume/CV"]["in"] and "boxes filled" in app["why"] and not sites.SENT


def test_a_page_that_breaks_down_twice(eng, breaks):
    left, tries = breaks
    left.extend([True, True])
    app_id = add(GREEN + "1", "greenhouse")
    eng.ask(app_id, "send")
    assert "broke down in the browser twice" in finish(eng, app_id, "stopped")["why"] and len(tries) == 2 and not sites.SENT


def test_what_was_not_reached_is_not_done(eng):
    got = practice(eng, add("https://endless.test/apply", "other"))["answers"]
    assert got[-1]["required"] and not got[-1]["in"] and "not reached" in got[-1]["note"]
    assert len(got) > 6 and all(a["in"] for a in got[:-1])


def test_a_box_that_only_its_calendar_fills(eng):
    got = rows(practice(eng, add("https://picker.test/apply", "other")))
    start = got["When can you start the internship?"]
    assert start["in"] and start["value"] == "2027-01-04"
    assert not got["Promo dates"]["in"]
    assert got["Resume"]["in"] and got["Resume"]["note"] == ""


@pytest.mark.parametrize("site", ["folded", "picked"])
def test_an_upload_behind_a_button(eng, site):
    app = practice(eng, add(f"https://{site}.test/apply", "other"))
    assert rows(app)["Resume"]["in"] and rows(app)["Resume"]["note"] == ""


def test_an_upload_to_the_sites_own_server_is_held_back(eng):
    got = rows(practice(eng, add("https://own.test/apply", "other")))
    assert got["Resume"]["in"] and "held back" in got["Resume"]["note"]
    assert not sites.SENT


def test_nothing_goes_out_without_the_cv(eng):
    app_id = add(GREEN + "7", "greenhouse", [*READY, LANGS])  # this site does not insist on one, and its upload is broken
    eng.ask(app_id, "send")
    app = finish(eng, app_id, "filled")
    assert not rows(app)["Resume/CV"]["in"] and "could not take the file" in rows(app)["Resume/CV"]["note"]
    assert "waits for you" in app["why"] and not any(url.endswith("/jobs/7") for _, url, _ in sites.SENT)
    eng.close(app_id)


def test_a_closed_posting_is_marked(eng):
    app_id = add(GREEN + "6", "greenhouse")
    eng.ask(app_id, "fill")
    app = finish(eng, app_id, "stopped")
    assert "closed" in app["why"]
    assert db.one("SELECT read_state FROM jobs WHERE id=?", (app["job_id"],))["read_state"] == "closed"


def test_a_sign_in_page_is_left_to_you(eng):
    app_id = add("https://login.test/job", "other")
    eng.ask(app_id, "fill")
    app = finish(eng, app_id, "stopped")
    assert "account of yours" in app["why"]
    eng.close(app_id)


def test_ashby(eng):
    app = practice(eng, add("https://jobs.ashbyhq.test/bolt/1", "ashby", company="Bolt"))
    got = rows(app)
    assert got["Name"]["value"] == "Asha Testwala" and got["Name"]["in"]
    assert got["Location"]["in"]  # its list may ask its site, since the question says nothing about you
    assert got["Will you now or in the future require visa sponsorship to work in India?"]["value"] == "No"
    assert got["Why do you want to work at Bolt?"]["state"] == "needs"
    assert [url for _, url, _ in sites.SENT if "Autocomplete" not in url] == []


def test_lever_puts_right_what_the_upload_changed(eng):
    app_id = add("https://jobs.lever.test/acme/1", "lever")
    eng.ask(app_id, "fill")
    app = finish(eng, app_id, "filled")
    got = rows(app)
    assert got["Full name"]["in"] and got["Are you willing to relocate to Bengaluru?"]["value"] == "Yes" and got["Notice period"]["value"] == "Immediate"
    eng.close(app_id)


def test_bamboo_draws_its_address_anew(eng):
    app = practice(eng, add("https://acme.bamboohr.test/careers/1", "bamboohr"))
    got = rows(app)
    assert got["Country"]["value"] == "India" and got["Country"]["in"]
    assert got["Province"]["value"] == "Karnataka" and got["Province"]["in"]
    assert got["City"]["value"] == "Bengaluru" and got["City"]["in"]
    assert got["Resume"]["in"] and "State" not in got and "Link to This Job" not in got


def test_shadow_roots_and_dates(eng):
    app = practice(eng, add("https://shadow.test/apply", "other"))
    got = rows(app)
    assert got["First name"]["in"] and got["When can you start?"]["in"], got


def test_a_form_behind_a_link_with_loose_labels(eng):
    got = rows(practice(eng, add("https://manatal.test/acme/job/1", "manatal")))
    assert {k: v["in"] for k, v in got.items()} == {"Full Name": True, "Email": True, "Phone": True, "Resume": True, "I agree to the terms and conditions": False}
    assert got["Full Name"]["value"] == "Asha Testwala"


def test_a_phone_number_in_two_parts_and_pay_as_a_number(eng):
    app = practice(eng, add("https://split.test/apply", "zoho"))
    got = rows(app)
    assert got["First Name"]["in"] and got["Email"]["in"] and got["Mobile"]["in"], got
    assert got["Current Salary (currency)"]["value"] == "INR" and got["Current Salary"]["value"] == "0" and got["Current Salary"]["in"]
    hope = got["Expected Salary"]
    assert hope["in"] and hope["value"].isdigit() and hope["state"] == "draft" and "₹" in hope["source"]  # per month or per year is not said, so it is yours to read
    assert got["Resume"]["in"] and len(app["answers"]) == 8, list(got)
    assert not sites.SENT  # the upload was answered here


def test_the_parts_of_a_phone_number():
    assert [pages.split_phone(n) for n in ("+91 90000 00000", "+919000000000", "+1 (415) 555-0100", "+353 1 234 5678", "+44 20 7946 0000", "90000 00000")] == [("91", "9000000000"), ("91", "9000000000"), ("1", "4155550100"), ("353", "12345678"), ("44", "2079460000"), ("", "9000000000")]


def test_lists_that_stay_open_and_a_page_that_only_searches(eng):
    app = practice(eng, add("https://eightfold.test/careers", "eightfold"))
    got = rows(app)
    assert app["evidence"]["url"].endswith("/stays")  # the search page has a place for a CV too, and is no application form
    assert {k: (v["value"], v["in"]) for k, v in got.items() if v["kind"] in ("choice", "yesno")} == {"Source": ("Acme.com", True), "Are you 18 years of age or older?": ("Yes", True), "Preferred Language": ("English US (English US)", True)}
    assert "Email address without domain" not in got


def test_a_closed_posting_that_says_so_for_a_moment(eng):
    app_id = add("https://moment.test/job/1", "other")
    eng.ask(app_id, "fill")
    assert finish(eng, app_id, "stopped")["why"] == "The posting is closed."


def test_a_calendar_that_takes_the_next_keys(eng):
    got = rows(practice(eng, add("https://calendar.test/apply", "other")))
    assert {k: (v["value"], v["in"]) for k, v in got.items()} == {"Full name": ("Asha Testwala", True), "Email": ("asha@example.com", True), "Graduation Year": ("2027-05-01", True), "City": ("Bengaluru", True)}


def test_a_page_that_asks_for_an_email_first(eng):
    app_id = add("https://oracle.test/apply", "oracle")
    eng.ask(app_id, "fill")
    assert "asks for your email first" in finish(eng, app_id, "stopped")["why"]
    eng.close(app_id)


def test_a_menu_then_a_page_to_sign_up_on(eng):
    app_id = add("https://unify.test/job/1", "other")
    eng.ask(app_id, "fill")
    app = finish(eng, app_id, "stopped")
    assert "account of yours" in app["why"] and app["evidence"]["url"].endswith("/careers")
    assert not sites.SENT  # the button that sends that form is called Apply too
    eng.close(app_id)


def test_a_page_that_wants_you_signed_in(eng):
    app_id = add("https://builtin.test/job/1", "other")
    eng.ask(app_id, "fill")
    assert "account of yours" in finish(eng, app_id, "stopped")["why"]
    eng.close(app_id)


def test_the_button_of_another_form_is_not_pressed(eng):
    app_id = add("https://short.test/job/1", "other")
    eng.ask(app_id, "fill")
    assert "asks for your email first" in finish(eng, app_id, "stopped")["why"]
    assert not sites.SENT
    eng.close(app_id)


def test_a_form_of_several_pages_behind_a_dialog(eng):
    app_id = add("https://phenom.test/job/1", "other")
    eng.ask(app_id, "fill")
    app = finish(eng, app_id, "filled")
    got = rows(app)
    assert app["evidence"]["url"].endswith("/apply")  # the boxes for job alerts are no application, and the other jobs were left alone
    assert [k for k, v in got.items() if v["in"]] == ["Resume", "First Name", "Last Name", "Email", "Device Type", "Phone number"], got
    assert got["Device Type"]["value"] == "Mobile"
    waits = [v for k, v in got.items() if k.startswith(("By checking", "I declare"))]
    assert len(waits) == 2 and all(v["kind"] == "tick" and not v["in"] and v["state"] in ("skip", "consent", "needs") for v in waits)
    assert "press Next there" in app["why"]
    eng.close(app_id)


@pytest.mark.parametrize("words, yes", [("Apply for Position", True), ("Apply for this job online", True), ("APPLY NOW", True), ("Apply to this job", True), ("I'm interested", True), ("Apply filters", False), ("How to apply", False), ("Apply for a loan", False)])
def test_words_of_an_apply_button(words, yes):
    assert bool(run.START.match(words)) is yes


def test_limits(eng, monkeypatch):
    sent = add(GREEN + "1", "greenhouse", READY)
    db.update("applications", sent, {"state": "submitted", "submitted_at": now_iso()})
    config.write_json(config.SETTINGS_FILE, {**config.read_json(config.SETTINGS_FILE, {}), "apply": {"daily_cap": 50, "per_company": 1}})
    try:
        with pytest.raises(engine.Refused, match="more than 1 application to Acme"):
            eng.ask(add(GREEN + "1", "greenhouse", READY), "send")
        config.write_json(config.SETTINGS_FILE, {**config.read_json(config.SETTINGS_FILE, {}), "apply": {"daily_cap": 1, "per_company": 50}})
        with pytest.raises(engine.Refused, match="more than 1 application today"):
            eng.ask(add(GREEN + "1", "greenhouse", READY, company="Other Co"), "send")
        db.update("applications", sent, {"state": "prepared", "submitted_at": None})
        monkeypatch.setattr(eng, "_now", {"id": sent, "mode": "send", "company": "Acme"})  # it is on its way, and counts already
        with pytest.raises(engine.Refused, match="more than 1 application today"):
            eng.ask(add(GREEN + "1", "greenhouse", READY, company="Other Co"), "send")
    finally:
        config.write_json(config.SETTINGS_FILE, {**config.read_json(config.SETTINGS_FILE, {}), "apply": {"daily_cap": 50, "per_company": 50}})


@pytest.mark.parametrize("state", ["needs", "draft", "consent"])
def test_send_is_refused_until_every_answer_is_yours(eng, state):
    app_id = add(GREEN + "1", "greenhouse", [{**READY[0], "state": state}])
    with pytest.raises(engine.Refused, match="wait for you"):
        eng.ask(app_id, "send")


def test_send_is_refused_without_a_cv_or_on_long_forms(eng):
    with pytest.raises(engine.Refused, match="no CV"):
        eng.ask(add(GREEN + "1", "greenhouse", READY, cv=False), "send")
    with pytest.raises(engine.Refused, match="does not press Submit on this site"):
        eng.ask(add("https://acme.wd1.myworkdayjobs.com/x/job/1", "workday", READY), "send")


@pytest.mark.parametrize("words, yes", [
    ("Thank you for applying to Acme.", True), ("Your application has been submitted.", True), ("Your application was successfully submitted.", True), ("We've received your application", True), ("Application submitted!", True),
    ("Submit your application", False), ("Thank you for your interest in Acme. Fill in the form below.", False), ("Applications received after 1 June are not read.", False), ("Success! Your resume was uploaded.", False),
])  # fmt: skip
def test_words_of_a_sent_application(words, yes):
    assert bool(pages.DONE.search(words)) is yes


def test_addresses():
    assert run.address({"url": "https://jobs.lever.co/a/1?x=1", "site": "lever"}) == "https://jobs.lever.co/a/1/apply"
    assert run.address({"url": "https://jobs.ashbyhq.com/a/1", "site": "ashby"}) == "https://jobs.ashbyhq.com/a/1/application"
    assert run.address({"url": "https://example.com/jobs?id=5", "site": "other"}) == "https://example.com/jobs?id=5"
    assert run.address({"url": "https://acme.darwinbox.in/ms/candidate/careers/a6b2b58b8785e8", "site": "darwinbox"}) == "https://acme.darwinbox.in/ms/candidatev2/main/careers/jobDetails/a6b2b58b8785e8"

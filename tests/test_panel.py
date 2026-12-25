"""The panel in a real browser: every page opens in both looks, and the switch between them does what it says."""
import json
import socket
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from shikra import app, config, db
from shikra.textutil import now_iso

from .conftest import ME

PAGES = ("today", "jobs", "applications", "questions", "projects", "you", "settings")
PAPER = {"light": "rgb(255, 255, 255)", "dark": "rgb(15, 34, 82)"}


@pytest.fixture(scope="module")
def panel(folder):
    """The server on a port of its own, with one job in it."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    was, config.PORT = config.PORT, port
    db.execute("DELETE FROM applications")  # the pages show all there is, and other tests leave some behind
    db.execute("DELETE FROM jobs")
    config.write_json(config.PROFILE_FILE, ME)
    settings = config.read_json(config.SETTINGS_FILE, {})
    form = [{"id": "why", "label": "Why do you want to work here?", "kind": "long", "required": True}]
    db.insert("jobs", {"id": "panel1", "url": "https://job-boards.greenhouse.test/panel1", "site": "greenhouse", "source": "test", "title": "Software Engineer", "company": "Acme", "location": "Pune, India", "region": "India", "first_seen": now_iso(), "last_seen": now_iso(),
                       "read_state": "read", "description": "Python and SQL.", "skills": {"Python": 2.0}, "score": 88, "verdict": "strong", "form": form, "form_at": now_iso()})  # fmt: skip
    server = app.Server()
    assert server.start()
    yield f"http://127.0.0.1:{port}/"
    server.stop()
    db.execute("DELETE FROM jobs WHERE id='panel1'")
    config.write_json(config.SETTINGS_FILE, settings)
    config.PORT = was


@pytest.fixture(scope="module")
def chrome():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        yield browser
        browser.close()


@pytest.fixture
def tab(chrome, panel):
    """A page that remembers what went wrong in it. `tab("dark")` opens it on a computer that is dark."""
    made = []

    def open_(mode="light", width=1280, at="today"):
        page = chrome.new_context(viewport={"width": width, "height": 820}, color_scheme=mode, reduced_motion="reduce").new_page()
        page.wrong = []
        page.on("pageerror", lambda e: page.wrong.append(str(e)))
        page.on("console", lambda m: page.wrong.append(m.text) if m.type == "error" else None)
        page.goto(f"{panel}#/{at}")
        page.locator(".main .page, .main .two").first.wait_for()
        made.append(page)
        return page

    yield open_
    config.update_settings({"look": {"theme": "auto"}})
    for page in made:
        page.context.close()


def paper(page):
    return page.evaluate("getComputedStyle(document.body).backgroundColor")


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("width", [1280, 1000, 390])
def test_every_page_opens(tab, mode, width):
    page = tab(mode, width)
    assert paper(page) == PAPER[mode]
    for name in [*PAGES, "jobs/panel1"]:
        page.goto(page.url.split("#")[0] + "#/" + name)
        page.locator("h1:visible").first.wait_for()
        page.wait_for_timeout(150)
        wide = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        assert wide <= 0, f"{name} is {wide} too wide"
    assert page.wrong == []


SMALL = """() => {  // the first words of every block of text, where they start with a small letter
  const found = [], seen = new Set(), walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    let e = walk.currentNode.parentElement;
    if (!walk.currentNode.data.trim() || !e.checkVisibility()) continue;
    while (getComputedStyle(e).display === "inline") e = e.parentElement;
    if (!seen.has(e) && /^[a-z]/.test(e.innerText.trim())) found.push(e.innerText.trim().slice(0, 60));
    seen.add(e);
  }
  return found;
}"""


@pytest.mark.parametrize("many", [1, 2])
def test_every_line_starts_with_a_capital(tab, many):
    """Also the lines of the first page that are seldom there, for one and for several."""

    def state(route):
        answer = route.fetch()
        said = answer.json()
        said["applications"] = {k: many for k in said["applications"]}
        said["jobs"]["strong"], said["missed"], said["engine"]["open"] = many, "The last search could not read the open index.", [{"id": n, "job_id": ""} for n in range(many)]
        route.fulfill(response=answer, json=said)

    page = tab()
    page.route("**/api/state", state)
    page.reload()
    page.locator(".need").nth(6).wait_for()
    small = page.evaluate(SMALL)
    for name in [*PAGES[1:], "jobs/panel1"]:
        page.goto(page.url.split("#")[0] + "#/" + name)
        page.locator("h1:visible").first.wait_for()
        page.wait_for_timeout(150)
        page.evaluate("document.querySelectorAll('details').forEach((d) => (d.open = true))")
        for part in page.locator("[role=tab]").all() or [None]:
            if part:
                part.click()
                page.wait_for_timeout(100)
            small += [f"{name}: {words}" for words in page.evaluate(SMALL)]
    assert small == [] and page.wrong == []
    page.unroute_all(behavior="ignoreErrors")


def test_the_list_goes_to_the_job_that_is_open(tab):
    for n in range(24):
        db.insert("jobs", {**db.one("SELECT * FROM jobs WHERE id='panel1'"), "id": f"more{n}", "url": f"https://job-boards.greenhouse.test/more{n}", "title": f"Engineer {n}", "score": 87 - n, "dupe_key": f"acme|{min(n, 22)}|{n}"})
    try:
        page = tab(at="jobs/more23")
        row = page.locator(".side a.job[aria-current]")  # the last of 23 rows, for one job in two places
        row.wait_for()
        assert "Engineer 22" in row.inner_text()
        page.wait_for_timeout(200)
        box, inside = row.bounding_box(), page.locator(".side .scroll").bounding_box()
        assert inside["y"] <= box["y"] and box["y"] + box["height"] <= inside["y"] + inside["height"] + 1
        assert page.evaluate("scrollY") == 0, "only the list moves"
        assert page.wrong == []
    finally:
        db.execute("DELETE FROM jobs WHERE id LIKE 'more%'")


def test_a_filled_form_whose_window_is_closed(tab):
    number = db.insert("applications", {"job_id": "panel1", "created_at": now_iso(), "updated_at": now_iso(), "state": "filled", "why": "Its window was closed before the site said that it arrived.", "cv": {"file": "x.pdf"}, "answers": []})
    try:
        page = tab(at="today")
        page.get_by_text("Form was filled, and its window is closed").wait_for()
        page.get_by_role("link", name="Look").click()
        page.get_by_role("heading", name="Did you send this one?").wait_for()
        assert page.locator("h2").count() == 1 and page.wrong == []
    finally:
        db.execute("DELETE FROM applications WHERE id=?", (number,))


def test_one_that_may_have_gone_through_is_not_offered_again(tab):
    """Submit was pressed, and the site said nothing. Only you can find out, so the page asks you, and has no button that would send it twice."""
    number = db.insert("applications", {"job_id": "panel1", "created_at": now_iso(), "updated_at": now_iso(), "state": "unconfirmed", "why": "The site never said that it arrived.", "cv": {"file": "x.pdf"}, "answers": []})
    try:
        page = tab(at="applications")
        assert page.locator("h2").all_inner_texts() == ["May have gone through"]
        page.get_by_text("Software Engineer").click()
        page.get_by_text("This one may have gone through").wait_for()
        assert page.get_by_role("button", name="Send it").count() == page.get_by_role("button", name="Fill it for me").count() == 0
        page.get_by_role("button", name="It was not sent").click()
        page.get_by_role("button", name="Send it").wait_for()  # only now, by your word
        assert db.one("SELECT state FROM applications WHERE id=?", (number,))["state"] == "prepared" and page.wrong == []
    finally:
        db.execute("DELETE FROM applications WHERE id=?", (number,))


def test_the_switch(tab):
    page = tab("dark")
    kept = lambda: json.loads(Path(config.SETTINGS_FILE).read_text(encoding="utf-8"))["look"]["theme"]  # noqa: E731
    on = lambda: page.locator('.modes [aria-pressed="true"]').inner_text().strip()  # noqa: E731
    assert (paper(page), on()) == (PAPER["dark"], "Dark"), "without a choice it is as the computer is"
    with page.expect_response("**/api/settings"):
        page.get_by_role("button", name="Light", exact=True).click()
    assert (paper(page), on(), kept()) == (PAPER["light"], "Light", "light")
    assert page.locator('meta[name="theme-color"]').get_attribute("content") == PAPER["light"]
    page.reload()
    page.locator(".sky").wait_for()
    assert (paper(page), on()) == (PAPER["light"], "Light"), "it is still there after loading the page again"
    page.goto(page.url.split("#")[0] + "#/settings")
    with page.expect_response(lambda r: r.request.method == "PUT"):
        page.get_by_text("Same as this computer").click()
    assert (paper(page), kept()) == (PAPER["dark"], "auto")
    page.emulate_media(color_scheme="light")
    page.wait_for_function("() => document.querySelector('.modes [aria-pressed=\"true\"]').textContent.trim() === 'Light'")
    assert paper(page) == PAPER["light"], "and it follows when the computer changes"
    assert page.wrong == []


def test_on_a_narrow_screen_one_button_is_enough(tab):
    page = tab("light", 390)
    assert page.locator(".modes button:visible").count() == 1
    with page.expect_response("**/api/settings"):
        page.locator(".modes button:visible").click()
    assert paper(page) == PAPER["dark"] and page.locator(".modes button:visible").get_attribute("title") == "Light colours"

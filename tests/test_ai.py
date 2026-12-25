"""Drafts by Claude: what is sent, what is never sent, and what becomes of the answer. A stand-in answers in place of the real service."""
import json

import anthropic
import httpx2
import pytest

from shikra import ai, config, db, prepare
from shikra.textutil import now_iso

from .conftest import ME

WHY = {"id": "why", "label": "Why do you want to work here?", "kind": "long", "required": True}
WORK = {"id": "work", "label": "Tell us about a project you are proud of.", "kind": "long", "required": True}
CITY = {"id": "city", "label": "City", "kind": "text", "required": True}
PAY = {"id": "pay", "label": "Expected salary", "kind": "text", "required": True}


class Stand:
    """Answers as the service would, and keeps what it was sent."""

    def __init__(self):
        self.asked, self.answers = [], []

    def __call__(self, request):
        self.asked.append(json.loads(request.content) if request.content else {})
        self.headers = request.headers
        kind, said = self.answers.pop(0)
        if isinstance(kind, int):
            return httpx2.Response(kind, json={"type": "error", "error": {"type": "error", "message": said}})
        return httpx2.Response(200, json={"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "stop_reason": kind, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
                                          "content": [{"type": "text", "text": said if isinstance(said, str) else json.dumps(said)}] if said else []})  # fmt: skip


@pytest.fixture
def stand(folder, monkeypatch):
    it = Stand()
    monkeypatch.setattr(ai, "_client", lambda: anthropic.Anthropic(api_key="test", max_retries=0, http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(it))))
    monkeypatch.setattr(prepare.cv, "make", lambda job, pinned=None, again=False: {"file": "", "base": "", "projects": [{"repo": "trailmap", "title": "Trailmap", "why": "", "shows": ["Python"], "bullets": ["Built a hiking map in **Python** for 40 trails"]}]})
    config.write_json(config.PROFILE_FILE, ME)
    db.execute("DELETE FROM applications")
    db.execute("DELETE FROM jobs")
    config.update_settings({"ai": {"on": True}})
    yield it
    config.update_settings({"ai": {"on": False}})


def app(*form, text="We need Python and Kubernetes."):
    db.insert("jobs", {"id": "j1", "url": "https://x.test/1", "site": "greenhouse", "source": "test", "title": "Software Engineer", "company": "Acme", "location": "Pune", "first_seen": now_iso(), "last_seen": now_iso(), "read_state": "read",
                       "description": text, "skills": {"Python": 2.0}, "form": list(form), "form_at": now_iso()})  # fmt: skip
    return prepare.prepare("j1")["id"]


def rows(app_id):
    return {r["id"]: r for r in db.one("SELECT answers FROM applications WHERE id=?", (app_id,))["answers"]}


def test_a_draft_waits_for_you(stand):
    number = app(WHY, WORK, PAY)
    stand.answers = [("end_turn", {"answers": [{"question": 1, "answer": "", "missing": "Say what draws you to maps."}, {"question": 2, "answer": "I built Trailmap, a hiking map in Python for 40 trails.", "missing": ""}]})]
    assert ai.write_answers(number) == {"written": 1, "asked": 2}
    got = rows(number)
    assert got["work"]["state"] == "draft" and got["work"]["by"] == "Claude" and "Trailmap" in got["work"]["value"]
    assert got["why"]["state"] == "needs" and got["why"]["source"] == "Say what draws you to maps."
    one = db.one("SELECT * FROM applications")
    assert not prepare.readiness(one, db.one("SELECT * FROM jobs"))["ready"]  # a draft never counts as an answer
    assert "salary" not in stand.asked[0]["messages"][0]["content"].lower()  # pay is a fact, so it is not asked


def test_nothing_that_says_who_you_are_is_sent(stand):
    number = app(WHY)
    stand.answers = [("end_turn", {"answers": []})]
    ai.write_answers(number)
    sent = json.dumps(stand.asked[0])
    known = [ME[k] for k in ("first_name", "last_name", "email", "phone", "github", "linkedin") if ME.get(k)]
    assert len(known) >= 4 and not [k for k in known if k.lower() in sent.lower()]
    assert "Trailmap" in sent and "Kubernetes" in sent


def test_the_request_is_one_the_service_takes(stand):
    number = app(WHY)
    stand.answers = [("end_turn", {"answers": []})]
    ai.write_answers(number)
    asked = stand.asked[0]
    assert asked["model"] == "claude-opus-5-6" and asked["fallbacks"] == "default" and "server-side-fallback" in stand.headers["anthropic-beta"]
    assert asked["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert not {"temperature", "top_p", "top_k", "thinking"} & set(asked)  # this model refuses them, or needs none


def test_what_your_facts_do_not_say_is_pointed_out(stand):
    number = app(WORK)
    stand.answers = [("end_turn", {"answers": [{"question": 1, "answer": "I ran Trailmap on Kubernetes for 9000 users with Terraform.", "missing": ""}]})]
    ai.write_answers(number)
    note = rows(number)["work"]["source"]
    assert "9000" in note and "Terraform" in note and "Only the posting says Kubernetes" in note


def test_a_draft_stays_until_you_replace_it(stand):
    number = app(WORK)
    stand.answers = [("end_turn", {"answers": [{"question": 1, "answer": "I built Trailmap.", "missing": ""}]})]
    ai.write_answers(number)
    again = prepare.prepare("j1")
    assert again["answers"][0]["value"] == "I built Trailmap." and again["answers"][0]["state"] == "draft" and again["answers"][0]["by"] == "Claude"


@pytest.mark.parametrize("said", [
    "AI generated responses will not be considered",
    "I have filled out this application without the use of artificial intelligence and without another person’s input.",
    "Please do not use AI tools to write your answers.",
    "Answer in your own words. Please avoid using ChatGPT for your responses.",
    "During this application process I agree to use only my own words. I understand that plagiarism, the use of AI or other generated content will disqualify my application.",
    "Please note that using generative AI in this form may result in your application being rejected.",
])  # fmt: skip
def test_an_employer_who_wants_no_ai_gets_none(stand, said):
    number = app(WHY, {**CITY, "id": "note", "label": said, "required": False})
    with pytest.raises(prepare.NotPossible, match="without AI"):
        ai.write_answers(number)
    assert not stand.asked


@pytest.mark.parametrize("said", [
    "You may use AI to help research, prepare, or refine your application materials. However, we ask that you do not use AI tools during live, real-time interviews unless you've been explicitly told otherwise.",
    "Opt Out Right: I request that my application be screened manually by a recruiter without the use of AI-assistance.",
    "AI Use: Include a brief note on whether and how you used AI in your application. Using AI won’t disqualify you, we just want to get a sense of how you use it.",
    "You will build AI generated content pipelines and answer questions from customers.",
    "The use of AI will change how our customers work, and you would lead that.",
    "Using AI will not disqualify you.",
])  # fmt: skip
def test_other_talk_of_ai_is_no_ban(said):
    assert not ai.forbids({"description": said}, [])


def test_the_whole_sentence_is_shown():
    said = "During this application process I agree to use only my own words. I understand that plagiarism, the use of AI or other generated content will disqualify my application."
    assert ai.forbids({}, [{"label": said}]) == "I understand that plagiarism, the use of AI or other generated content will disqualify my application."
    assert ai.forbids({"description": "Apply now!\nPlease write your answers without AI. We read every one."}, []) == "Please write your answers without AI."


def test_a_question_about_ai_is_answered_truthfully(stand):
    number = app(WORK, {"id": "ai", "label": "Did you use AI to write this application?", "kind": "yesno", "required": True, "options": ["Yes", "No"]})
    stand.answers = [("end_turn", {"answers": [{"question": 1, "answer": "I built Trailmap.", "missing": ""}]})]
    ai.write_answers(number)
    assert rows(number)["ai"]["state"] == "needs" and "Claude drafted" in rows(number)["ai"]["source"]


def test_the_letter_gets_its_name_here(stand):
    number = app(WORK)
    stand.answers = [("end_turn", {"letter": "I am applying for the Software Engineer role."})]
    ai.write_letter(number)
    text = db.one("SELECT letter FROM applications")["letter"]
    assert text.startswith("Dear Acme team,") and text.endswith(f"{ME['first_name']} {ME['last_name']}") and ME["last_name"] not in json.dumps(stand.asked[0])


@pytest.mark.parametrize("answers, words", [
    ([("refusal", "")], "declined"),
    ([("schema_enforcement_failed", ""), ("schema_enforcement_failed", "")], "cut short"),
    ([(401, "bad key")], "did not accept the key"),
    ([(400, "Your credit balance is too low")], "no credit"),
    ([(429, "slow down")], "limit"),
    ([(529, "overloaded")], "few minutes"),
])  # fmt: skip
def test_what_goes_wrong_is_said_plainly(stand, answers, words):
    number = app(WORK)
    stand.answers = answers
    with pytest.raises(prepare.NotPossible, match=words):
        ai.write_answers(number)
    assert rows(number)["work"]["state"] == "needs"


def test_off_means_off(stand):
    number = app(WORK)
    config.update_settings({"ai": {"on": False}})
    with pytest.raises(prepare.NotPossible, match="Switch Claude on"):
        ai.write_answers(number)
    assert not stand.asked and config.DEFAULTS["ai"]["on"] is False


# ------------------------------------------------------------------ an assistant of your own, over MCP
def test_an_assistant_leaves_drafts_and_nothing_else(stand):
    from shikra import mcp_server

    config.update_settings({"ai": {"on": False}})  # this needs no key: the assistant brings its own mind
    number = app(WORK, PAY, {"id": "weeks", "label": "Can you work all ten weeks of the program?", "kind": "yesno", "required": True, "options": ["Yes", "No"]})
    names = set(mcp_server.server._tool_manager._tools)
    assert names == {"jobs", "job", "prepare_application", "open_questions", "leave_draft"}  # no way to send
    seen = mcp_server.job("j1")
    assert {q["id"] for q in seen["application"]["open_questions"]} == {"work", "weeks"} and ME["email"] not in json.dumps(seen)
    mcp_server.leave_draft(number, "work", "I built Trailmap.")
    assert rows(number)["work"]["state"] == "draft" and rows(number)["work"]["by"] == "your assistant"
    with pytest.raises(mcp_server.ToolError, match="only the applicant"):
        mcp_server.leave_draft(number, "weeks", "Yes")
    assert not stand.asked

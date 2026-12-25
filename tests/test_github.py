"""Reading a project without asking GitHub: names from awkward READMEs."""
import pytest

from shikra import config, github
from shikra.github import _title

F = "```"


@pytest.mark.parametrize(
    ("readme", "repo", "name"),
    [
        (f'<h1 align="center">GeoWatch</h1>\n\ntext\n{F}\n# Windows\npy x\n{F}\n', "geowatch", "GeoWatch"),
        (f"{F}bash\n# 1. Build each native component\n{F}\n## Setup", "titan-endpoint", "Titan Endpoint"),
        ("# React + Vite\n\nThis template provides", "elevenlabs-free-studio", "Elevenlabs Free Studio"),
        ("Hybrid Encryption\n======\ntext", "hy", "Hybrid Encryption"),
        ("# 🚀 **Pit Wall** `Twin`", "pit", "Pit Wall Twin"),
        ("", "Fitness-Tracker", "Fitness Tracker"),
        ("# [Shikra](https://example.test)\n", "shikra", "Shikra"),
        ("<h1><img src='a.png'> </h1>\n# Real name", "real_name", "Real name"),
        ("# focus_os\n", "focus_os-", "focus_os"),
        ("text only\n\n## Part", "CC-Lab-2", "CC Lab 2"),
    ],
)
def test_a_project_is_called_what_it_calls_itself(readme, repo, name):
    assert _title(readme, repo) == name


@pytest.mark.parametrize("said", ["octo-cat", "@octo-cat", " github.com/octo-cat ", "https://github.com/octo-cat/", "http://www.github.com/octo-cat/hello?tab=readme"])
def test_an_id_and_a_link_name_the_same_account(said):
    assert github.name_in(said) == "octo-cat"


@pytest.mark.parametrize("said", ["", "two words", "github.com/", "https://gitlab.com/octo-cat", "https://github.com.evil.test/octo-cat", "-octo", "../user", "a" * 40])
def test_what_is_no_github_account_is_refused(said):
    with pytest.raises(ValueError, match="GitHub ID or link"):
        github.name_in(said)


@pytest.mark.parametrize(("entered", "way", "user"), [("", "gh", "Signed-In"), ("signed-in", "gh", "Signed-In"), ("someone", "public", "someone")])
def test_only_the_signed_in_account_shows_private_projects(folder, monkeypatch, entered, way, user):
    monkeypatch.setattr(github, "_gh", lambda *a, **k: "Signed-In\n")
    config.update_settings({"github": {"user": entered}})
    try:
        link = github.connection()
    finally:
        config.update_settings({"github": {"user": ""}})
    assert (link["way"], link["user"], link["private"]) == (way, user, way == "gh")

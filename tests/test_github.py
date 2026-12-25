"""Reading a project without asking GitHub: names from awkward READMEs."""
import pytest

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

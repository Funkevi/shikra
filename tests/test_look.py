"""Light and dark: the choice is kept and comes with the page, and in both everything can be read."""
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from shikra import app, config, desktop

ROOT = Path(__file__).parent.parent
HOST = f"127.0.0.1:{config.PORT}"
SHADES = {name: both for name, *both in re.findall(r"--([\w-]+): light-dark\((#\w{6}|transparent), (#\w{6}|transparent)\)", (ROOT / "shikra/web/app.css").read_text(encoding="utf-8"))}
MOODS = ("eye", "ok", "no", "blue")
WORDS = [
    *((word, ground) for word in ("ink", "slate", "faint", "blue") for ground in ("paper", "card", "tint", "sunk")),
    *((word, f"{mood}-soft") for word in ("ink", "slate", "blue") for mood in MOODS),
    *((mood, ground) for mood in MOODS for ground in (f"{mood}-soft", "card", "paper")),
    *((word, ground) for word in ("ink", "slate") for ground in ("sky", "sky-low", "dusk")),
    *((word, "warm") for word in ("warm-ink", "ink", "slate", "faint", "blue")),
    ("accent-ink", "accent"), ("mark-ink", "mark"), ("menu-ink", "menu-on"), ("menu-soft", "menu"), ("menu-soft", "menu-low"), ("menu-faint", "menu"), ("paper", "ink"), ("card", "no"),
]  # fmt: skip
MARKS = [("bar", "card"), ("bar", "track"), ("bar-low", "card"), *(("edge", ground) for ground in ("paper", "card", "tint", "warm", "eye-soft")), ("menu-icon", "menu"), ("menu-icon", "menu-low"), ("menu-on", "menu-low")]  # also large numbers


def light(shade):
    """How bright a shade is, as the web's rules for contrast count it."""
    parts = [int(shade[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    low, high = sorted((light(a), light(b)))
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("mode", [0, 1], ids=["light", "dark"])
def test_everything_can_be_read(mode):
    weak = [f"{a} on {b}: {contrast(SHADES[a][mode], SHADES[b][mode]):.2f}" for pairs, least in ((WORDS, 4.5), (MARKS, 2.95)) for a, b in pairs if contrast(SHADES[a][mode], SHADES[b][mode]) < least]
    white = [f"white on {b}" for b in ("menu", "menu-low") if contrast("#ffffff", SHADES[b][mode]) < 4.5]
    assert not weak and not white


def test_the_bar_of_the_window_is_as_blue_as_the_menu():
    assert list(desktop.BAR) == SHADES["menu"]


def test_the_phone_wears_the_same_shades():
    dart = (ROOT / "phone/lib/theme.dart").read_text(encoding="utf-8")
    phone = re.findall(r"(\w+)\(0x(\w{8}), 0x(\w{8})\)", dart[dart.index("enum Shade") : dart.index("const Shade(")])
    assert len(phone) > 30
    for name, *both in phone:
        here = SHADES[re.sub("([A-Z])", r"-\1", name).lower()]
        assert [f"#{x[2:].lower()}" if x[:2] == "FF" else "transparent" for x in both] == here, name


def test_your_choice_is_kept_and_comes_with_the_page(folder):
    before = config.read_json(config.SETTINGS_FILE, {})
    worn = lambda: re.search(r'<html[^>]* data-theme="(.*?)"', web.get("/").text)[1]  # noqa: E731
    try:
        with TestClient(app.make(), base_url=f"http://{HOST}", headers={"X-Shikra": app.TOKEN, "Host": HOST}) as web:
            assert worn() == "auto"
            for mode in ("dark", "light", "auto"):
                assert web.put("/api/settings", json={"change": {"look": {"theme": mode}}}).json()["settings"]["look"]["theme"] == mode and worn() == mode
            web.put("/api/settings", json={"change": {"look": {"theme": "dark"}}})
            for odd in ("purple", "", 'dark"><script>', 1):
                assert web.put("/api/settings", json={"change": {"look": {"theme": odd}}}).status_code == 400 and worn() == "dark"
            config.write_json(config.SETTINGS_FILE, {**before, "look": {"theme": '"><script src="https://evil.test/x.js"></script>'}})  # a file edited by hand
            assert worn() == "auto" and "evil" not in web.get("/").text
    finally:
        config.write_json(config.SETTINGS_FILE, before)

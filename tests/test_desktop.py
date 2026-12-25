"""The desktop app, without opening a window: what it opens, when it stays, and where data goes."""
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from shikra import config, db, desktop, tasks
from shikra.textutil import now_iso


@pytest.fixture
def app(folder, tmp_path):
    cv = tmp_path / "cv.pdf"
    cv.write_bytes(b"%PDF-1.4")
    db.execute("DELETE FROM applications WHERE job_id='deskjob'")
    db.execute("DELETE FROM jobs WHERE id='deskjob'")
    db.insert("jobs", {"id": "deskjob", "url": "https://desk.test/1", "site": "lever", "source": "test", "title": "Intern", "company": "Desk", "first_seen": now_iso(), "last_seen": now_iso()})
    return db.insert("applications", {"job_id": "deskjob", "created_at": now_iso(), "updated_at": now_iso(), "state": "prepared", "cv": {"file": str(cv)}, "answers": []}), cv


def test_the_window_opens_your_files_and_no_others(app, monkeypatch):
    number, cv = app
    picture = config.EVIDENCE_DIR / str(number) / "filled.png"
    picture.parent.mkdir(parents=True, exist_ok=True)
    picture.write_bytes(b"png")
    opened = []
    monkeypatch.setattr(desktop.os, "startfile", opened.append, raising=False)
    bridge = desktop.Bridge()
    assert bridge.open(f"/api/applications/{number}/cv.pdf") and bridge.open(f"/api/applications/{number}/evidence/filled.png")
    assert opened == [cv, picture] if desktop.WINDOWS else True
    opened.clear()
    for other in ("C:/Windows/System32/calc.exe", "file:///C:/Windows/System32/calc.exe", "https://example.test/", f"/api/applications/{number}/evidence/../../../profile.png", "/api/applications/999999/cv.pdf", f"/api/applications/{number}/evidence/none.png", ""):
        assert not bridge.open(other), other
    assert opened == []


def test_it_stays_only_while_something_needs_it(monkeypatch):
    said = {"phone": {"on": False}, "search": {"every_hours": 0}}
    monkeypatch.setattr(desktop.config, "settings", lambda: said)
    monkeypatch.setattr(tasks, "_tasks", {})
    assert desktop.still_needed() == ""
    said["phone"]["on"] = True
    assert "phone" in desktop.still_needed()
    said.update(phone={"on": False}, search={"every_hours": 12})
    assert "search again" in desktop.still_needed()
    said["search"]["every_hours"] = 0
    tasks._tasks["prepare"] = {"name": "prepare", "state": "running"}
    assert desktop.still_needed() == "until its work is done"


def test_a_form_that_leaves_the_line_is_never_lost(monkeypatch):
    """Between the line and the browser it must not look finished, or closing the window would end the program with it."""
    from shikra.apply.engine import Engine

    engine, form, seen = Engine(), {"id": 7, "mode": "practice"}, []
    engine._line.append(form)
    monkeypatch.setattr("shikra.work.loaded", lambda: engine)
    asks = threading.Thread(target=lambda: seen.append(desktop.still_needed()))
    with engine._lock:
        engine._line.remove(form)
        asks.start()
        asks.join(0.3)
        engine._now = form
    asks.join(5)
    assert seen == ["until your applications are done"]


def test_closing_ends_it_when_nothing_needs_it_or_windows_ends(monkeypatch):
    tray = desktop.Tray()
    monkeypatch.setattr(desktop, "still_needed", lambda: "")
    assert tray.closing()
    monkeypatch.setattr(desktop, "still_needed", lambda: "so that your phone can reach it")
    monkeypatch.setattr(desktop, "_windows_ends", lambda: True)
    assert tray.closing()
    monkeypatch.setattr(desktop, "_windows_ends", lambda: False)
    tray.ending = True
    assert tray.closing()


@pytest.mark.parametrize("was, want", [({}, 1360), ({"width": 900, "height": 700}, 900), ({"width": 10, "height": 700}, 1360), ({"width": "900", "height": 700}, 1360)])
def test_the_window_comes_back_at_its_size(monkeypatch, was, want):
    monkeypatch.setattr(desktop.config, "read_json", lambda *_: was)
    assert desktop._place()["width"] == want


def test_where_data_goes(tmp_path, monkeypatch):
    monkeypatch.delenv("SHIKRA_DATA")
    home = tmp_path / "app"
    home.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(home / "Shikra.exe"))
    assert config._data() == home / "data"
    (home / "data-folder.txt").write_text(f"{tmp_path / 'mine'}\n", encoding="utf-8-sig")
    assert config._data() == tmp_path / "mine"
    (home / "data-folder.txt").unlink()
    (home / "data").rmdir()
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))

    def refuse(*_, **__):
        raise PermissionError

    monkeypatch.setattr(Path, "mkdir", refuse)
    assert config._data() == tmp_path / "local" / "Shikra"


def test_only_shikra_counts_as_running(monkeypatch):
    import http.server
    import threading

    from shikra import __main__ as start

    said = [b"<title>Another program</title>"]

    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(said[0])

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(start.config, "PORT", server.server_port)
    assert not start.running()
    said[0] = b'<meta name="shikra-version" content="1">'
    assert start.running()
    server.shutdown()
    server.server_close()
    assert not start.running()


@pytest.mark.parametrize(("chosen", "windows", "dark"), [("light", 0, False), ("dark", 1, True), ("auto", 0, True), ("auto", 1, False)])
def test_the_window_starts_in_your_colours(monkeypatch, chosen, windows, dark):
    monkeypatch.setattr(desktop.config, "theme", lambda: chosen)
    if desktop.WINDOWS:
        import winreg

        monkeypatch.setattr(winreg, "QueryValueEx", lambda *_: (windows, winreg.REG_DWORD))
        assert desktop._dark() is dark
    elif chosen != "auto":
        assert desktop._dark() is dark


@pytest.mark.parametrize("painted", [True, False], ids=["Windows 11", "Windows 10"])
def test_the_title_bar_follows_the_page(monkeypatch, painted):
    shades = []
    monkeypatch.setattr(desktop, "_paint", lambda form, shade: shades.append(shade) or painted)

    class Form:
        drawn = None

        def is_dark_theme(self):
            return True  # what Windows has

        def update_title_bar_theme(self):  # pywebview calls this too, whenever a setting of Windows changes
            self.drawn = self.is_dark_theme()

    class Window:
        native = Form()

    bridge = desktop.Bridge()
    bridge._window = Window()
    for dark in (False, True, False):
        bridge.dark(dark)
        Window.native.update_title_bar_theme()
        assert Window.native.drawn is (dark or painted if desktop.WINDOWS else True), "white signs on blue, else as light or dark as the page"
    assert shades == ([desktop.BAR[0], desktop.BAR[1], desktop.BAR[0]] if desktop.WINDOWS else [])
    Window.native = object()  # a window of another kind keeps its own bar
    bridge.dark(True)


def test_the_window_has_the_hawk_and_keeps_its_size(folder, monkeypatch):
    """Without an icon of ours, a window started from source would carry Python's."""
    started = {}

    class Event(list):
        def __iadd__(self, what):
            self.append(what)
            return self

    window = SimpleNamespace(events=SimpleNamespace(before_show=Event(), resized=Event(), maximized=Event(), closing=Event()))

    def start(**how):
        started.update(how)
        window.events.resized[0](900.0, 700.0)

    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(create_window=lambda *_, **__: window, start=start))
    monkeypatch.setattr(desktop, "_first", lambda show: True)
    monkeypatch.setattr("shikra.__main__.running", lambda: True)
    assert desktop.main() == 0
    assert Path(started["icon"]).read_bytes()[:4] == b"\0\0\1\0", "a real .ico file"
    assert desktop._place() == {"width": 900, "height": 700, "maximized": False}

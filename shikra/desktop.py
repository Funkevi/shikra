"""The desktop app: the same pages in a window of their own.

Closing the window ends Shikra, unless something still needs it: a form being filled, a paired phone, or a search that repeats.
Then it stays beside the clock until that is done or you quit it there.
"""
from __future__ import annotations

import os
import re
import sys
import threading
import webbrowser
from pathlib import Path

from . import config

ICON = Path(__file__).with_name("web") / "icon.ico"
NAME = f"Shikra-{config.PORT}"
WINDOWS = sys.platform == "win32"


def _file(address: str) -> Path | None:
    """The file behind an address of the panel, and only those two kinds."""
    from . import db

    if m := re.match(r"/api/applications/(\d+)/cv\.pdf\b", address):
        app = db.one("SELECT cv FROM applications WHERE id=?", (int(m.group(1)),))
        return Path(app["cv"]["file"]) if app and app["cv"].get("file") else None
    if m := re.match(r"/api/applications/(\d+)/evidence/(\w+)\.png\b", address):
        return config.EVIDENCE_DIR / m.group(1) / f"{m.group(2)}.png"
    return None


class Bridge:
    """What a page in this window may ask of Windows: to open a CV or a picture of yours, to choose a folder, or to colour the title bar like itself."""

    def __init__(self) -> None:
        self._window = None

    def open(self, address: str) -> bool:
        file = _file(address)
        if not file or not file.is_file():
            return False
        os.startfile(file) if WINDOWS else webbrowser.open(file.as_uri())
        return True

    def folder(self) -> str:
        import webview

        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return chosen[0] if chosen else ""

    def dark(self, on: bool) -> None:
        _title_bar(self._window, bool(on))


BAR = ("#1766e8", "#1b49b8")  # the blue of the menu below it, in light and in dark: --menu in web/app.css


def _title_bar(window, dark: bool) -> None:
    """pywebview gives it the colour Windows has, and asks for that again whenever a setting of Windows changes. Here it goes with the page:
    blue with white signs where Windows can paint it, and else light or dark."""
    form = window.native
    if WINDOWS and hasattr(form, "update_title_bar_theme"):
        blue = _paint(form, BAR[dark])
        form.is_dark_theme = lambda: dark or blue
        form.update_title_bar_theme()


def _paint(form, shade: str) -> bool:
    """Windows 11 can give the bar and its words a colour of our own. Windows 10 says no."""
    import ctypes

    colour = lambda s: ctypes.byref(ctypes.c_int(int.from_bytes(bytes.fromhex(s[1:]), "little")))  # noqa: E731
    return all(ctypes.windll.dwmapi.DwmSetWindowAttribute(form.Handle.ToInt32(), what, colour(s), 4) == 0 for what, s in ((35, shade), (36, "#ffffff")))


def _dark() -> bool:
    """Whether the window starts dark: by your choice, or because Windows is."""
    chosen = config.theme()
    if chosen != "auto" or not WINDOWS:
        return chosen == "dark"
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def still_needed() -> str:
    """Why Shikra should go on when its window is closed, or nothing."""
    from . import tasks, work

    engine = work.loaded()
    doing = engine.state() if engine else {}
    if doing.get("now") or doing.get("line"):
        return "until your applications are done"
    if any(t["state"] == "running" for t in tasks.everything().values()):
        return "until its work is done"
    said = config.settings()
    return "so that your phone can reach it" if said["phone"]["on"] else "to search again on time" if said["search"]["every_hours"] else ""


class Tray:
    """The icon beside the clock, there only while the window is hidden."""

    def __init__(self) -> None:
        self.window = self.icon = None
        self.ending = False

    def back(self, *_) -> None:
        if self.icon:
            self.icon.stop()
            self.icon = None
        if self.window:
            self.window.show()
            _forward(self.window)

    def end(self, *_) -> None:
        self.ending = True
        if self.icon:
            self.icon.stop()
            self.icon = None
        self.window.destroy()

    def closing(self) -> bool:
        """Called before the window closes. False keeps it, hidden."""
        why = "" if self.ending or _windows_ends() else still_needed()
        if not why:
            return True
        import pystray
        from PIL import Image

        if not self.icon:
            self.icon = pystray.Icon("shikra", Image.open(ICON), f"Shikra goes on {why}", pystray.Menu(pystray.MenuItem("Open Shikra", self.back, default=True), pystray.MenuItem("Quit", self.end)))
            self.icon.run_detached()
            threading.Timer(1, lambda: self.icon and self.icon.notify(f"Shikra goes on here {why}. Quit it from this icon.", "Shikra")).start()
        threading.Thread(target=self.window.hide, daemon=True).start()  # not from inside the event that asks
        return False


def _forward(window) -> None:
    """To the front, at the size it had. pywebview's own `on_top` and `restore` would freeze the program from here, or shrink a full-size window."""
    if not WINDOWS:
        return
    import ctypes

    user, handle = ctypes.WinDLL("user32"), ctypes.c_void_p(window.native.Handle.ToInt64())
    if user.IsIconic(handle):
        user.ShowWindow(handle, 9)
    user.SetForegroundWindow(handle)


def _windows_ends() -> bool:
    """Whether Windows is shutting down or signing you out. Nothing here may hold that up."""
    if not WINDOWS:
        return False
    import ctypes

    return bool(ctypes.WinDLL("user32").GetSystemMetrics(0x2000))


def _first(show) -> bool:
    """False when Shikra is open already: then that window comes forward instead of a second one."""
    if not WINDOWS:
        return True
    import ctypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateEventW.restype = ctypes.c_void_p
    signal = ctypes.c_void_p(kernel.CreateEventW(None, False, False, NAME))
    if ctypes.get_last_error() == 183:  # it exists: another window made it
        ctypes.WinDLL("user32").AllowSetForegroundWindow(-1)  # Windows lets the other window come forward only if this one, just started by you, agrees
        kernel.SetEvent(signal)
        return False

    def listen() -> None:
        while kernel.WaitForSingleObject(signal, 0xFFFFFFFF) == 0:
            show()

    threading.Thread(target=listen, name="shikra-show", daemon=True).start()
    return True


def _place() -> dict:
    """Where the window was last time."""
    was = config.read_json(config.DATA / "window.json", {})
    good = all(isinstance(was.get(k), int) for k in ("width", "height")) and was["width"] >= 420 and was["height"] >= 480
    return {"width": was["width"], "height": was["height"], "maximized": bool(was.get("maximized"))} if good else {"width": 1360, "height": 880}


def main() -> int:
    for name in ("stdout", "stderr"):  # a program without a console has neither
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115
    tray = Tray()
    if not _first(tray.back):
        return 0
    config.make_folders()
    if WINDOWS:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Funkevi.Shikra")
    from .__main__ import running
    from .app import Server

    server = None
    if not running():  # it may have been started from a console already
        server = Server()
        if not server.start():
            _say(f"Shikra could not start. Another program may use port {config.PORT}.")
            return 1
    address = f"http://127.0.0.1:{config.PORT}/"
    try:
        import webview

        bridge, dark = Bridge(), _dark()
        window = tray.window = bridge._window = webview.create_window("Shikra", address, js_api=bridge, min_size=(420, 480), text_select=True, zoomable=True, background_color="#0F2252" if dark else "#FFFFFF", **_place())
        window.events.before_show += lambda: _title_bar(window, dark)
        size = {}
        window.events.resized += lambda width, height: size.update(width=int(width), height=int(height), maximized=False)
        window.events.maximized += lambda: size.update(maximized=True)
        window.events.closing += tray.closing
        webview.start(private_mode=False, storage_path=str(config.DATA / "window"), gui="edgechromium" if WINDOWS else None, icon=str(ICON))
        if size.get("maximized"):
            size.update({k: v for k, v in _place().items() if k != "maximized"})
        if size:
            config.write_json(config.DATA / "window.json", size)
    except Exception as error:  # noqa: BLE001  no WebView2 on this computer: the browser shows the same pages
        with (config.DATA / "errors.log").open("a", encoding="utf-8") as log:
            log.write(f"window: {type(error).__name__}: {error}\n")
        webbrowser.open(address)
        _say("Shikra opened in your browser, because its own window needs Microsoft's WebView2 Runtime. Press OK to quit Shikra.")
    if server:
        server.stop()
    return 0


def _say(words: str) -> None:
    if WINDOWS:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, words, "Shikra", 0x40)
    else:
        print(words)


if __name__ == "__main__":
    sys.exit(main())

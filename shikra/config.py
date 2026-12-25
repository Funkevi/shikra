"""Where things live, and the settings you can change from the control panel."""
from __future__ import annotations

import copy
import json
import os
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def _data() -> Path:
    """Where your data is kept: beside the program, so that nothing lands on another drive unasked.
    A file `data-folder.txt` beside the program can name another folder."""
    if os.environ.get("SHIKRA_DATA"):
        return Path(os.environ["SHIKRA_DATA"])
    app = getattr(sys, "frozen", False)
    here = Path(sys.executable).parent if app else ROOT
    told = here / "data-folder.txt"
    if told.is_file() and (name := told.read_text(encoding="utf-8-sig").strip()):
        return Path(name)
    if app or (here / "start.py").is_file():
        try:
            (here / "data").mkdir(exist_ok=True)
            return here / "data"
        except OSError:  # a folder that only an administrator may write to
            pass
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "Shikra"


DATA = _data()
PORT = int(os.environ.get("SHIKRA_PORT") or 8840)

DB_PATH = DATA / "shikra.db"
SETTINGS_FILE = DATA / "settings.json"
PROFILE_FILE = DATA / "profile.json"
BANK_FILE = DATA / "cv_bank.json"
GITHUB_FILE = DATA / "github.json"
CV_DIR = DATA / "cvs"
EVIDENCE_DIR = DATA / "evidence"
BROWSER_DIR = DATA / "browser"
TMP_DIR = DATA / "tmp"
CACHE_DIR = DATA / "cache"
COMPANIES_FILE = Path(__file__).with_name("companies.json")
DEMO_MARK = DATA / "made-up-applicant"  # with this file in the folder nothing is ever sent from it: the applicant does not exist

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"

DEFAULTS: dict[str, Any] = {
    "search": {
        "roles": ["Software", "AI / ML", "Data", "DevOps / Cloud", "Security"],
        "levels": ["Intern", "Fresher", "Junior", "Not stated"],
        "max_years": 1,
        "days": 14,
        "country": "India",
        "remote": True,
        "cities": [],
        "skip_companies": [],
        "skip_words": [],
        "every_hours": 0,
    },
    "sources": {"index": True, "boards": True, "remote_boards": True, "adzuna": True, "jsearch": True},
    "apply": {
        "daily_cap": 15,
        "per_company": 2,
        "tick_consents": False,
        "auto": False,
        "auto_score": 85,
        "photo_on_cv": True,
        "browser": "chrome",
        "min_score": 60,
    },
    "github": {"user": "", "include_private": False, "hide": []},
    "cv": {"sources": [], "max_pages": 1, "projects": 5},
    "ai": {"on": False, "model": "claude-opus-5-6"},
    "phone": {"on": False},
    "look": {"theme": "auto"},
}
CHOICES = {("look", "theme"): ("auto", "light", "dark")}

_lock = threading.Lock()
_writing = threading.Lock()


def make_folders() -> None:
    for folder in (DATA, CV_DIR, EVIDENCE_DIR, TMP_DIR, CACHE_DIR):
        folder.mkdir(parents=True, exist_ok=True)
    # Everything this program and its children write as temporary goes with its data, not to the system drive.
    for name in ("TEMP", "TMP", "TMPDIR"):
        os.environ[name] = str(TMP_DIR)


def _patiently(do: Callable[[], Any]) -> Any:
    """Windows refuses a file for a moment while someone else reads it or puts a new one in its place."""
    until = time.monotonic() + 3
    while True:
        try:
            return do()
        except PermissionError:
            if time.monotonic() > until:
                raise
            time.sleep(0.005)


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(_patiently(lambda: path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return copy.deepcopy(default)


def write_json(path: Path, value: Any) -> None:
    """Written beside the file and moved over it, so a crash never leaves half a profile."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".part")
    with _writing:
        partial.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
        _patiently(lambda: partial.replace(path))


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (over or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def settings() -> dict[str, Any]:
    return _merge(DEFAULTS, read_json(SETTINGS_FILE, {}))


def theme() -> str:
    """light, dark, or auto for what the computer has."""
    chosen = settings()["look"]["theme"]
    return chosen if chosen in CHOICES["look", "theme"] else "auto"


def update_settings(change: dict[str, Any]) -> dict[str, Any]:
    """Only known settings are kept, and a value of another type than the default is refused."""
    with _lock:
        now = settings()
        for section, values in change.items():
            if section not in DEFAULTS or not isinstance(values, dict):
                raise ValueError(f"unknown settings section: {section}")
            for key, value in values.items():
                if key not in DEFAULTS[section]:
                    raise ValueError(f"unknown setting: {section}.{key}")
                want = type(DEFAULTS[section][key])
                if want is int and isinstance(value, float) and value.is_integer():
                    value = int(value)
                if not isinstance(value, want) or (want is int and isinstance(value, bool)):
                    raise ValueError(f"{section}.{key} must be {want.__name__}")
                if value not in CHOICES.get((section, key), (value,)):
                    raise ValueError(f"{section}.{key} must be one of: {', '.join(CHOICES[section, key])}")
                now[section][key] = value
        write_json(SETTINGS_FILE, now)
        return now

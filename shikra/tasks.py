"""Long work in the background, one of each kind at a time, with progress the panel can show."""
from __future__ import annotations

import threading
import time
import traceback
from collections.abc import Callable
from typing import Any

from . import config
from .textutil import now_iso

_lock = threading.Lock()
_tasks: dict[str, dict[str, Any]] = {}


class Task:
    def __init__(self, name: str):
        self.state = _tasks[name]

    def stage(self, text: str, done: int = 0, of: int = 0) -> None:
        self.state.update(stage=text, done=done, of=of)

    def step(self, done: int, of: int) -> None:
        self.state.update(done=done, of=of)

    def note(self, text: str) -> None:
        self.state["notes"] = [*self.state["notes"], text][-40:]


def start(name: str, work: Callable[[Task], Any], again: bool = False) -> bool:
    """False when it is running already. With `again`, one that runs is done once more at its end, for what changed meanwhile."""
    with _lock:
        if _tasks.get(name, {}).get("state") == "running":
            _tasks[name]["_again"] = again or _tasks[name].get("_again", False)
            return False
        _tasks[name] = {"name": name, "state": "running", "stage": "Starting", "done": 0, "of": 0, "notes": [], "started_at": now_iso(), "finished_at": None, "result": None, "error": "", "_clock": time.time()}

    def body() -> None:
        state = _tasks[name]
        try:
            while True:
                state["result"] = work(Task(name))
                with _lock:
                    if not state.pop("_again", False):
                        state["state"] = "done"
                        break
        except Exception as error:  # noqa: BLE001  shown in the panel, written in full to the log
            state.update(state="failed", error=f"{error}"[:400] or type(error).__name__)
            with (config.DATA / "errors.log").open("a", encoding="utf-8") as log:
                log.write(f"{now_iso()} {name}\n{traceback.format_exc()}\n")
        finally:
            state["finished_at"] = now_iso()
            state["seconds"] = round(time.time() - state["_clock"], 1)

    threading.Thread(target=body, name=f"shikra-{name}", daemon=True).start()
    return True


def look(name: str) -> dict[str, Any]:
    state = _tasks.get(name)
    return {k: v for k, v in state.items() if not k.startswith("_")} if state else {"name": name, "state": "idle"}


def everything() -> dict[str, dict[str, Any]]:
    return {name: look(name) for name in list(_tasks)}

"""shikra            starts it and opens the web app
shikra window     the same in a window of its own
shikra search     looks for new jobs and prints the best
shikra mcp        lets Claude read your open questions and leave drafts (see README)
"""
from __future__ import annotations

import sys
import time
import webbrowser

from . import config


def running() -> bool:
    """Whether Shikra answers on its port. Another program there does not count."""
    import http.client

    line = http.client.HTTPConnection("127.0.0.1", config.PORT, timeout=2)
    try:
        line.request("GET", "/")
        return b'name="shikra-version"' in line.getresponse().read(4000)
    except (OSError, http.client.HTTPException):
        return False
    finally:
        line.close()


def serve(open_page: bool = True) -> int:
    from .app import Server

    address = f"http://127.0.0.1:{config.PORT}"
    if running():
        print(f"Shikra is running already: {address}")
        if open_page:
            webbrowser.open(address)
        return 0
    server = Server()
    if not server.start():
        print(f"Shikra could not start. Is port {config.PORT} used by another program? Set SHIKRA_PORT to choose another.")
        return 1
    print(f"Shikra is at {address}\nPress Ctrl+C to stop it.")
    if open_page:
        webbrowser.open(address)
    try:
        while server.alive:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("Stopping")
    server.stop()
    return 0


def search() -> int:
    from . import db, tasks, work

    config.make_folders()
    db.init()
    work.search()
    said = ""
    while (now := tasks.look("search"))["state"] == "running":
        line = now["stage"] + (f" {now['done']}/{now['of']}" if now["of"] else "")
        if line != said:
            print(line, flush=True)
            said = line
        time.sleep(0.5)
    if now["state"] == "failed":
        print(now["error"])
        return 1
    print(f"{now['result']['new']} new jobs\n")
    for job in work.best(15):
        print(f"{job['score']:>3}  {job['title']}, {job['company']}")
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if stream and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "search":
        return search()
    if what == "window":
        from .desktop import main as window

        return window()
    if what == "mcp":
        from .mcp_server import main as mcp

        return mcp()
    if what in ("", "--no-open"):
        return serve(what == "")
    print(__doc__)
    return 0 if what in ("-h", "--help", "help") else 2


if __name__ == "__main__":
    sys.exit(main())

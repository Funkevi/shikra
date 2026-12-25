"""The server on your own computer that the apps talk to.

It listens on 127.0.0.1 only. Any page you have open could send requests there, so the address asked for, the page that asks
and a token made afresh at every start are all checked. Your phone comes in by another door, see link.py.
"""
from __future__ import annotations

import secrets
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.staticfiles import StaticFiles

from . import __version__, api, config, db, link, sync, work

WEB = Path(__file__).with_name("web")
TOKEN = secrets.token_urlsafe(24)
COOKIE = "shikra"
POLICY = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"


def hosts() -> set[str]:
    return {f"127.0.0.1:{config.PORT}", f"localhost:{config.PORT}"}


def allowed(request: Request) -> str:
    """Why a request is turned away, or nothing."""
    if request.headers.get("host", "").lower() not in hosts():
        return "This address is not Shikra's."  # a page that points its own name at 127.0.0.1
    if not request.url.path.startswith("/api"):
        return ""
    origin = request.headers.get("origin")
    if origin and origin.lower() not in {f"http://{h}" for h in hosts()}:
        return "Another page asked for this."
    given = request.headers.get("x-shikra", "")
    if request.method == "GET":
        given = given or request.cookies.get(COOKIE, "")  # pictures and PDFs cannot send a header
    return "" if secrets.compare_digest(given.encode(), TOKEN.encode()) else "Load the page again: Shikra was started anew."


@asynccontextmanager
async def life(_: FastAPI):
    config.make_folders()
    db.init()
    sync.renew()
    work.keep_time()
    if config.settings()["phone"]["on"]:
        link.open_door()
    yield
    link.close_door()
    if engine := work.loaded():
        engine.shut()


def make() -> FastAPI:
    app = FastAPI(title="Shikra", version=__version__, docs_url=None, redoc_url=None, openapi_url=None, lifespan=life)

    @app.middleware("http")
    async def door(request: Request, call_next):
        wrong = allowed(request)
        if wrong:
            return JSONResponse({"detail": wrong}, 403)
        answer: Response = await call_next(request)
        answer.headers.update({"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Content-Security-Policy": POLICY, "Cache-Control": answer.headers.get("cache-control", "no-store") if request.url.path.startswith("/api") else "no-cache"})
        return answer

    api.catch(app)
    app.include_router(api.local)

    @app.get("/", response_class=HTMLResponse)
    def home() -> HTMLResponse:
        page = HTMLResponse((WEB / "index.html").read_text(encoding="utf-8").replace("__TOKEN__", TOKEN).replace("__VERSION__", __version__).replace("__THEME__", config.theme()))
        page.set_cookie(COOKIE, TOKEN, httponly=True, samesite="strict")
        return page

    app.mount("/web", StaticFiles(directory=WEB), name="web")
    return app


class Server:
    """The server in a thread, for the desktop app and the command line."""

    def __init__(self) -> None:
        import uvicorn

        self._server = uvicorn.Server(uvicorn.Config(make(), host="127.0.0.1", port=config.PORT, log_level="warning", access_log=False))
        self._thread = threading.Thread(target=self._server.run, name="shikra-server", daemon=True)

    def start(self, wait: float = 20) -> bool:
        self._thread.start()
        until = time.time() + wait
        while time.time() < until and self._thread.is_alive():
            if self._server.started:
                return True
            time.sleep(0.05)
        return False

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(12)

    @property
    def alive(self) -> bool:
        return self._thread.is_alive()

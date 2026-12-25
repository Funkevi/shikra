"""The door for your phone: the same work, over your own network, encrypted, and only for a phone you paired.

The computer makes its own certificate, and the phone remembers that one certificate and trusts no other. Pairing shows a code
once: both sides prove that they know it together with the certificate they see, so nobody in between can pose as either.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import os
import secrets
import socket
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import __version__, api, config
from .api import no
from .textutil import now_iso

PORT = int(os.environ.get("SHIKRA_PHONE_PORT") or config.PORT + 1)
BIND = os.environ.get("SHIKRA_PHONE_BIND") or "0.0.0.0"  # all your networks; 127.0.0.1 keeps it on this computer, for tests and emulators
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # none that look alike
LASTS = 600  # seconds a pairing code is good for
_folder = config.DATA / "phone"
_pairing: dict[str, Any] = {}
_door: dict[str, Any] = {"server": None, "thread": None, "problem": ""}


# ------------------------------------------------------------------ the certificate
def certificate() -> tuple[Path, Path, str]:
    """The certificate, its key and its fingerprint. Made once, for this computer."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    cert_file, key_file = _folder / "cert.pem", _folder / "key.pem"
    if not cert_file.is_file() or not key_file.is_file():
        _folder.mkdir(parents=True, exist_ok=True)
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Shikra on this computer")])
        now = datetime.now(timezone.utc)
        cert = (
            x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=3650)).add_extension(x509.SubjectAlternativeName([x509.DNSName("shikra.local")]), critical=False).sign(key, hashes.SHA256())
        )  # fmt: skip
        key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    cert = x509.load_pem_x509_certificate(cert_file.read_bytes())
    return cert_file, key_file, hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()


def addresses() -> list[str]:
    """This computer's addresses on your own networks, the likeliest first."""
    found: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # nothing is sent: it only asks which way out would be taken
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        found += [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    return [a for a in dict.fromkeys(found) if ipaddress.ip_address(a).is_private and not a.startswith(("127.", "169.254."))]


# ------------------------------------------------------------------ paired phones
def _devices() -> list[dict[str, Any]]:
    return config.read_json(_folder / "devices.json", [])


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def known(token: str) -> dict[str, Any] | None:
    mark = _hash(token)
    return next((d for d in _devices() if hmac.compare_digest(d["token"], mark)), None)


def _stretch(code: str, salt: bytes) -> bytes:
    return hashlib.scrypt(code.replace("-", "").upper().encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


def _proof(key: bytes, who: str, nonce: str, fingerprint: str) -> str:
    return hmac.new(key, f"{who}|{nonce}|{fingerprint}".encode(), hashlib.sha256).hexdigest()


def new_code() -> dict[str, Any]:
    """A code for one phone, good for ten minutes and five tries."""
    code = "".join(secrets.choice(LETTERS) for _ in range(12))
    salt = secrets.token_bytes(16)
    _pairing.clear()
    _pairing.update(key=_stretch(code, salt), salt=salt.hex(), until=time.time() + LASTS, tries=0)
    _, _, mark = certificate()
    at = addresses()
    shown = "-".join(code[i : i + 4] for i in range(0, 12, 4))
    return {"code": shown, "address": at[0] if at else "", "port": PORT, "seconds": LASTS, "link": f"shikra://pair?a={','.join(at[:3])}&p={PORT}&c={code}&f={mark}"}


def picture(text: str) -> str:
    """A QR code as an SVG."""
    import io

    import segno

    out = io.BytesIO()
    segno.make(text, error="m").save(out, kind="svg", border=2, omitsize=True, xmldecl=False, svgns=True, dark="#12285c", light="#ffffff")
    return out.getvalue().decode()


# ------------------------------------------------------------------ the server the phone talks to
class Hello(BaseModel):
    nonce: str


class Pair(BaseModel):
    nonce: str
    proof: str
    name: str = "Phone"


def make() -> FastAPI:
    app = FastAPI(title="Shikra for your phone", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def door(request: Request, call_next):
        if request.url.path.startswith("/api"):
            given = request.headers.get("authorization", "")
            if not given.startswith("Bearer ") or not known(given[7:]):
                return JSONResponse({"detail": "This phone is not paired with Shikra."}, 401)
        answer = await call_next(request)
        answer.headers["Cache-Control"] = "no-store"
        return answer

    @app.get("/hello")
    def hello() -> dict[str, Any]:
        return {"app": "shikra", "version": __version__, "pairing": bool(_pairing) and time.time() < _pairing["until"], "salt": _pairing.get("salt", "")}

    @app.post("/pair")
    def pair(body: Pair) -> dict[str, Any]:
        if not _pairing or time.time() > _pairing["until"]:
            raise no("Ask Shikra on your computer for a new code.", 403)
        _pairing["tries"] += 1
        if _pairing["tries"] > 5:
            _pairing.clear()
            raise no("Too many wrong codes. Ask Shikra on your computer for a new one.", 403)
        _, _, mark = certificate()
        if not (16 <= len(body.nonce) <= 128) or not hmac.compare_digest(body.proof, _proof(_pairing["key"], "phone", body.nonce, mark)):
            raise no("That code is not right.", 403)
        mine = _proof(_pairing["key"], "computer", body.nonce, mark)
        _pairing.clear()
        token = secrets.token_urlsafe(32)
        config.write_json(_folder / "devices.json", [*_devices(), {"id": secrets.token_hex(4), "name": body.name[:60], "token": _hash(token), "at": now_iso()}])
        return {"token": token, "proof": mine, "computer": socket.gethostname(), "fingerprint": mark}

    @app.get("/api/where")
    def where() -> dict[str, Any]:
        """Where else this computer can be found, for the next time."""
        return {"computer": socket.gethostname(), "addresses": addresses(), "port": PORT}

    @app.post("/unpair")
    def leave(request: Request) -> dict[str, Any]:
        """The phone takes itself off the list."""
        device = known(request.headers.get("authorization", "")[7:])
        if not device:
            raise no("This phone is not paired with Shikra.", 401)
        config.write_json(_folder / "devices.json", [d for d in _devices() if d["id"] != device["id"]])
        return {"ok": True}

    api.catch(app)
    app.include_router(api.phone)
    return app


def open_door() -> bool:
    """Starts listening for your phone. Windows asks once whether to allow it."""
    import uvicorn

    if _door["thread"] and _door["thread"].is_alive():
        return True
    cert, key, _ = certificate()
    server = uvicorn.Server(uvicorn.Config(make(), host=BIND, port=PORT, ssl_certfile=str(cert), ssl_keyfile=str(key), timeout_keep_alive=60, log_level="warning", access_log=False))
    thread = threading.Thread(target=server.run, name="shikra-phone", daemon=True)
    _door.update(server=server, thread=thread, problem="")
    thread.start()
    for _ in range(100):
        if server.started:
            return True
        if not thread.is_alive():
            break
        time.sleep(0.05)
    _door["problem"] = f"Port {PORT} is taken by another program."
    return False


def close_door() -> None:
    if _door["server"]:
        _door["server"].should_exit = True
        _door["thread"].join(8)
        _door.update(server=None, thread=None)


# ------------------------------------------------------------------ what the panel asks
class Switch(BaseModel):
    on: bool


@api.route("GET", "/phone")
def how() -> dict[str, Any]:
    return {"on": bool(_door["thread"] and _door["thread"].is_alive()), "problem": _door["problem"], "addresses": addresses(), "port": PORT, "devices": [{k: d[k] for k in ("id", "name", "at")} for d in _devices()]}


@api.route("POST", "/phone")
def switch(body: Switch) -> dict[str, Any]:
    if body.on:
        open_door()
    else:
        close_door()
    config.update_settings({"phone": {"on": body.on}})
    return how()


@api.route("POST", "/phone/code")
def code() -> dict[str, Any]:
    if not (_door["thread"] and _door["thread"].is_alive()):
        raise no("Switch the phone link on first.")
    made = new_code()
    return {**made, "picture": picture(made["link"])}


@api.route("DELETE", "/phone/{device}")
def unpair(device: str) -> dict[str, Any]:
    config.write_json(_folder / "devices.json", [d for d in _devices() if d["id"] != device])
    return how()

"""Pairing a phone, over the real encrypted link, on this computer alone."""
import hashlib
import hmac
import os
import re
import socket
import ssl

import httpx
import pytest

from shikra import link


@pytest.fixture(scope="module")
def door(folder):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        link.PORT, link.BIND = s.getsockname()[1], "127.0.0.1"
    assert link.open_door(), link._door["problem"]
    yield f"https://127.0.0.1:{link.PORT}"
    link.close_door()


@pytest.fixture
def phone(door):
    with httpx.Client(base_url=door, verify=False, timeout=20) as client:  # the phone compares the certificate itself, as below
        yield client


def seen(port):
    """The fingerprint of the certificate the computer shows."""
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(ssl.get_server_certificate(("127.0.0.1", port)))).hexdigest()


def pair(phone, code, mark, name="Test phone"):
    """What the app does."""
    salt = bytes.fromhex(phone.get("/hello").json()["salt"] or "00" * 16)
    key = hashlib.scrypt(code.replace("-", "").upper().encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    nonce = os.urandom(16).hex()
    sign = lambda who: hmac.new(key, f"{who}|{nonce}|{mark}".encode(), hashlib.sha256).hexdigest()  # noqa: E731
    return phone.post("/pair", json={"nonce": nonce, "proof": sign("phone"), "name": name}), sign("computer")


def test_pairing_and_unpairing(phone):
    made = link.new_code()
    mark = re.search(r"f=([0-9a-f]{64})", made["link"]).group(1)
    assert seen(link.PORT) == mark
    assert phone.get("/api/state").status_code == 401
    said, proof = pair(phone, made["code"].lower(), mark)
    assert said.status_code == 200 and said.json()["proof"] == proof  # the computer knows the code too
    key = {"Authorization": f"Bearer {said.json()['token']}"}
    assert phone.get("/api/state", headers=key).status_code == 200
    assert phone.get("/api/state", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    kept = link._devices()[-1]
    assert kept["name"] == "Test phone" and said.json()["token"] not in str(kept)  # only its hash is kept
    link.unpair(kept["id"])
    assert phone.get("/api/state", headers=key).status_code == 401


def test_a_phone_learns_other_addresses_and_can_leave(phone):
    said, _ = pair(phone, (made := link.new_code())["code"], re.search(r"f=([0-9a-f]{64})", made["link"]).group(1))
    key = {"Authorization": f"Bearer {said.json()['token']}"}
    assert phone.get("/api/where").status_code == 401  # not for everybody on the network
    at = phone.get("/api/where", headers=key).json()
    assert at["port"] == link.PORT and at["addresses"] == link.addresses() and at["computer"]
    assert set(phone.get("/hello").json()) == {"app", "version", "pairing", "salt"}  # strangers hear no name and no address
    assert phone.post("/unpair", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    before = len(link._devices())
    assert phone.post("/unpair", headers=key).status_code == 200
    assert len(link._devices()) == before - 1 and phone.get("/api/state", headers=key).status_code == 401


def test_a_code_works_once(phone):
    made = link.new_code()
    mark = link.certificate()[2]
    assert pair(phone, made["code"], mark)[0].status_code == 200
    assert pair(phone, made["code"], mark)[0].status_code == 403


def test_five_wrong_codes_end_it(phone):
    made = link.new_code()
    mark = link.certificate()[2]
    assert [pair(phone, "AAAA-AAAA-AAAA", mark)[0].status_code for _ in range(5)] == [403] * 5
    assert pair(phone, made["code"], mark)[0].status_code == 403  # even the right one, now


def test_another_certificate_is_noticed(phone):
    """Someone in between shows a certificate of their own: the proofs no longer agree."""
    made = link.new_code()
    assert pair(phone, made["code"], "ab" * 32)[0].status_code == 403


def test_an_old_code_is_refused(phone, monkeypatch):
    made = link.new_code()
    link._pairing["until"] = 0
    assert pair(phone, made["code"], link.certificate()[2])[0].status_code == 403


def test_the_phone_cannot_reach_what_is_the_computers(phone):
    made = link.new_code()
    key = {"Authorization": f"Bearer {pair(phone, made['code'], link.certificate()[2])[0].json()['token']}"}
    for path in ("/api/settings", "/api/profile", "/api/keys", "/api/phone", "/api/github"):
        assert phone.get(path, headers=key).status_code == 404, path


def test_the_picture_is_a_code(folder):
    assert link.picture("shikra://pair?c=X").startswith("<svg") and "script" not in link.picture("shikra://pair?c=X")

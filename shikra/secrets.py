"""API keys, kept in the system's own credential store (Windows Credential Manager) and never in a file here."""
from __future__ import annotations

import os

SERVICE = "shikra"
NAMES = {"anthropic", "adzuna_id", "adzuna_key", "rapidapi"}


def get(name: str) -> str:
    if name not in NAMES:
        raise ValueError(name)
    if name == "anthropic" and os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"]
    try:
        import keyring

        return keyring.get_password(SERVICE, name) or ""
    except Exception:  # noqa: BLE001  no store on this system: the same as no key
        return ""


def put(name: str, value: str) -> None:
    if name not in NAMES:
        raise ValueError(name)
    import keyring

    if value:
        keyring.set_password(SERVICE, name, value.strip())
    elif keyring.get_password(SERVICE, name):
        keyring.delete_password(SERVICE, name)

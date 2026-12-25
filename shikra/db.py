"""SQLite storage: jobs, applications, remembered answers and small state."""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from . import config

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,            -- hash of the posting's address, without tracking parts
    url TEXT NOT NULL,
    site TEXT NOT NULL,             -- greenhouse | lever | ashby | workday | ... | other
    source TEXT NOT NULL,           -- which source found it first
    company TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    region TEXT NOT NULL DEFAULT '', -- India | Remote
    roles TEXT NOT NULL DEFAULT '[]',
    level TEXT NOT NULL DEFAULT 'Not stated',
    min_years INTEGER,
    posted_at TEXT,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    read_state TEXT NOT NULL DEFAULT 'title', -- title | read | closed | unreadable
    read_at TEXT,
    skills TEXT NOT NULL DEFAULT '{}',  -- name -> weight, from the description
    score INTEGER,
    verdict TEXT NOT NULL DEFAULT '',   -- strong | good | stretch | skip
    fit TEXT NOT NULL DEFAULT '{}',     -- the score's parts, reasons and warnings
    status TEXT NOT NULL DEFAULT 'new', -- new | saved | hidden | applied | interview | offer | rejected
    notes TEXT NOT NULL DEFAULT '',
    form TEXT,                          -- the application's questions, when the site publishes them
    form_at TEXT,
    origin TEXT NOT NULL DEFAULT '',    -- the index file it came from, where its text can be read if its site cannot
    dupe_key TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS jobs_dupe ON jobs(dupe_key);
CREATE INDEX IF NOT EXISTS jobs_score ON jobs(status, score);

CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    state TEXT NOT NULL,        -- prepared | filled | submitted | unconfirmed | stopped | practice
    why TEXT NOT NULL DEFAULT '',
    cv TEXT NOT NULL DEFAULT '{}',      -- the CV sent: file, projects, bullets
    answers TEXT NOT NULL DEFAULT '[]', -- what was written in each field
    letter TEXT NOT NULL DEFAULT '',
    evidence TEXT NOT NULL DEFAULT '{}',-- the page's own words, its address and a screenshot
    submitted_at TEXT
);
CREATE INDEX IF NOT EXISTS applications_job ON applications(job_id);

CREATE TABLE IF NOT EXISTS answers (
    key TEXT NOT NULL,          -- the question, simplified
    company TEXT NOT NULL DEFAULT '', -- empty: good for any company
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    state TEXT NOT NULL,        -- yours | draft
    updated_at TEXT NOT NULL,
    PRIMARY KEY (key, company)
);

CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

WRITTEN: Counter[str] = Counter()  # how often this program changed each table, always after the change. The times in them are whole seconds, too coarse to tell
JSON_COLUMNS = {"roles", "skills", "fit", "form", "cv", "answers", "evidence"}


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """One writer at a time, committed when the block ends and undone when it fails."""
    with _lock:
        config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(config.DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()


def init() -> None:
    with connect() as conn:
        for table, columns in _columns().items():  # a database of an older version gains what is new
            have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            for name, rest in columns.items():
                if have and name not in have:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {rest}")
        conn.executescript(SCHEMA)


def _columns() -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for table, body in re.findall(r"CREATE TABLE IF NOT EXISTS (\w+) \((.*?)\n\);", SCHEMA, re.S):
        lines = [re.sub(r"\s*--.*", "", line).strip().rstrip(",") for line in body.split("\n")]
        out[table] = {line.split()[0]: line.split(maxsplit=1)[1] for line in lines if line and line.split()[0].islower()}
    return out


def row(record: sqlite3.Row | None) -> dict[str, Any] | None:
    if record is None:
        return None
    out = dict(record)
    for key in JSON_COLUMNS & out.keys():
        if isinstance(out[key], str):
            out[key] = json.loads(out[key])
    return out


def query(sql: str, args: Any = ()) -> list[dict[str, Any]]:
    with connect() as conn:
        return [row(r) for r in conn.execute(sql, args).fetchall()]


def one(sql: str, args: Any = ()) -> dict[str, Any] | None:
    with connect() as conn:
        return row(conn.execute(sql, args).fetchone())


def execute(sql: str, args: Any = ()) -> int:
    with connect() as conn:
        done = conn.execute(sql, args)
        return done.lastrowid if sql.lstrip()[:6].upper() == "INSERT" else done.rowcount


def _pack(values: dict[str, Any]) -> dict[str, Any]:
    return {k: json.dumps(v, ensure_ascii=False) if k in JSON_COLUMNS and v is not None else v for k, v in values.items()}


def update(table: str, key: Any, values: dict[str, Any]) -> None:
    if table not in ("jobs", "applications"):
        raise ValueError(table)
    values = _pack(values)
    execute(f"UPDATE {table} SET {', '.join(f'{k}=:{k}' for k in values)} WHERE id=:_id", {**values, "_id": key})
    WRITTEN[table] += 1


def insert(table: str, values: dict[str, Any]) -> int:
    if table not in ("jobs", "applications"):
        raise ValueError(table)
    values = _pack(values)
    made = execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join(':' + k for k in values)})", values)
    WRITTEN[table] += 1
    return made


def get(key: str, default: Any = None) -> Any:
    found = one("SELECT value FROM kv WHERE key=?", (key,))
    return json.loads(found["value"]) if found else default


def put(key: str, value: Any) -> None:
    execute(
        "INSERT INTO kv(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value, ensure_ascii=False)),
    )

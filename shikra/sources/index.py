"""The big index: about five million live postings, merged from public sources by the AIHawk project (MIT).

AIHawk downloads the whole of it, gigabytes, and searches it on your disk. Here only the short columns are read over the
network (title, company, place, date, address: about 1.7 MB of each 30 MB file), filtered to your country and remote, and
the text of the few that fit is read at the employer's own page, which also says whether the job is still open.

After the first run only what changed since the last one is read.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import duckdb

from .. import config, db, filters
from ..textutil import company_name, to_iso
from .base import Found

MANIFEST = "https://huggingface.co/datasets/feder-cr/jobs/resolve/main/library/manifest.json"
COLUMNS = "url, title, company, location, country, posted_at"
AT_ONCE = 8
_one = threading.Lock()


def manifest() -> dict:
    with urllib.request.urlopen(urllib.request.Request(MANIFEST, headers={"User-Agent": "shikra"}), timeout=60) as answer:
        return json.load(answer)


def _connection() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    folder = (config.CACHE_DIR / "duckdb").as_posix()
    con.execute(f"SET extension_directory='{folder}'")
    con.execute(f"SET temp_directory='{config.TMP_DIR.as_posix()}'")
    con.execute("SET threads=2")
    return con


def _ready() -> None:
    """Fetches the part of DuckDB that reads over the network, 50 MB, the first time ever. This comes before several files are
    read at once: Windows lets only one of them put it into the folder."""
    with _one, _connection() as con:
        for wait in (0, 1, 3):
            try:
                con.execute("LOAD httpfs")
                return
            except duckdb.Error:
                time.sleep(wait)
            try:
                con.execute("INSTALL httpfs")
            except duckdb.Error:
                pass  # another Shikra may have been quicker: look again
        con.execute("LOAD httpfs")


def _where(country: str, remote: bool) -> str:
    codes, names = filters.country_rule(country)
    listed = ", ".join(f"'{code}'" for code in codes)
    clauses = [f"upper(coalesce(country,'')) IN ({listed})", f"regexp_matches(coalesce(location,''), '(?i){names.pattern}')"]
    if remote:
        clauses.append("(coalesce(country,'')='' AND regexp_matches(coalesce(location,''), '(?i)remote|anywhere|worldwide|global|apac|asia'))")
    return "(" + " OR ".join(clauses) + ")"


def _read(url: str, where: str) -> list[tuple]:
    last: Exception | None = None
    for attempt in range(3):
        try:
            with _connection() as con:
                con.execute("LOAD httpfs")
                return con.execute(f"SELECT {COLUMNS} FROM read_parquet('{url}') WHERE {where}").fetchall()
        except duckdb.Error as error:
            last = error
            time.sleep(1 + 2 * attempt)
    raise RuntimeError(f"{url.rsplit('/', 1)[-1]}: {str(last)[:160]}")


def _plan(m: dict, days: int, full: bool) -> tuple[list[tuple[str, str]], str]:
    """The files to read and why: the changes since the last run when they can be followed, else every file new enough."""
    at = None if full else db.get("index_at")
    if at == m["build"]:
        return [], "nothing new since the last run"
    deltas = m.get("deltas", [])
    start = next((i for i, d in enumerate(deltas) if d["after"] == at), None) if at else None
    if start is not None:
        return [(d["url"], "op = 'add'") for d in deltas[start:]], "changes since the last run"
    since = (datetime.now(timezone.utc) - timedelta(days=days)).replace(tzinfo=None).isoformat()
    chunks = [c for c in m["chunks"] if not c.get("newest") or c["newest"] >= since]
    return [(f"{m['base_url']}/{c['name']}", "true") for c in chunks], f"the last {days} days"


def fetch(keep: Callable[[Found], bool], country: str, remote: bool, days: int, full: bool = False, progress: Callable[[int, int], None] = lambda done, of: None) -> tuple[list[Found], dict]:
    """The postings worth a look, and how it went. Titles are checked here, so only a few thousand of millions come back."""
    m = manifest()
    files, why = _plan(m, days, full)
    where = _where(country, remote)
    oldest = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    out: list[Found] = []
    errors: list[str] = []
    seen = done = 0
    try:
        if files:
            _ready()
    except duckdb.Error as error:
        raise RuntimeError(f"What reads the index could not be fetched: {str(error)[:160]}") from None

    def one(file: tuple[str, str]) -> list[tuple]:
        return _read(file[0], f"{file[1]} AND {where}")

    with ThreadPoolExecutor(AT_ONCE) as pool:
        jobs = [pool.submit(one, f) for f in files]
        for job, (file, _) in zip(jobs, files):
            try:
                rows = job.result()
            except RuntimeError as error:
                errors.append(str(error))
                rows = []
            seen += len(rows)
            done += 1
            progress(done, len(files))
            for url, title, company, location, code, posted in rows:
                when = to_iso(posted)
                if when and when < oldest:
                    continue
                if not url or not re.match(r"https?://", url, re.I):
                    continue
                item = Found("Index", url, title or "", _name(company or "", url), location or "", code or None, None, "", when, origin=file)
                if keep(item):
                    out.append(item)
    if not errors:
        db.put("index_at", m["build"])
    return out, {"read": seen, "files": len(files), "why": why, "built_at": m.get("built_at"), "total": m.get("rows_out"), "errors": errors}


def descriptions(wanted: dict[str, list[str]], files: int = 14) -> dict[str, str]:
    """The text of postings whose own site turns programs away, from the index: {file: [addresses]} in, {address: text} out.

    Reading one text brings a few megabytes of others with it, so the files with the most wanted postings come first.
    """
    out: dict[str, str] = {}
    if not wanted:
        return out
    try:
        _ready()
    except duckdb.Error:
        return out

    def one(file: str, urls: list[str]) -> dict[str, str]:
        try:
            with _connection() as con:
                con.execute("LOAD httpfs")
                marks = ", ".join("?" * len(urls))
                return {u: d or "" for u, d in con.execute(f"SELECT url, description FROM read_parquet('{file}') WHERE url IN ({marks})", urls).fetchall()}
        except duckdb.Error:
            return {}

    chosen = sorted(wanted.items(), key=lambda x: -len(x[1]))[:files]
    with ThreadPoolExecutor(5) as pool:
        for part in pool.map(lambda x: one(*x), chosen):
            out.update(part)
    return out


def _name(company: str, url: str) -> str:
    """Workday rows carry 'tenant/wd1/site' for a name: the tenant is the readable part."""
    if re.match(r"^[\w.-]+/wd\d+/", company):
        company = company.split("/")[0].lower()
    return company_name(company)

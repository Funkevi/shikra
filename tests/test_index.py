"""Reading the big index, without the network: DuckDB is a stand-in that behaves as it does on Windows."""
import threading
import time

import duckdb
import pytest

from shikra import db, sync
from shikra.sources import index

FILES = {"build": "today", "base_url": "https://index.test", "chunks": [{"name": f"part_{n}.parquet"} for n in range(12)]}


class Duck:
    """Its add-on for the network has to be fetched once, and two that fetch it at the same moment are in each other's way."""

    def __init__(self, blocked=False):
        self.there, self.busy, self.fetched, self.blocked = threading.Event(), threading.Lock(), 0, blocked

    def connect(self):
        return self

    __enter__ = connect

    def __exit__(self, *_):
        pass

    def execute(self, sql, args=None):
        self.rows = []
        if sql == "INSTALL httpfs":
            if self.blocked or not self.busy.acquire(blocking=False):
                raise duckdb.IOException("Could not move file")
            time.sleep(0.05)
            self.fetched += 1
            self.there.set()
            self.busy.release()
        elif not self.there.is_set() and (sql == "LOAD httpfs" or "read_parquet" in sql):
            raise duckdb.IOException("httpfs is not installed")
        return self

    def fetchall(self):
        return [("https://jobs.lever.co/acme/1", "Software Engineer", "Acme", "Pune, India", "IN", None)]


@pytest.fixture
def quiet(folder, monkeypatch):
    before = db.get("index_at")
    db.put("index_at", None)
    monkeypatch.setattr(index, "manifest", lambda: FILES)
    monkeypatch.setattr(index.time, "sleep", lambda s, real=time.sleep: real(min(s, 0.05)))
    yield monkeypatch
    db.put("index_at", before)


def test_the_first_search_ever_reads_every_file(quiet):
    duck = Duck()
    quiet.setattr(index.duckdb, "connect", duck.connect)
    found, how = index.fetch(lambda job: True, "India", True, 14)
    assert (len(found), how["files"], how["errors"], duck.fetched) == (12, 12, [], 1)
    assert index.fetch(lambda job: True, "India", True, 14)[1]["why"] == "nothing new since the last run"


def test_a_blocked_download_is_said_once_and_soon(quiet):
    quiet.setattr(index.duckdb, "connect", Duck(blocked=True).connect)
    with pytest.raises(RuntimeError, match="could not be fetched"):
        index.fetch(lambda job: True, "India", True, 14)
    assert db.get("index_at") is None, "the next search starts from the beginning"
    assert index.descriptions({"https://index.test/part_1.parquet": ["https://jobs.lever.co/acme/1"]}) == {}


def test_a_search_without_the_index_says_so():
    ran = lambda **index: sync.missed({"sources": [{"source": "Lever", "errors": ["one board is gone"]}, {"source": "Index", "errors": [], **index}]})  # noqa: E731
    assert "could not read" in ran(errors=["What reads the index could not be fetched"]) and "could not read" in ran(errors=["a", "b"], part=False)
    assert "only part of" in ran(errors=["part_3.parquet: timed out"], part=True)
    assert ran() == ran(part=True) == sync.missed({}) == ""

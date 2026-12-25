"""Tries Shikra on real application forms as a made-up person, and counts what came of it. Nothing is sent: once the form has loaded,
every form post, upload, socket and address with one of the made-up details in it is stopped before it leaves the browser.

    python tools/practice.py https://jobs.lever.co/... https://apply.workable.com/j/...
    python tools/practice.py --unseen 3 --seed 11              three postings of each hiring system, drawn from your own job list
    python tools/practice.py --list urls.txt --out docs/practice.json

"had" counts the boxes there was an answer for, "in" those that held it at the end. "yours" are the required ones only you can answer.
"""
import argparse
import asyncio
import collections
import json
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def one_share(urls: list[str]) -> None:
    """Runs in a process of its own, with a data folder of its own. Says one line of JSON for each posting."""
    from tests import conftest as made  # sets the folder before anything of Shikra is read

    from playwright.sync_api import Error, sync_playwright

    from shikra import config, db, filters, prepare
    from shikra.apply import run
    from shikra.sources.base import job_id, site_of
    from shikra.textutil import now_iso

    config.make_folders()
    shutil.copytree(made.HERE / "fixtures" / "cv", made.DATA / "my-cv")
    config.write_json(config.SETTINGS_FILE, {"cv": {"sources": [str(made.DATA / "my-cv" / "main.tex")]}})
    config.write_json(config.GITHUB_FILE, json.loads((made.HERE / "fixtures" / "github.json").read_text(encoding="utf-8")))
    config.write_json(config.PROFILE_FILE, made.ME)
    db.init()
    ready = []
    for url in urls:
        began, key, site = time.time(), job_id(url), site_of(url)
        said = {"url": url, "site": site, "outcome": "", "boxes": 0, "had": 0, "in": 0, "required": 0, "required_in": 0, "yours": 0, "missed": []}
        db.insert("jobs", {"id": key, "url": url, "site": site, "source": "practice", "title": "Software Engineer", "location": "Bengaluru, India", "region": "India", "first_seen": now_iso(), "last_seen": now_iso()})
        try:
            found = asyncio.run(prepare._read(db.one("SELECT * FROM jobs WHERE id=?", (key,))))
            place = {"location": found.location, "region": filters.region(found.location, None, found.remote) or ""} if found.location else {}
            db.update("jobs", key, {"title": found.title or "Software Engineer", "company": found.company or "", **place})
            ready.append((prepare.prepare(key), said, time.time() - began))
        except prepare.NotPossible as why:
            print(json.dumps(said | {"outcome": str(why)}, ensure_ascii=False), flush=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        for application, said, took in ready:
            began = time.time() - took
            try:
                app = run.Application(application, "practice")
                app.complete(lambda: browser.new_context(service_workers="block", viewport={"width": 1200, "height": 1000}))
                rows = app.filled
                had = [r for r in rows if r["value"] not in ("", None, []) and r["state"] not in ("needs", "skip", "consent")]
                said |= {"outcome": "filled", "boxes": len(rows), "had": len(had), "in": sum(r["in"] for r in had), "required": sum(r["required"] for r in rows), "required_in": sum(r["required"] and r["in"] for r in rows),
                         "yours": sum(r["required"] and r["state"] in ("needs", "consent", "skip") for r in rows), "missed": [f"{r['label'][:80]}: {r['note']}" for r in had if not r["in"]]}  # fmt: skip
            except run.Stop as why:
                said["outcome"] = str(why).split(". ")[0].rstrip(".") + "."
            except Error as why:
                said["outcome"] = f"The page stopped answering: {str(why).splitlines()[0][:120]}"
            for context in browser.contexts:
                context.close()
            print(json.dumps(said | {"seconds": round(time.time() - began, 1)}, ensure_ascii=False), flush=True)
        browser.close()
    shutil.rmtree(made.DATA, ignore_errors=True)


def draw(jobs: Path, each: int, seed: int) -> list[str]:
    """Postings that fit you, `each` of every hiring system and no two of one employer."""
    with sqlite3.connect(f"file:{jobs.as_posix()}?mode=ro", uri=True) as conn:
        rows = conn.execute("SELECT site, url, company FROM jobs WHERE score>=50 AND read_state<>'closed' ORDER BY id").fetchall()
    random.Random(seed).shuffle(rows)
    took: dict[str, dict[str, str]] = collections.defaultdict(dict)
    for site, url, company in rows:
        if len(took[site]) < each:
            took[site].setdefault(company or url, url)
    return [url for of_site in took.values() for url in of_site.values()]


def spread(urls: list[str]) -> list[str]:
    """The same addresses in an order that asks no hiring system many times in a row."""
    from shikra.sources.base import site_of

    of: dict[str, list[str]] = collections.defaultdict(list)
    for url in urls:
        of[site_of(url)].append(url)
    return [url for _, url in sorted(((k + 0.5) / len(some), url) for some in of.values() for k, url in enumerate(some))]


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("urls", nargs="*")
    ask.add_argument("--list", type=Path, help="a file with one address on each line")
    ask.add_argument("--unseen", type=int, default=0, metavar="N", help="draw N postings of each hiring system from your job list")
    ask.add_argument("--seed", type=int, default=1)
    ask.add_argument("--jobs", type=Path, default=ROOT / "data" / "shikra.db")
    ask.add_argument("--shares", type=int, default=4, help="how many browsers at the same time")
    ask.add_argument("--out", type=Path, help="write what came of it here, as JSON and without the addresses")
    ask.add_argument("--share", action="store_true", help=argparse.SUPPRESS)
    said = ask.parse_args()
    if said.share:
        return one_share(said.urls)
    urls = said.urls + (said.list.read_text(encoding="utf-8").split() if said.list else []) + (draw(said.jobs, said.unseen, said.seed) if said.unseen else [])
    urls = spread([u for u in dict.fromkeys(urls) if u.startswith("http")])
    env = {**os.environ, "PYTHONUTF8": "1"}
    shares = [subprocess.Popen([sys.executable, __file__, "--share", *urls[k :: said.shares]], stdout=subprocess.PIPE, text=True, encoding="utf-8", env=env) for k in range(min(said.shares, len(urls)))]
    done = [json.loads(line) for share in shares for line in share.communicate()[0].splitlines() if line.startswith("{")]
    for r in sorted(done, key=lambda r: (r["site"], r["url"])):
        print(f"{r['site']:<14}{r['in']:>3} of {r['had']:<3} answers in, {r['yours']:>2} of {r['required']:<2} required are yours  {'; '.join(r['missed'])}  {r['url']}" if r["outcome"] == "filled" else f"{r['site']:<14}{r['outcome']}  {r['url']}")
    opened = [r for r in done if r["outcome"] == "filled"]
    total = {k: sum(r[k] for r in opened) for k in ("boxes", "had", "in", "required", "required_in", "yours")}
    print(f"\n{len(opened)} of {len(done)} postings opened a form. {total['in']} of {total['had']} answers went in. {total['yours']} of {total['required']} required questions wait for the applicant.")
    if said.out:
        said.out.parent.mkdir(parents=True, exist_ok=True)
        said.out.write_text(json.dumps({"date": time.strftime("%Y-%m-%d"), "postings": len(done), "forms": len(opened), **total, "runs": [{k: v for k, v in r.items() if k != "url"} for r in sorted(done, key=lambda r: r["site"])]}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

"""Makes a data folder for a made-up applicant, so that Shikra can be shown and tried without anyone's real details.

    python tools/demo/make.py D:/shikra-demo --github Funkevi [--jobs data/shikra.db]

The applicant is invented. The GitHub projects are the real public ones of the user you name, and the jobs are real postings: from a
search, or copied from a database you already have. Start it with SHIKRA_DATA set to the folder.
"""
import argparse
import os
import shutil
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ask.add_argument("folder", type=Path)
ask.add_argument("--github", default="Funkevi")
ask.add_argument("--jobs", type=Path, help="a shikra.db to copy the postings from, and nothing else")
said = ask.parse_args()
os.environ["SHIKRA_DATA"] = str(said.folder.resolve())

from shikra import config, db, github, profile, sync  # noqa: E402

ME = {
    "city": "Bengaluru", "state": "Karnataka", "country": "India", "pincode": "560001", "study_start": "2023-08", "cgpa": "8.1", "cgpa_scale": "10", "total_years": "0", "citizenship": "Indian", "work_countries": "India", "intern_start": "2027-01-04",
    "fulltime_start": "2027-06-15", "notice_days": "0", "relocate": "Yes", "office": "Yes", "shifts": "No", "travel": "Yes", "current_ctc": "0", "expected_ctc": "8", "expected_stipend": "30000", "over_18": "Yes", "english": "Fluent",
    "relatives": "No", "noncompete": "No", "convicted": "No", "government": "No",
}  # fmt: skip


config.make_folders()
config.DEMO_MARK.write_text("The applicant in this folder is made up. Shikra sends nothing from here, whatever is clicked.\n", encoding="utf-8")
shutil.copytree(HERE / "cv", config.DATA / "my-cv", dirs_exist_ok=True)
config.update_settings({"cv": {"sources": [str(config.DATA / "my-cv" / "main.tex")]}, "github": {"user": said.github, "include_private": False}})
db.init()
profile.save(ME)
if not config.GITHUB_FILE.exists():
    print("Reading the public projects of", said.github, flush=True)
    print(github.sync()["total"], "projects read")
kept = config.read_json(config.GITHUB_FILE, {})
kept["skipped"] = [s for s in kept["skipped"] if not s["why"].startswith("private")]  # names of private projects have no place in a picture
config.write_json(config.GITHUB_FILE, kept)
if said.jobs:
    # postings only: no applications, answers, notes or what was done with a job
    db.execute("DELETE FROM jobs")
    with sqlite3.connect(config.DATA / "shikra.db") as conn:
        conn.execute("ATTACH DATABASE ? AS other", (str(said.jobs.resolve()),))
        names = [r[1] for r in conn.execute("PRAGMA table_info(jobs)")]
        columns = ", ".join(n for n in names if n not in ("status", "notes"))
        conn.execute(f"INSERT INTO jobs({columns}) SELECT {columns} FROM other.jobs")
        for key in ("last_sync", "syncs"):
            conn.execute("INSERT OR REPLACE INTO kv SELECT * FROM other.kv WHERE key=?", (key,))
    print(sync.rescore(), "jobs scored for this applicant")
print(f"Ready. Set SHIKRA_DATA={config.DATA} and start Shikra.")

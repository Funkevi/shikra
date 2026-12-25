"""Every test runs in a folder of its own, with a made-up person. Nothing here is anyone's real data."""
import json
import os
import shutil
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
(HERE.parent / ".tests").mkdir(exist_ok=True)
DATA = Path(tempfile.mkdtemp(prefix="run-", dir=HERE.parent / ".tests"))  # beside the program, not in the system's own temporary folder
os.environ["SHIKRA_DATA"] = str(DATA)

import pytest  # noqa: E402

from shikra import config, db  # noqa: E402

ME = {
    "first_name": "Asha", "last_name": "Testwala", "preferred_name": "", "email": "asha@example.com", "phone": "+91 90000 00000", "city": "Bengaluru", "state": "Karnataka", "country": "India", "pincode": "560001",
    "address": "12 Test Road, Bengaluru", "linkedin": "https://linkedin.com/in/example", "github": "https://github.com/example", "school": "Example University", "degree": "Bachelor of Technology", "field": "Computer Science Engineering",
    "study_start": "2023-08", "graduation": "2027-05", "cgpa": "8.1", "cgpa_scale": "10", "total_years": "0", "current_company": "Example Telecom", "current_title": "Security Intern", "citizenship": "Indian",
    "work_countries": "India", "intern_start": "2027-01-04", "fulltime_start": "2027-06-15", "notice_days": "0", "relocate": "Yes", "office": "Yes", "shifts": "No", "travel": "Yes", "current_ctc": "0", "expected_ctc": "8",
    "expected_stipend": "30000", "over_18": "Yes", "english": "Fluent", "relatives": "No", "noncompete": "No", "convicted": "No", "government": "No",
}  # fmt: skip


@pytest.fixture(scope="session", autouse=True)
def folder():
    config.make_folders()
    shutil.copytree(HERE / "fixtures" / "cv", DATA / "my-cv", dirs_exist_ok=True)
    config.write_json(config.SETTINGS_FILE, {"cv": {"sources": [str(DATA / "my-cv" / "main.tex"), str(DATA / "my-cv" / "security" / "security.tex")]}})
    config.write_json(config.GITHUB_FILE, json.loads((HERE / "fixtures" / "github.json").read_text(encoding="utf-8")))
    db.init()
    yield DATA
    shutil.rmtree(DATA, ignore_errors=True)


@pytest.fixture
def me():
    return dict(ME)


@pytest.fixture
def job():
    return {"id": "job1", "title": "Software Engineer", "company": "Acme Software", "location": "Bengaluru, India", "region": "India", "fit": {}}


# ------------------------------------------------------------------ several parts at the same time: --part 1/3, --part 2/3, --part 3/3
def pytest_addoption(parser):
    parser.addoption("--part", default="1/1", help="run one share of the tests, such as 2/3")


def pytest_collection_modifyitems(config, items):
    part, of = map(int, config.getoption("--part").split("/"))
    items[:] = items[part - 1 :: of]

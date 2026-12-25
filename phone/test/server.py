"""The phone's door of Shikra on an empty folder, for the tests of the phone app. It reads lines: 'code' for a new code, 'again' to shut the door and open it anew."""
import json
import os
import shutil
import socket
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
folder = Path(tempfile.mkdtemp(prefix="shikra-phone-", dir=str(ROOT / ".tests") if (ROOT / ".tests").is_dir() else None))
with socket.socket() as free:
    free.bind(("127.0.0.1", 0))
    os.environ.update(SHIKRA_DATA=str(folder), SHIKRA_PHONE_PORT=str(free.getsockname()[1]), SHIKRA_PHONE_BIND="127.0.0.1")
sys.path.insert(0, str(ROOT))
import uvicorn  # noqa: E402

from shikra import config, db, link  # noqa: E402

real = uvicorn.Config
uvicorn.Config = lambda *a, **k: real(*a, **{**k, "timeout_keep_alive": 5})  # hangs up on a quiet phone after five seconds, not sixty

config.make_folders()
db.init()
link.open_door()
print(json.dumps({"mark": link.certificate()[2], "port": link.PORT}), flush=True)
for line in sys.stdin:
    if line.strip() == "again":
        link.close_door()
        link.open_door()
    print(json.dumps(link.new_code()), flush=True)
shutil.rmtree(folder, ignore_errors=True)

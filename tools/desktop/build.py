"""Builds the Windows app into dist/Shikra, and with --zip also the file for a release: python tools/desktop/build.py [--zip]"""
import os
import re
import shutil
import subprocess
import sys
import time
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
from shikra import __version__  # noqa: E402

OTHERS = """Shikra for Windows carries the libraries below. Each keeps its own licence, given here in full where the library ships it.

pystray is under the LGPLv3. Its source is at https://github.com/moses-palmer/pystray, and tools/desktop/build.py in Shikra's own
source builds this program again with a changed copy of it.
The starter in Shikra.exe is PyInstaller's, under the GPL with an exception that allows any program to be packed with it.
Playwright carries Node.js: see the licence files in _internal/playwright/driver.
WebView2 is a part of Windows. The small libraries that talk to it are Microsoft's: https://www.nuget.org/packages/Microsoft.Web.WebView2/
"""


def licences(to: Path) -> int:
    """The licence of Python and of every library that went into the build."""
    packed = "".join((ROOT / "build" / "shikra" / f"{n}-00.toc").read_text(encoding="utf-8") for n in ("PYZ", "COLLECT"))
    tops = {re.split(r"[.\\/]", name)[0] for name in re.findall(r"\(\s*'([^']+)'", packed)}
    used = sorted({d for top, dists in metadata.packages_distributions().items() if top in tops for d in dists} - {"shikra", "pyinstaller", "pyinstaller-hooks-contrib"}, key=str.lower)
    said = [OTHERS]
    for name, version, texts in [("Python", sys.version.split()[0], [Path(sys.base_prefix) / "LICENSE.txt"])] + [
        (d.metadata["Name"], d.version, [Path(str(d.locate_file(f))) for f in d.files or [] if ".dist-info" in str(f) and re.search(r"licen[sc]e|copying|notice|authors", str(f), re.I)]) for d in map(metadata.distribution, used)
    ]:
        kind = "" if name == "Python" else metadata.metadata(name).get("License-Expression") or next((c.split(" :: ")[-1] for c in metadata.metadata(name).get_all("Classifier") or [] if c.startswith("License")), "")
        said.append("\n".join(["=" * 100, f"{name} {version}" + (f", {kind}" if kind else ""), "=" * 100, *(p.read_text(encoding="utf-8", errors="replace").strip() + "\n" for p in texts if p.is_file())]))
    to.write_text("\n".join(said), encoding="utf-8")
    return len(used)


out, began = ROOT / "dist" / "Shikra", time.time()
keep = {n: (out / n).read_bytes() for n in ("data-folder.txt",) if (out / n).is_file()}
if (out / "data").exists():
    sys.exit(f"{out / 'data'} holds somebody's data. Move it away first, because the build empties this folder.")
env = {**os.environ, "PYINSTALLER_CONFIG_DIR": os.environ.get("PYINSTALLER_CONFIG_DIR", str(ROOT / "build" / "cache"))}
done = subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"), str(ROOT / "tools" / "desktop" / "shikra.spec")], cwd=ROOT, env=env)
if done.returncode:
    sys.exit(done.returncode)
for name in ("LICENSE", "NOTICE"):
    if (ROOT / name).is_file():
        shutil.copy(ROOT / name, out / name)
print(licences(out / "THIRD-PARTY-LICENSES.txt"), "libraries named in THIRD-PARTY-LICENSES.txt")
size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
print(f"{out}: {size / 1e6:.0f} MB in {time.time() - began:.0f} s")
if "--zip" in sys.argv:
    file = shutil.make_archive(str(ROOT / "dist" / f"Shikra-{__version__}-windows-x64"), "zip", out.parent, "Shikra")
    print(f"{file}: {Path(file).stat().st_size / 1e6:.0f} MB")
for name, inside in keep.items():
    (out / name).write_bytes(inside)

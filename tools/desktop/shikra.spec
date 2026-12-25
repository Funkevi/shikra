# PyInstaller: one folder with Shikra.exe (its own window) and shikra-cli.exe (search, mcp). Built by tools/desktop/build.py
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata
from PyInstaller.utils.win32.versioninfo import FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo

ROOT = Path(SPECPATH).parent.parent
scope = {}
exec((ROOT / "shikra" / "__init__.py").read_text(encoding="utf-8"), scope)
version = scope["__version__"]
four = tuple(int(x) for x in (version.split(".") + ["0"] * 4)[:4])


def about(name, words):
    strings = [StringStruct("CompanyName", "Funkevi"), StringStruct("FileDescription", words), StringStruct("FileVersion", version), StringStruct("InternalName", name), StringStruct("OriginalFilename", f"{name}.exe"), StringStruct("ProductName", "Shikra"), StringStruct("ProductVersion", version), StringStruct("LegalCopyright", "MIT licence")]
    return VSVersionInfo(ffi=FixedFileInfo(filevers=four, prodvers=four), kids=[StringFileInfo([StringTable("040904B0", strings)]), VarFileInfo([VarStruct("Translation", [1033, 1200])])])


web = ROOT / "shikra" / "web"
datas = [(str(f), str(f.parent.relative_to(ROOT))) for f in web.rglob("*") if f.is_file()]
datas += [(str(ROOT / "shikra" / n), "shikra") for n in ("companies.json", "wordings.json")] + [(str(ROOT / "shikra" / "apply" / "scan.js"), "shikra/apply")]
for package in ("mcp", "anthropic", "keyring"):
    datas += copy_metadata(package)

a = Analysis(
    [str(ROOT / "tools" / "desktop" / "entry.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=collect_submodules("shikra") + ["pystray._win32", "keyring.backends.Windows"],
    excludes=["tkinter", "unittest.mock", "pytest", "_pytest", "numpy", "pandas", "pyarrow", "matplotlib", "IPython", "setuptools", "pip", "PyInstaller", "PyQt5", "PyQt6", "PySide6", "gi"],
    noarchive=False,
)
pyz = PYZ(a.pure)
icon = str(web / "icon.ico")
window = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Shikra", icon=icon, console=False, upx=False, version=about("Shikra", "Shikra"))
line = EXE(pyz, a.scripts, [], exclude_binaries=True, name="shikra-cli", icon=icon, console=True, upx=False, version=about("shikra-cli", "Shikra for the command line"))
COLLECT(window, line, a.binaries, a.datas, name="Shikra", upx=False)

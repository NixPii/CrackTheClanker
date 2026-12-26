"""Build dist/cracktheclanker-VERSION-windows-x64.zip. On Windows:

    python -m pip install pyinstaller .
    python packaging/windows/build.py
"""
import importlib.metadata
import re
import shutil
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parent.parent
version = re.search(r'^version = "(.+)"', (root / "pyproject.toml").read_text(encoding="utf-8"), re.M)[1]
name = f"cracktheclanker-{version}-windows-x64"
build = root / "build" / "windows"

shutil.rmtree(build, ignore_errors=True)
subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level=WARN", "--workpath", build / "work",
                "--distpath", build, here / "whip.spec"], check=True)
folder = build / name
(build / "app").rename(folder)
shutil.copy(here / "README.txt", folder)
shutil.copy(root / "LICENSE", folder / "LICENSE.txt")

licenses = folder / "licenses"
licenses.mkdir()
shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", licenses / "Python.txt")
shutil.copy(here / "LGPL-3.0.txt", licenses / "Qt-LGPL-3.0.txt")
shutil.copy(here / "GPL-3.0.txt", licenses / "Qt-GPL-3.0.txt")  # the LGPL refers to it
(licenses / "versions.txt").write_text(
    f"Python {sys.version.split()[0]}\nPySide6 {importlib.metadata.version('PySide6-Essentials')}\n", encoding="utf-8")

(root / "dist").mkdir(exist_ok=True)
print(shutil.make_archive(str(root / "dist" / name), "zip", build, name))

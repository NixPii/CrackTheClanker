"""Build dist/cracktheclanker-VERSION-macos-ARCH.zip, for the kind of Mac it runs on:

    python -m pip install pyinstaller .
    python packaging/macos/build.py
"""
import importlib.metadata
import platform
import re
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parent.parent
version = re.search(r'^version = "(.+)"', (root / "pyproject.toml").read_text(encoding="utf-8"), re.M)[1]
name = f"cracktheclanker-{version}-macos-{platform.machine()}"  # arm64 or x86_64
build = root / "build" / "macos"
folder = build / name
app = folder / "CrackTheClanker.app"

shutil.rmtree(build, ignore_errors=True)
subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level=WARN", "--workpath", build / "work",
                "--distpath", folder, here / "whip.spec"], check=True)
shutil.rmtree(folder / "app")  # what the .app was made from
subprocess.run(["codesign", "--verify", "--deep", "--strict", "--verbose=2", app], check=True)
shutil.copy(here / "README.txt", folder)
shutil.copy(root / "LICENSE", folder / "LICENSE.txt")

licenses = folder / "licenses"
licenses.mkdir()
shutil.copy(Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", licenses / "Python.txt")
shutil.copy(here.parent / "windows" / "LGPL-3.0.txt", licenses / "Qt-LGPL-3.0.txt")
shutil.copy(here.parent / "windows" / "GPL-3.0.txt", licenses / "Qt-GPL-3.0.txt")  # the LGPL refers to it
(licenses / "versions.txt").write_text(
    f"Python {sys.version.split()[0]}\nPySide6 {importlib.metadata.version('PySide6-Essentials')}\n", encoding="utf-8")

(root / "dist").mkdir(exist_ok=True)
target = root / "dist" / f"{name}.zip"
target.unlink(missing_ok=True)
# Not make_archive: it would follow the symbolic links in the app, which breaks its signature.
subprocess.run(["zip", "-qry", target, name], cwd=build, check=True)
print(target)

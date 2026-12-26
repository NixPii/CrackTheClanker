# PyInstaller recipe; use packaging/macos/build.py.
import importlib.metadata
import os
import re

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as project:
    VERSION = re.search(r'^version = "(.+)"', project.read(), re.M)[1]
# Qt decides which macOS is the oldest that works.
OLDEST = re.search(r"macosx_(\d+)_(\d+)", importlib.metadata.distribution("PySide6-Essentials").read_text("WHEEL"))

a = Analysis(
    [os.path.join(SPECPATH, "..", "windows", "start.py")],
    pathex=[ROOT],
    excludes=["PyQt6", "gi", "cairo", "tkinter", "unittest", "PySide6.QtNetwork", "PySide6.QtOpenGL", "PySide6.QtSvg"],
)
# Large parts of Qt that a few lines and a tray icon don't need.
UNUSED = ("qtnetwork", "qtsvg", "qtpdf", "qtopengl", "qtquick", "qtqml", "qtvirtualkeyboard", "translations",
          "iconengines", "imageformats", "plugins/tls", "networkinformation", "platforminputcontexts", "plugins/generic")
a.binaries = [f for f in a.binaries if not any(part in f[0].lower() for part in UNUSED)]
a.datas = [f for f in a.datas if not any(part in f[0].lower() for part in UNUSED)]

program = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name="whip", console=False, upx=False)
BUNDLE(
    COLLECT(program, a.binaries, a.datas, name="app", upx=False),
    name="CrackTheClanker.app",
    icon=os.path.join(SPECPATH, "whip.icns"),
    bundle_identifier="io.github.nixpii.cracktheclanker",
    version=VERSION,
    info_plist={
        "CFBundleName": "CrackTheClanker",
        "CFBundleVersion": VERSION,
        "LSUIElement": True,  # a menu bar program: no Dock icon
        "LSMinimumSystemVersion": f"{OLDEST[1]}.{OLDEST[2]}",
        "NSHumanReadableCopyright": "MIT licensed. https://github.com/NixPii/CrackTheClanker",
    },
)

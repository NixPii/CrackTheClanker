# PyInstaller recipe; use packaging/windows/build.py.
# Two programs share one folder: whip.exe can print to a terminal, and
# CrackTheClanker.exe is for double clicking, as it opens no console window.
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
ICON = os.path.join(SPECPATH, "whip.ico")

a = Analysis(
    [os.path.join(SPECPATH, "start.py")],
    pathex=[ROOT],
    excludes=["PyQt6", "gi", "cairo", "tkinter", "unittest", "PySide6.QtNetwork", "PySide6.QtOpenGL", "PySide6.QtSvg"],
)
# Large parts of Qt that a few lines and a tray icon don't need.
UNUSED = ("opengl32sw", "qt6network", "qt6svg", "qt6pdf", "qt6opengl", "qt6quick", "qt6qml", "qt6virtualkeyboard",
          "translations", "imageformats", "tls", "networkinformation", "platforminputcontexts", "generic")
a.binaries = [f for f in a.binaries if not any(part in f[0].lower() for part in UNUSED)]
a.datas = [f for f in a.datas if "translations" not in f[0].lower()]
pyz = PYZ(a.pure)


def program(name, console):
    return EXE(pyz, a.scripts, [], exclude_binaries=True, name=name, console=console, icon=ICON, upx=False,
               contents_directory="files")


COLLECT(program("whip", True), program("CrackTheClanker", False), a.binaries, a.datas, name="app", upx=False)

"""Baut eine eigenständige Programmdatei mit PyInstaller.

    python build.py            -> dist/MHSFileManager (Linux) bzw. dist/MHSFileManager.exe (Windows)
    python build.py --dir      -> dist/MHSFileManager/ als Ordner (startet schneller)

Voraussetzung: pip install -r requirements-dev.txt
Gebaut wird immer für das laufende Betriebssystem; für Windows also unter Windows bauen.
"""
import os
import shutil
import sys
import tempfile

try:
    import PyInstaller.__main__
except ImportError:
    sys.exit("PyInstaller fehlt: pip install -r requirements-dev.txt")

ROOT = os.path.dirname(os.path.abspath(__file__))
NAME = "MHSFileManager"

# Nicht benutzte Qt-Module weglassen (macht die Datei deutlich kleiner)
EXCLUDE = ["PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtSql", "PySide6.QtTest",
           "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtPrintSupport", "PySide6.QtXml",
           "PySide6.QtDBus", "PySide6.QtConcurrent", "PySide6.QtSvg", "tkinter", "unittest"]


def _make_ico():
    from PySide6.QtGui import QGuiApplication
    from mhsfm.icon import write_ico
    app = QGuiApplication.instance() or QGuiApplication(["build", "-platform", "offscreen"])  # noqa: F841
    # nicht in build/ ablegen: das leert PyInstaller wegen --clean vor dem Bauen
    path = os.path.join(tempfile.mkdtemp(prefix="mhsfm-icon-"), NAME + ".ico")
    write_ico(path)
    return path


def main():
    onedir = "--dir" in sys.argv[1:]
    os.chdir(ROOT)
    for d in ("build", os.path.join("dist", NAME), os.path.join("dist", NAME + ".exe")):
        if os.path.isdir(d):
            shutil.rmtree(d)
        elif os.path.exists(d):
            os.remove(d)
    args = [os.path.join(ROOT, "main.py"),
            "--name", NAME,
            "--onedir" if onedir else "--onefile",
            "--windowed",           # kein Konsolenfenster unter Windows
            "--noconfirm", "--clean",
            "--distpath", os.path.join(ROOT, "dist"),
            "--workpath", os.path.join(ROOT, "build"),
            "--specpath", os.path.join(ROOT, "build")]
    if os.name == "nt":  # Symbol der .exe (unter Linux setzt das Programm sein Fenstersymbol selbst)
        args += ["--icon", _make_ico()]
    for m in EXCLUDE:
        args += ["--exclude-module", m]
    # Git-ID ins Programm schreiben (dort gibt es kein git); danach wieder entfernen
    from mhsfm.version import git_id
    info = os.path.join(ROOT, "mhsfm", "_build_info.py")
    gid = git_id(ROOT)
    with open(info, "w", encoding="utf-8") as f:
        f.write(f"GIT_ID = {gid!r}\n")
    try:
        PyInstaller.__main__.run(args)
    finally:
        os.remove(info)
    out = os.path.join(ROOT, "dist", NAME if onedir else NAME + (".exe" if os.name == "nt" else ""))
    print(f"\nFertig: {out}  (Version {gid or '?'})")


if __name__ == "__main__":
    main()

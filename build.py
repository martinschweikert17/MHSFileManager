r"""Baut eine eigenständige Programmdatei mit PyInstaller.

    python build.py            -> dist/MHSFileManager (Linux) bzw. dist/MHSFileManager.exe (Windows)
    python build.py --dir      -> dist/MHSFileManager/ als Ordner (startet schneller)
    python build.py --install  -> danach nach ~/bin/MHSFileManager kopieren (Windows:
                                  %LOCALAPPDATA%\Programs\MHSFileManager\MHSFileManager.exe) und den
                                  Startmenü-Eintrag darauf zeigen lassen
    python build.py --dir --package
                               -> Windows: zusätzlich dist/MHSFileManager-<Version>-windows.zip und, wenn
                                  Inno Setup installiert ist, dist/MHSFileManager-<Version>-setup.exe

Weniger Fehlalarme bei Virenscannern: Die Windows-.exe bekommt Versionsangaben (Hersteller, Produkt,
Version), wird nie mit UPX gepackt, und für die Weitergabe gibt es den Programmordner (--dir) statt
der Einzeldatei, die sich bei jedem Start in einen temporären Ordner entpackt. Der GitHub-Build
übersetzt außerdem PyInstallers Startprogramm (Bootloader) selbst, siehe windows-build.yml.

Voraussetzung: pip install -r requirements-dev.txt
Gebaut wird immer für das laufende Betriebssystem; für Windows also unter Windows bauen.
"""
import os
import shutil
import subprocess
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


def _license_files():
    """Lizenztexte für die Programmdatei: eigene (MIT), Qt-Hinweis, LGPL/GPL und die der mitgelieferten
    Bibliotheken (aus den Paket-Metadaten erzeugt – in der Programmdatei gibt es die nicht mehr)."""
    from mhsfm import licenses
    d = tempfile.mkdtemp(prefix="mhsfm-licenses-")
    with open(os.path.join(d, licenses.THIRD_PARTY), "w", encoding="utf-8") as f:
        f.write(licenses.third_party_text())
    files = [os.path.join(ROOT, "LICENSE"), os.path.join(d, licenses.THIRD_PARTY)]
    lic = os.path.join(ROOT, "licenses")
    files += [os.path.join(lic, n) for n in sorted(os.listdir(lic)) if n.endswith(".txt")]
    return files


def _version_file(gid):
    """Windows-Versionsangaben für die .exe (Eigenschaften → Details). Programme ohne solche Angaben
    wirken auf Virenscanner anonymer."""
    from mhsfm import APP_NAME, AUTHOR, HOMEPAGE, __version__
    nums = [int(x) for x in __version__.split(".") if x.isdigit()][:4]
    nums += [0] * (4 - len(nums))
    ver = __version__ + (f" ({gid})" if gid else "")

    def entry(key, value):
        return f"StringStruct({key!r}, {value!r})"
    strings = ",\n          ".join([
        entry("CompanyName", AUTHOR),
        entry("FileDescription", f"{APP_NAME} - zweispaltiger Dateimanager"),
        entry("FileVersion", ver),
        entry("InternalName", APP_NAME),
        entry("LegalCopyright", f"(c) 2026 {AUTHOR}, MIT-Lizenz"),
        entry("OriginalFilename", APP_NAME + ".exe"),
        entry("ProductName", APP_NAME),
        entry("ProductVersion", ver),
        entry("Comments", HOMEPAGE),
    ])
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={tuple(nums)}, prodvers={tuple(nums)}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040704B0', [
          {strings}])]),
    VarFileInfo([VarStruct('Translation', [0x0407, 1200])])
  ]
)
"""
    path = os.path.join(tempfile.mkdtemp(prefix="mhsfm-version-"), "version.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def _find_iscc():
    """Inno-Setup-Compiler (ISCC.exe) oder None."""
    found = shutil.which("iscc")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        if base:
            p = os.path.join(base, "Inno Setup 6", "ISCC.exe")
            if os.path.exists(p):
                return p
    return None


def package(app_dir, lic_files, ico):
    """Windows-Weitergabe aus dem Programmordner: ZIP und (mit Inno Setup) Installer."""
    from mhsfm import __version__
    # Lizenztexte auch sichtbar in den Programmordner (stecken außerdem in _internal/licenses)
    lic_dir = os.path.join(app_dir, "licenses")
    os.makedirs(lic_dir, exist_ok=True)
    for f in lic_files:
        shutil.copy2(f, os.path.join(lic_dir, os.path.basename(f) + ("" if f.endswith(".txt") else ".txt")))
    dist = os.path.dirname(app_dir)
    base = os.path.join(dist, f"{NAME}-{__version__}-windows")
    zip_path = shutil.make_archive(base, "zip", root_dir=dist, base_dir=os.path.basename(app_dir))
    print(f"ZIP: {zip_path}")
    iscc = _find_iscc()
    if not iscc:
        print("Inno Setup nicht gefunden – kein Installer (https://jrsoftware.org/isinfo.php)")
        return
    script = os.path.join(ROOT, "packaging", "windows", NAME + ".iss")
    r = subprocess.run([iscc, "/Q", f"/DAppVersion={__version__}", f"/DSourceDir={app_dir}",
                        f"/DOutputDir={dist}", f"/DIconFile={ico}",
                        f"/DLicenseFile={os.path.join(ROOT, 'LICENSE')}", script])
    if r.returncode:
        sys.exit("Installer konnte nicht gebaut werden.")
    print(f"Installer: {os.path.join(dist, f'{NAME}-{__version__}-setup.exe')}")


def install_dir():
    if os.name == "nt":
        return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Programs", NAME)
    return os.path.expanduser("~/bin")


def install(built):
    """Programmdatei ins Installationsverzeichnis kopieren – über eine temporäre Datei und Umbenennen, so
    geht es auch, während die alte Version läuft (Linux). Dann den Startmenü-Eintrag aktualisieren
    (ein eventuell gesetzter Standard-Dateimanager bleibt bestehen, er verweist auf denselben Eintrag)."""
    d = install_dir()
    os.makedirs(d, exist_ok=True)
    target = os.path.join(d, os.path.basename(built))
    tmp = target + ".new"
    shutil.copy2(built, tmp)
    try:
        os.replace(tmp, target)
    except PermissionError:  # Windows: laufende .exe lässt sich nicht ersetzen
        os.remove(tmp)
        sys.exit(f"{target} läuft noch – bitte beenden und erneut installieren.")
    print(f"Installiert: {target}")
    r = subprocess.run([target, "--install-desktop"], env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
    if r.returncode:
        sys.exit("Startmenü-Eintrag konnte nicht angelegt werden.")


def main():
    onedir = "--dir" in sys.argv[1:]
    if "--package" in sys.argv[1:] and not (onedir and os.name == "nt"):
        sys.exit("--package geht nur unter Windows zusammen mit --dir.")
    if onedir and "--install" in sys.argv[1:]:
        sys.exit("--install geht nur mit der einzelnen Programmdatei (ohne --dir).")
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
            "--noupx",              # gepackte Programme halten Virenscanner besonders oft für verdächtig
            "--distpath", os.path.join(ROOT, "dist"),
            "--workpath", os.path.join(ROOT, "build"),
            "--specpath", os.path.join(ROOT, "build")]
    from mhsfm.version import git_id
    gid = git_id(ROOT)
    ico = None
    if os.name == "nt":  # Symbol und Versionsangaben der .exe (unter Linux setzt das Programm sein Symbol selbst)
        ico = _make_ico()
        args += ["--icon", ico, "--version-file", _version_file(gid)]
    for m in EXCLUDE:
        args += ["--exclude-module", m]
    lic_files = _license_files()
    for f in lic_files:  # im Programm unter Hilfe → Lizenzen
        args += ["--add-data", f + os.pathsep + "licenses"]
    # Git-ID ins Programm schreiben (dort gibt es kein git); danach wieder entfernen
    info = os.path.join(ROOT, "mhsfm", "_build_info.py")
    with open(info, "w", encoding="utf-8") as f:
        f.write(f"GIT_ID = {gid!r}\n")
    try:
        PyInstaller.__main__.run(args)
    finally:
        os.remove(info)
    out = os.path.join(ROOT, "dist", NAME if onedir else NAME + (".exe" if os.name == "nt" else ""))
    # zum Weitergeben neben die Programmdatei: dist/licenses/
    lic_out = os.path.join(ROOT, "dist", "licenses")
    shutil.rmtree(lic_out, ignore_errors=True)
    os.makedirs(lic_out)
    for f in lic_files:
        shutil.copy2(f, os.path.join(lic_out, os.path.basename(f) + ("" if f.endswith(".txt") else ".txt")))
    print(f"\nFertig: {out}  (Version {gid or '?'})")
    if "--package" in sys.argv[1:]:
        package(out, lic_files, ico)
    if "--install" in sys.argv[1:]:
        install(out)


if __name__ == "__main__":
    main()

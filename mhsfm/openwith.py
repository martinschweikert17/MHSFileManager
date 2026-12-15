"""'Öffnen mit …': Regeln (Dateimuster → Programm), Desktop-Anwendungen (Linux),
Ausführen von Befehlen. Ohne passende Regel wird die System-Standardanwendung benutzt."""
import fnmatch
import glob
import json
import os
import shutil
import subprocess
import sys

from PySide6.QtCore import QProcess, QUrl
from PySide6.QtGui import QDesktopServices

from .cmdline import split_command

IS_WIN = sys.platform.startswith("win")
INTERNAL = "intern"  # Befehl für den internen Viewer
FILE_CODES = ("{file}", "%f", "%F", "%u", "%U")


# -- Regeln -----------------------------------------------------------------
def load_rules(settings):
    try:
        rules = json.loads(settings.value("open_rules", "[]"))
        return [r for r in rules if isinstance(r, dict) and r.get("patterns") and r.get("command")]
    except (TypeError, ValueError):
        return []


def save_rules(settings, rules):
    settings.setValue("open_rules", json.dumps(rules))


def _matches(patterns, name):
    name = name.lower()
    return any(fnmatch.fnmatch(name, p.strip().lower()) for p in patterns.replace(",", ";").split(";") if p.strip())


def matching_rules(rules, path):
    name = os.path.basename(path)
    return [r for r in rules if _matches(r["patterns"], name)]


# -- Befehle ausführen ------------------------------------------------------
def _start(start, program, args, cwd):
    """start(program, args, cwd) – z.B. OutputLog.start, das die Ausgabe mitliest – sonst einfach losgelöst."""
    if start:
        return start(program, args, cwd)
    ok = QProcess.startDetached(program, args, cwd)
    return ok[0] if isinstance(ok, tuple) else bool(ok)


def run_command(cmd, path, start=None):
    """Startet `cmd` mit der Datei `path`. Platzhalter: {file}, %f, %F, %u, %U;
    ohne Platzhalter wird der Pfad angehängt.

    Arbeitsverzeichnis ist das Home-Verzeichnis, nicht das der Datei: Ein Editor, der so gestartet wird,
    liefe sonst bis zum Beenden „in“ diesem Verzeichnis und hielte z.B. einen USB-Stick oder ein
    VeraCrypt-Volume fest („das Ziel wird gerade benutzt“). Der Pfad wird ohnehin vollständig übergeben."""
    parts = split_command(cmd)
    if not parts:
        return False
    out, used = [], False
    for p in parts:
        if p in ("%i", "%c", "%k"):
            continue
        for code in FILE_CODES:
            if code in p:
                p = p.replace(code, path)
                used = True
        out.append(p.replace("%%", "%"))
    if not used:
        out.append(path)
    return _start(start, out[0], out[1:], os.path.expanduser("~"))


def executable_kind(path):
    """'binary' für ausführbare Programmdateien (ELF, auch AppImage), 'script' für ausführbare Skripte
    (beginnen mit '#!'), sonst None. Andere Dateien mit gesetztem Ausführrecht (z.B. PDFs von FAT/NTFS-
    Laufwerken oder aus Downloads) gelten nicht als ausführbar und werden normal geöffnet.
    Unter Windows None: dort startet der System-Standard .exe-Dateien selbst."""
    if IS_WIN or not os.path.isfile(path) or not os.access(path, os.X_OK):
        return None
    try:
        with open(path, "rb") as f:
            head = f.read(4)
    except OSError:
        return None
    if head == b"\x7fELF":
        return "binary"
    return "script" if head.startswith(b"#!") else None


def run_executable(path, start=None):
    """Startet eine ausführbare Datei im eigenen Verzeichnis (manche Programme suchen ihre Dateien daneben)."""
    return _start(start, path, [], os.path.dirname(path))


def find_java():
    """Java-Laufzeit für 'java -jar': unter Windows javaw (ohne Konsolenfenster), sonst java;
    erst im PATH, dann unter JAVA_HOME. None, wenn keine gefunden wird."""
    names = ("javaw", "java") if IS_WIN else ("java",)
    for n in names:
        exe = shutil.which(n)
        if exe:
            return exe
    home = os.environ.get("JAVA_HOME")
    if home:
        for n in names:
            exe = os.path.join(home, "bin", n + (".exe" if IS_WIN else ""))
            if os.path.isfile(exe):
                return exe
    return None


def run_jar(path, start=None):
    """Startet ein Java-Archiv mit 'java -jar' in seinem Verzeichnis. None = keine Java-Laufzeit gefunden."""
    java = find_java()
    if not java:
        return None
    return _start(start, java, ["-jar", path], os.path.dirname(path))


def open_default(path):
    return QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def open_system_chooser(path):
    """Windows: systemeigener 'Öffnen mit'-Dialog."""
    if IS_WIN:
        return QProcess.startDetached("rundll32.exe", ["shell32.dll,OpenAs_RunDLL", path])[0]
    return False


# -- Desktop-Anwendungen (Linux/BSD, freedesktop.org) ------------------------
_apps_cache = None


def _app_dirs():
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    dirs = [home] + (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    dirs += [os.path.expanduser("~/.local/share/flatpak/exports/share"), "/var/lib/flatpak/exports/share"]
    seen, out = set(), []
    for d in dirs:
        d = os.path.join(d, "applications")
        if d not in seen and os.path.isdir(d):
            seen.add(d)
            out.append(d)
    return out


def _parse_desktop(path):
    entry, in_section = {}, False
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.startswith("["):
                    in_section = line == "[Desktop Entry]"
                    continue
                if in_section and "=" in line:
                    k, v = line.split("=", 1)
                    entry.setdefault(k.strip(), v.strip())
    except OSError:
        return None
    return entry


def _load_apps():
    """{desktop-id: {name, exec, icon, mimes}} – erster Fund gewinnt (XDG-Priorität)."""
    apps = {}
    lang = (os.environ.get("LANG") or "").split(".")[0]
    for d in _app_dirs():
        for f in glob.glob(os.path.join(d, "**", "*.desktop"), recursive=True):
            app_id = os.path.relpath(f, d).replace(os.sep, "-")
            if app_id in apps:
                continue
            e = _parse_desktop(f)
            if not e or e.get("Type", "Application") != "Application" or not e.get("Exec"):
                apps[app_id] = None
                continue
            if e.get("Hidden") == "true":
                apps[app_id] = None
                continue
            name = e.get(f"Name[{lang}]") or e.get(f"Name[{lang[:2]}]") or e.get("Name") or app_id
            apps[app_id] = {
                "id": app_id, "name": name, "exec": e["Exec"], "icon": e.get("Icon", ""),
                "mimes": {m for m in e.get("MimeType", "").split(";") if m},
            }
    return {k: v for k, v in apps.items() if v}


def is_desktop_command(cmd):
    """Ist `cmd` der Startbefehl einer installierten Desktop-Anwendung (aus dem Menü „Öffnen mit“ gewählt
    oder von dort als Standardprogramm übernommen) – und kein selbst eingetragener Befehl?"""
    global _apps_cache
    if IS_WIN or sys.platform == "darwin":
        return False
    if _apps_cache is None:
        _apps_cache = _load_apps()
    return any(a["exec"] == cmd for a in _apps_cache.values())


def desktop_apps_for(path):
    """Liste passender Anwendungen; die System-Standardanwendung zuerst."""
    global _apps_cache
    if IS_WIN or sys.platform == "darwin":
        return []
    if _apps_cache is None:
        _apps_cache = _load_apps()
    from .filetype import mime_for
    mt = mime_for(path)  # aus dem Inhalt, nicht aus der Endung
    mimes = {mt.name(), *mt.aliases(), *mt.allAncestors()}
    found = [a for a in _apps_cache.values() if a["mimes"] & mimes]
    default = None
    if shutil.which("xdg-mime"):
        try:
            default = subprocess.run(["xdg-mime", "query", "default", mt.name()], capture_output=True,
                                     text=True, timeout=2).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    # spezifischer MIME-Typ vor Obertypen (z.B. text/plain), dann alphabetisch
    found.sort(key=lambda a: (a["id"] != default, mt.name() not in a["mimes"], a["name"].lower()))
    return found

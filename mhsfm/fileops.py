"""Dateioperationen (Kopieren, Verschieben, Löschen) in einem Hintergrund-Thread."""
import filecmp
import os
import shutil
import sys
import threading
import time
from collections import deque

from PySide6.QtCore import QObject, QProcess, Signal
from PySide6.QtCore import QFile

from . import descriptions
from .i18n import _, dec

CHUNK = 1024 * 1024
NEWER = "newer"  # Überschreib-Modus: vorhandene Dateien nur ersetzen, wenn die Quelle neu oder geändert ist
MTIME_SLACK = 2  # Sekunden; FAT/exFAT speichern die Zeit nur auf 2 s genau


def human_size(n) -> str:
    for unit in ("Bytes", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n} Bytes" if unit == "Bytes" else dec(f"{n:.1f} {unit}")
        n /= 1024


def fmt_duration(sec: float) -> str:
    """Restzeit als min:sec (4:05), ab einer Stunde als h:mm:ss (1:34:12)."""
    sec = max(0, int(round(sec)))
    h, rest = divmod(sec, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class RateMeter:
    """Übertragungsrate über die letzten WINDOW Sekunden und daraus die Restzeit. Gezählt werden nur
    wirklich übertragene Bytes – übersprungene Dateien (vorhanden, nicht neuer) kosten keine Zeit und
    würden die Rate sonst in die Höhe treiben. Restzeit erst nach MIN_TIME Sekunden Übertragung."""
    WINDOW = 20.0
    MIN_TIME = 3.0

    def __init__(self):
        self.moved = 0  # übertragene Bytes
        self.last_data = None  # Zeitpunkt der letzten übertragenen Bytes
        self._first = None  # Zeitpunkt der ersten übertragenen Bytes
        self._samples = deque()  # (Zeit, übertragene Bytes)

    def start(self, now):
        """Eine Datei beginnt (die Uhr läuft ab der ersten)."""
        if self._first is None:
            self._first = now
            self._samples.append((now, self.moved))

    def add(self, nbytes, now):
        self.start(now)
        self.moved += nbytes
        if nbytes:
            self.last_data = now

    def stalled(self, now):
        """Seit WINDOW Sekunden keine Daten (z.B. Verbindung hängt)?"""
        return now - (self.last_data if self.last_data is not None else self._first) >= self.WINDOW

    def sample(self, now):
        if self._first is None:
            return
        self._samples.append((now, self.moved))
        while len(self._samples) > 2 and now - self._samples[1][0] >= self.WINDOW:
            self._samples.popleft()

    def rate(self, now):
        """Bytes pro Sekunde oder None (noch zu früh)."""
        if self._first is None or now - self._first < self.MIN_TIME:
            return None
        t0, b0 = self._samples[0]
        return (self.moved - b0) / max(now - t0, 1e-6)

    def eta(self, remaining, now):
        """Restzeit in Sekunden, None = noch unbekannt, inf = Übertragung steht."""
        r = self.rate(now)
        if r is None:
            return None
        return remaining / r if r > 0 and not self.stalled(now) else float("inf")


def is_newer(src: str, dst: str) -> bool:
    """Ist die Quelle „neu oder geändert“ gegenüber dem vorhandenen Ziel? Ja, wenn sie neuer ist, oder bei
    gleicher Zeit (±2 s) eine andere Größe hat. Eine ältere Quelle ersetzt nie ein neueres Ziel."""
    try:
        s, d = os.lstat(src), os.lstat(dst)
    except OSError:
        return True
    if s.st_mtime > d.st_mtime + MTIME_SLACK:
        return True
    return abs(s.st_mtime - d.st_mtime) <= MTIME_SLACK and s.st_size != d.st_size


def older_sources(src: str, dst: str) -> list:
    """Paare (quelle, ziel), bei denen die vorhandene Zieldatei neuer ist als die Quelle UND einen anderen
    Inhalt hat – für die Nachfrage bei „nur neue und geänderte“. Geht in Ordner hinein, die es auf beiden
    Seiten gibt.

    Nur „neuer“ reicht nicht: Wurde eine Datei mit einem Programm hochgeladen, das die Änderungszeit nicht
    mitnimmt (der Dateimanager selbst nimmt sie mit, auch über gvfs/SFTP), ist sie im Ziel jünger als ihre
    unveränderte Quelle. Das ist kein Grund zu fragen. Der Inhalt wird nur bei gleich großen Dateien gelesen,
    und nur bei denen, die im Ziel neuer sind – also selten."""
    found = []
    try:
        if os.path.isdir(src) and not os.path.islink(src):
            if os.path.isdir(dst) and not os.path.islink(dst):
                with os.scandir(src) as it:
                    for e in it:
                        found += older_sources(e.path, os.path.join(dst, e.name))
        elif os.path.lexists(dst) and not (os.path.isdir(dst) and not os.path.islink(dst)):
            s, d = os.lstat(src), os.lstat(dst)
            if d.st_mtime > s.st_mtime + MTIME_SLACK and (d.st_size != s.st_size
                                                         or not filecmp.cmp(src, dst, shallow=False)):
                found.append((src, dst))
    except OSError:
        pass
    return found


class Cancelled(Exception):
    pass


def is_inside(child: str, parent: str) -> bool:
    child, parent = os.path.abspath(child), os.path.abspath(parent)
    try:
        return os.path.commonpath([child, parent]) == parent
    except ValueError:  # verschiedene Laufwerke (Windows)
        return False


def unique_name(dest_dir: str, name: str, label: str = _("Kopie"), is_dir=None) -> str:
    """Liefert einen freien Namen im Zielverzeichnis: 'datei (Kopie).txt', 'datei (Kopie 2).txt' ..."""
    base, ext = os.path.splitext(name)
    if is_dir if is_dir is not None else os.path.isdir(os.path.join(dest_dir, name)):
        base, ext = name, ""
    candidate, n = f"{base} ({label}){ext}", 2
    while os.path.lexists(os.path.join(dest_dir, candidate)):
        candidate = f"{base} ({label} {n}){ext}"
        n += 1
    return candidate


def _tree_size(path: str) -> int:
    try:
        if os.path.islink(path) or not os.path.isdir(path):
            return os.lstat(path).st_size
        total = 0
        for root, _dirs, files in os.walk(path):
            for f in files:
                try:
                    total += os.lstat(os.path.join(root, f)).st_size
                except OSError:
                    pass
        return total
    except OSError:
        return 0


class FileOpWorker(QObject):
    """op: 'copy' | 'move' | 'trash' | 'delete'
    jobs: Liste von (quelle, ziel) – bei trash/delete ist ziel None – oder (quelle, ziel, überschreiben)
    mit eigener Entscheidung je Eintrag (Konfliktdialog).
    overwrite: vorhandene Ziele überschreiben (True), überspringen (False) oder nur ersetzen, wenn die Quelle
    neu oder geändert ist (NEWER) – für Einträge ohne eigene Entscheidung. Bei NEWER wird nur bei Dateien
    verglichen: In vorhandene Ordner wird immer hineingegangen, denn das Datum eines Ordners sagt nichts
    darüber, ob Dateien darin neu oder geändert sind."""

    progress = Signal(int, str, str)  # Prozent, aktuelle Datei, Stand (übertragen, Rate, Restzeit)
    finished = Signal(str)       # Fehlermeldungen, durch Zeilenumbruch getrennt
    logged = Signal(str)         # Protokollzeilen (nur mit log_verb), gebündelt

    def __init__(self, op, jobs, overwrite=False):
        super().__init__()
        self.op, self.jobs, self.overwrite = op, jobs, overwrite
        self._default_overwrite = overwrite
        self._cancel = False
        self._total = 1
        self._done = 0
        self._last_emit = 0.0
        self.meter = RateMeter()
        self.errors = []
        # Protokoll je Datei (z.B. für den Ausgabebereich bei Netzlaufwerken): log_verb ist das Wort für eine
        # übertragene Datei („hochgeladen“), None = kein Protokoll
        self.log_verb = None
        self.counts = {"done": 0, "skipped": 0}
        self._log_buf = []
        self._last_log = 0.0
        self._base = ""
        # bei NEWER trotzdem zu ersetzende Ziele (Ziel neuer als Quelle, Nutzer hat „ersetzen“ gewählt)
        self.force = set()

    def cancel(self):
        self._cancel = True

    def _replace(self, src, dst) -> bool:
        """Soll das vorhandene Nicht-Ordner-Ziel `dst` durch `src` ersetzt werden?"""
        if self.overwrite == NEWER:
            return dst in self.force or is_newer(src, dst)
        return bool(self.overwrite)

    # -- Protokoll ----------------------------------------------------------
    def _note(self, what, path, skipped=False):
        """Eine Datei protokollieren: übertragen oder übersprungen. Zeilen werden gesammelt und höchstens
        ~5-mal pro Sekunde gemeldet, damit tausende Dateien den Ausgabebereich nicht lahmlegen."""
        self.counts["skipped" if skipped else "done"] += 1
        if not self.log_verb:
            return
        rel = os.path.relpath(path, self._base) if self._base else path
        self._log_buf.append(f"{what}: {rel}")
        self._flush_log()

    def _flush_log(self, force=False):
        now = time.monotonic()
        if self._log_buf and (force or now - self._last_log >= 0.2):
            self._last_log = now
            self.logged.emit("\n".join(self._log_buf))
            self._log_buf = []

    def _skip_reason(self):
        return _("übersprungen (nicht neuer)") if self.overwrite == NEWER else _("übersprungen (vorhanden)")

    # -- Fortschritt --------------------------------------------------------
    def _check(self):
        if self._cancel:
            raise Cancelled()

    def _advance(self, nbytes, name, moved=False):
        """Fortschritt melden – höchstens ~20-mal pro Sekunde: bei zehntausenden kleinen Dateien würde der
        Fortschrittsdialog sonst mit Meldungen überschwemmt und die Oberfläche hinge.
        moved: nbytes wurden wirklich übertragen (zählt für Rate und Restzeit)."""
        self._done += nbytes
        now = time.monotonic()
        if moved:
            self.meter.add(nbytes, now)
        if now - self._last_emit >= 0.05 or self._done >= self._total:
            self._last_emit = now
            self.meter.sample(now)
            self.progress.emit(min(100, int(self._done * 100 / self._total)), name, self.status(now))

    def status(self, now=None):
        """„3,2 GB von 96,0 GB · 45,1 MB/s · noch 34:12“ – nur beim Kopieren/Verschieben, sobald Daten
        übertragen werden. Wird auch vom Fortschrittsdialog aufgerufen, wenn der Worker in einem hängenden
        Lesevorgang steckt und sich nicht meldet (dann sinkt die Rate, bis „Übertragung steht“)."""
        now = time.monotonic() if now is None else now
        if self.op not in ("copy", "move") or not self.meter.moved:
            return ""
        parts = [_("{done} von {total}").format(done=human_size(self._done), total=human_size(self._total))]
        rate = self.meter.rate(now)
        if rate is not None:
            eta = self.meter.eta(self._total - self._done, now)
            if eta == float("inf"):
                parts.append(_("Übertragung steht"))
            else:
                parts += [f"{human_size(rate)}/s", _("noch {time}").format(time=fmt_duration(eta))]
        return " · ".join(parts)

    # -- Hauptschleife ------------------------------------------------------
    def run(self):
        try:
            if self.op in ("copy", "move"):
                self._total = max(1, sum(_tree_size(job[0]) for job in self.jobs))
            else:
                self._total = max(1, len(self.jobs))
            for job in self.jobs:
                src, dst = job[0], job[1]
                self.overwrite = job[2] if len(job) > 2 else self._default_overwrite
                self._base = os.path.dirname(dst) if dst else ""
                self._check()
                try:
                    # Beschreibung vorher lesen (beim Verschieben ist die Quelle danach weg); übernommen wird
                    # sie nur, wenn das Ziel nicht übersprungen wurde
                    desc = descriptions.get(src) if self.op in ("copy", "move") else ""
                    carry = self.op in ("copy", "move") and (self.overwrite or not os.path.lexists(dst))
                    if self.op == "copy":
                        self._copy(src, dst)
                    elif self.op == "move":
                        self._move(src, dst)
                    elif self.op == "trash":
                        self._trash(src)
                    elif self.op == "delete":
                        self._remove(src)
                        self._advance(1, src)
                    if self.op in ("move", "trash", "delete"):
                        descriptions.removed([src])  # Zeile in der descript.ion der Quelle
                    if carry and os.path.lexists(dst):
                        descriptions.carry(desc, dst)
                except Cancelled:
                    raise
                except OSError as e:
                    self.errors.append(f"{src}: {e.strerror or e}")
        except Cancelled:
            self.errors.append(_("Abgebrochen."))
        if self.log_verb:
            for err in self.errors:
                self._log_buf.append(_("Fehler: {err}").format(err=err))
            c = self.counts
            self._log_buf.append(_("Fertig: {done} {log_verb}, {skipped} übersprungen").format(
                done=c['done'], log_verb=self.log_verb, skipped=c['skipped'])
                + (_(", {n} Fehler").format(n=len(self.errors)) if self.errors else ""))
            self._flush_log(force=True)
        self.finished.emit("\n".join(self.errors))

    # -- Operationen --------------------------------------------------------
    def _copy(self, src, dst):
        self._check()
        if os.path.islink(src):
            if os.path.lexists(dst):
                if not self._replace(src, dst):
                    self._note(self._skip_reason(), dst, skipped=True)
                    return
                self._remove(dst)
            try:
                os.symlink(os.readlink(src), dst)
            except (OSError, NotImplementedError):
                shutil.copy2(src, dst)
            self._note(self.log_verb or _("kopiert"), dst)
            self._advance(0, src)
        elif os.path.isdir(src):
            if os.path.lexists(dst) and not os.path.isdir(dst):
                if not self._replace(src, dst):
                    self._note(self._skip_reason(), dst, skipped=True)
                    return
                self._remove(dst)
            os.makedirs(dst, exist_ok=True)
            with os.scandir(src) as it:
                entries = list(it)
            for e in entries:
                try:
                    self._copy(e.path, os.path.join(dst, e.name))
                except Cancelled:
                    raise
                except OSError as ex:
                    self.errors.append(f"{e.path}: {ex.strerror or ex}")
            try:
                shutil.copystat(src, dst)
            except OSError:
                pass
        else:
            if os.path.lexists(dst):
                if not self._replace(src, dst):
                    self._note(self._skip_reason(), dst, skipped=True)
                    self._advance(_tree_size(src), src)
                    return
                if os.path.isdir(dst) and not os.path.islink(dst):
                    shutil.rmtree(dst)
            self._copy_file(src, dst)
            self._note(self.log_verb or _("kopiert"), dst)

    def _copy_file(self, src, dst):
        self.meter.start(time.monotonic())
        try:
            with open(src, "rb") as fi, open(dst, "wb") as fo:
                while True:
                    if self._cancel:
                        break
                    buf = fi.read(CHUNK)
                    if not buf:
                        break
                    fo.write(buf)
                    self._advance(len(buf), src, moved=True)
        except Exception:
            # unvollständige Zieldatei nicht liegen lassen
            try:
                os.remove(dst)
            except OSError:
                pass
            raise
        if self._cancel:
            try:
                os.remove(dst)
            except OSError:
                pass
            raise Cancelled()
        try:
            shutil.copystat(src, dst)  # kopiert unter Linux auch die Dateiattribute (Beschreibung)
        except OSError:
            pass
        _carry_attr(src, dst)

    def _move(self, src, dst):
        self._check()
        if os.path.lexists(dst):
            if not self.overwrite:
                self._note(self._skip_reason(), dst, skipped=True)
                self._advance(_tree_size(src), src)
                return
            dirs = (os.path.isdir(src) and not os.path.islink(src)
                    and os.path.isdir(dst) and not os.path.islink(dst))
            if not dirs and not self._replace(src, dst):  # NEWER: nicht neuer → Quelle bleibt liegen
                self._note(self._skip_reason(), dst, skipped=True)
                self._advance(_tree_size(src), src)
                return
            if dirs:
                # Verzeichnisse zusammenführen
                with os.scandir(src) as it:
                    entries = list(it)
                for e in entries:
                    self._move(e.path, os.path.join(dst, e.name))
                try:
                    os.rmdir(src)
                except OSError:
                    pass
                return
            self._remove(dst)
        size = _tree_size(src)
        try:
            os.rename(src, dst)
            self._note(self.log_verb or _("verschoben"), dst)
            self._advance(size, src)
        except OSError:
            # z.B. anderes Dateisystem: kopieren und Quelle löschen
            self._copy(src, dst)
            self._remove(src)

    def _trash(self, src):
        ok = QFile.moveToTrash(src)
        if isinstance(ok, tuple):
            ok = ok[0]
        if not ok:
            raise OSError(_("Konnte nicht in den Papierkorb verschoben werden"))
        self._advance(1, src)

    @staticmethod
    def _remove(path):
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.remove(path)


def _carry_attr(src, dst):
    """Beschreibung am Objekt, die beim Kopieren nicht mitgekommen ist (Ziel ohne Dateiattribute, z.B.
    USB-Stick, oder Windows), am Ziel ablegen – dort notfalls in descript.ion."""
    text = descriptions.attr_get(src)
    if text and descriptions.attr_get(dst) != text:
        try:
            descriptions.put(dst, text)
        except OSError:
            pass


def start_worker(worker: FileOpWorker) -> threading.Thread:
    """Startet den Worker in einem Python-Thread. Der Worker (QObject) bleibt im GUI-Thread,
    seine Signale werden daher automatisch in den GUI-Thread eingereiht."""
    thread = threading.Thread(target=worker.run, daemon=True)
    thread.start()
    return thread


def make_junction(src: str, dst: str) -> bool:
    """Windows: Verzeichnis-Junction anlegen (braucht keine Administratorrechte)."""
    import subprocess
    try:
        r = subprocess.run(["cmd", "/c", "mklink", "/J", dst, src], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0
    except OSError:
        return False


# -- Externes Terminal ------------------------------------------------------
_LINUX_TERMINALS = [
    "x-terminal-emulator", "konsole", "gnome-terminal", "xfce4-terminal", "mate-terminal",
    "lxterminal", "tilix", "terminator", "alacritty", "kitty", "wezterm", "foot", "xterm",
]


# Wie man einem Terminal den auszuführenden Befehl übergibt: Schalter vor den Argumenten.
# "str:" = das Terminal erwartet den Befehl als eine einzige Zeichenkette.
_EXEC_FLAG = {
    "gnome-terminal": "--", "xfce4-terminal": "-x", "mate-terminal": "-x", "terminator": "-x",
    "konsole": "-e", "xterm": "-e", "alacritty": "-e", "x-terminal-emulator": "-e",
    "tilix": "str:-e", "lxterminal": "str:-e", "wezterm": "start --", "kitty": "", "foot": "",
}


def _term_name(prog: str) -> str:
    """Name des Terminals hinter `prog`, auch hinter x-terminal-emulator (Debian-Alternativen)."""
    found = shutil.which(prog) or prog
    name = os.path.basename(os.path.realpath(found))
    name = name.removesuffix(".wrapper")
    return name if name in _EXEC_FLAG else os.path.basename(prog)


def _exec_args(term: str, argv: list) -> list:
    """Argumente, mit denen das Terminal `term` den Befehl `argv` ausführt."""
    import shlex
    flag = _EXEC_FLAG.get(_term_name(term), "-e")
    if flag.startswith("str:"):
        return [flag[4:], shlex.join(argv)]
    return flag.split() + argv


def _shell_argv(command: str) -> list:
    """Befehl in einer interaktiven Shell ausführen (lädt ~/.bashrc, also auch PATH-Ergänzungen
    wie ~/.local/bin); danach bleibt die Shell offen, das Terminal schließt sich also nicht."""
    sh = os.environ.get("SHELL") or "/bin/sh"
    return [sh, "-ic", f'{command}; exec "{sh}"']


def _start_native(program: str, args: str, cwd: str) -> bool:
    """Windows: Programm mit einer fertigen Befehlszeile starten. QProcess würde Anführungszeichen in den
    Argumenten mit \\" maskieren – das versteht cmd.exe nicht."""
    p = QProcess()
    p.setProgram(program)
    p.setNativeArguments(args)
    p.setWorkingDirectory(cwd)
    ok = p.startDetached()
    return ok[0] if isinstance(ok, tuple) else bool(ok)


def default_webserver_command() -> str:
    """Pythons eingebauter Webserver auf Port 8000, im ganzen Netz erreichbar.
    Die Programmdatei bringt zwar Python mit, aber nicht als aufrufbaren Interpreter: daher das installierte."""
    py = ("py" if shutil.which("py") else "python") if sys.platform.startswith("win") else "python3"
    return f"{py} -m http.server"


def webserver_command(settings) -> str:
    """Befehl für Strg+F9: aus den Einstellungen, sonst default_webserver_command()."""
    return (settings.value("webserver_cmd", "") or "").strip() or default_webserver_command()


def open_terminal(path: str, custom_cmd: str = "", command: str = "") -> bool:
    """Öffnet ein externes Terminal im Verzeichnis `path`.
    custom_cmd darf die Platzhalter {path} und {cmd} enthalten, z.B. 'konsole --workdir {path} -e {cmd}'.
    `command` (z.B. 'claude') wird im Terminal gleich ausgeführt; danach bleibt es offen."""
    import shlex
    win = sys.platform.startswith("win")
    if custom_cmd.strip():
        from .cmdline import split_command
        parts = split_command(custom_cmd)
        parts = [p.replace("{path}", path) for p in parts]
        if command:
            run = ["cmd.exe", "/K", command] if win else _shell_argv(command)
        else:  # F9 ohne Befehl: {cmd} wird zur normalen Shell
            run = ["cmd.exe"] if win else [os.environ.get("SHELL") or "/bin/sh"]
        if "{cmd}" in parts:
            i = parts.index("{cmd}")
            parts[i:i + 1] = run
        elif command:
            parts += _exec_args(parts[0], run)
        return QProcess.startDetached(parts[0], parts[1:], path)[0]
    if win:
        if command:  # Befehlszeile unverändert durchreichen (sie kann eigene Anführungszeichen enthalten)
            if shutil.which("wt"):
                # wt trennt an „;“ mehrere Tabs – im Befehl als \\; maskieren
                return _start_native("wt", f'-d "{path}" cmd.exe /K {command.replace(";", chr(92) + ";")}', path)
            return _start_native("cmd.exe", f"/K {command}", path)
        if shutil.which("wt"):
            return QProcess.startDetached("wt", ["-d", path], path)[0]
        return QProcess.startDetached("cmd.exe", ["/K"], path)[0]
    if sys.platform == "darwin":
        if command:
            script = f'tell application "Terminal" to do script "cd {shlex.quote(path)} && {command}"'
            return QProcess.startDetached("osascript", ["-e", script, "-e",
                                                        'tell application "Terminal" to activate'], path)[0]
        return QProcess.startDetached("open", ["-a", "Terminal", path], path)[0]
    for term in _LINUX_TERMINALS:
        if shutil.which(term):
            if not command:
                return QProcess.startDetached(term, [], path)[0]
            real = _term_name(term)  # x-terminal-emulator: gleich das Terminal dahinter starten
            prog = real if real in _EXEC_FLAG and shutil.which(real) else term
            return QProcess.startDetached(prog, _exec_args(prog, _shell_argv(command)), path)[0]
    return False

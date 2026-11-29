"""Dateityp aus dem Inhalt ermitteln – die Endung zählt nur, wo der Inhalt nichts hergibt.

Eine Endung, die nicht zum Inhalt passt (z.B. ein Programm namens „rechnung.pdf“), ist ein typisches
Einfallstor für Schadsoftware. Deshalb:

1. Der Typ kommt aus dem Inhalt (Kennungen am Dateianfang, „Magic Numbers“; Qt-MIME-Datenbank).
2. Die Endung darf ihn nur **verfeinern**, wenn ihr Typ eine Unterart des Inhaltstyps ist: Inhalt „Text“ +
   Endung .csv → „CSV-Dokument“, Inhalt „ZIP“ + Endung .docx → „Word-Dokument“ (DOCX ist ZIP).
3. Nur wenn der Inhalt gar nichts verrät (unbekannte Binärdaten), gilt die Endung allein.
4. Widerspricht die Endung dem Inhalt, wird der Inhaltstyp angezeigt und die Datei als verdächtig
   markiert (``mismatch``). Ausnahme: beide sind Text (Endung .py, Inhalt sieht nach HTML aus) – Text wird
   nicht anhand der Endung ausgeführt, dort gilt die Endung als Verfeinerung.
5. Windows führt Skripte allein wegen ihrer Endung aus (.bat, .ps1, .vbs …), obwohl ihr Inhalt wie
   harmloser Text aussieht. Das wird dort zusätzlich gemeldet (``executes``). Echte Programme (.exe) zeigt
   der Typ ohnehin als „Programmdatei“; tarnt sich eins mit anderer Endung, greift Punkt 4.
"""
import os
import sys
import threading
from dataclasses import dataclass

from PySide6.QtCore import QMimeDatabase, QMimeType

IS_WIN = sys.platform == "win32"
# Skript-Endungen, die Windows beim Öffnen ausführt, obwohl der Inhalt nur Text ist
WIN_EXEC = {".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta", ".reg"}
_TEXT = "text/plain"
_UNKNOWN = "application/octet-stream"
_EMPTY = "application/x-zerosize"

_db = None
_lock = threading.Lock()
_cache = {}  # Pfad -> ((mtime_ns, size), FileType)
_CACHE_MAX = 20000


@dataclass
class FileType:
    mime: QMimeType            # angezeigter Typ
    source: str                # 'content', 'refined' (Inhalt + passende Endung) oder 'extension'
    ext_mime: QMimeType = None  # Typ laut Endung, wenn er dem Inhalt widerspricht
    executes: bool = False     # Windows würde die Datei wegen ihrer Endung ausführen

    @property
    def mismatch(self):
        return self.ext_mime is not None

    def comment(self):
        return self.mime.comment() or self.mime.name()

    def label(self, path):
        """Text für die Spalte „Typ“."""
        text = self.comment()
        if self.mismatch:
            return f"⚠ {text} (Endung {_ext(path) or '?'} passt nicht)"
        if self.executes:
            return f"{text} – wird ausgeführt"
        return text

    def warning(self, path):
        """Erklärung für Tooltip, Eigenschaften und die Rückfrage beim Öffnen ('' wenn unauffällig)."""
        name = os.path.basename(path)
        if self.mismatch:
            return (f"„{name}“ ist laut Inhalt „{self.comment()}“ ({self.mime.name()}), die Endung "
                    f"„{_ext(path)}“ steht aber für „{self.ext_mime.comment() or self.ext_mime.name()}“. "
                    "Eine falsche Endung kann Schadsoftware tarnen.")
        if self.executes:
            return (f"Windows führt „{name}“ wegen der Endung „{_ext(path)}“ beim Öffnen aus, "
                    "statt sie nur anzuzeigen.")
        return ""


def _ext(path):
    return os.path.splitext(path)[1].lower()


def database():
    global _db
    if _db is None:
        _db = QMimeDatabase()
    return _db


def _detect(path):
    db = database()
    content = db.mimeTypeForFile(path, QMimeDatabase.MatchContent)
    by_ext = db.mimeTypeForFile(path, QMimeDatabase.MatchExtension)
    executes = IS_WIN and _ext(path) in WIN_EXEC
    ext_known = by_ext.isValid() and by_ext.name() != _UNKNOWN
    if not content.isValid() or content.name() == _UNKNOWN:  # Inhalt verrät nichts
        return FileType(by_ext if ext_known else content, "extension" if ext_known else "content",
                        executes=executes)
    if not ext_known or content.name() == by_ext.name() or content.name() == _EMPTY \
            or content.inherits(by_ext.name()):
        return FileType(content, "content", executes=executes)
    if by_ext.inherits(content.name()):  # Endung verfeinert: Text → CSV, ZIP → DOCX
        return FileType(by_ext, "refined", executes=executes)
    if content.inherits(_TEXT) and by_ext.inherits(_TEXT):  # Text bleibt Text
        return FileType(by_ext, "refined", executes=executes)
    return FileType(content, "content", ext_mime=by_ext, executes=executes)


def detect(path):
    """FileType für eine Datei (zwischengespeichert, bis sie sich ändert). Für Ordner nicht gedacht."""
    try:
        st = os.stat(path)
        sig = (st.st_mtime_ns, st.st_size)
    except OSError:
        sig = None
    with _lock:
        hit = _cache.get(path)
        if hit and hit[0] == sig and sig is not None:
            return hit[1]
    ft = _detect(path)
    with _lock:
        if len(_cache) >= _CACHE_MAX:
            _cache.clear()
        _cache[path] = (sig, ft)
    return ft


def mime_for(path):
    """Der ermittelte MIME-Typ (für „Öffnen mit“ u.ä.)."""
    return detect(path).mime

"""Dateityp aus dem Inhalt ermitteln – die Endung zählt nur, wo der Inhalt nichts hergibt.

Eine Endung, die nicht zum Inhalt passt (z.B. ein Programm namens „rechnung.pdf“), ist ein typisches
Einfallstor für Schadsoftware. Deshalb:

1. Der Typ kommt aus dem Inhalt (Kennungen am Dateianfang, „Magic Numbers“; Qt-MIME-Datenbank).
2. Die Endung darf ihn nur **verfeinern**, wenn ihr Typ eine Unterart des Inhaltstyps ist: Inhalt „Text“ +
   Endung .csv → „CSV-Dokument“, Inhalt „ZIP“ + Endung .docx → „Word-Dokument“ (DOCX ist ZIP).
3. Nur wenn der Inhalt gar nichts verrät (unbekannte Binärdaten), gilt die Endung allein.
4. Widerspricht die Endung dem Inhalt, wird der Inhaltstyp angezeigt und die Datei als verdächtig
   markiert (``mismatch``).
   Ausnahme Text: Textdateien dürfen jede Endung haben (.conf, .bak, .ts, .nfo, eigene Endungen von
   Programmen und Benutzern). Steht die Endung (auch) für eine Textart, gilt sie als Verfeinerung
   (.ts → TypeScript statt MPEG-Video). Verdächtig ist Text nur, wenn die Endung ein Binärformat vorspiegelt
   (Bild, Audio, Video, Schrift, PDF, Archiv, Office, Programm …), z.B. ein Skript namens „foto.jpg“.
5. Windows führt Skripte allein wegen ihrer Endung aus (.bat, .ps1, .vbs …), obwohl ihr Inhalt wie
   harmloser Text aussieht. Das wird dort zusätzlich gemeldet (``executes``). Echte Programme (.exe) zeigt
   der Typ ohnehin als „Programmdatei“; tarnt sich eins mit anderer Endung, greift Punkt 4.
"""
import os
import sys
import threading
from dataclasses import dataclass

from PySide6.QtCore import QMimeDatabase, QMimeType
from .i18n import LANG, _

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
        return german_comment(self.mime)

    def label(self, path):
        """Text für die Spalte „Typ“."""
        text = self.comment()
        if self.mismatch:
            return _("⚠ {text} (Endung {x} passt nicht)").format(text=text, x=_ext(path) or '?')
        if self.executes:
            return _("{text} – wird ausgeführt").format(text=text)
        return text

    def warning(self, path):
        """Erklärung für Tooltip, Eigenschaften und die Rückfrage beim Öffnen ('' wenn unauffällig)."""
        name = os.path.basename(path)
        if self.mismatch:
            return (_("„{name}“ ist laut Inhalt „{comment}“ ({name2}), die Endung „{ext}“ steht aber für „{x}“. Eine falsche Endung kann Schadsoftware tarnen.").format(name=name, comment=self.comment(), name2=self.mime.name(), ext=_ext(path), x=self.ext_mime.comment() or self.ext_mime.name()))
        if self.executes:
            return (_("Windows führt „{name}“ wegen der Endung „{ext}“ beim Öffnen aus, statt sie nur anzuzeigen.").format(name=name, ext=_ext(path)))
        return ""


# Deutsche Bezeichnungen für häufige Typen. Unter Linux kommen sie aus der Systemdatenbank
# (shared-mime-info); der Windows-Build von Qt bringt nur englische oder gar keine mit.
GERMAN = {
    # Programme und Skripte
    "application/x-ms-dos-executable": "Windows-Programm",
    "application/x-msdownload": "Windows-Programm",
    "application/vnd.microsoft.portable-executable": "Windows-Programm",
    "application/x-msi": "Windows-Installationspaket",
    "application/x-ms-shortcut": "Verknüpfung",
    "application/x-executable": "Programm",
    "application/x-pie-executable": "Programm",
    "application/x-sharedlib": "Programmbibliothek",
    "application/x-shellscript": "Shell-Skript",
    "application/x-bat": "Windows-Stapelverarbeitung",
    "application/x-powershell": "PowerShell-Skript",
    "text/x-python": "Python-Skript",
    "text/x-python3": "Python-Skript",
    "application/javascript": "JavaScript",
    "text/javascript": "JavaScript",
    "application/x-java-archive": "Java-Archiv",
    "application/vnd.android.package-archive": "Android-Paket",
    # Text
    "text/plain": "Textdokument",
    "text/csv": "CSV-Tabelle",
    "text/tab-separated-values": "TSV-Tabelle",
    "text/html": "HTML-Dokument",
    "application/xhtml+xml": "XHTML-Dokument",
    "text/css": "CSS-Stylesheet",
    "text/markdown": "Markdown-Dokument",
    "text/x-readme": "README-Dokument",
    "application/xml": "XML-Dokument",
    "text/xml": "XML-Dokument",
    "application/json": "JSON-Dokument",
    "application/x-yaml": "YAML-Dokument",
    "application/yaml": "YAML-Dokument",
    "application/toml": "TOML-Dokument",
    "text/x-log": "Protokolldatei",
    "text/rtf": "RTF-Dokument",
    "application/rtf": "RTF-Dokument",
    "text/x-c": "C-Quelltext",
    "text/x-csrc": "C-Quelltext",
    "text/x-c++src": "C++-Quelltext",
    "text/x-java": "Java-Quelltext",
    "text/x-sql": "SQL-Skript",
    "application/sql": "SQL-Skript",
    "text/calendar": "Kalender",
    "text/vcard": "Visitenkarte",
    "text/x-vcard": "Visitenkarte",
    # Dokumente
    "application/pdf": "PDF-Dokument",
    "application/postscript": "PostScript-Dokument",
    "application/msword": "Word-Dokument",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "Word-Dokument",
    "application/vnd.ms-excel": "Excel-Tabelle",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "Excel-Tabelle",
    "application/vnd.ms-powerpoint": "PowerPoint-Präsentation",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "PowerPoint-Präsentation",
    "application/vnd.oasis.opendocument.text": "OpenDocument-Text",
    "application/vnd.oasis.opendocument.spreadsheet": "OpenDocument-Tabelle",
    "application/vnd.oasis.opendocument.presentation": "OpenDocument-Präsentation",
    "application/vnd.oasis.opendocument.graphics": "OpenDocument-Zeichnung",
    "application/epub+zip": "E-Book (EPUB)",
    "application/x-mobipocket-ebook": "E-Book (Mobipocket)",
    "message/rfc822": "E-Mail",
    "application/vnd.ms-outlook": "Outlook-Nachricht",
    "application/x-sqlite3": "SQLite-Datenbank",
    "application/vnd.sqlite3": "SQLite-Datenbank",
    # Bilder
    "image/png": "PNG-Bild",
    "image/jpeg": "JPEG-Bild",
    "image/gif": "GIF-Bild",
    "image/webp": "WebP-Bild",
    "image/bmp": "BMP-Bild",
    "image/tiff": "TIFF-Bild",
    "image/svg+xml": "SVG-Bild",
    "image/x-icon": "Windows-Symbol",
    "image/vnd.microsoft.icon": "Windows-Symbol",
    "image/heif": "HEIF-Bild",
    "image/heic": "HEIC-Bild",
    "image/avif": "AVIF-Bild",
    "image/x-canon-cr2": "Canon-RAW-Bild",
    "image/x-nikon-nef": "Nikon-RAW-Bild",
    "image/x-adobe-dng": "DNG-RAW-Bild",
    "image/vnd.adobe.photoshop": "Photoshop-Bild",
    "image/x-xcf": "GIMP-Bild",
    # Audio und Video
    "audio/mpeg": "MP3-Audio",
    "audio/x-wav": "WAV-Audio",
    "audio/wav": "WAV-Audio",
    "audio/flac": "FLAC-Audio",
    "audio/x-flac": "FLAC-Audio",
    "audio/ogg": "Ogg-Audio",
    "audio/x-vorbis+ogg": "Ogg-Vorbis-Audio",
    "audio/mp4": "MPEG-4-Audio",
    "audio/x-m4a": "MPEG-4-Audio",
    "audio/aac": "AAC-Audio",
    "video/mp4": "MPEG-4-Video",
    "video/x-matroska": "Matroska-Video",
    "video/webm": "WebM-Video",
    "video/x-msvideo": "AVI-Video",
    "video/quicktime": "QuickTime-Video",
    "video/mpeg": "MPEG-Video",
    "video/x-ms-wmv": "WMV-Video",
    # Archive und Abbilder
    "application/zip": "ZIP-Archiv",
    "application/x-7z-compressed": "7-Zip-Archiv",
    "application/vnd.rar": "RAR-Archiv",
    "application/x-rar": "RAR-Archiv",
    "application/x-rar-compressed": "RAR-Archiv",
    "application/x-tar": "TAR-Archiv",
    "application/gzip": "Gzip-Archiv",
    "application/x-gzip": "Gzip-Archiv",
    "application/x-compressed-tar": "TAR-Archiv (gzip)",
    "application/x-bzip2": "Bzip2-Archiv",
    "application/x-bzip": "Bzip2-Archiv",
    "application/x-bzip-compressed-tar": "TAR-Archiv (bzip2)",
    "application/x-xz": "XZ-Archiv",
    "application/x-xz-compressed-tar": "TAR-Archiv (xz)",
    "application/zstd": "Zstandard-Archiv",
    "application/vnd.ms-cab-compressed": "CAB-Archiv",
    "application/x-iso9660-image": "CD/DVD-Abbild (ISO)",
    "application/x-cd-image": "CD/DVD-Abbild (ISO)",
    "application/x-raw-disk-image": "Datenträgerabbild",
    "application/x-apple-diskimage": "macOS-Datenträgerabbild",
    "application/vnd.debian.binary-package": "Debian-Paket",
    "application/x-rpm": "RPM-Paket",
    "application/vnd.appimage": "AppImage-Programm",
    "application/x-appimage": "AppImage-Programm",
    # Schriften, Sonstiges
    "font/ttf": "TrueType-Schrift",
    "font/otf": "OpenType-Schrift",
    "font/woff": "WOFF-Schrift",
    "font/woff2": "WOFF2-Schrift",
    "application/x-font-ttf": "TrueType-Schrift",
    "application/vnd.ms-fontobject": "Schrift (EOT)",
    "application/x-zerosize": "Leere Datei",
    "application/octet-stream": "unbekannt",
    "application/x-desktop": "Desktop-Verknüpfung",
    "application/x-bittorrent": "Torrent-Datei",
    "application/pgp-encrypted": "PGP-verschlüsselt",
    "application/pgp-signature": "PGP-Signatur",
    "application/x-x509-ca-cert": "Zertifikat",
    "application/pkcs12": "Zertifikat mit Schlüssel (PKCS #12)",
    "inode/directory": "Verzeichnis",
}


def german_comment(mime):
    """Bezeichnung eines Typs auf Deutsch. Unter Windows hat die Ersatzliste Vorrang (Qt liefert dort
    Englisch), sonst nur, wenn Qt keine Bezeichnung kennt. Unbekanntes: Qts Text bzw. der technische Name."""
    c = mime.comment()
    if LANG != "de":  # Englisch: Qts Bezeichnungen (Qt-Sprache ist dann auf Englisch gestellt)
        return c or mime.name()
    if IS_WIN or not c or c == mime.name():
        for name in (mime.name(), *mime.aliases()):
            if name in GERMAN:
                return GERMAN[name]
        if not c or c == mime.name():  # z.B. text/x-foo: über den Obertyp, etwa „Textdokument (text/x-foo)“
            for parent in mime.allAncestors():
                if parent in GERMAN and parent != "application/octet-stream":
                    return f"{GERMAN[parent]} ({mime.name()})"
    return c or mime.name()


def _ext(path):
    return os.path.splitext(path)[1].lower()


def database():
    global _db
    if _db is None:
        _db = QMimeDatabase()
    return _db


# Binärformate: Text mit einer dieser Endungen täuscht etwas vor (auch Untertypen, z.B. DOCX ⊂ ZIP)
_BINARY_TOP = {"image", "audio", "video", "font", "model"}
_BINARY = {
    "application/pdf", "application/zip", "application/gzip", "application/x-gzip", "application/x-tar",
    "application/x-compressed-tar", "application/x-7z-compressed", "application/vnd.rar", "application/x-rar",
    "application/x-rar-compressed", "application/x-bzip", "application/x-bzip2", "application/x-xz",
    "application/zstd", "application/x-zstd", "application/x-lzma", "application/x-cd-image",
    "application/x-iso9660-image", "application/vnd.ms-cab-compressed", "application/x-cpio",
    "application/x-rpm", "application/vnd.debian.binary-package", "application/x-deb",
    "application/x-executable", "application/x-pie-executable", "application/x-sharedlib",
    "application/x-object", "application/x-core", "application/x-ms-dos-executable", "application/x-msdownload",
    "application/vnd.microsoft.portable-executable", "application/x-msi", "application/x-ole-storage",
    "application/msword", "application/vnd.ms-excel", "application/vnd.ms-powerpoint", "application/x-sqlite3",
    "application/vnd.sqlite3", "application/java-archive", "application/x-java-archive", "application/x-java",
    "application/vnd.android.package-archive", "application/x-shockwave-flash", "application/x-appimage",
    "application/vnd.ms-fontobject", "application/x-font-ttf", "application/wasm", "application/x-mach-binary",
}


def is_binary_type(mime):
    """Steht der Typ für ein Binärformat (und nicht für eine Textart)?"""
    if not mime.isValid() or mime.inherits(_TEXT):
        return False
    names = {mime.name(), *mime.aliases(), *mime.allAncestors()}
    return bool(names & _BINARY) or any(n.split("/")[0] in _BINARY_TOP for n in names)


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
    if content.inherits(_TEXT):
        # Textdateien dürfen jede Endung haben. Kann die Endung (auch) eine Textart bedeuten, verfeinert sie
        # (.ts: TypeScript statt MPEG-Video); verdächtig nur, wenn sie ausschließlich Binärformate meint.
        candidates = db.mimeTypesForFileName(path) or [by_ext]
        for cand in candidates:
            if cand.inherits(_TEXT):
                return FileType(cand, "refined", executes=executes)
        binary = next((c for c in candidates if is_binary_type(c)), None)
        if binary is None:
            return FileType(content, "content", executes=executes)
        return FileType(content, "content", ext_mime=binary, executes=executes)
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

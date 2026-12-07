"""Dateisuche: Suchkern ohne Oberfläche (search_ui.py zeigt das Fenster dazu).

„Symlinks“ heißt hier unter Windows: symbolische Links und Junctions (Verzeichnisverknüpfungen) – Python
zählt Junctions nicht zu den Symlinks, für die Suche verhalten sie sich aber genauso.

Name: ohne Platzhalter Teil des Namens oder ganzer Name, mit * ? [..] als Muster (wie in der Shell),
oder als regulärer Ausdruck. Dazu Dateitypen, Inhalt (Wörter, und/oder, ganze Wörter), Alter, Größe,
Erzeugungs- und Änderungsdatum und Doubletten (gleicher Name, gleiche Größe, gleiche Prüfsumme).

Alle Bedingungen müssen zutreffen. Ordner zählen nur als Treffer, solange keine Bedingung gilt,
die nur Dateien haben (Typ, Inhalt, Größe, Doubletten). Mit dirs_only gibt es nur Ordner (wie find -type d).
"""
import ctypes
import fnmatch
import hashlib
import os
import re
import shlex
import stat
import sys
import threading
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, Signal
from .i18n import _

IS_WIN = sys.platform.startswith("win")

# Dateitypen: Gruppe → Endungen (klein, ohne Punkt)
TYPE_GROUPS = {
    _("Bilder"): "jpg jpeg png gif bmp tif tiff webp svg heic heif raw cr2 nef arw dng ico psd xcf",
    _("Dokumente"): "pdf odt ods odp doc docx xls xlsx ppt pptx rtf txt md tex epub csv",
    _("Audio"): "mp3 flac ogg oga opus wav m4a aac wma aiff",
    _("Video"): "mp4 mkv avi mov webm wmv flv m4v mpg mpeg ts 3gp",
    _("Archive"): "zip 7z rar tar gz tgz bz2 tbz2 xz txz zst iso deb rpm",
    _("Quelltext"): "py c h cpp hpp cc java js ts kt go rs rb php pl sh bash ps1 bat cmd html htm css "
                 "xml json yaml yml toml ini sql",
}
TYPE_GROUPS = {k: frozenset(v.split()) for k, v in TYPE_GROUPS.items()}

# Zeiteinheiten für „älter als“ (Monat 30, Jahr 365 Tage)
UNITS = {_("Sekunden"): 1, _("Minuten"): 60, _("Stunden"): 3600, _("Tage"): 86400, _("Wochen"): 7 * 86400,
         _("Monate"): 30 * 86400, _("Jahre"): 365 * 86400}
SIZE_UNITS = {"Bytes": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3}

# Zeichen, die in einem Dateinamen-Muster auf einen regulären Ausdruck deuten (* ? [ ] sind Shell-Muster)
_REGEX_HINT = re.compile(r"[\\^$|()+{}]|\.[*+?]")


def looks_like_regex(text: str) -> bool:
    """Ist die Eingabe vermutlich ein regulärer Ausdruck? `*.txt` nein (Shell-Muster), `^IMG_\\d+` ja."""
    return bool(_REGEX_HINT.search(text or ""))


def extensions(text: str) -> frozenset:
    """„pdf, .odt  txt“ → {"pdf", "odt", "txt"}"""
    return frozenset(e.lstrip(".").lower() for e in re.split(r"[\s,;]+", text or "") if e.lstrip("."))


@dataclass
class Spec:
    root: str
    name: str = ""
    case: bool = not IS_WIN  # Groß-/Kleinschreibung beachten (Name und Inhalt)
    part: bool = True  # Name: Teil genügt (sonst ganzer Name)
    regex: bool = False
    subdirs: bool = True
    follow_links: bool = True
    cross_mounts: bool = False  # eingehängte Dateisysteme unterhalb von root mit durchsuchen
    exts: frozenset = frozenset()  # leer: alle Dateitypen
    content: str = ""  # Wörter (mit "…" für Wortgruppen)
    content_all: bool = False  # True: alle Wörter (und), False: eines genügt (oder)
    whole_words: bool = False
    age_min: float = None  # älter als (Sekunden, nach dem Änderungsdatum)
    age_max: float = None  # nicht älter als (Sekunden); beide zusammen: Bereich
    exclude: tuple = ()  # auszunehmende Ordner: Namen/Muster (.git, node_*) oder Pfade (/timeshift, ~/tmp)
    broken_links: bool = False  # nur Symlinks, die ins Leere zeigen
    dirs_only: bool = False  # nur Verzeichnisse (Dateitypen, Inhalt, Größe, Doubletten gelten dann nicht)
    size_min: int = None  # größer als (Bytes)
    size_max: int = None  # kleiner als (Bytes)
    created_after: float = None  # Zeitstempel
    created_before: float = None
    modified_after: float = None
    modified_before: float = None
    dupes: frozenset = frozenset()  # Teilmenge von {"name", "size", "hash"}
    now: float = field(default_factory=time.time)

    def files_only(self) -> bool:
        if self.broken_links or self.dirs_only:
            return False
        return bool(self.exts or self.content.strip() or self.size_min is not None or self.size_max is not None
                    or self.dupes)


def name_matcher(spec: Spec):
    """Funktion name → bool. Wirft re.error bei einem ungültigen regulären Ausdruck."""
    text = spec.name.strip()
    if not text:
        return lambda name: True
    flags = 0 if spec.case else re.IGNORECASE
    if spec.regex:
        rx = re.compile(text, flags)
        return (lambda n: rx.search(n) is not None) if spec.part else (lambda n: rx.fullmatch(n) is not None)
    if any(c in text for c in "*?["):
        pat = f"*{text}*" if spec.part else text
        rx = re.compile(fnmatch.translate(pat), flags)
        return lambda n: rx.match(n) is not None
    if spec.case:
        return (lambda n: text in n) if spec.part else (lambda n: n == text)
    low = text.casefold()
    return (lambda n: low in n.casefold()) if spec.part else (lambda n: n.casefold() == low)


def content_terms(text: str) -> list:
    """Suchwörter; "zwei Wörter" in Anführungszeichen zählt als eines."""
    try:
        return [t for t in shlex.split(text) if t]
    except ValueError:  # Anführungszeichen nicht geschlossen
        return text.split()


class ContentMatcher:
    CHUNK = 1 << 20

    def __init__(self, spec: Spec):
        self.terms = content_terms(spec.content)
        flags = 0 if spec.case else re.IGNORECASE
        b = r"\b" if spec.whole_words else ""
        self.rxs = [re.compile(b + re.escape(t) + b, flags) for t in self.terms]
        self.all = spec.content_all
        # Überlappung zwischen Blöcken, damit ein Wort an der Blockgrenze gefunden wird
        self.overlap = max((len(t) for t in self.terms), default=0) + 2

    def __call__(self, path, cancelled=lambda: False) -> bool:
        if not self.rxs:
            return True
        todo = set(range(len(self.rxs)))
        tail = ""
        try:
            with open(path, "rb") as f:
                while True:
                    if cancelled():
                        return False
                    block = f.read(self.CHUNK)
                    if not block:
                        return False
                    text = tail + block.decode("utf-8", "replace")
                    for i in list(todo):
                        if self.rxs[i].search(text):
                            if not self.all:
                                return True
                            todo.discard(i)
                    if not todo:
                        return True
                    tail = text[-self.overlap:]
        except OSError:
            return False


# --- Erzeugungsdatum ---------------------------------------------------------------------------------------
_statx = None
if sys.platform.startswith("linux"):
    try:
        _libc = ctypes.CDLL(None, use_errno=True)
        _statx = _libc.statx
        _statx.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p]
        _statx.restype = ctypes.c_int
    except (OSError, AttributeError):  # glibc vor 2.28
        _statx = None
_AT_FDCWD, _AT_SYMLINK_NOFOLLOW, _STATX_BTIME = -100, 0x100, 0x800


def birth_time(path, st=None, follow=True):
    """Erzeugungszeit (Unix-Zeit) oder None, wenn das Dateisystem sie nicht kennt."""
    if IS_WIN:
        return (st or os.stat(path)).st_ctime  # unter Windows ist ctime das Erzeugungsdatum
    if st is not None and hasattr(st, "st_birthtime"):  # macOS, BSD
        return st.st_birthtime
    if _statx is None:
        return None
    buf = ctypes.create_string_buffer(256)
    if _statx(_AT_FDCWD, os.fsencode(path), 0 if follow else _AT_SYMLINK_NOFOLLOW, _STATX_BTIME, buf) != 0:
        return None
    mask = int.from_bytes(buf.raw[0:4], sys.byteorder)
    if not mask & _STATX_BTIME:
        return None
    sec = int.from_bytes(buf.raw[80:88], sys.byteorder, signed=True)
    nsec = int.from_bytes(buf.raw[88:92], sys.byteorder)
    return sec + nsec / 1e9


def exclude_matcher(entries, case=True):
    """Funktion (Pfad, Name) → bool für auszunehmende Ordner. Ein Eintrag mit / (oder \\, ~) ist ein Pfad:
    der Ordner und alles darunter; sonst ein Name oder Muster (.git, node_*, *.bak) für Ordner überall."""
    paths, rxs = [], []
    flags = 0 if case and not IS_WIN else re.IGNORECASE
    for x in entries:
        x = x.strip()
        if not x:
            continue
        if "/" in x or os.sep in x or x.startswith("~"):
            paths.append(os.path.normcase(os.path.abspath(os.path.expanduser(x))))
        else:
            rxs.append(re.compile(fnmatch.translate(x), flags))
    if not paths and not rxs:
        return lambda path, name: False

    def match(path, name):
        if any(rx.match(name) for rx in rxs):
            return True
        p = os.path.normcase(os.path.abspath(path))
        return any(_contains(x, p) for x in paths)
    return match


def split_list(text: str) -> tuple:
    """„/timeshift; .git; node_modules“ → ("/timeshift", ".git", "node_modules") – Komma gehört zum Namen"""
    return tuple(x.strip() for x in re.split(r"[;\n]", text or "") if x.strip())


LEGACY = "legacy"
_REPARSE_POINT, _HIDDEN_SYSTEM = 0x400, 0x2 | 0x4
_MOUNT_POINT = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003)


def _junction(entry):
    """Windows: ist der Eintrag eine Junction (Verzeichnisverknüpfung)? False, True oder LEGACY:
    versteckt + System, wie die Kompatibilitäts-Junctions im Benutzerprofil („Anwendungsdaten“,
    „Eigene Dateien“, „Dokumente und Einstellungen“), deren Inhalt sich absichtlich nicht auflisten lässt."""
    try:
        attrs = entry.stat(follow_symlinks=False).st_file_attributes
        if not attrs & _REPARSE_POINT or os.lstat(entry.path).st_reparse_tag != _MOUNT_POINT:
            return False
    except (OSError, AttributeError):
        return False
    return LEGACY if attrs & _HIDDEN_SYSTEM == _HIDDEN_SYSTEM else True


def _contains(outer: str, inner: str) -> bool:
    """Liegt `inner` in `outer` (oder ist es)? Beide Pfade absolut und aufgelöst."""
    outer = outer.rstrip(os.sep) + os.sep
    return (inner.rstrip(os.sep) + os.sep).startswith(outer)


def file_hash(path, cancelled=lambda: False):
    h = hashlib.blake2b(digest_size=20)
    try:
        with open(path, "rb") as f:
            while True:
                if cancelled():
                    return None
                block = f.read(1 << 20)
                if not block:
                    return h.hexdigest()
                h.update(block)
    except OSError:
        return None


@dataclass
class Hit:
    path: str
    is_dir: bool
    size: int
    mtime: float
    group: int = 0  # Doubletten: Nummer der Gruppe (ab 1)
    is_link: bool = False
    target: str = None  # Symlink ins Leere: wohin er zeigt
    inode: tuple = None  # (Gerät, Inode) – unter Windows aus scandir nicht immer bekannt


class Searcher:
    """Durchsucht spec.root. Treffer, Fortschritt und Ende über Rückruffunktionen (aus dem Such-Thread).
    stats: dirs, files (geprüft), errors (nicht lesbare Ordner), no_btime (ohne Erzeugungsdatum übergangen),
    skipped_mounts, loops (Symlink-Schleifen), legacy (Windows: Kompatibilitäts-Junctions, still übergangen),
    up_links (Links auf einen Ordner über dem Startverzeichnis,
    z.B. Wines ~/.wine/dosdevices/z: → /: ihnen zu folgen hieße, alles darüber zu durchsuchen)."""

    def __init__(self, spec: Spec, on_hits=None, on_progress=None):
        self.spec = spec
        self.on_hits = on_hits or (lambda hits: None)
        self.on_progress = on_progress or (lambda text: None)
        self._cancel = threading.Event()
        self.stats = dict(dirs=0, files=0, errors=0, no_btime=0, skipped_mounts=0, loops=0, up_links=0,
                          excluded=0, legacy=0)
        self.match_name = name_matcher(spec)  # wirft re.error schon beim Anlegen
        self.match_content = ContentMatcher(spec)
        self.excluded = exclude_matcher(spec.exclude, spec.case)
        self.cancelled = False

    def cancel(self):
        self._cancel.set()

    def is_cancelled(self):
        return self._cancel.is_set()

    # Bedingungen, die die Metadaten prüfen
    def _meta_ok(self, path, st, is_dir) -> bool:
        s = self.spec
        if s.age_min is not None and st.st_mtime >= s.now - s.age_min:
            return False
        if s.age_max is not None and st.st_mtime < s.now - s.age_max:
            return False
        if s.modified_after is not None and st.st_mtime < s.modified_after:
            return False
        if s.modified_before is not None and st.st_mtime >= s.modified_before:
            return False
        if not is_dir and not s.broken_links:
            if s.size_min is not None and st.st_size <= s.size_min:
                return False
            if s.size_max is not None and st.st_size >= s.size_max:
                return False
        if s.created_after is not None or s.created_before is not None:
            bt = birth_time(path, st, self.spec.follow_links)
            if bt is None:
                self.stats["no_btime"] += 1
                return False
            if s.created_after is not None and bt < s.created_after:
                return False
            if s.created_before is not None and bt >= s.created_before:
                return False
        return True

    def run(self) -> list:
        """Sucht und gibt alle Treffer zurück (Doubletten: nur die Gruppen, nach Gruppe sortiert)."""
        s = self.spec
        files_only = s.files_only()
        root = os.path.abspath(s.root)
        try:
            root_st = os.stat(root)
        except OSError:
            self.stats["errors"] += 1
            return []
        seen = {(root_st.st_dev, root_st.st_ino)}
        root_real = os.path.normcase(os.path.realpath(root))
        stack = [root]
        hits, batch, last = [], [], 0.0
        while stack:
            if self.is_cancelled():
                self.cancelled = True
                break
            d = stack.pop()
            self.stats["dirs"] += 1
            now = time.monotonic()
            if now - last > 0.2:
                last = now
                self.on_progress(d)
                if batch and not s.dupes:
                    self.on_hits(batch)
                    batch = []
            try:
                with os.scandir(d) as it:
                    entries = sorted(it, key=lambda e: e.name, reverse=True)
            except OSError:
                self.stats["errors"] += 1
                continue
            subdirs = []
            for e in entries:
                if self.is_cancelled():
                    break
                broken = False
                try:
                    is_link = e.is_symlink()
                    if IS_WIN and not is_link:
                        junction = _junction(e)
                        if junction == LEGACY:  # „Anwendungsdaten“ & Co.: absichtlich nicht lesbar
                            self.stats["legacy"] += 1
                            continue
                        is_link = bool(junction)
                    if is_link and not os.path.exists(e.path):  # Symlink ins Leere
                        if not s.broken_links:
                            continue
                        broken, is_dir = True, False
                        st = e.stat(follow_symlinks=False)
                    elif is_link and not s.follow_links:
                        is_dir = False
                        st = e.stat(follow_symlinks=False)
                    else:
                        is_dir = e.is_dir()
                        # unter Windows liefert scandir keine Gerät-/Inode-Nummer: für Ordner nachfragen
                        st = os.stat(e.path) if (IS_WIN and is_dir) else e.stat()
                except OSError:  # nicht lesbar
                    continue
                if is_dir and self.excluded(e.path, e.name):
                    self.stats["excluded"] += 1
                    continue
                if is_dir:
                    if s.subdirs:
                        key = (st.st_dev, st.st_ino)
                        if st.st_dev != root_st.st_dev and not s.cross_mounts:
                            self.stats["skipped_mounts"] += 1
                        elif key in seen:
                            self.stats["loops"] += is_link
                        elif is_link and _contains(os.path.normcase(os.path.realpath(e.path)), root_real):
                            self.stats["up_links"] += 1
                        else:
                            seen.add(key)
                            subdirs.append(e.path)
                    if files_only or s.broken_links:
                        continue
                elif s.broken_links and not broken:
                    continue
                elif s.dirs_only:
                    continue
                else:
                    self.stats["files"] += 1
                    if s.exts:
                        ext = os.path.splitext(e.name)[1].lstrip(".").lower()
                        if ext not in s.exts:
                            continue
                if not self.match_name(e.name) or not self._meta_ok(e.path, st, is_dir):
                    continue
                if not is_dir and self.match_content.rxs and not s.broken_links:
                    if not stat.S_ISREG(st.st_mode) or not self.match_content(e.path, self.is_cancelled):
                        continue
                h = Hit(e.path, is_dir, 0 if is_dir else st.st_size, st.st_mtime, is_link=is_link,
                        inode=(st.st_dev, st.st_ino) if st.st_ino else None)
                if broken:
                    try:
                        h.target = os.readlink(e.path)
                    except OSError:
                        h.target = "?"
                hits.append(h)
                batch.append(h)
            stack.extend(reversed(subdirs))  # Unterordner in Namensreihenfolge abarbeiten
        if self.is_cancelled():
            self.cancelled = True
        if s.dupes:
            return self._dupes(hits)
        if batch:
            self.on_hits(batch)
        return hits

    def _dupes(self, hits) -> list:
        """Gruppen gleicher Dateien nach den gewählten Merkmalen; Prüfsummen nur innerhalb gleicher Größe."""
        s = self.spec
        # Symlinks und weitere harte Links auf dieselbe Datei sind keine Doubletten: Löschen spart nichts,
        # und wer den „doppelten“ Eintrag löscht, kann das Original treffen
        files, seen = [], set()
        for h in hits:
            if h.is_dir or h.is_link or (h.inode is not None and h.inode in seen):
                continue
            if h.inode is not None:
                seen.add(h.inode)
            files.append(h)

        def name_key(h):
            n = os.path.basename(h.path)
            return n if s.case else n.casefold()

        def group_by(items, key):
            groups = {}
            for h in items:
                groups.setdefault(key(h), []).append(h)
            return [g for g in groups.values() if len(g) > 1]

        groups = [files]
        if "name" in s.dupes:
            groups = [g2 for g in groups for g2 in group_by(g, name_key)]
        if "size" in s.dupes or "hash" in s.dupes:  # gleicher Inhalt hat gleiche Größe
            groups = [g2 for g in groups for g2 in group_by(g, lambda h: h.size)]
        if "hash" in s.dupes:
            todo = sum(len(g) for g in groups)
            done, out = 0, []
            for g in groups:
                sums = {}
                for h in g:
                    if self.is_cancelled():
                        self.cancelled = True
                        break
                    done += 1
                    self.on_progress(_("Prüfsummen {done} von {todo}: {path}").format(done=done, todo=todo, path=h.path))
                    digest = file_hash(h.path, self.is_cancelled)
                    if digest is not None:
                        sums.setdefault(digest, []).append(h)
                out += [g2 for g2 in sums.values() if len(g2) > 1]
            groups = out
        elif len(groups) == 1 and groups[0] is files:  # kein Merkmal gewählt
            groups = []
        result = []
        groups.sort(key=lambda g: (-g[0].size, g[0].path))
        for n, g in enumerate(groups, 1):
            for h in sorted(g, key=lambda h: h.path):
                h.group = n
                result.append(h)
        if result:
            self.on_hits(result)
        return result


class SearchWorker(QObject):
    """Führt einen Searcher in einem Python-Thread aus; Signale landen im GUI-Thread."""
    hits = Signal(list)
    progress = Signal(str)
    finished = Signal(list)

    def __init__(self, spec: Spec):
        super().__init__()
        self.searcher = Searcher(spec, self.hits.emit, self.progress.emit)

    def start(self):
        t = threading.Thread(target=lambda: self.finished.emit(self.searcher.run()), daemon=True)
        t.start()
        return t

    def cancel(self):
        self.searcher.cancel()

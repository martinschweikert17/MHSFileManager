"""Archive: erkennen, auflisten, entpacken, erzeugen und ändern.

ZIP und TAR (auch .tar.gz/.tar.bz2/.tar.xz) laufen über die Python-Standardbibliothek und damit überall.
7z, RAR, ISO und CAB gehen über das Programm 7z (p7zip bzw. 7-Zip), falls installiert; RAR, ISO und CAB
nur lesen. Einzeln gepackte Dateien (.gz/.bz2/.xz) lassen sich entpacken.

Ändern (Hinzufügen, Löschen, Umbenennen) schreibt bei ZIP und TAR ein neues Archiv in eine temporäre
Datei daneben und ersetzt das alte erst, wenn alles geklappt hat.

Alle langen Vorgänge bekommen ein Job-Objekt: job.check() wirft Cancelled bei Abbruch,
job.report(erledigt, gesamt, name) meldet den Fortschritt.
"""
import bz2
import gzip
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from dataclasses import dataclass
from .i18n import _

IS_WIN = sys.platform.startswith("win")
CHUNK = 1024 * 1024


class ArchiveError(Exception):
    pass


class NeedPassword(ArchiveError):
    """Archiv ist verschlüsselt; wrong=True: das angegebene Passwort stimmt nicht."""

    def __init__(self, wrong=False):
        super().__init__(_("Falsches Passwort.") if wrong else _("Das Archiv ist verschlüsselt."))
        self.wrong = wrong


class Cancelled(Exception):
    pass


class Job:
    """Fortschritt und Abbruch für einen Vorgang (wird aus dem Arbeits-Thread benutzt)."""

    def __init__(self, report=None):
        self.cancelled = False
        self._report = report

    def check(self):
        if self.cancelled:
            raise Cancelled()

    def report(self, done, total, name=""):
        if self._report:
            self._report(done, total, name)


@dataclass
class Entry:
    name: str           # Pfad im Archiv, mit '/' getrennt, ohne '/' am Ende
    is_dir: bool
    size: int = 0
    packed: int = None  # None = unbekannt
    mtime: float = None


# -- Formate ---------------------------------------------------------------------------------------
_TAR_EXT = {".tar": "", ".tar.gz": "gz", ".tgz": "gz", ".tar.bz2": "bz2", ".tbz2": "bz2", ".tbz": "bz2",
            ".tar.xz": "xz", ".txz": "xz"}
_7Z_EXT = {".7z": True, ".rar": False, ".iso": False, ".cab": False}  # True = änderbar
_SINGLE_EXT = (".gz", ".bz2", ".xz")

# Formate zum Erzeugen: (Schlüssel, Bezeichnung, Endung)
CREATE_FORMATS = [("zip", "ZIP", ".zip"), ("tar.gz", _("TAR mit gzip"), ".tar.gz"),
                  ("tar.xz", _("TAR mit xz (klein, langsamer)"), ".tar.xz"), ("tar.bz2", _("TAR mit bzip2"), ".tar.bz2"),
                  ("tar", _("TAR (unkomprimiert)"), ".tar"), ("7z", _("7z (sehr klein, braucht 7z)"), ".7z")]

# Kompressionsstufen: (Schlüssel, Bezeichnung). Normal entspricht der Voreinstellung der Werkzeuge.
LEVELS = [("store", _("Ohne Kompression (am schnellsten)")), ("fast", _("Schnell")), ("normal", _("Normal")),
          ("small", _("Klein (langsam)"))]
_ZIP_LEVEL = {"fast": 1, "normal": 6, "small": 9}
_GZ_LEVEL = {"store": 0, "fast": 1, "normal": 6, "small": 9}
_BZ2_LEVEL = {"store": 1, "fast": 1, "normal": 9, "small": 9}  # bzip2: 1–9, Standard 9
_XZ_PRESET = {"store": 0, "fast": 1, "normal": 6, "small": 9}
_7Z_LEVEL = {"store": 0, "fast": 1, "normal": 5, "small": 9}


def levels(fmt):
    """Wählbare Stufen für ein Format (leer: keine Wahl, z.B. TAR)."""
    if fmt == "tar":
        return []
    if fmt == "tar.bz2":
        return [lv for lv in LEVELS if lv[0] != "store"]
    return LEVELS


def can_encrypt(fmt):
    """Verschlüsseln mit Passwort geht für ZIP und 7z – geschrieben wird dann mit 7z."""
    return fmt in ("zip", "7z") and seven_zip() is not None


def seven_zip():
    """Pfad zum 7z-Programm oder None."""
    for name in ("7z", "7zz", "7za"):
        p = shutil.which(name)
        if p:
            return p
    if IS_WIN:
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
            p = os.path.join(base, "7-Zip", "7z.exe")
            if os.path.isfile(p):
                return p
    return None


def _ext(path):
    low = path.lower()
    for e in sorted(list(_TAR_EXT) + list(_7Z_EXT) + list(_SINGLE_EXT) + [".zip", ".jar"], key=len, reverse=True):
        if low.endswith(e):
            return e
    return None


def kind(path):
    """'zip' | 'tar' | '7z' | 'single' | None (kein unterstütztes Archiv)."""
    e = _ext(path)
    if e in (".zip", ".jar"):
        return "zip"
    if e in _TAR_EXT:
        return "tar"
    if e in _7Z_EXT:
        return "7z" if seven_zip() else None
    if e in _SINGLE_EXT:
        return "single"
    return None


def is_archive(path):
    return os.path.isfile(path) and kind(path) is not None


def writable(path):
    """Lässt sich das Archiv ändern (Hinzufügen/Löschen/Umbenennen)?"""
    k = kind(path)
    return k in ("zip", "tar") or (k == "7z" and _7Z_EXT.get(_ext(path), False))


def stem(path):
    """Archivname ohne Endung: 'fotos.tar.gz' → 'fotos'."""
    name = os.path.basename(path)
    e = _ext(name)
    return name[:-len(e)] if e and len(name) > len(e) else os.path.splitext(name)[0]


def create_formats():
    return [f for f in CREATE_FORMATS if f[0] != "7z" or seven_zip()]


# -- Hilfsfunktionen -------------------------------------------------------------------------------
def _norm(name):
    return name.replace("\\", "/").strip("/")


def _unsafe(name):
    """Pfad, der aus dem Zielordner herausführen würde (absolut oder mit '..')."""
    n = name.replace("\\", "/")
    return n.startswith("/") or re.match(r"^[A-Za-z]:", n) is not None or ".." in n.split("/")


_WIN_BAD = re.compile(r'[<>:"|?*\x00-\x1f]')


def _target(dest, name):
    """Zielpfad für einen Archiv-Eintrag. Unter Windows werden dort unzulässige Zeichen (: ? * " < > |)
    durch '_' ersetzt und Punkte/Leerzeichen am Ende entfernt – wie es auch zipfile und 7-Zip tun."""
    parts = name.split("/")
    if IS_WIN:
        parts = [_WIN_BAD.sub("_", p).rstrip(". ") or "_" for p in parts]
    return os.path.join(dest, *parts)


def _with_parents(entries):
    """Fehlende Ordner-Einträge ergänzen (viele Archive speichern Ordner nur implizit)."""
    names = {e.name for e in entries}
    out = list(entries)
    for e in entries:
        parts = e.name.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            d = "/".join(parts[:i])
            if d not in names:
                names.add(d)
                out.append(Entry(d, True))
    return out


def _selected(names, members):
    """Gehört name zur Auswahl (members = Einträge/Ordner im Archiv, None = alles)?"""
    if members is None:
        return lambda n: True
    sel = [_norm(m) for m in members]
    return lambda n: any(n == m or n.startswith(m + "/") for m in sel)


def _walk_sources(sources):
    """(Pfad auf der Platte, Name im Archiv) für Dateien/Ordner samt Inhalt; Namen relativ zum Elternordner."""
    for src in sources:
        src = os.path.abspath(src)
        base = os.path.basename(src.rstrip("/\\"))
        yield src, base
        if os.path.isdir(src) and not os.path.islink(src):
            for root, dirs, files in os.walk(src):
                dirs.sort()
                rel = os.path.relpath(root, src)
                prefix = base if rel == "." else f"{base}/{rel.replace(os.sep, '/')}"
                for n in dirs + sorted(files):
                    yield os.path.join(root, n), f"{prefix}/{n}"


def _pairs_size(pairs):
    total = 0
    for p, _a in pairs:
        try:
            if os.path.isfile(p) and not os.path.islink(p):
                total += os.path.getsize(p)
        except OSError:
            pass
    return total


def _sources_size(sources):
    total = 0
    for path, _arc in _walk_sources(sources):
        try:
            if os.path.isfile(path) and not os.path.islink(path):
                total += os.path.getsize(path)
        except OSError:
            pass
    return max(total, 1)


def _replace_atomically(path, write):
    """write(tmp) schreibt das neue Archiv; danach ersetzt es das alte (Rechte bleiben erhalten)."""
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".mhsfm-", suffix=".tmp", dir=d)
    os.close(fd)
    try:
        write(tmp)
        try:
            shutil.copymode(path, tmp)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


class _Reader:
    """Liest aus src und prüft dabei auf Abbruch und meldet Fortschritt – so lässt sich auch eine einzelne
    große Datei, die tarfile in einem Stück schreibt, abbrechen."""

    def __init__(self, src, job, done, total, name):
        self.src, self.job, self.done, self.total, self.name = src, job, done, total, name

    def read(self, n=-1):
        self.job.check()
        buf = self.src.read(CHUNK if n is None or n < 0 or n > CHUNK else n)
        self.done += len(buf)
        self.job.report(self.done, self.total, self.name)
        return buf


def _tar_add(tf, path, arcname, job, done, total):
    """Wie tf.add(path, arcname, recursive=False), aber abbrechbar. Rückgabe: neuer Fortschritt."""
    info = tf.gettarinfo(path, arcname)
    if info is None:  # Sockets u.ä. lassen sich nicht archivieren
        return done
    if info.isreg():
        with open(path, "rb") as f:
            r = _Reader(f, job, done, total, arcname)
            tf.addfile(info, r)
        return r.done
    tf.addfile(info)
    job.report(done, total, arcname)
    return done


def _copy_stream(src, dst, job, done, total, name):
    while True:
        job.check()
        buf = src.read(CHUNK)
        if not buf:
            return done
        dst.write(buf)
        done += len(buf)
        job.report(done, total, name)


# -- ZIP -------------------------------------------------------------------------------------------
def _zip_entries(path):
    with zipfile.ZipFile(path) as zf:
        out = []
        for i in zf.infolist():
            n = _norm(i.filename)
            if not n:
                continue
            out.append(Entry(n, i.is_dir(), i.file_size, i.compress_size, time.mktime(i.date_time + (0, 0, -1))))
        return _with_parents(out), any(i.flag_bits & 0x1 for i in zf.infolist())


def _zip_extract(path, dest, members, overwrite, job, password):
    with zipfile.ZipFile(path) as zf:
        sel = _selected(None, members)
        infos = [i for i in zf.infolist() if _norm(i.filename) and sel(_norm(i.filename))]
        total, done = max(1, sum(i.file_size for i in infos)), 0
        pwd = password.encode() if password else None
        for i in infos:
            job.check()
            n = _norm(i.filename)
            if _unsafe(n):
                raise ArchiveError(_("Unsicherer Pfad im Archiv: {n}").format(n=n))
            target = _target(dest, n)
            if i.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            if os.path.lexists(target) and not overwrite:
                done += i.file_size
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            try:
                with zf.open(i, pwd=pwd) as src, open(target, "wb") as dst:
                    done = _copy_stream(src, dst, job, done, total, n)
            except (NotImplementedError, zipfile.BadZipFile) as e:  # z.B. AES-verschlüsselt (vor RuntimeError:
                if os.path.exists(target):                           # NotImplementedError ist eine davon)
                    os.remove(target)
                raise _Fallback7z(str(e)) from None
            except RuntimeError as e:  # verschlüsselt, kein/falsches Passwort
                if os.path.exists(target):
                    os.remove(target)
                msg = str(e).lower()
                if "password" in msg or "encrypted" in msg:
                    raise NeedPassword(wrong=bool(password)) from None
                raise
            t = time.mktime(i.date_time + (0, 0, -1))
            try:
                os.utime(target, (t, t))
            except OSError:
                pass


class _Fallback7z(ArchiveError):
    """ZIP-Eigenheit, die zipfile nicht kann (z.B. AES) – mit 7z versuchen."""


def _zip_rewrite(path, job, keep=lambda n: True, rename=lambda n: n, add=()):
    """Neues ZIP: vorhandene Einträge (gefiltert/umbenannt) plus add = [(Pfad, Name im Archiv)]."""
    def write(tmp):
        with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
            added = {a for _p, a in add}
            items = [i for i in zin.infolist() if keep(_norm(i.filename)) and rename(_norm(i.filename)) not in added]
            total = max(1, sum(i.file_size for i in items) + _pairs_size(add))
            done = 0
            for i in items:
                job.check()
                new = rename(_norm(i.filename)) + ("/" if i.is_dir() else "")
                info = zipfile.ZipInfo(new, i.date_time)
                info.compress_type, info.external_attr, info.comment = i.compress_type, i.external_attr, i.comment
                with zin.open(i) as src, zout.open(info, "w") as dst:
                    done = _copy_stream(src, dst, job, done, total, new)
            for p, a in add:
                done = _zip_add_file(zout, p, a, job, done, total)
    _replace_atomically(path, write)


def _zip_add_file(zf, path, arcname, job, done, total, level="normal"):
    job.check()
    if os.path.isdir(path) and not os.path.islink(path):
        zf.write(path, arcname + "/")
        return done
    info = zipfile.ZipInfo.from_file(path, arcname)
    if level == "store":
        info.compress_type = zipfile.ZIP_STORED
    else:
        info.compress_type = zipfile.ZIP_DEFLATED
        info._compresslevel = _ZIP_LEVEL.get(level, 6)  # ZipFile.open(info) übernimmt sonst keine Stufe
    with open(path, "rb") as src, zf.open(info, "w") as dst:
        return _copy_stream(src, dst, job, done, total, arcname)


# -- TAR -------------------------------------------------------------------------------------------
def _tar_mode(path, write=False):
    comp = _TAR_EXT[_ext(path)]
    return (f"w:{comp}" if comp else "w") if write else "r:*"


def _tar_entries(path):
    with tarfile.open(path, "r:*") as tf:
        out = [Entry(_norm(m.name), m.isdir(), m.size if m.isfile() else 0, None, m.mtime)
               for m in tf.getmembers() if _norm(m.name)]
    return _with_parents(out), False


def _tar_extract(path, dest, members, overwrite, job):
    with tarfile.open(path, "r:*") as tf:
        sel = _selected(None, members)
        items = [m for m in tf.getmembers() if _norm(m.name) and sel(_norm(m.name))]
        total, done = max(1, sum(m.size for m in items if m.isfile())), 0
        for m in items:
            job.check()
            n = _norm(m.name)
            if _unsafe(n) or (m.issym() or m.islnk()) and (_unsafe(m.linkname) or os.path.isabs(m.linkname)):
                raise ArchiveError(_("Unsicherer Pfad im Archiv: {n}").format(n=n))
            if m.isdev():
                continue  # keine Gerätedateien anlegen
            target = _target(dest, n)
            if os.path.lexists(target) and not m.isdir():
                if not overwrite:
                    done += m.size
                    continue
                os.remove(target)
            if m.isfile():
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with tf.extractfile(m) as src, open(target, "wb") as dst:
                    done = _copy_stream(src, dst, job, done, total, n)
                os.chmod(target, m.mode & 0o777)
                os.utime(target, (m.mtime, m.mtime))
            elif m.isdir():
                os.makedirs(target, exist_ok=True)
            elif m.issym():
                os.makedirs(os.path.dirname(target), exist_ok=True)
                try:
                    os.symlink(m.linkname, target)
                except (OSError, NotImplementedError):
                    pass  # z.B. Windows ohne Rechte für Links
            elif m.islnk():
                src = _target(dest, _norm(m.linkname))
                if os.path.isfile(src):
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    try:
                        os.link(src, target)
                    except OSError:
                        shutil.copy2(src, target)


def _tar_rewrite(path, job, keep=lambda n: True, rename=lambda n: n, add=()):
    def write(tmp):
        with tarfile.open(path, "r:*") as tin, tarfile.open(tmp, _tar_mode(path, write=True)) as tout:
            added = {a for _p, a in add}
            items = [m for m in tin.getmembers() if keep(_norm(m.name)) and rename(_norm(m.name)) not in added]
            total = max(1, sum(m.size for m in items if m.isfile()) + _pairs_size(add))
            done = 0
            for m in items:
                job.check()
                new = rename(_norm(m.name))
                if new != _norm(m.name):
                    m.name = new
                    m.pax_headers.pop("path", None)  # sonst gewinnt der alte Name aus dem PAX-Header
                if m.isfile():
                    with tin.extractfile(m) as src:
                        r = _Reader(src, job, done, total, m.name)
                        tout.addfile(m, r)
                    done = r.done
                else:
                    tout.addfile(m)
            for p, a in add:
                done = _tar_add(tout, p, a, job, done, total)
    _replace_atomically(path, write)


# -- 7z (Programm) ---------------------------------------------------------------------------------
_7Z_ENV = {"LC_ALL": "C.UTF-8", "LANGUAGE": ""}


def _7z_run(args, job=None, password=None, cwd=None):
    """7z ausführen: args = [Befehl, Schalter …, Archiv, Namen …]. Fortschritt aus '-bsp1'
    ('  42% 17 - name'). Rückgabe: Ausgabe."""
    exe = seven_zip()
    if not exe:
        raise ArchiveError(_("Für dieses Format wird 7z benötigt (Paket p7zip-full bzw. 7-Zip)."))
    # Passwort: 7z kennt nur -p…. Beim Lesen verhindert ein leeres -p, dass 7z auf der Konsole nachfragt;
    # beim Schreiben hieße es „mit leerem Passwort verschlüsseln“ – dort nur mit echtem Passwort.
    # Schalter müssen vor dem Archivnamen stehen.
    pw = [f"-p{password}"] if password else (["-p"] if args[0] in ("l", "x", "e", "t") else [])
    cmd = [exe, args[0]] + pw + ["-y", "-bsp1", "-bso1", "-bse1"] + args[1:]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            cwd=cwd, env=dict(os.environ, **_7Z_ENV),
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out, buf = [], b""
    try:
        while True:
            if job and job.cancelled:
                proc.kill()
                proc.wait()
                raise Cancelled()
            ch = proc.stdout.read1(4096) if hasattr(proc.stdout, "read1") else proc.stdout.read(1)
            if not ch:
                break
            buf += ch
            parts = re.split(rb"\r?\n|\r|\x08+", buf)
            buf = parts.pop()
            for p in parts:
                line = p.decode(errors="replace")
                out.append(line)
                m = re.match(r"\s*(\d+)%(?:\s+\d+)?(?:\s+[-+U]\s+(.*))?", line)
                if m and job:
                    job.report(int(m.group(1)), 100, m.group(2) or "")
        out.append(buf.decode(errors="replace"))
    finally:
        proc.stdout.close()
    rc = proc.wait()
    text = "\n".join(out)
    low = text.lower()
    if "wrong password" in low or "can not open encrypted archive" in low or "data error in encrypted" in low:
        raise NeedPassword(wrong=bool(password))
    if rc >= 2:
        errs = [ln.strip() for ln in out if ln.strip() and ("error" in ln.lower() or "cannot" in ln.lower()
                                                             or "can not" in ln.lower())]
        raise ArchiveError("\n".join(errs[-5:]) or _("7z beendet mit Code {rc}").format(rc=rc))
    return text


def _7z_entries(path, password=None):
    text = _7z_run(["l", "-slt", os.path.abspath(path)], password=password)
    body = text.split("\n----------\n", 1)[-1] if "\n----------\n" in text else ""
    out, encrypted = [], False
    for block in re.split(r"(?m)^(?=Path = )", body):  # jeder Eintrag beginnt mit „Path = “
        f = dict(re.findall(r"^([^=\n]+?) = (.*)$", block, re.M))
        if "Path" not in f:
            continue
        n = _norm(f["Path"])
        if not n:
            continue
        mtime = None
        if f.get("Modified"):
            try:
                mtime = time.mktime(time.strptime(f["Modified"][:19], "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                pass
        is_dir = f.get("Folder") == "+" or "D" in f.get("Attributes", "")[:1]
        packed = f.get("Packed Size")
        out.append(Entry(n, is_dir, int(f.get("Size") or 0), int(packed) if packed and packed.isdigit() else None,
                         mtime))
        encrypted = encrypted or f.get("Encrypted") == "+"
    return _with_parents(out), encrypted


def _listfile(names):
    fd, p = tempfile.mkstemp(prefix="mhsfm-", suffix=".lst")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(names) + "\n")
    return p


def _7z_extract(path, dest, members, overwrite, job, password):
    entries, _enc = _7z_entries(path, password)
    bad = [e.name for e in entries if _unsafe(e.name)]
    if bad:
        raise ArchiveError(_("Unsicherer Pfad im Archiv: {x}").format(x=bad[0]))
    args = ["x", f"-o{dest}", "-aoa" if overwrite else "-aos", "-scsUTF-8"]
    lst = None
    if members is not None:
        sel = _selected(None, members)
        lst = _listfile([e.name for e in entries if sel(e.name)])
        args.append(f"-i@{lst}")
    try:
        _7z_run(args + [os.path.abspath(path)], job, password)
    finally:
        if lst:
            os.remove(lst)


def _zip_encrypted(path):
    with zipfile.ZipFile(path) as zf:
        return any(i.flag_bits & 0x1 for i in zf.infolist())


def _check_password(path, password):
    """Vor dem Hinzufügen zu einem verschlüsselten Archiv: Passwort an der kleinsten Datei prüfen – sonst
    würden die neuen Dateien mit einem falschen Passwort verschlüsselt."""
    if not password:
        raise NeedPassword(wrong=False)
    files = [e for e in _7z_entries(path, password)[0] if not e.is_dir]
    if files:
        _7z_run(["t", os.path.abspath(path), min(files, key=lambda e: e.size).name], password=password)


def _7z_modify(path, job, delete=(), renames=(), add=(), password=None):
    """Ändern mit 7z (auch für verschlüsselte ZIPs). Mit Passwort bleibt die Verschlüsselung erhalten:
    bei 7z samt Dateinamen, bei ZIP mit AES-256 für neue Dateien."""
    enc = []
    if password:
        enc = ["-mhe=on"] if kind(path) == "7z" else ["-mem=AES256"]
    if delete:
        lst = _listfile(delete)
        try:
            _7z_run(["d", "-scsUTF-8", f"-i@{lst}"] + enc + [os.path.abspath(path)], job, password)
        finally:
            os.remove(lst)
    if renames:
        args = ["rn"] + enc + [os.path.abspath(path)]
        for old, new in renames:
            args += [old, new]
        _7z_run(args, job, password)
    if add:  # [(Pfad, Zielordner im Archiv)]: aus dem Elternordner hinzufügen, dann ggf. verschieben
        by_parent = {}
        for p, arc_dir in add:
            by_parent.setdefault((os.path.dirname(os.path.abspath(p)), arc_dir), []).append(os.path.basename(p))
        for (parent, arc_dir), names in by_parent.items():
            _7z_run(["a"] + enc + [os.path.abspath(path)] + [os.path.join(".", n) for n in names], job, password,
                    cwd=parent)
            if arc_dir:
                entries, _e = _7z_entries(path, password)
                pairs = []
                for e in entries:
                    top = e.name.split("/")[0]
                    if top in names and not e.name.startswith(arc_dir + "/"):
                        pairs += [e.name, f"{arc_dir}/{e.name}"]
                if pairs:
                    _7z_run(["rn"] + enc + [os.path.abspath(path)] + pairs, job, password)


# -- Einzeldatei (.gz/.bz2/.xz) --------------------------------------------------------------------
def _single_name(path):
    return os.path.basename(path)[:-len(_ext(path))] or _("entpackt")


def _single_extract(path, dest, overwrite, job):
    target = os.path.join(dest, _single_name(path))
    if os.path.lexists(target) and not overwrite:
        return
    total = max(1, os.path.getsize(path))
    opener = {".gz": gzip.GzipFile, ".bz2": bz2.BZ2File, ".xz": lzma.LZMAFile}[_ext(path)]
    with open(path, "rb") as raw, opener(fileobj=raw) if opener is gzip.GzipFile else opener(raw) as src, \
            open(target, "wb") as dst:
        while True:
            job.check()
            buf = src.read(CHUNK)
            if not buf:
                break
            dst.write(buf)
            job.report(min(raw.tell(), total), total, os.path.basename(target))


# -- Öffentliche Funktionen ------------------------------------------------------------------------
def list_entries(path, password=None):
    """(Einträge, verschlüsselt?) des Archivs."""
    k = kind(path)
    try:
        if k == "zip":
            return _zip_entries(path)
        if k == "tar":
            return _tar_entries(path)
        if k == "7z":
            return _7z_entries(path, password)
        if k == "single":
            return [Entry(_single_name(path), False, 0, os.path.getsize(path), os.path.getmtime(path))], False
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, lzma.LZMAError, OSError) as e:
        raise ArchiveError(_("Archiv kann nicht gelesen werden: {e}").format(e=e)) from None
    raise ArchiveError(_("Kein unterstütztes Archivformat."))


def extract(path, dest, members=None, overwrite=False, job=None, password=None):
    """members: Namen im Archiv (Ordner samt Inhalt) oder None für alles."""
    job = job or Job()
    os.makedirs(dest, exist_ok=True)
    k = kind(path)
    try:
        if k == "zip":
            try:
                return _zip_extract(path, dest, members, overwrite, job, password)
            except _Fallback7z as e:
                if not seven_zip():
                    raise ArchiveError(_("Dieses ZIP braucht 7z zum Entpacken ({e}).").format(e=e)) from None
                return _7z_extract(path, dest, members, overwrite, job, password)
        if k == "tar":
            return _tar_extract(path, dest, members, overwrite, job)
        if k == "7z":
            return _7z_extract(path, dest, members, overwrite, job, password)
        if k == "single":
            return _single_extract(path, dest, overwrite, job)
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, lzma.LZMAError) as e:
        raise ArchiveError(_("Archiv ist beschädigt: {e}").format(e=e)) from None
    raise ArchiveError(_("Kein unterstütztes Archivformat."))


def create(path, fmt, sources, job=None, level="normal", password=None):
    """Neues Archiv path im Format fmt (siehe CREATE_FORMATS) aus Dateien/Ordnern sources.
    level: siehe LEVELS. password (nur ZIP/7z, braucht 7z): AES-256; bei 7z auch die Dateinamen."""
    job = job or Job()
    total, done = _sources_size(sources), 0
    if fmt == "7z" or (fmt == "zip" and password):
        # in eine neue Datei schreiben (7z würde zu einem vorhandenen Archiv hinzufügen) und dann ersetzen
        tmp = os.path.join(os.path.dirname(os.path.abspath(path)), f".mhsfm-{os.getpid()}-{os.path.basename(path)}")
        opts = ["-t7z" if fmt == "7z" else "-tzip", f"-mx={_7Z_LEVEL.get(level, 5)}"]
        if password:
            opts.append("-mhe=on" if fmt == "7z" else "-mem=AES256")
        by_parent = {}
        for s in sources:
            by_parent.setdefault(os.path.dirname(os.path.abspath(s)), []).append(os.path.basename(s.rstrip("/\\")))
        try:
            for parent, names in by_parent.items():
                _7z_run(["a"] + opts + [tmp] + [os.path.join(".", n) for n in names], job,
                        password=password, cwd=parent)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        return

    def write(tmp):
        nonlocal done
        if fmt == "zip":
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
                for p, a in _walk_sources(sources):
                    done = _zip_add_file(zf, p, a, job, done, total, level)
        else:
            comp = fmt.split(".", 1)[1] if "." in fmt else ""
            kw = {}
            if comp in ("gz", "bz2"):
                kw["compresslevel"] = (_GZ_LEVEL if comp == "gz" else _BZ2_LEVEL).get(level, 6)
            elif comp == "xz":
                kw["preset"] = _XZ_PRESET.get(level, 6)
            with tarfile.open(tmp, f"w:{comp}" if comp else "w", **kw) as tf:
                for p, a in _walk_sources(sources):
                    done = _tar_add(tf, p, a, job, done, total)

    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".mhsfm-", suffix=".tmp", dir=d)
    os.close(fd)
    try:
        write(tmp)
        os.chmod(tmp, 0o666 & ~_umask())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _umask():
    m = os.umask(0)
    os.umask(m)
    return m


def _need_7z_for_encrypted_zip():
    """Verschlüsselte ZIPs ändert 7z (Python kann sie nicht neu schreiben)."""
    if not seven_zip():
        raise ArchiveError(_("Verschlüsselte ZIP-Archive lassen sich nur mit 7z ändern (Paket p7zip-full bzw. 7-Zip)."))
    return "7z"


def add(path, files, arc_dir="", job=None, password=None):
    """Dateien/Ordner (samt Inhalt) in den Ordner arc_dir des Archivs aufnehmen; gleichnamige ersetzen."""
    job = job or Job()
    arc_dir = _norm(arc_dir)
    k = kind(path)
    if k == "zip" and _zip_encrypted(path):
        k = _need_7z_for_encrypted_zip()
    if k == "7z":
        if _7z_entries(path, password)[1]:
            _check_password(path, password)
        return _7z_modify(path, job, add=[(f, arc_dir) for f in files], password=password)
    pairs = [(p, f"{arc_dir}/{a}" if arc_dir else a) for p, a in _walk_sources(files)]
    if k == "zip":
        return _zip_rewrite(path, job, add=pairs)
    if k == "tar":
        return _tar_rewrite(path, job, add=pairs)
    raise ArchiveError(_("Dieses Archiv lässt sich nicht ändern."))


def delete(path, members, job=None, password=None):
    """Einträge (Ordner samt Inhalt) aus dem Archiv entfernen."""
    job = job or Job()
    sel = _selected(None, members)
    k = kind(path)
    if k == "zip" and _zip_encrypted(path):
        k = _need_7z_for_encrypted_zip()
    if k == "7z":
        entries, _e = _7z_entries(path, password)
        return _7z_modify(path, job, delete=[e.name for e in entries if sel(e.name)], password=password)
    if k == "zip":
        return _zip_rewrite(path, job, keep=lambda n: not sel(n))
    if k == "tar":
        return _tar_rewrite(path, job, keep=lambda n: not sel(n))
    raise ArchiveError(_("Dieses Archiv lässt sich nicht ändern."))


def rename(path, old, new, job=None, password=None):
    """Eintrag old (Datei oder Ordner samt Inhalt) in new umbenennen (jeweils voller Pfad im Archiv)."""
    job = job or Job()
    old, new = _norm(old), _norm(new)

    def ren(n):
        return new + n[len(old):] if n == old or n.startswith(old + "/") else n
    k = kind(path)
    if k == "zip" and _zip_encrypted(path):
        k = _need_7z_for_encrypted_zip()
    if k == "7z":
        entries, _e = _7z_entries(path, password)
        pairs = [(e.name, ren(e.name)) for e in entries if ren(e.name) != e.name]
        return _7z_modify(path, job, renames=pairs, password=password)
    if k == "zip":
        return _zip_rewrite(path, job, rename=ren)
    if k == "tar":
        return _tar_rewrite(path, job, rename=ren)
    raise ArchiveError(_("Dieses Archiv lässt sich nicht ändern."))

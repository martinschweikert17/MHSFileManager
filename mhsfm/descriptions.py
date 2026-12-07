"""Beschreibungen zu Dateien und Ordnern – ohne Datenbank.

Zwei Speicherorte, die sich ergänzen:

1. Am Objekt selbst (bevorzugt):
   - Linux/macOS: erweitertes Attribut ``user.xdg.comment`` (Freedesktop-Standard, auch KDE/Dolphin)
   - Windows: NTFS-Datenstrom ``datei:comment``
   Die Beschreibung wandert mit der Datei, auch wenn andere Programme sie verschieben oder umbenennen.
   FAT/exFAT, manche Netzlaufwerke und Symlinks können das nicht.

2. ``descript.ion`` im Ordner (wie 4DOS, Total Commander, Double Commander): eine Textzeile je Eintrag,
   ``name beschreibung`` bzw. ``"name mit leerzeichen" beschreibung``. Geht überall, kann aber veralten, wenn
   ein anderes Programm umbenennt (die Beschreibung fehlt dann nur; verwaiste Zeilen werden beim nächsten
   Schreiben entfernt).

Lesen (get): Attribut, sonst descript.ion. Schreiben (put) je nach ``mode``:
  'auto'     Attribut, wenn das Dateisystem es kann, sonst descript.ion
  'xattr'    nur Attribut (Fehler, wenn nicht möglich)
  'descript' nur descript.ion
Wird in den einen Ort geschrieben, wird der andere für diesen Eintrag geleert – so gibt es keine zwei
widersprüchlichen Beschreibungen.

Thread-sicher (Kopieren/Verschieben laufen im Hintergrund).
"""
import errno
import os
import sys
import tempfile
import threading
from .i18n import _

IS_WIN = sys.platform == "win32"
XATTR = "user.xdg.comment"
STREAM = ":comment"
DESC_NAMES = ("descript.ion", "DESCRIPT.ION")
MODES = (("auto", _("Automatisch (am Objekt, sonst descript.ion)")), ("xattr", _("Nur am Objekt (Dateiattribut)")),
         ("descript", _("Nur descript.ion im Verzeichnis")))
_TC_MULTILINE = "\x04\xc2"  # Total Commander: Kennung für mehrzeilige Beschreibungen

mode = "auto"
_lock = threading.RLock()
_cache = {}  # Ordner -> (Signatur, Pfad der descript.ion oder None, {Schlüssel: (Name, Text)})


class DescriptionError(OSError):
    pass


def normalize(text):
    """Beschreibungen sind einzeilig."""
    return " ".join((text or "").split())


def _key(name):
    return name.lower() if IS_WIN else name


def is_desc_file(name):
    return name.lower() == "descript.ion"


# -- am Objekt ---------------------------------------------------------------------------------------
def _attr_get(path):
    """Text oder None (nicht vorhanden / nicht unterstützt)."""
    try:
        if IS_WIN:
            with open(path + STREAM, encoding="utf-8") as f:
                return normalize(f.read()) or None
        return normalize(os.getxattr(path, XATTR, follow_symlinks=False).decode("utf-8", "replace")) or None
    except (OSError, AttributeError, ValueError):
        return None


def _attr_set(path, text):
    """Setzen (text) bzw. entfernen (leer). Wirft OSError, wenn das Dateisystem es nicht kann."""
    if IS_WIN:
        if text:
            with open(path + STREAM, "w", encoding="utf-8") as f:
                f.write(text)
        else:
            try:
                os.remove(path + STREAM)
            except FileNotFoundError:
                pass
        return
    if not hasattr(os, "setxattr"):
        raise OSError(errno.ENOTSUP, _("Dateiattribute werden hier nicht unterstützt"))
    if text:
        os.setxattr(path, XATTR, text.encode("utf-8"), follow_symlinks=False)
    else:
        try:
            os.removexattr(path, XATTR, follow_symlinks=False)
        except OSError as e:
            if e.errno not in (errno.ENODATA, getattr(errno, "ENOATTR", errno.ENODATA), errno.ENOTSUP,
                               errno.EOPNOTSUPP):
                raise


# -- descript.ion -------------------------------------------------------------------------------------
def _find_desc(d):
    for n in DESC_NAMES:
        p = os.path.join(d, n)
        if os.path.isfile(p):
            return p
    return None


def _signature(p):
    try:
        st = os.stat(p)
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def _decode(data):
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")  # ältere Total-Commander-Dateien (ANSI)


def parse(text):
    """{Schlüssel: (Name, Beschreibung)} aus dem Inhalt einer descript.ion."""
    out = {}
    for line in text.splitlines():
        line = line.rstrip("\r\n")
        if not line.strip():
            continue
        if line.startswith('"'):
            end = line.find('"', 1)
            if end < 0:
                continue
            name, rest = line[1:end], line[end + 1:]
        else:
            parts = line.split(None, 1)
            name, rest = parts[0], (parts[1] if len(parts) > 1 else "")
        if _TC_MULTILINE in rest:
            rest = rest.split(_TC_MULTILINE, 1)[0].replace("\\n", " ")
        text_ = normalize(rest)
        if name and text_:
            out[_key(name)] = (name, text_)
    return out


def format_entries(entries):
    lines = []
    for name, text in sorted(entries.values(), key=lambda e: e[0].lower()):
        n = f'"{name}"' if any(c.isspace() for c in name) else name
        lines.append(f"{n} {text}")
    return "\n".join(lines) + "\n" if lines else ""


def _load(d):
    """(Pfad der descript.ion oder None, Einträge) – mit Zwischenspeicher, der Änderungen von außen bemerkt."""
    with _lock:
        p = _find_desc(d)
        sig = _signature(p) if p else None
        hit = _cache.get(d)
        if hit and hit[0] == sig and hit[1] == p:
            return p, hit[2]
        entries = {}
        if p:
            try:
                with open(p, "rb") as f:
                    entries = parse(_decode(f.read()))
            except OSError:
                entries = {}
        _cache[d] = (sig, p, entries)
        return p, entries


def _save(d, entries):
    """descript.ion schreiben (UTF-8 mit BOM, wie Total Commander) bzw. löschen, wenn leer. Einträge zu nicht
    mehr vorhandenen Dateien werden dabei entfernt."""
    with _lock:
        p, _old = _load(d)
        entries = {k: v for k, v in entries.items() if os.path.lexists(os.path.join(d, v[0]))}
        target = p or os.path.join(d, DESC_NAMES[0])
        if not entries:
            if p:
                os.remove(p)
        else:
            data = ("﻿" + format_entries(entries)).encode("utf-8")
            if IS_WIN:  # versteckte Datei: direkt schreiben (Ersetzen versteckter Dateien kann scheitern)
                with open(target, "r+b" if os.path.exists(target) else "wb") as f:
                    f.write(data)
                    f.truncate()
                _hide(target)
            else:
                fd, tmp = tempfile.mkstemp(prefix=".descript-", dir=d)
                try:
                    with os.fdopen(fd, "wb") as f:
                        f.write(data)
                    if p:
                        try:
                            os.chmod(tmp, os.stat(p).st_mode & 0o7777)
                        except OSError:
                            pass
                    else:
                        os.chmod(tmp, 0o666 & ~_umask())
                    os.replace(tmp, target)
                except BaseException:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                    raise
        _cache.pop(d, None)


def _umask():
    m = os.umask(0)
    os.umask(m)
    return m


def _hide(path):
    try:
        import ctypes
        attrs = ctypes.windll.kernel32.GetFileAttributesW(path)
        if attrs != -1 and not attrs & 2:
            ctypes.windll.kernel32.SetFileAttributesW(path, attrs | 2)
    except (OSError, AttributeError):
        pass


def _desc_get(path):
    d, name = os.path.split(os.path.normpath(path))
    _p, entries = _load(d)
    e = entries.get(_key(name))
    return e[1] if e else None


def _desc_set(path, text):
    d, name = os.path.split(os.path.normpath(path))
    with _lock:
        _p, entries = _load(d)
        if not text and _key(name) not in entries:
            return
        entries = dict(entries)
        if text:
            entries[_key(name)] = (name, text)
        else:
            entries.pop(_key(name), None)
        _save(d, entries)


# -- öffentlich ---------------------------------------------------------------------------------------
def get(path):
    """Beschreibung oder ''."""
    if not path:
        return ""
    return _attr_get(path) or _desc_get(path) or ""


def attr_get(path):
    """Nur die Beschreibung am Objekt (für Dateien in kopierten Ordnern – deren descript.ion wird ohnehin
    mitkopiert)."""
    return _attr_get(path) or ""


def where(path):
    """'xattr', 'descript' oder '' – wo die Beschreibung gerade steht."""
    if _attr_get(path):
        return "xattr"
    if _desc_get(path):
        return "descript"
    return ""


def put(path, text, how=None):
    """Beschreibung setzen (leer = entfernen). Rückgabe: 'xattr', 'descript' oder '' (entfernt).
    Wirft OSError, wenn es nicht geht."""
    text = normalize(text)
    how = how or mode
    if not text:
        errs = []
        for fn in (_attr_set, _desc_set):
            try:
                fn(path, "")
            except OSError as e:
                errs.append(e)
        if get(path):
            raise errs[0] if errs else DescriptionError(_("Beschreibung ließ sich nicht entfernen"))
        return ""
    if how in ("auto", "xattr"):
        try:
            _attr_set(path, text)
        except OSError as e:
            if how == "xattr":
                raise DescriptionError(e.errno, _("Dateiattribut nicht möglich: {x}").format(x=e.strerror or e)) from None
        else:
            try:
                _desc_set(path, "")  # alte Zeile in descript.ion entfernen
            except OSError:
                pass
            return "xattr"
    _desc_set(path, text)
    try:
        _attr_set(path, "")  # ein veraltetes Attribut hätte beim Lesen Vorrang
    except OSError:
        pass
    return "descript"


def renamed(pairs):
    """Nach dem Umbenennen/Verschieben von (alt, neu): Einträge in descript.ion nachziehen. Attribute wandern
    von selbst mit (gleiches Dateisystem). Tauschungen (a→b, b→a) werden richtig behandelt."""
    pairs = [(os.path.normpath(a), os.path.normpath(b)) for a, b in pairs]
    moved = []
    with _lock:
        by_dir = {}
        for old, new in pairs:
            by_dir.setdefault(os.path.dirname(old), []).append((old, new))
        for d, items in by_dir.items():
            _p, entries = _load(d)
            if not entries:
                continue
            entries = dict(entries)
            take = [(new, entries.pop(_key(os.path.basename(old)), None)) for old, new in items]
            same_dir = [(new, e) for new, e in take if e and os.path.dirname(new) == d]
            for new, e in same_dir:
                entries[_key(os.path.basename(new))] = (os.path.basename(new), e[1])
            moved += [(new, e[1]) for new, e in take if e and os.path.dirname(new) != d]
            if any(e for _n, e in take):
                try:
                    _save(d, entries)
                except OSError:
                    pass
    for new, text in moved:  # in einen anderen Ordner: dort neu ablegen
        try:
            if not _attr_get(new):
                put(new, text)
        except OSError:
            pass


def removed(paths):
    """Nach dem Löschen: Zeilen aus descript.ion entfernen."""
    for p in paths:
        try:
            _desc_set(p, "")
        except OSError:
            pass


def carry(src_text, dst):
    """Nach dem Kopieren/Verschieben: Beschreibung der Quelle (vorher mit get() gelesen) am Ziel herstellen,
    falls sie nicht schon mitgekommen ist (z.B. auf einen USB-Stick oder vom descript.ion-Ordner)."""
    try:
        if get(dst) != (src_text or ""):
            put(dst, src_text or "")
    except OSError:
        pass


def invalidate(directory=None):
    with _lock:
        if directory is None:
            _cache.clear()
        else:
            _cache.pop(os.path.normpath(directory), None)

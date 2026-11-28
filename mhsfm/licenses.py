"""Lizenzen: die eigene (MIT), der Qt-Hinweis (LGPL-3.0) und die der mitgelieferten Bibliotheken.

Die Texte liegen im Quellcode unter LICENSE und licenses/. In der Programmdatei (PyInstaller) packt
build.py sie nach licenses/ dazu, samt THIRD-PARTY-LICENSES.txt, das third_party_text() beim Bauen aus den
Paket-Metadaten erzeugt (dort gibt es keine Metadaten mehr).
"""
import os
import re
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THIRD_PARTY = "THIRD-PARTY-LICENSES.txt"
# Laufzeit-Abhängigkeiten (requirements.txt); deren Abhängigkeiten werden mit erfasst
TOP = ("PySide6-Essentials", "keyring")


def _dir():
    """Ordner mit den Lizenztexten (Programmdatei: im entpackten Paket, sonst im Quellcode)."""
    base = getattr(sys, "_MEIPASS", None)
    return os.path.join(base, "licenses") if base else os.path.join(_ROOT, "licenses")


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def own_license():
    base = getattr(sys, "_MEIPASS", None)
    return _read(os.path.join(_dir(), "LICENSE") if base else os.path.join(_ROOT, "LICENSE"))


def qt_notice():
    return _read(os.path.join(_dir(), "QT-NOTICE.txt"))


def lgpl():
    return _read(os.path.join(_dir(), "LGPL-3.0.txt"))


def gpl():
    return _read(os.path.join(_dir(), "GPL-3.0.txt"))


def _distributions():
    """Installierte Laufzeit-Pakete (TOP samt Abhängigkeiten für dieses System), sortiert."""
    from importlib import metadata
    seen, todo, out = set(), list(TOP), []
    while todo:
        name = todo.pop()
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue  # nur auf anderen Systemen/Python-Versionen nötig
        out.append(dist)
        for req in dist.requires or []:
            if "extra ==" in req:
                continue
            todo.append(re.match(r"[A-Za-z0-9_.-]+", req).group(0))
    return sorted(out, key=lambda d: d.metadata["Name"].lower())


def _license_files(dist):
    files = [f for f in dist.files or []
             if re.search(r"licen[cs]e|copying|notice|authors", str(f), re.I) and ".dist-info" in str(f)]
    return [(os.path.basename(str(f)), dist.locate_file(f)) for f in files]


def third_party_text():
    """Lizenzen aller mitgelieferten Bibliotheken als ein Text (aus den Paket-Metadaten)."""
    parts = ["Lizenzen der mitgelieferten Software / Third-party licenses",
             "=" * 60, ""]
    py = os.path.join(os.path.dirname(os.__file__), "LICENSE.txt")
    if not os.path.exists(py):
        py = os.path.join(sys.base_prefix, "LICENSE.txt")
    parts += [f"Python {sys.version.split()[0]} – Python Software Foundation License",
              "-" * 60, _read(py).strip() or "https://docs.python.org/3/license.html", ""]
    for dist in _distributions():
        md = dist.metadata
        name, ver = md["Name"], md["Version"]
        lic = md.get("License-Expression") or md.get("License") or ""
        if not lic or len(lic) > 120:
            lic = ", ".join(c.split("::")[-1].strip() for c in md.get_all("Classifier") or [] if "License" in c)
        parts += [f"{name} {ver} – {lic}", "-" * 60]
        if name.lower() in ("pyside6-essentials", "shiboken6"):
            parts += ["Siehe QT-NOTICE.txt und LGPL-3.0.txt / see QT-NOTICE.txt and LGPL-3.0.txt.", ""]
            continue
        texts = [_read(p).strip() for _n, p in _license_files(dist)]
        texts = [t for t in texts if t]
        parts += (texts or [md.get("Home-page") or md.get("Project-URL") or "(kein Lizenztext im Paket)"])
        parts.append("")
    parts += ["PyInstaller (Startprogramm der Programmdatei) – GPL-2.0-or-later mit Ausnahme", "-" * 60,
              "Die Ausnahme der PyInstaller-Lizenz erlaubt ausdrücklich, mit PyInstaller gebaute Programme unter",
              "beliebiger Lizenz weiterzugeben. / The PyInstaller bootloader exception allows distributing",
              "programs built with PyInstaller under any license. https://pyinstaller.org/en/stable/license.html", ""]
    return "\n".join(parts)


def third_party():
    """Programmdatei: der beim Bauen erzeugte Text; aus dem Quellcode: frisch erzeugt."""
    if getattr(sys, "frozen", False):
        return _read(os.path.join(_dir(), THIRD_PARTY))
    return third_party_text()

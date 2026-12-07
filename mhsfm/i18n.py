"""Sprache der Oberfläche: Deutsch (Ausgangssprache) oder Englisch.

Die Texte stehen deutsch im Code und laufen durch _(); unter Englisch liefert _() die
Übersetzung aus lang_en.py. Viele Texte entstehen schon beim Laden der Module, daher steht
die Sprache beim ersten Import fest – ein Wechsel in den Einstellungen wirkt nach dem Neustart.

Wahl (Einstellung "language"): "system" (Deutsch, wenn die Systemsprache Deutsch ist, sonst
Englisch), "de" oder "en". Die Umgebungsvariable MHSFM_LANG geht vor (Tests, Ausprobieren).
"""
import os

from PySide6.QtCore import QLocale, QSettings

from . import APP_NAME

CHOICES = ("system", "de", "en")


def choice():
    """Die eingestellte Wahl (system/de/en)."""
    v = os.environ.get("MHSFM_LANG", "").strip().lower() or QSettings(APP_NAME, APP_NAME).value("language", "system")
    return v if v in CHOICES else "system"


def resolve(c):
    if c in ("de", "en"):
        return c
    return "de" if QLocale.system().language() == QLocale.German else "en"


LANG = resolve(choice())
_EN = None


def _table():
    global _EN
    if _EN is None:
        from .lang_en import EN
        _EN = EN
    return _EN


def _(text):
    """Übersetzt einen deutschen Text in die eingestellte Sprache (fehlt die Übersetzung: deutsch)."""
    if LANG == "de":
        return text
    return _table().get(text, text)


def ngettext(singular, plural, n):
    """Einzahl/Mehrzahl, z.B. ngettext("{n} Datei", "{n} Dateien", n).format(n=n)."""
    if LANG == "de":
        return singular if n == 1 else plural
    t = _table()
    return t.get(singular, singular) if n == 1 else t.get(plural, plural)


def qt_locale():
    """QLocale für Qt (Standardknöpfe, Dialoge, Typbezeichnungen, Datumsformat): die des Systems, wenn sie
    die gewählte Sprache spricht, sonst Deutsch bzw. Englisch."""
    system = QLocale.system()
    want = QLocale.German if LANG == "de" else QLocale.English
    return system if system.language() == want else QLocale(want)


def dec(text):
    """Dezimalzeichen: „3,2 MB“ auf Deutsch, „3.2 MB“ auf Englisch (text mit Punkt erzeugt)."""
    return text.replace(".", ",") if LANG == "de" else text


def num(n):
    """Ganze Zahl mit Tausendertrennung: 1.234.567 bzw. 1,234,567."""
    s = f"{n:,}"
    return s.replace(",", ".") if LANG == "de" else s


def n_dirs(n):
    """„1 Verzeichnis“, „3 Verzeichnisse“."""
    return ngettext("{n} Verzeichnis", "{n} Verzeichnisse", n).format(n=n)


def n_files(n):
    """„1 Datei“, „3 Dateien“."""
    return ngettext("{n} Datei", "{n} Dateien", n).format(n=n)

"""Kleine Qt-Hilfen."""
import sys

from PySide6.QtCore import QElapsedTimer, QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu


class _RightClickGuard(QObject):
    """Kontextmenü: die rechte Maustaste kurz nach dem Öffnen ignorieren.

    Unter Linux öffnet sich das Menü schon beim Drücken. Bewegt sich die Maus bis zum Loslassen ein paar
    Pixel, löst Qt sonst den Eintrag darunter aus (meist „Öffnen“) und das Menü verschwindet sofort; ebenso
    schließt ein zweiter Klick (prellende Taste) es gleich wieder. Längeres Halten, Ziehen und Loslassen auf
    einem Eintrag wählt ihn weiterhin aus."""

    def __init__(self, menu):
        super().__init__(menu)
        self._time = QElapsedTimer()
        self._time.start()
        menu.installEventFilter(self)

    def eventFilter(self, obj, e):
        if e.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.MouseButtonRelease) \
                and e.button() == Qt.RightButton:
            return self._time.elapsed() < QApplication.doubleClickInterval()
        return False


def run_modal(widget, *args):
    """widget.exec(*args) für Dialoge, Meldungsfenster und Kontextmenüs, danach das Objekt löschen.

    Ohne das bleiben solche Objekte (mit Eltern-Fenster, aber ohne Python-Verweis) bis zum Programmende
    hängen. Beim Beenden räumen Python und Qt sie dann in unverträglicher Reihenfolge ab, was zu
    Speicherfehlern führt („shared QObject was deleted directly“). deleteLater() wirkt erst in der nächsten
    Runde der Ereignisschleife – Werte aus dem Dialog lassen sich also direkt danach noch lesen."""
    if isinstance(widget, QMenu):
        _RightClickGuard(widget)  # gehört dem Menü und wird mit ihm gelöscht
    try:
        return widget.exec(*args)
    finally:
        widget.deleteLater()


def pick_dir(parent, title, start=""):
    """Verzeichnis auswählen, "" bei Abbruch.

    Unter Linux mit dem Qt-eigenen Dialog: Geht man im GTK-Dialog eine Ebene höher, markiert er das
    Verzeichnis, aus dem man kommt, und „Öffnen“ liefert dieses statt des angezeigten – die Auswahl änderte
    also nichts."""
    opts = QFileDialog.ShowDirsOnly
    if sys.platform.startswith("linux"):
        opts |= QFileDialog.DontUseNativeDialog
    return QFileDialog.getExistingDirectory(parent, title, start, opts)

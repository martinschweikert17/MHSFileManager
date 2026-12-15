"""Ausgabebereich am unteren Fensterrand: zeigt, was gestartete Programme und Netzwerkverbindungen ausgeben.

Gestartete Programme sollen weiterlaufen, wenn der Dateimanager beendet wird. Sie laufen deshalb in einer
eigenen Sitzung und schreiben ihre Ausgabe nicht in eine Pipe (die mit dem Dateimanager verschwände),
sondern in eine temporäre Datei, die hier regelmäßig nachgelesen wird, solange das Programm läuft.
Danach wird die Datei gelöscht.
"""
import locale
import os
import subprocess
import sys
import tempfile
import time

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QFontDatabase, QPalette, QTextCursor
from PySide6.QtWidgets import QAbstractButton, QDockWidget, QPlainTextEdit

from .qtutil import run_modal
from .theme import tint
from .i18n import _

IS_WIN = sys.platform == "win32"
MAX_LINES = 5000
QUIET_TAIL = 20  # so viele letzte Zeilen zeigt ein still gestartetes Programm, wenn es mit Fehler endet


def add_float_tooltip(dock):
    """Tooltip für den Ablösen-Knopf in der Titelleiste eines Docks (Qt gibt ihm keinen)."""
    button = dock.findChild(QAbstractButton, "qt_dockwidget_floatbutton")
    if button:
        button.setToolTip(_("Als eigenes Fenster ablösen / wieder andocken"))


def _decode(data):
    """Meist UTF-8; Windows-Programme schreiben oft in der Codepage des Systems."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode(locale.getpreferredencoding(False) or "latin-1", errors="replace")


class _Watched:
    def __init__(self, name, proc, path, quiet=False):
        self.name, self.proc, self.path, self.pos = name, proc, path, 0
        self.quiet = quiet
        self.partial = b""


class OutputLog(QObject):
    """Sammelstelle für Ausgaben. text(Zeilen) geht an den Ausgabebereich; auch aus Threads aufrufbar
    (Signal)."""
    text = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._watched = []
        self._timer = QTimer(self)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self._poll)

    def write(self, source, text):
        """Mehrzeiligen Text mit Uhrzeit und Herkunft ausgeben (leere Zeilen werden weggelassen)."""
        lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
        lines = [ln for ln in lines if ln.strip()]
        if lines:
            stamp = time.strftime("%H:%M:%S")
            self.text.emit("\n".join(f"{stamp} [{source}] {ln}" for ln in lines))

    # -- Programme starten -------------------------------------------------------------------------
    def start_quiet(self, program, args, cwd=None):
        """Wie start(), aber die Ausgabe erscheint nur, wenn das Programm mit Fehler endet. Für Desktop-
        Anwendungen: Browser u.ä. geben ständig belanglose Meldungen aus (GTK-Module, Chromium-Interna)."""
        return self.start(program, args, cwd, quiet=True)

    def start(self, program, args, cwd=None, quiet=False):
        """Programm losgelöst starten und seine Ausgabe mitlesen. Rückgabe: Erfolg."""
        fd, log = tempfile.mkstemp(prefix="mhsfm-out-", suffix=".log")
        if IS_WIN:  # eigene Prozessgruppe, kein Konsolenfenster (die Ausgabe landet ja hier)
            kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
        else:  # eigene Sitzung: Strg+C o.ä. im Dateimanager trifft das Programm nicht
            kw = {"start_new_session": True}
        try:
            with os.fdopen(fd, "ab") as out:
                proc = subprocess.Popen([program, *args], cwd=cwd or None, stdin=subprocess.DEVNULL, stdout=out,
                                        stderr=subprocess.STDOUT, **kw)
        except OSError as e:
            os.remove(log)
            self.write(os.path.basename(program), _("Start fehlgeschlagen: {x}").format(x=e.strerror or e))
            return False
        name = os.path.basename(program)
        self._watched.append(_Watched(name, proc, log, quiet))
        self._timer.start()
        return True

    def _poll(self):
        for w in list(self._watched):
            code = w.proc.poll()  # vor dem Lesen prüfen, damit nichts vom Ende verloren geht; räumt auch ab
            if not w.quiet:
                self._read(w, final=code is not None)
            elif code:
                self._read_tail(w)
            if code is not None:
                if code:
                    self.write(w.name, _("beendet mit Code {code}").format(code=code))
                self._watched.remove(w)
                try:
                    os.remove(w.path)
                except OSError:
                    pass
        if not self._watched:
            self._timer.stop()

    def _read(self, w, final=False):
        try:
            with open(w.path, "rb") as f:
                f.seek(w.pos)
                data = f.read(1 << 20)
                w.pos = f.tell()
        except OSError:
            return
        data = w.partial + data
        if not final:  # unvollständige letzte Zeile aufheben
            cut = data.rfind(b"\n") + 1
            data, w.partial = data[:cut], data[cut:]
        if data:
            self.write(w.name, _decode(data))

    def _read_tail(self, w):
        """Die letzten Zeilen der Ausgabe (still gestartetes Programm, das mit Fehler geendet hat)."""
        try:
            with open(w.path, "rb") as f:
                f.seek(max(0, os.path.getsize(w.path) - (1 << 16)))
                data = f.read()
        except OSError:
            return
        self.write(w.name, _decode(b"\n".join(data.splitlines()[-QUIET_TAIL:])))

    def stop(self):
        """Beim Beenden: noch Vorhandenes lesen; die Programme laufen weiter, ihre Ausgabe geht ins Leere
        (die Datei wird gelöscht – unter Linux schreiben sie in die dann namenlose Datei)."""
        self._timer.stop()
        for w in self._watched:
            try:
                os.remove(w.path)
            except OSError:
                pass  # Windows: Datei noch geöffnet – bleibt im Temp-Ordner
        self._watched.clear()


class OutputDock(QDockWidget):
    """Der Ausgabebereich: nur lesbar, mit Rollbalken. Kontextmenü: Leeren, automatisch einblenden."""
    autoShowChanged = Signal(bool)

    def __init__(self, log: OutputLog, parent=None, auto_show=True):
        super().__init__(_("Ausgabe"), parent)
        self.setObjectName("output_dock")
        self.setAllowedAreas(Qt.BottomDockWidgetArea | Qt.TopDockWidgetArea)
        self.auto_show = auto_show
        self.edit = QPlainTextEdit()
        self.edit.setReadOnly(True)
        self.edit.setMaximumBlockCount(MAX_LINES)
        self.edit.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.edit.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.edit.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.edit.setContextMenuPolicy(Qt.CustomContextMenu)
        self.edit.customContextMenuRequested.connect(self._menu)
        self.edit.setPlaceholderText(_("Hier erscheinen Ausgaben gestarteter Programme und von Netzwerkverbindungen."))
        self.setWidget(self.edit)
        add_float_tooltip(self)
        self.apply_tint()
        log.text.connect(self.append)

    def changeEvent(self, e):
        if e.type() in (QEvent.PaletteChange, QEvent.ApplicationPaletteChange):
            self.apply_tint()
        super().changeEvent(e)

    def apply_tint(self):
        pal = self.edit.palette()
        if pal.color(QPalette.Base) != tint():
            pal.setColor(QPalette.Base, tint())
            self.edit.setPalette(pal)

    def append(self, text):
        sb = self.edit.verticalScrollBar()
        at_end = sb.value() >= sb.maximum() - 2
        cur = QTextCursor(self.edit.document())
        cur.movePosition(QTextCursor.End)
        if not self.edit.document().isEmpty():
            cur.insertText("\n")
        cur.insertText(text)
        if at_end:  # nur mitlaufen, wenn man nicht gerade weiter oben liest
            sb.setValue(sb.maximum())
        if self.auto_show and not self.isVisible():
            self.show()
            sb.setValue(sb.maximum())

    def _menu(self, pos):
        m = self.edit.createStandardContextMenu()
        m.addSeparator()
        a = QAction(_("Leeren"), m)
        a.triggered.connect(self.edit.clear)
        m.addAction(a)
        b = QAction(_("Bei neuen Ausgaben automatisch einblenden"), m, checkable=True, checked=self.auto_show)
        b.toggled.connect(self._set_auto_show)
        m.addAction(b)
        run_modal(m, self.edit.viewport().mapToGlobal(pos))

    def _set_auto_show(self, on):
        self.auto_show = on
        self.autoShowChanged.emit(on)

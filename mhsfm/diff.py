"""Zwei Textdateien vergleichen: „Markierte vergleichen“ und „Unterschiede“ in der Rückfrage „Ziel ist neuer“.

Das Vergleichsprogramm ist einstellbar (Einstellungen → Programme, Schlüssel diff_cmd). Standard unter Linux und
macOS ist `diff -u`, unter Windows leer: Dann vergleicht der Dateimanager selbst (Python difflib). Gibt das Programm
etwas aus (diff, fc …), erscheint die Ausgabe farbig in einem Fenster; grafische Programme (meld, kdiff3,
WinMerge) zeigen ihr eigenes Fenster.
"""
import difflib
import filecmp
import mimetypes
import os
import sys

from PySide6.QtCore import QObject, QProcess, Qt
from PySide6.QtGui import QColor, QFontDatabase, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QMessageBox, QPlainTextEdit, QVBoxLayout

from .cmdline import split_command
from .viewer import decode, looks_binary
from .i18n import _

IS_WIN = sys.platform.startswith("win")
DEFAULT_CMD = "" if IS_WIN else "diff -u"
MAX_BYTES = 20 * 1024 * 1024  # größere Dateien vergleicht der eingebaute Vergleich nicht
_TEXT_EXT = {".html", ".htm", ".css", ".js", ".json", ".xml", ".svg", ".php", ".md", ".txt", ".py", ".ini", ".cfg",
             ".conf", ".yml", ".yaml", ".toml", ".csv", ".sh", ".bat", ".ps1", ".c", ".h", ".cpp", ".java", ".ion",
             ".htaccess", ".log", ".sql", ".tex", ".rst"}


def diff_command(settings) -> str:
    """Eingestelltes Vergleichsprogramm; noch nie eingestellt → Standard des Systems, leer → eingebaut."""
    value = settings.value("diff_cmd", None)
    return DEFAULT_CMD if value is None else str(value).strip()


def is_text(path) -> bool:
    """Textdatei? Nach der Endung, sonst nach den ersten 8 KB."""
    ext = os.path.splitext(path)[1].lower() or os.path.basename(path).lower()
    if ext in _TEXT_EXT or (mimetypes.guess_type(path)[0] or "").startswith("text/"):
        return True
    try:
        if not os.path.isfile(path):
            return False
        with open(path, "rb") as f:
            sample = f.read(8192)
    except OSError:
        return False
    return bool(sample) and not looks_binary(sample)


def builtin_diff(a, b, label_a, label_b) -> str:
    """Unified diff mit Python-Mitteln (wie diff -u)."""
    texts = []
    for p in (a, b):
        with open(p, "rb") as f:
            texts.append(decode(f.read(MAX_BYTES))[0].splitlines(keepends=True))
    lines = difflib.unified_diff(texts[0], texts[1], label_a, label_b)
    return "".join(ln if ln.endswith("\n") else ln + "\n" for ln in lines)


class _Highlighter(QSyntaxHighlighter):
    """Färbt unified diff (+/-/@@) und normales diff (</>)."""

    def __init__(self, doc, dark):
        super().__init__(doc)

        def fmt(fg, bold=False):
            f = QTextCharFormat()
            f.setForeground(QColor(fg))
            if bold:
                f.setFontWeight(700)
            return f
        green, red, blue = ("#7ee787", "#ff7b72", "#79c0ff") if dark else ("#116329", "#b31d28", "#0550ae")
        self.formats = {"+": fmt(green), ">": fmt(green), "-": fmt(red), "<": fmt(red), "@": fmt(blue),
                        "head": fmt(blue, True)}

    def highlightBlock(self, text):
        if text.startswith(("+++", "---")) and self.currentBlock().blockNumber() < 2:
            self.setFormat(0, len(text), self.formats["head"])
        elif text[:1] in self.formats:
            self.setFormat(0, len(text), self.formats[text[:1]])
        elif text[:1].isdigit():  # normales diff: „3c3“, „5,7d4“
            self.setFormat(0, len(text), self.formats["@"])


class DiffWindow(QDialog):
    """Ausgabe eines Vergleichs, farbig, größenveränderbar, nicht modal."""

    def __init__(self, text, title, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(title)
        self.setSizeGripEnabled(True)
        self.resize(900, 600)
        lay = QVBoxLayout(self)
        self.view = QPlainTextEdit(text)
        self.view.setReadOnly(True)
        self.view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.view.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.highlighter = _Highlighter(self.view.document(), self.palette().base().color().lightness() < 128)
        lay.addWidget(self.view)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.close)
        lay.addWidget(buttons)


class _Run(QObject):
    """Externes Vergleichsprogramm im Hintergrund – grafische Programme dürfen offen bleiben."""

    def __init__(self, argv, title, parent):
        super().__init__(parent)
        self.title, self.parent_widget = title, parent
        self.proc = QProcess(self)
        self.proc.finished.connect(self._done)
        self.proc.errorOccurred.connect(self._error)
        self.proc.start(argv[0], argv[1:])

    def _done(self, code, _status):
        out = bytes(self.proc.readAllStandardOutput())
        err = bytes(self.proc.readAllStandardError()).decode(errors="replace").strip()
        if out:
            DiffWindow(decode(out)[0], self.title, self.parent_widget).show()
        elif code > 1 and err:  # diff: 0 gleich, 1 verschieden, 2 Fehler
            QMessageBox.warning(self.parent_widget, _("Vergleichen"), err)
        self.deleteLater()

    def _error(self, error):
        if error == QProcess.FailedToStart:
            QMessageBox.warning(self.parent_widget, _("Vergleichen"),
                                _("Das Vergleichsprogramm „{program}“ ließ sich nicht starten.\nEinstellen unter Optionen → Einstellungen → Programme.").format(program=self.proc.program()))
            self.deleteLater()


def compare(a, b, settings, parent, label_a=None, label_b=None):
    """Unterschiede zwischen a (links, „-“) und b (rechts, „+“) zeigen. label_*: Namen für Titel und Kopfzeilen."""
    label_a, label_b = label_a or a, label_b or b
    title = _("Vergleich: {a}  ↔  {b}").format(a=label_a, b=label_b)
    try:
        if filecmp.cmp(a, b, shallow=False):
            QMessageBox.information(parent, _("Vergleichen"), _("Die Dateien sind gleich:\n{label_a}\n{label_b}").format(label_a=label_a, label_b=label_b))
            return
    except OSError as e:
        QMessageBox.warning(parent, _("Vergleichen"), f"{e.filename}: {e.strerror or e}")
        return
    cmd = diff_command(settings)
    if not cmd:
        try:
            text = builtin_diff(a, b, label_a, label_b)
        except OSError as e:
            QMessageBox.warning(parent, _("Vergleichen"), f"{e.filename}: {e.strerror or e}")
            return
        DiffWindow(text, title, parent).show()
        return
    argv = split_command(cmd)
    if "{a}" in cmd or "{b}" in cmd:
        argv = [x.replace("{a}", a).replace("{b}", b) for x in argv]
    else:
        if os.path.splitext(os.path.basename(argv[0]))[0].lower() == "diff" and label_a != a:
            argv += ["--label", label_a, "--label", label_b]  # kurze Namen in den Kopfzeilen
        argv += [a, b]
    _Run(argv, title, parent)

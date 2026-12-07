"""Einfaches eingebettetes Shellfenster, das im aktuellen Verzeichnis arbeitet.

Jeder Befehl wird über die System-Shell ausgeführt ($SHELL -c bzw. cmd /c).
'cd' wird intern behandelt und wechselt auch das Verzeichnis der aktiven Dateiansicht.
Läuft ein Prozess, gehen Eingaben an dessen Standardeingabe.
"""
import locale
import os
import re
import sys

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, Signal
from PySide6.QtGui import QFontDatabase, QTextCursor
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QToolButton,
                               QVBoxLayout, QWidget)
from .i18n import _

IS_WIN = sys.platform.startswith("win")
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\r(?!\n)")


class HistoryLineEdit(QLineEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.history, self._pos = [], 0

    def add(self, text):
        if text and (not self.history or self.history[-1] != text):
            self.history.append(text)
        self._pos = len(self.history)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Up and self.history:
            self._pos = max(0, self._pos - 1)
            self.setText(self.history[self._pos])
        elif e.key() == Qt.Key_Down and self.history:
            self._pos = min(len(self.history), self._pos + 1)
            self.setText(self.history[self._pos] if self._pos < len(self.history) else "")
        else:
            super().keyPressEvent(e)


class ShellWidget(QWidget):
    cdRequested = Signal(str)        # Verzeichniswechsel per 'cd'
    externalRequested = Signal()     # externes Terminal öffnen

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cwd = os.path.expanduser("~")
        self.proc = None
        self.encoding = "oem" if IS_WIN else (locale.getpreferredencoding(False) or "utf-8")

        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        self.output = QPlainTextEdit(readOnly=True)
        self.output.setFont(font)
        self.output.setMaximumBlockCount(5000)
        self.output.setFocusPolicy(Qt.ClickFocus)

        self.prompt = QLabel()
        self.prompt.setFont(font)
        self.prompt.setMaximumWidth(380)
        self.input = HistoryLineEdit()
        self.input.setFont(font)
        self.input.setPlaceholderText(_("Befehl eingeben … (cd wechselt auch die Dateiansicht)"))
        self.input.returnPressed.connect(self._on_enter)

        def btn(text, tip, slot):
            b = QToolButton(text=text, toolTip=tip)
            b.clicked.connect(slot)
            return b

        self.stop_btn = btn(_("Stopp"), _("Laufenden Befehl abbrechen (Strg+C)"), self.stop)
        self.stop_btn.setEnabled(False)
        row = QHBoxLayout()
        row.addWidget(self.prompt)
        row.addWidget(self.input, 1)
        row.addWidget(self.stop_btn)
        row.addWidget(btn(_("Leeren"), _("Ausgabe leeren"), self.output.clear))
        row.addWidget(btn(_("Terminal"), _("Externes Terminal im aktuellen Verzeichnis öffnen"),
                          self.externalRequested.emit))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.addWidget(self.output, 1)
        lay.addLayout(row)
        self._update_prompt()

    # ----------------------------------------------------------------------
    def set_cwd(self, path):
        if path and os.path.isdir(path):
            self.cwd = path
            self._update_prompt()

    def _update_prompt(self):
        home = os.path.expanduser("~")
        shown = self.cwd
        if not IS_WIN and (shown == home or shown.startswith(home + os.sep)):
            shown = "~" + shown[len(home):]
        self._prompt_text = shown + (">" if IS_WIN else " $")
        fm = self.prompt.fontMetrics()
        self.prompt.setText(fm.elidedText(self._prompt_text, Qt.ElideLeft, self.prompt.maximumWidth()))
        self.prompt.setToolTip(self.cwd)

    def _append(self, text):
        self.output.moveCursor(QTextCursor.End)
        self.output.insertPlainText(text)
        self.output.moveCursor(QTextCursor.End)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_C and e.modifiers() & Qt.ControlModifier and self.proc:
            self.stop()
        else:
            super().keyPressEvent(e)

    # ----------------------------------------------------------------------
    def _on_enter(self):
        text = self.input.text()
        self.input.clear()
        if self.proc is not None:  # Eingabe an laufenden Prozess
            self._append(text + "\n")
            self.proc.write((text + os.linesep).encode(self._enc(), "replace"))
            return
        self.input.add(text)
        cmd = text.strip()
        self._append(f"{self._prompt_text} {text}\n")
        if not cmd:
            return
        if cmd in ("clear", "cls"):
            self.output.clear()
            return
        if cmd == "cd" or cmd.startswith("cd ") or (IS_WIN and cmd.startswith("cd\\")):
            self._cd(cmd[2:].strip().strip('"'))
            return
        if IS_WIN and re.fullmatch(r"[A-Za-z]:", cmd):
            self._cd(cmd + "\\")
            return
        self._run(cmd)

    def _cd(self, arg):
        if IS_WIN and arg.lower().startswith("/d "):
            arg = arg[3:].strip()
        if not arg:
            target = os.path.expanduser("~")
        elif arg == "-":
            target = getattr(self, "_oldpwd", self.cwd)
        else:
            target = os.path.expandvars(os.path.expanduser(arg))
            if not os.path.isabs(target):
                target = os.path.join(self.cwd, target)
        target = os.path.normpath(target)
        if os.path.isdir(target):
            self._oldpwd = self.cwd
            self.set_cwd(target)
            self.cdRequested.emit(target)
        else:
            self._append(_("cd: {arg}: Verzeichnis nicht gefunden\n").format(arg=arg))

    def _enc(self):
        try:
            "".encode(self.encoding)
            return self.encoding
        except LookupError:
            return "utf-8"

    def _run(self, cmd):
        p = QProcess(self)
        p.setWorkingDirectory(self.cwd)
        p.setProcessChannelMode(QProcess.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        for k, v in (("TERM", "dumb"), ("PAGER", "cat"), ("GIT_PAGER", "cat"), ("SYSTEMD_PAGER", "")):
            env.insert(k, v)
        p.setProcessEnvironment(env)
        p.readyReadStandardOutput.connect(self._read)
        p.finished.connect(self._finished)
        p.errorOccurred.connect(self._error)
        if IS_WIN:
            p.setProgram(os.environ.get("COMSPEC", "cmd.exe"))
            p.setNativeArguments(f'/d /s /c "{cmd}"')
        else:
            p.setProgram(os.environ.get("SHELL") or "/bin/sh")
            p.setArguments(["-c", cmd])
        self.proc = p
        self.stop_btn.setEnabled(True)
        p.start()

    def _read(self):
        if self.proc:
            data = bytes(self.proc.readAllStandardOutput())
            self._append(_ANSI.sub("", data.decode(self._enc(), "replace")))

    def _finished(self, code, _status):
        self._read()
        if code:
            self._append(f"[Exit-Code {code}]\n")
        self._cleanup()

    def _error(self, err):
        if err == QProcess.FailedToStart:
            self._append(_("Fehler: Shell konnte nicht gestartet werden.\n"))
            self._cleanup()

    def _cleanup(self):
        if self.proc:
            self.proc.deleteLater()
        self.proc = None
        self.stop_btn.setEnabled(False)

    def stop(self):
        if self.proc:
            self.proc.kill()
            self._append("^C\n")

    def focus_input(self):
        self.input.setFocus()

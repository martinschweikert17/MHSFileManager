"""Dialog, wenn ein Dateisystem belegt ist: zeigt die Prozesse, die es festhalten, und kann sie beenden."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QHeaderView, QLabel, QMessageBox,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from . import APP_NAME, mounts, remote
from .qtutil import run_modal


class BusyDialog(QDialog):
    """retry() hängt erneut aus und gibt die Fehlermeldung zurück ('' = ausgehängt)."""

    def __init__(self, parent, title, root, error, retry, verb="aushängen", done="ausgehängt"):
        super().__init__(parent)
        self.setWindowTitle(f"{title} ist belegt")
        self.root, self.retry, self.title, self.done_word = root, retry, title, done
        lay = QVBoxLayout(self)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        self.msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.msg)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Prozess", "PID", "Was", "Befehl"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        h = self.tree.header()
        for c in (0, 1, 2):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        h.setStretchLastSection(True)
        lay.addWidget(self.tree, 1)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        bb = QDialogButtonBox()
        self.b_term = bb.addButton(f"Beenden und {verb}", QDialogButtonBox.ActionRole)
        self.b_term.setToolTip("Schickt den angehakten Prozessen SIGTERM (Programme können noch speichern)\n"
                               f"und versucht danach erneut zu {verb}.")
        self.b_kill = bb.addButton(f"Abschießen und {verb}", QDialogButtonBox.ActionRole)
        self.b_kill.setToolTip("SIGKILL: beendet sofort, ungespeicherte Daten gehen verloren.\n"
                               "Für Prozesse, die auf „Beenden“ nicht reagieren.")
        self.b_retry = bb.addButton("Erneut versuchen", QDialogButtonBox.ActionRole)
        bb.addButton("Schließen", QDialogButtonBox.RejectRole)
        bb.rejected.connect(self.reject)
        self.b_term.clicked.connect(lambda: self._kill(False))
        self.b_kill.clicked.connect(lambda: self._kill(True))
        self.b_retry.clicked.connect(self._retry)
        lay.addWidget(bb)
        self.resize(820, 300)
        self._show(error)

    def _show(self, error):
        self.msg.setText(f"<b>{self.title}</b> konnte nicht {self.done_word} werden:<br>"
                         f"<tt>{_html(error)}</tt><br><br>Diese Prozesse verwenden das Dateisystem:")
        self.tree.clear()
        procs = remote.busy_processes(self.root)
        for p in procs:
            cmd = p["cmd"]
            if p["origin"]:
                cmd += f"   (gestartet von {' in '.join(p['origin'])})"
            it = QTreeWidgetItem([p["name"], str(p["pid"]), ", ".join(p["how"]), cmd])
            it.setToolTip(3, cmd)
            it.setData(0, Qt.UserRole, p["pid"])
            if p["me"]:  # sich selbst beendet der Dateimanager nicht
                it.setFlags(it.flags() & ~Qt.ItemIsUserCheckable & ~Qt.ItemIsEnabled)
            else:
                it.setCheckState(0, Qt.Checked)
            self.tree.addTopLevelItem(it)
        others = not procs or all(p["me"] for p in procs)
        if not procs:
            self.tree.hide()
            self.msg.setText(self.msg.text().rsplit("<br><br>", 1)[0])
        self.hint.setText("Keine eigenen Prozesse gefunden, die es verwenden. Prozesse anderer Benutzer oder des "
                          "Systems sind ohne Administratorrechte nicht sichtbar."
                          if others and mounts.busy_message(error) else
                          "" if others else
                          "Beenden schickt den angehakten Prozessen SIGTERM; nicht gespeicherte Daten in diesen "
                          "Programmen können verloren gehen.")
        for b in (self.b_term, self.b_kill):
            b.setEnabled(not others)

    def _checked(self):
        return [self.tree.topLevelItem(i).data(0, Qt.UserRole) for i in range(self.tree.topLevelItemCount())
                if self.tree.topLevelItem(i).checkState(0) == Qt.Checked]

    def _kill(self, hard):
        pids = self._checked()
        if not pids:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            failed = mounts.terminate(pids, hard=hard)
        finally:
            QApplication.restoreOverrideCursor()
        if failed:
            QMessageBox.warning(self, APP_NAME, "Nicht beendet:\n\n" + "\n".join(
                f"PID {pid}: {why}" for pid, why in failed)
                + ("" if hard else "\n\n„Abschießen“ beendet hartnäckige Prozesse sofort."))
        self._retry()

    def _retry(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            err = self.retry()
        finally:
            QApplication.restoreOverrideCursor()
        if err:
            self._show(err)
        else:
            self.accept()


def _html(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")


def ask(parent, title, root, error, retry, verb="aushängen", done="ausgehängt") -> bool:
    """Zeigt den Dialog; True, wenn das Dateisystem danach ausgehängt bzw. getrennt ist."""
    return run_modal(BusyDialog(parent, title, root, error, retry, verb, done)) == QDialog.Accepted

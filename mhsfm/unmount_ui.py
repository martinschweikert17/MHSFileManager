"""Dialog, wenn ein Dateisystem belegt ist: zeigt die Prozesse, die es festhalten, und kann sie beenden."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QHeaderView, QLabel, QMessageBox,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from . import APP_NAME, mounts, remote
from .qtutil import run_modal
from .i18n import _


def texts(kind):
    """Satzbausteine für Aushängen ("unmount") bzw. Trennen einer Netzwerkverbindung ("disconnect")."""
    if kind == "disconnect":
        return {"failed": _("Trennen fehlgeschlagen: {err}"),
                "failed_box": _("{title}: Trennen fehlgeschlagen.\n\n{err}"),
                "done": _("Getrennt"), "status": _("{title} getrennt"),
                "term": _("Beenden und trennen"), "kill": _("Abschießen und trennen"),
                "term_tip": _("\nund versucht danach erneut zu trennen."),
                "not_done": _("<b>{title}</b> konnte nicht getrennt werden:<br><tt>{error}</tt>")}
    return {"failed": _("Aushängen fehlgeschlagen: {err}"),
            "failed_box": _("{title}: Aushängen fehlgeschlagen.\n\n{err}"),
            "done": _("Ausgehängt"), "status": _("{title} ausgehängt"),
            "term": _("Beenden und aushängen"), "kill": _("Abschießen und aushängen"),
            "term_tip": _("\nund versucht danach erneut auszuhängen."),
            "not_done": _("<b>{title}</b> konnte nicht ausgehängt werden:<br><tt>{error}</tt>")}


class BusyDialog(QDialog):
    """retry() hängt erneut aus und gibt die Fehlermeldung zurück ('' = ausgehängt).
    Ohne retry nur nachsehen („Wer belegt es?“): Prozesse zeigen und beenden, nicht selbst aushängen –
    z.B. bei VeraCrypt, das sein Volume selbst trennt; note erscheint dann unter der Liste."""

    def __init__(self, parent, title, root, error, retry, kind="unmount", note=""):
        super().__init__(parent)
        self.setWindowTitle(_("{title} ist belegt").format(title=title) if retry else _("Wer belegt {title}?").format(title=title))
        self.root, self.retry, self.title, self.note = root, retry, title, note
        self.texts = t = texts(kind)
        lay = QVBoxLayout(self)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        self.msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.msg)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([_("Prozess"), "PID", _("Was"), _("Befehl")])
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
        self.b_term = bb.addButton(t["term"] if retry else _("Beenden"), QDialogButtonBox.ActionRole)
        self.b_term.setToolTip(_("Schickt den angehakten Prozessen SIGTERM (Programme können noch speichern)")
                               + (t["term_tip"] if retry else "."))
        self.b_kill = bb.addButton(t["kill"] if retry else _("Abschießen"), QDialogButtonBox.ActionRole)
        self.b_kill.setToolTip(_("SIGKILL: beendet sofort, ungespeicherte Daten gehen verloren.\n"
                               "Für Prozesse, die auf „Beenden“ nicht reagieren."))
        self.b_retry = bb.addButton(_("Erneut versuchen") if retry else _("Aktualisieren"), QDialogButtonBox.ActionRole)
        bb.addButton(_("Schließen"), QDialogButtonBox.RejectRole)
        bb.rejected.connect(self.reject)
        self.b_term.clicked.connect(lambda: self._kill(False))
        self.b_kill.clicked.connect(lambda: self._kill(True))
        self.b_retry.clicked.connect(self._retry)
        lay.addWidget(bb)
        self.resize(820, 300)
        self._show(error)

    def _show(self, error):
        procs = remote.busy_processes(self.root)
        if self.retry:
            text = self.texts["not_done"].format(title=self.title, error=_html(error))
            if procs:
                text += _("<br><br>Diese Prozesse verwenden das Dateisystem:")
        else:
            text = (_("Diese Prozesse verwenden <b>{title}</b>:") if procs else
                    _("Keine eigenen Prozesse verwenden <b>{title}</b>.")).format(title=self.title)
        self.msg.setText(text)
        self.tree.clear()
        self.tree.setVisible(bool(procs))
        for p in procs:
            cmd = p["cmd"]
            if p["origin"]:
                cmd += _("   (gestartet von {origin})").format(origin=_(' in ').join(p['origin']))
            it = QTreeWidgetItem([p["name"], str(p["pid"]), ", ".join(p["how"]), cmd])
            it.setToolTip(3, cmd)
            it.setData(0, Qt.UserRole, p["pid"])
            if p["me"]:  # sich selbst beendet der Dateimanager nicht
                it.setFlags(it.flags() & ~Qt.ItemIsUserCheckable & ~Qt.ItemIsEnabled)
            else:
                it.setCheckState(0, Qt.Checked)
            self.tree.addTopLevelItem(it)
        others = not procs or all(p["me"] for p in procs)
        hint = (_("Keine eigenen Prozesse gefunden, die es verwenden. Prozesse anderer Benutzer oder des "
                "Systems sind ohne Administratorrechte nicht sichtbar.")
                if others and (mounts.busy_message(error) or not self.retry) else
                "" if others else
                _("Beenden schickt den angehakten Prozessen SIGTERM; nicht gespeicherte Daten in diesen "
                "Programmen können verloren gehen."))
        self.hint.setText("\n".join(t for t in (hint, self.note) if t))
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
            QMessageBox.warning(self, APP_NAME, _("Nicht beendet:\n\n") + "\n".join(
                f"PID {pid}: {why}" for pid, why in failed)
                + ("" if hard else _("\n\n„Abschießen“ beendet hartnäckige Prozesse sofort.")))
        self._retry()

    def _retry(self):
        if not self.retry:  # nur nachsehen: Liste neu einlesen
            self._show("")
            return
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


def ask(parent, title, root, error, retry, kind="unmount") -> bool:
    """Zeigt den Dialog; True, wenn das Dateisystem danach ausgehängt bzw. getrennt ist."""
    return run_modal(BusyDialog(parent, title, root, error, retry, kind)) == QDialog.Accepted


def inspect(parent, title, root, note=""):
    """„Wer belegt es?“: Prozesse zeigen und auf Wunsch beenden, ohne selbst auszuhängen."""
    run_modal(BusyDialog(parent, title, root, "", None, note=note))

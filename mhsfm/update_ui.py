"""Oberfläche zur Aktualisierung: Suche beim Programmstart und über Hilfe → Nach Updates suchen …"""
import threading

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from . import APP_NAME, __version__, archive_ui, update
from .i18n import _


class Updater(QObject):
    """Netzzugriffe laufen in Threads; Ergebnisse kommen über Signale in den GUI-Thread."""
    checked = Signal(object, str, bool)  # Release oder None, Fehlertext, von Hand ausgelöst
    progressed = Signal(int)
    installed = Signal(object, str, str)  # Release, Pfad des Installers (Windows), Fehlertext ("-" = abgebrochen)

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.busy = False
        self.dialog = None
        self._cancel = threading.Event()
        self.checked.connect(self._on_checked)
        self.progressed.connect(self._on_progress)
        self.installed.connect(self._on_installed)

    @staticmethod
    def _emit(signal, *args):
        try:
            signal.emit(*args)
        except RuntimeError:  # Programm wurde inzwischen beendet
            pass

    # -- Suchen ------------------------------------------------------------
    def check(self, manual=False):
        if self.busy:
            return
        self.busy = True

        def work():
            try:
                self._emit(self.checked, update.latest(), "", manual)
            except Exception as e:  # kein Netz, Antwort unlesbar … – darf den Start nie stören
                self._emit(self.checked, None, str(e) or type(e).__name__, manual)
        threading.Thread(target=work, daemon=True).start()

    def _on_checked(self, release, error, manual):
        self.busy = False
        if error:
            if manual:  # beim Start still: z.B. ohne Internet
                QMessageBox.warning(self.win, APP_NAME, _("Suche nach Updates fehlgeschlagen:\n\n{error}").format(
                    error=error))
            return
        if not update.is_newer(release.version):
            if manual:
                QMessageBox.information(self.win, APP_NAME, _("{app} {version} ist die neueste Version.").format(
                    app=APP_NAME, version=__version__))
            return
        if manual or self.win.settings.value("update_skip", "") != release.version:
            self._offer(release)

    def _offer(self, release):
        """Nicht modal: Wer gerade arbeiten will, muss sich nicht erst darum kümmern."""
        if self.dialog:
            self.dialog.raise_()
            return
        name = update.asset_name(release)
        text = _("{app} {new} ist verfügbar, installiert ist {old}.").format(
            app=APP_NAME, new=release.version, old=__version__)
        if not name:
            text += "\n\n" + _("Diese Installation kann sich nicht selbst aktualisieren (Quellcode, ZIP oder kein "
                               "Schreibrecht). Die neue Version gibt es auf der Download-Seite.")
        elif update.IS_WIN:
            text += "\n\n" + _("Zum Aktualisieren wird das Programm beendet und danach neu gestartet, auch andere "
                               "offene Fenster davon werden geschlossen.")
        box = QMessageBox(QMessageBox.Information, _("Neue Version"), text, parent=self.win)
        go = box.addButton(_("Jetzt aktualisieren"), QMessageBox.AcceptRole) if name else None
        page = box.addButton(_("Download-Seite öffnen") if not name else _("Änderungen ansehen"),
                             QMessageBox.ActionRole)
        skip = box.addButton(_("Diese Version überspringen"), QMessageBox.DestructiveRole)
        later = box.addButton(_("Später"), QMessageBox.RejectRole)
        box.setDefaultButton(go or page)
        box.setEscapeButton(later)
        box.setModal(False)
        box.setAttribute(Qt.WA_DeleteOnClose)

        def clicked(button):
            if button is go:
                self._install(release, name)
            elif button is page:
                QDesktopServices.openUrl(QUrl(release.page))
            elif button is skip:
                self.win.settings.setValue("update_skip", release.version)

        def closed():
            self.dialog = None
        box.buttonClicked.connect(clicked)
        box.finished.connect(closed)
        self.dialog = box
        box.show()

    # -- Installieren ------------------------------------------------------
    def _operations_running(self):
        return bool(self.win.ops or archive_ui.running())

    def _install(self, release, name):
        if self.busy:
            return
        if update.IS_WIN and self._operations_running():
            self._tell_running()
            return
        self.busy = True
        self._cancel.clear()
        dlg = QProgressDialog(_("Version {version} wird geladen …").format(version=release.version), _("Abbrechen"),
                              0, 100, self.win)
        dlg.setWindowTitle(_("Neue Version"))
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.canceled.connect(self._cancel.set)
        dlg.setValue(0)
        self.progress = dlg

        def work():
            path = ""
            try:
                path = update.download(release, name, lambda p: self._emit(self.progressed, p), self._cancel.is_set)
                if not update.IS_WIN:
                    update.replace_program(path, release.version)
                self._emit(self.installed, release, path, "")
            except update.Cancelled:
                self._emit(self.installed, release, "", "-")
            except Exception as e:
                self._emit(self.installed, release, "", str(e) or type(e).__name__)
        threading.Thread(target=work, daemon=True).start()

    def _on_progress(self, percent):
        if self.progress.wasCanceled():
            return
        self.progress.setValue(percent)
        if percent >= 100:  # ab hier wird geprüft und getauscht
            self.progress.setLabelText(_("Wird geprüft und installiert …"))
            self.progress.setCancelButton(None)

    def _on_installed(self, release, path, error):
        self.busy = False
        self.progress.canceled.disconnect()
        self.progress.close()
        self.progress.deleteLater()
        if error == "-":
            self.win.statusBar().showMessage(_("Aktualisierung abgebrochen"), 5000)
            return
        if error:
            QMessageBox.warning(self.win, APP_NAME, _("Aktualisierung fehlgeschlagen:\n\n{error}").format(error=error))
            return
        if update.IS_WIN:
            if self._operations_running():  # während des Ladens gestartet
                self._tell_running()
                return
            try:
                update.run_installer(path)
            except OSError as e:
                QMessageBox.warning(self.win, APP_NAME, _("Aktualisierung fehlgeschlagen:\n\n{error}").format(error=e))
                return
            self._quit()
            return
        if self._operations_running():
            QMessageBox.information(self.win, APP_NAME, _(
                "Version {version} ist installiert. Es laufen noch Dateioperationen – bitte danach das Programm neu "
                "starten.").format(version=release.version))
            return
        answer = QMessageBox.question(self.win, APP_NAME, _(
            "Version {version} ist installiert und gilt ab dem nächsten Start.\n\nJetzt neu starten?").format(
                version=release.version), QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if answer == QMessageBox.Yes:
            if self._operations_running():
                self._tell_running()
                return
            paths = [p.path for p in self.win.panels if p.path]
            self._quit(lambda: update.start_again(paths))

    def _tell_running(self):
        QMessageBox.information(self.win, APP_NAME, _(
            "Es laufen noch Dateioperationen. Bitte warten, bis sie fertig sind, und es dann noch einmal versuchen."))

    def _quit(self, then=None):
        self.win.close()
        self.win.settings.sync()  # erst speichern, dann liest die neue Version die Einstellungen
        if then:
            then()
        QApplication.quit()

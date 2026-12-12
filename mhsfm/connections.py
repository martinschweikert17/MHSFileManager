"""Dialog zum Anlegen und Bearbeiten von Netzwerkverbindungen (NAS, Webserver)."""
import copy
import sys

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QGuiApplication, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from .remote import (SCHEMES, build_url, connection_title, forget_password, keyring_available, list_shares,
                     load_password, saved_password, secret_id, store_password, uses_password)
from .i18n import _

_HINTS = {
    "smb": _("Synology: SMB ist standardmäßig eingeschaltet. Server = Name oder IP-Adresse der DiskStation, "
           "Freigabe z.B. „home“ oder „photo“, Benutzer = DSM-Benutzer."),
    "sftp": _("Server mit SSH-Zugang (z.B. Webserver). Pfad = Startverzeichnis, z.B. „var/www“; leer = /. "
            "Bei Synology SFTP erst unter Systemsteuerung → Dateidienste → FTP einschalten."),
    "ftp": _("Unverschlüsselt – Passwort und Daten gehen im Klartext übers Netz. Wenn möglich FTPS oder SFTP nehmen."),
    "ftps": _("FTP mit TLS-Verschlüsselung (explizit, Port 21)."),
    "davs": _("WebDAV über HTTPS, z.B. Nextcloud: Pfad „remote.php/dav/files/BENUTZER“."),
    "dav": _("Unverschlüsselt – nur im eigenen Netz verwenden."),
    "ssh": _("Öffnet ein Terminal mit einer Shell auf dem Server (Befehl „ssh“). Pfad = Startverzeichnis, "
           "z.B. „/var/www“ oder „~/htdocs“; leer = Home-Verzeichnis. Das Passwort bzw. die Passphrase fragt ssh "
           "im Terminal ab; Hosts aus ~/.ssh/config gehen auch (Server = Name hinter „Host“, Rest leer)."),
    "nfs": _("NFS-Export, Pfad = exportiertes Verzeichnis (z.B. volume1/daten). Kein Passwort, Zugriff per IP-Freigabe."),
}


IS_WIN = sys.platform.startswith("win")
if IS_WIN:
    _HINTS.update({
        "smb": _("Synology: SMB ist standardmäßig eingeschaltet. Server = Name oder IP-Adresse der DiskStation, "
               "Freigabe z.B. „home“, Benutzer = DSM-Benutzer. Ohne Benutzer meldet sich Windows mit dem eigenen "
               "Konto an. Der Port lässt sich unter Windows nicht ändern."),
        "davs": _("Nutzt den Windows-Dienst „WebClient“ (muss laufen). Nextcloud: Pfad „remote.php/dav/files/BENUTZER“. "
                "Windows begrenzt WebDAV-Dateien ab Werk auf 50 MB."),
        "dav": _("Unverschlüsselt – Windows erlaubt dabei ab Werk keine Anmeldung mit Passwort; besser HTTPS. "
               "Nutzt den Dienst „WebClient“."),
        "sftp": _("Braucht das kostenlose SSHFS-Win mit WinFsp (winget install SSHFS-Win.SSHFS-Win). Server mit "
                "SSH-Zugang, z.B. Webserver; Benutzer ist nötig. Pfad = Startverzeichnis ab /, z.B. „var/www“; "
                "leer = /. Erreichbar dann als \\\\sshfs.r\\benutzer@server\\pfad."),
    })


def fetch_shares(parent, conn):
    """Freigaben eines SMB-Servers abrufen, bei Bedarf mit Passwortabfrage.
    Rückgabe: (Freigaben, Passwort oder None); bei Fehler oder Abbruch ([], None) nach einer Meldung."""
    host, user = conn.get("host", ""), conn.get("user", "")
    password, stored = None, saved_password(conn)
    while True:
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            shares, err, auth = list_shares(host, user, password)
        finally:
            QGuiApplication.restoreOverrideCursor()
        if shares:
            return shares, password
        if not auth:
            QMessageBox.warning(parent, conn.get("name") or _("Freigaben"),
                                _("Die Freigaben von {host} konnten nicht abgerufen werden.\n\n{err}").format(host=host, err=err))
            return [], None
        if stored is not None:  # erst das gespeicherte Passwort versuchen
            password, stored = stored, None
            continue
        who = f"{user}@{host}" if user else host
        text = (_("Anmeldung fehlgeschlagen. Passwort für {who} erneut eingeben:").format(who=who) if password is not None
                else _("{host} zeigt die Freigaben nur nach Anmeldung.\nPasswort für {who}:").format(host=host, who=who))
        pw, ok = QInputDialog.getText(parent, conn.get("name") or _("Freigaben"), text, QLineEdit.Password)
        if not ok:
            return [], None
        password = pw


def new_connection():
    return {"name": _("Neue Verbindung"), "scheme": "smb", "host": "", "port": 0, "path": "", "user": "",
            "domain": "", "anonymous": False, "save_password": False}


def sync_passwords(old_conns, new_conns, typed):
    """Schlüsselbund an die bearbeiteten Verbindungen anpassen.
    typed: {secret_id: neu eingegebenes Passwort}. Rückgabe: Fehlermeldung oder ''."""
    errors = []
    wanted = {secret_id(c) for c in new_conns if c.get("save_password") and uses_password(c)}
    for sid in wanted:
        if typed.get(sid):
            err = store_password(sid, typed[sid])
            if err:
                errors.append(err)
    # Passwörter, die keine Verbindung mehr speichern will (gelöscht, Haken weg, Server/Benutzer geändert)
    for c in old_conns:
        sid = secret_id(c)
        if c.get("save_password") and sid not in wanted:
            forget_password(sid)
    return "\n".join(dict.fromkeys(errors))


class ConnectionsDialog(QDialog):
    """Liste gespeicherter Verbindungen links, Formular rechts. result_connect: zu verbindender Eintrag."""

    def __init__(self, connections, parent=None, select=None):
        super().__init__(parent)
        self.setWindowTitle(_("Netzwerkverbindungen"))
        self.conns = copy.deepcopy(connections)
        self.original = copy.deepcopy(connections)
        self.result_connect = None
        self._loading = False

        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._load)
        # Reihenfolge per Ziehen; jeder Eintrag trägt eine feste Nummer, damit self.conns danach mitzieht
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.model().rowsMoved.connect(self._sync_order)
        self.list.installEventFilter(self)
        self._ids = 0
        b_new = QPushButton(_("Neu"))
        b_new.clicked.connect(self._new)
        b_del = QPushButton(_("Löschen"))
        b_del.clicked.connect(self._delete)
        self.b_up = QPushButton(_("Nach oben"))
        self.b_up.clicked.connect(lambda: self._move(-1))
        self.b_down = QPushButton(_("Nach unten"))
        self.b_down.clicked.connect(lambda: self._move(1))
        for b, key in ((self.b_up, "Ctrl+Up"), (self.b_down, "Ctrl+Down")):
            b.setToolTip(QKeySequence(key).toString(QKeySequence.NativeText))
        for b in (b_new, b_del, self.b_up, self.b_down):
            b.setAutoDefault(False)  # Enter bestätigt den Dialog
        left = QVBoxLayout()
        left.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addWidget(b_new)
        row.addWidget(b_del)
        left.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(self.b_up)
        row.addWidget(self.b_down)
        left.addLayout(row)

        self.form_w = QWidget()
        form = QFormLayout(self.form_w)
        self.name = QLineEdit()
        self.scheme = QComboBox()
        for s, title, _port in SCHEMES:
            self.scheme.addItem(title, s)
        self.host = QLineEdit()
        self.host.setPlaceholderText(_("z.B. diskstation, 192.168.1.20 oder www.example.com"))
        self.port = QSpinBox(minimum=0, maximum=65535)
        self.port.setSpecialValueText(_("Standard"))
        self.path_label = QLabel(_("Freigabe/Pfad:"))
        self.path = QLineEdit()
        self.user = QLineEdit()
        self.domain = QLineEdit()
        self.domain.setPlaceholderText(_("meist leer"))
        self.domain_label = QLabel(_("Domäne:"))
        self.anonymous = QCheckBox(_("Anonym anmelden (ohne Benutzer und Passwort)"))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.textEdited.connect(self._password_edited)
        self.save_pw = QCheckBox(_("Passwort im Schlüsselbund speichern"))
        self.save_pw.setToolTip(_("Verschlüsselt im Schlüsselbund des Systems (GNOME-Schlüsselbund, KWallet bzw. "
                                "Windows-Anmeldeinformationen), nicht in der Konfigurationsdatei.\n"
                                "Verbindungen zum selben Server mit demselben Benutzer teilen sich das Passwort."))
        self._keyring = keyring_available()
        if not self._keyring:
            self.save_pw.setEnabled(False)
            self.save_pw.setToolTip(_("Kein Schlüsselbund verfügbar – das Passwort wird beim Verbinden abgefragt."))
        self.typed = {}  # secret_id → neu eingegebenes Passwort
        self.url = QLabel()
        self.url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        form.addRow(_("Name:"), self.name)
        form.addRow(_("Art:"), self.scheme)
        form.addRow(_("Server:"), self.host)
        form.addRow(_("Port:"), self.port)
        self.b_shares = QPushButton(_("Freigaben abrufen …"))
        self.b_shares.clicked.connect(self._fetch_shares)
        path_row = QHBoxLayout()
        path_row.addWidget(self.path, 1)
        path_row.addWidget(self.b_shares)
        form.addRow(self.path_label, path_row)
        form.addRow(_("Benutzer:"), self.user)
        form.addRow(self.domain_label, self.domain)
        form.addRow("", self.anonymous)
        form.addRow(_("Passwort:"), self.password)
        form.addRow("", self.save_pw)
        form.addRow(_("Adresse:"), self.url)
        form.addRow(self.hint)
        for w in (self.name, self.host, self.path, self.user, self.domain):
            w.textChanged.connect(self._store)
        self.port.valueChanged.connect(self._store)
        self.scheme.currentIndexChanged.connect(self._store)
        self.anonymous.toggled.connect(self._store)
        self.save_pw.toggled.connect(self._store)

        top = QHBoxLayout()
        top.addLayout(left, 1)
        top.addWidget(self.form_w, 2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.b_connect = bb.addButton(_("Verbinden"), QDialogButtonBox.AcceptRole)
        self.b_connect.clicked.connect(self._connect)
        bb.button(QDialogButtonBox.Ok).setText(_("Speichern"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(top, 1)
        lay.addWidget(bb)
        self.resize(780, 420)

        for c in self.conns:
            self._add_item(c)
        if not self.conns:
            self._new()
        else:
            self.list.setCurrentRow(select if isinstance(select, int) and 0 <= select < len(self.conns) else 0)
        self._update_enabled()

    def _add_item(self, conn):
        it = QListWidgetItem(connection_title(conn))
        it.setData(Qt.UserRole, self._ids)
        conn["_id"] = self._ids  # nur im Dialog, wird in connections() wieder entfernt
        self._ids += 1
        self.list.addItem(it)

    def _sync_order(self, *_):
        """self.conns in die Reihenfolge der Liste bringen (nach Ziehen mit der Maus)."""
        by_id = {c["_id"]: c for c in self.conns}
        self.conns = [by_id[self.list.item(i).data(Qt.UserRole)] for i in range(self.list.count())]
        self._load(self.list.currentRow())

    def _move(self, delta):
        r = self.list.currentRow()
        t = r + delta
        if r < 0 or not 0 <= t < self.list.count():
            return
        self.conns.insert(t, self.conns.pop(r))
        self.list.insertItem(t, self.list.takeItem(r))
        self.list.setCurrentRow(t)
        self._load(t)  # falls sich die aktuelle Zeile dabei nicht geändert hat

    def eventFilter(self, obj, e):
        """Strg+↑/↓ direkt an der Liste auswerten (die Liste würde sie sonst selbst verbrauchen)."""
        if obj is self.list and e.type() == QEvent.KeyPress and e.modifiers() & Qt.ControlModifier \
                and e.key() in (Qt.Key_Up, Qt.Key_Down):
            self._move(-1 if e.key() == Qt.Key_Up else 1)
            return True
        return super().eventFilter(obj, e)

    def _current(self):
        r = self.list.currentRow()
        return self.conns[r] if 0 <= r < len(self.conns) else None

    def _load(self, row):
        c = self._current()
        self._update_enabled()
        if c is None:
            return
        self._loading = True
        self.name.setText(c["name"])
        self.scheme.setCurrentIndex(max(0, self.scheme.findData(c.get("scheme", "smb"))))
        self.host.setText(c.get("host", ""))
        self.port.setValue(int(c.get("port") or 0))
        self.path.setText(c.get("path", ""))
        self.user.setText(c.get("user", ""))
        self.domain.setText(c.get("domain", ""))
        self.anonymous.setChecked(bool(c.get("anonymous")))
        self.save_pw.setChecked(bool(c.get("save_password")) and self._keyring)
        self.password.setText(self.typed.get(secret_id(c), ""))
        self._loading = False
        self._refresh_labels()

    def _store(self, *_):
        c = self._current()
        if c is None or self._loading:
            return
        old_sid = secret_id(c)
        c.update(name=self.name.text().strip() or _("Verbindung"), scheme=self.scheme.currentData(),
                 host=self.host.text().strip(), port=self.port.value(), path=self.path.text().strip(),
                 user=self.user.text().strip(), domain=self.domain.text().strip(),
                 anonymous=self.anonymous.isChecked(), save_password=self.save_pw.isChecked())
        if old_sid in self.typed and secret_id(c) != old_sid:  # eingegebenes Passwort wandert mit
            self.typed[secret_id(c)] = self.typed.pop(old_sid)
        self.list.currentItem().setText(connection_title(c))
        self._refresh_labels()

    def _refresh_labels(self):
        c = self._current()
        scheme = c.get("scheme", "smb")
        self.path_label.setText(_("Freigabe/Pfad:") if scheme == "smb" else _("Pfad:"))
        self.path.setPlaceholderText({"smb": _("z.B. home oder home/Fotos"),
                                      "ssh": _("leer = Home-Verzeichnis")}.get(scheme, _("leer = Wurzel /")))
        smb = scheme == "smb"
        self.b_shares.setVisible(smb)
        self.b_shares.setEnabled(bool(c.get("host")))
        self.domain.setVisible(smb)
        self.domain_label.setVisible(smb)
        # unter Windows heißt „ohne Benutzer“: mit dem Windows-Konto anmelden
        self.anonymous.setVisible(not IS_WIN and scheme in ("ftp", "ftps", "smb", "dav", "davs"))
        self.user.setEnabled(not c.get("anonymous") and scheme != "nfs")
        needs_pw = uses_password(c)
        self.password.setEnabled(needs_pw)
        self.save_pw.setEnabled(needs_pw and self._keyring)
        if scheme == "ssh":
            self.password.setPlaceholderText(_("fragt ssh im Terminal ab"))
        elif not c.get("save_password"):
            self.password.setPlaceholderText(_("wird beim Verbinden abgefragt"))
        elif self.typed.get(secret_id(c)) or load_password(secret_id(c)) is not None:
            self.password.setPlaceholderText(_("gespeichert – zum Ändern neu eingeben"))
        else:
            self.password.setPlaceholderText(_("noch nicht gespeichert"))
        self.url.setText(build_url(c) if c.get("host") else "–")
        self.hint.setText(_HINTS.get(scheme, ""))
        self.b_connect.setEnabled(bool(c.get("host")))
        self.b_connect.setText(_("Terminal öffnen") if scheme == "ssh" else _("Verbinden"))

    def _password_edited(self, text):
        c = self._current()
        if c is None:
            return
        self.typed[secret_id(c)] = text
        if text and self._keyring and not self.save_pw.isChecked():
            self.save_pw.setChecked(True)  # wer ein Passwort einträgt, will es speichern

    def accept(self):
        err = sync_passwords(self.original, self.conns, self.typed) if self._keyring else ""
        if err:
            QMessageBox.warning(self, self.windowTitle(), _("Passwort konnte nicht gespeichert werden:\n\n{err}").format(err=err))
        super().accept()

    def _fetch_shares(self):
        c = self._current()
        if not c or not c.get("host"):
            return
        shares, _pw = fetch_shares(self, c)
        if not shares:
            return
        cur = c.get("path", "").split("/")[0]
        share, ok = QInputDialog.getItem(self, self.windowTitle(), _("Freigabe auf {host}:").format(host=c['host']), shares,
                                         shares.index(cur) if cur in shares else 0, False)
        if ok:
            self.path.setText(share)

    def _update_enabled(self):
        self.form_w.setEnabled(self._current() is not None)
        r = self.list.currentRow()
        self.b_up.setEnabled(r > 0)
        self.b_down.setEnabled(0 <= r < self.list.count() - 1)

    def _new(self):
        self.conns.append(new_connection())
        self._add_item(self.conns[-1])
        self.list.setCurrentRow(len(self.conns) - 1)
        self.name.setFocus()
        self.name.selectAll()

    def _delete(self):
        r = self.list.currentRow()
        if r >= 0:
            del self.conns[r]
            self.list.takeItem(r)
        self._update_enabled()

    def _connect(self):
        # die Knopfleiste ruft danach selbst accept() auf (AcceptRole)
        self.result_connect = self._clean(self._current())

    @staticmethod
    def _clean(conn):
        return None if conn is None else {k: v for k, v in conn.items() if k != "_id"}

    def connections(self):
        return [self._clean(c) for c in self.conns]

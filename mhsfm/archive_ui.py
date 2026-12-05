"""Oberfläche für Archive: Archivfenster (ansehen, entpacken, hinzufügen, löschen, umbenennen),
Dialoge zum Entpacken und Erzeugen, Hintergrund-Lauf mit Fortschritt und Passwortabfrage."""
import os
import shutil
import tempfile
import threading
import time

import shiboken6
from PySide6.QtCore import QDateTime, QObject, Qt, Signal, Slot
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu,
                               QMessageBox, QProgressDialog, QPushButton, QStyle, QToolBar, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from . import APP_NAME
from . import archive as A
from .panel import counted, human_size, native
from .qtutil import run_modal

_running = set()  # laufende Vorgänge (hält die Python-Objekte am Leben)


# -- Hintergrund-Lauf ------------------------------------------------------------------------------
class ArchiveTask(QObject):
    """Führt fn(job) in einem Thread aus und zeigt dabei einen Fortschrittsdialog."""
    # Über Thread-Grenzen nur einfache Werte schicken; das Ergebnis liegt in self._err.
    _progress = Signal(int, str)
    _done = Signal()

    def __init__(self, parent, title, fn, on_done):
        super().__init__()  # ohne Qt-Parent: Lebensdauer über _running
        self.title, self.fn, self.on_done = title, fn, on_done
        self._last = 0.0
        self._err = None
        self.job = A.Job(report=self._report)
        self.dlg = QProgressDialog(f"{title} …", "Abbrechen", 0, 100, parent)
        self.dlg.setWindowTitle(APP_NAME)
        self.dlg.setWindowModality(Qt.WindowModal)
        self.dlg.setMinimumDuration(400)
        self.dlg.setAutoClose(False)
        self.dlg.setAutoReset(False)
        self.dlg.setValue(0)
        self.dlg.canceled.connect(self._cancel)
        self._progress.connect(self._on_progress, Qt.QueuedConnection)
        self._done.connect(self._on_done, Qt.QueuedConnection)
        _running.add(self)
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _cancel(self):
        self.job.cancelled = True

    def dispose(self, timeout):
        """Beim Beenden: abbrechen, auf den Thread warten und alles sofort abräumen. Ohne Ereignisschleife
        würde Qt Dialog und Signal-Verbindungen sonst in falscher Reihenfolge löschen (Absturz)."""
        self.job.cancelled = True
        self.thread.join(timeout)
        dispose_progress(self.dlg, (self._progress, self._done))
        _running.discard(self)

    def _report(self, done, total, name):
        now = time.monotonic()
        if now - self._last > 0.1:  # nicht öfter als 10× pro Sekunde
            self._last = now
            try:
                self._progress.emit(min(100, int(done * 100 / max(total, 1))), name)
            except RuntimeError:  # Programm wird gerade beendet
                self.job.cancelled = True

    def _run(self):
        try:
            self.fn(self.job)
        except Exception as e:  # noqa: BLE001 – wird im GUI-Thread gemeldet
            self._err = e
        try:
            self._done.emit()
        except RuntimeError:  # Programm wurde beendet, bevor der Vorgang fertig war
            pass

    @Slot(int, str)
    def _on_progress(self, pct, name):
        self.dlg.setValue(pct)
        if name:
            self.dlg.setLabelText(f"{self.title}: {name}")

    @Slot()
    def _on_done(self):
        self.dlg.close()
        self.dlg.deleteLater()
        _running.discard(self)
        self.on_done(self._err)


def dispose_progress(dlg, signals=()):
    """Fortschrittsdialog und Signal-Verbindungen eines Hintergrund-Vorgangs sofort abräumen."""
    for sig in signals:
        try:
            sig.disconnect()
        except (RuntimeError, TypeError):
            pass
    try:
        dlg.canceled.disconnect()
    except (RuntimeError, TypeError):
        pass
    if shiboken6.isValid(dlg):
        dlg.hide()
        shiboken6.delete(dlg)


def stop_all(timeout=3.0):
    """Beim Beenden: laufende Vorgänge abbrechen, kurz auf sie warten und abräumen (halbfertige Archive
    bleiben nicht zurück – geschrieben wird in eine temporäre Datei, die beim Abbruch gelöscht wird)."""
    for t in list(_running):
        t.job.cancelled = True
    end = time.monotonic() + timeout
    for t in list(_running):
        t.dispose(max(0.0, end - time.monotonic()))


def run(parent, title, op, on_success, password=None, on_finish=None):
    """op(job, password) im Hintergrund; fragt bei verschlüsselten Archiven nach dem Passwort und
    wiederholt dann. on_success(password) nach Erfolg; Fehler werden gemeldet. on_finish() immer am Ende."""
    def finished(err):
        if isinstance(err, A.NeedPassword):
            text = "Falsches Passwort. Bitte erneut eingeben:" if err.wrong else "Das Archiv ist verschlüsselt. Passwort:"
            pw, ok = QInputDialog.getText(parent, title, text, QLineEdit.Password)
            if ok:
                run(parent, title, op, on_success, pw, on_finish)
                return
        elif isinstance(err, A.Cancelled):
            pass
        elif err is not None:
            QMessageBox.warning(parent, APP_NAME, f"{title} fehlgeschlagen:\n\n{err}")
        else:
            on_success(password)
        if on_finish:
            on_finish()
    ArchiveTask(parent, title, lambda job: op(job, password), finished)


def list_with_password(parent, path, password=None):
    """Einträge lesen, bei Bedarf mit Passwortabfrage. Rückgabe: (Einträge, verschlüsselt, Passwort)
    oder None bei Abbruch/Fehler (nach einer Meldung)."""
    while True:
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            entries, enc = A.list_entries(path, password)
            return entries, enc, password
        except A.NeedPassword as e:
            err = e
        except A.ArchiveError as e:
            QGuiApplication.restoreOverrideCursor()
            QMessageBox.warning(parent, APP_NAME, str(e))
            return None
        finally:
            if QGuiApplication.overrideCursor():
                QGuiApplication.restoreOverrideCursor()
        text = "Falsches Passwort. Bitte erneut eingeben:" if err.wrong else "Das Archiv ist verschlüsselt. Passwort:"
        password, ok = QInputDialog.getText(parent, os.path.basename(path), text, QLineEdit.Password)
        if not ok:
            return None


# -- Entpacken -------------------------------------------------------------------------------------
def _dir_row(edit, parent):
    """Eingabefeld für ein Verzeichnis mit Knopf „…“ zum Auswählen."""
    def choose():
        d = QFileDialog.getExistingDirectory(parent, "Verzeichnis wählen", os.path.expanduser(edit.text()))
        if d:
            edit.setText(native(d))
    row = QHBoxLayout()
    b = QPushButton("…")
    b.setToolTip("Verzeichnis wählen")
    b.clicked.connect(choose)
    row.addWidget(edit, 1)
    row.addWidget(b)
    return row


def needs_subfolder(path):
    """Unterordner vorschlagen, wenn das Archiv nicht genau einen Ordner auf oberster Ebene enthält."""
    if A.kind(path) == "single":
        return False
    try:
        entries, _enc = A.list_entries(path)
    except A.ArchiveError:  # auch verschlüsselt: im Zweifel Unterordner
        return True
    tops = {e.name.split("/")[0] for e in entries}
    return not (len(tops) == 1 and any(e.is_dir and e.name in tops for e in entries))


class ExtractDialog(QDialog):
    def __init__(self, archives, dest, parent=None):
        super().__init__(parent)
        many = len(archives) > 1
        name = f"{len(archives)} Archive" if many else os.path.basename(archives[0])
        self.setWindowTitle(f"Entpacken – {name}")
        self.archives = archives
        form = QFormLayout(self)
        self.dest = QLineEdit(native(dest))
        form.addRow("Ziel:", _dir_row(self.dest, self))
        sub = "ein Verzeichnis je Archiv" if many else f"das neue Verzeichnis „{A.stem(archives[0])}“"
        self.subfolder = QCheckBox(f"In {sub} entpacken")
        self.subfolder.setChecked(many or needs_subfolder(archives[0]))
        self.subfolder.setToolTip("Vorgeschlagen, wenn das Archiv nicht schon genau ein Verzeichnis enthält –\n"
                                  "so landen nicht viele einzelne Dateien im Ziel.")
        form.addRow("", self.subfolder)
        self.overwrite = QCheckBox("Vorhandene Dateien überschreiben (sonst überspringen)")
        form.addRow("", self.overwrite)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Entpacken")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)
        self.resize(560, self.sizeHint().height())

    def target_for(self, archive):
        base = os.path.expandvars(os.path.expanduser(self.dest.text().strip()))
        return os.path.join(base, A.stem(archive)) if self.subfolder.isChecked() else base


# -- Erzeugen --------------------------------------------------------------------------------------
class CreateDialog(QDialog):
    """Name, Format, Kompression, Passwort und Ziel für ein neues Archiv. fmt/level: Vorauswahl
    (z.B. die zuletzt benutzte)."""

    def __init__(self, sources, dest, parent=None, fmt="zip", level="normal"):
        super().__init__(parent)
        self.setWindowTitle("Archiv erstellen")
        form = QFormLayout(self)
        if len(sources) == 1:
            n = os.path.basename(sources[0].rstrip("/\\"))
            default = n if os.path.isdir(sources[0]) else os.path.splitext(n)[0]
            what = n
        else:
            default = os.path.basename(os.path.dirname(sources[0].rstrip("/\\"))) or "archiv"
            what = f"{len(sources)} Elemente"
        form.addRow("Inhalt:", QLabel(what))
        self.name = QLineEdit(default)
        form.addRow("Name:", self.name)
        self.fmt = QComboBox()
        for key, title, ext in A.create_formats():
            self.fmt.addItem(f"{title}  ({ext})", key)
        form.addRow("Format:", self.fmt)
        self.level = QComboBox()
        form.addRow("Kompression:", self.level)
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText("leer: ohne Verschlüsselung")
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.Password)
        self.pw2.setPlaceholderText("Passwort wiederholen")
        self.pw_note = QLabel()
        self.pw_note.setWordWrap(True)
        self.pw_note.setEnabled(False)  # nur als Hinweis (grau)
        form.addRow("Passwort:", self.pw)
        form.addRow("", self.pw2)
        form.addRow("", self.pw_note)
        self.dest = QLineEdit(native(dest))
        form.addRow("Ziel:", _dir_row(self.dest, self))
        self.result_label = QLabel()
        self.result_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow("Ergebnis:", self.result_label)
        for w in (self.name, self.dest):
            w.textChanged.connect(self._update)
        self.fmt.currentIndexChanged.connect(self._fmt_changed)
        i = self.fmt.findData(fmt)
        self.fmt.setCurrentIndex(i if i >= 0 else 0)
        self._fmt_changed(want_level=level)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Erstellen")
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)
        self._update()
        self.resize(560, self.sizeHint().height())

    def fmt_key(self):
        return self.fmt.currentData()

    def level_key(self):
        return self.level.currentData() or "normal"

    def password(self):
        """Passwort oder None (keine Verschlüsselung)."""
        return self.pw.text() if self.pw.isEnabled() and self.pw.text() else None

    def _fmt_changed(self, _i=None, want_level=None):
        fmt = self.fmt_key()
        want = want_level or self.level.currentData() or "normal"
        self.level.clear()
        for key, title in A.levels(fmt):
            self.level.addItem(title, key)
        self.level.setEnabled(self.level.count() > 0)
        if not self.level.count():
            self.level.addItem("– (TAR packt nur zusammen)")
        else:
            i = self.level.findData(want)
            self.level.setCurrentIndex(i if i >= 0 else self.level.findData("normal"))
        enc = A.can_encrypt(fmt)
        for w in (self.pw, self.pw2):
            w.setEnabled(enc)
        if enc:
            self.pw_note.setText("AES-256; bei 7z werden auch die Dateinamen verschlüsselt." if fmt == "7z" else
                                 "AES-256 (ältere Entpacker wie der Windows-Explorer können das nicht öffnen); "
                                 "die Dateinamen bleiben lesbar.")
        elif fmt in ("zip", "7z"):
            self.pw_note.setText("Verschlüsseln braucht das Programm 7z (Paket p7zip-full bzw. 7-Zip).")
        else:
            self.pw_note.setText("Verschlüsseln geht nur mit ZIP oder 7z.")
        self._update()

    def target(self):
        ext = {k: e for k, _t, e in A.CREATE_FORMATS}[self.fmt_key()]
        name = self.name.text().strip()
        if name.lower().endswith(ext):
            name = name[:-len(ext)]
        base = os.path.expandvars(os.path.expanduser(self.dest.text().strip()))
        return os.path.join(base, name + ext)

    def _update(self):
        self.result_label.setText(native(self.target()) if self.name.text().strip() else "–")

    def _accept(self):
        if not self.name.text().strip():
            return
        if self.pw.isEnabled() and self.pw.text() != self.pw2.text():
            QMessageBox.warning(self, self.windowTitle(), "Die beiden Passwörter stimmen nicht überein.")
            self.pw2.setFocus()
            self.pw2.selectAll()
            return
        t = self.target()
        if not os.path.isdir(os.path.dirname(t)):
            QMessageBox.warning(self, self.windowTitle(), f"Verzeichnis nicht gefunden:\n{native(os.path.dirname(t))}")
            return
        if os.path.exists(t) and QMessageBox.question(
                self, self.windowTitle(), f"„{os.path.basename(t)}“ gibt es schon. Ersetzen?") != QMessageBox.Yes:
            return
        self.accept()


# -- Archivfenster ---------------------------------------------------------------------------------
class _Item(QTreeWidgetItem):
    """Ordner vor Dateien; Größe/Datum numerisch sortieren."""

    def __lt__(self, other):
        col = self.treeWidget().sortColumn() if self.treeWidget() else 0
        if self.data(0, Qt.UserRole + 1) != other.data(0, Qt.UserRole + 1):
            asc = self.treeWidget().header().sortIndicatorOrder() == Qt.AscendingOrder
            return bool(self.data(0, Qt.UserRole + 1)) == asc  # Ordner immer oben
        if col in (1, 2, 3):
            return (self.data(col, Qt.UserRole) or 0) < (other.data(col, Qt.UserRole) or 0)
        return self.text(0).lower() < other.text(0).lower()


class _Tree(QTreeWidget):
    filesDropped = Signal(list, str)  # Pfade, Zielordner im Archiv

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)

    def _target(self, pos):
        it = self.itemAt(pos)
        if it is None:
            return ""
        name = it.data(0, Qt.UserRole)
        return name if it.data(0, Qt.UserRole + 1) else name.rpartition("/")[0]

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            e.acceptProposedAction()
            self.filesDropped.emit(paths, self._target(e.position().toPoint()))


class ArchiveWindow(QMainWindow):
    """Inhalt eines Archivs; win = Hauptfenster (Öffnen von Dateien, Neuanzeige, andere Ansicht)."""

    def __init__(self, path, win, password=None):
        super().__init__(win)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.path, self.win, self.password = path, win, password
        self.writable = A.writable(path)
        self._tmp = None
        self.setWindowTitle(f"{os.path.basename(path)} – {APP_NAME}")
        self.resize(820, 560)

        self.tree = _Tree()
        self.tree.setHeaderLabels(["Name", "Größe", "Gepackt", "Geändert"])
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(0, Qt.AscendingOrder)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.header().resizeSection(0, 380)
        self.tree.itemActivated.connect(self._activated)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.filesDropped.connect(self.add_files)
        self.tree.setAcceptDrops(self.writable)
        self.setCentralWidget(self.tree)

        st = self.style()
        tb = QToolBar("Archiv")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(tb)

        def act(text, slot, key=None, icon=None, modifies=False):
            a = tb.addAction(st.standardIcon(icon), text, slot) if icon is not None else tb.addAction(text, slot)
            if key:
                keys = [QKeySequence(k) for k in (key if isinstance(key, list) else [key])]
                a.setShortcuts(keys)
                a.setToolTip(f"{text} ({keys[0].toString(QKeySequence.NativeText)})")
            if modifies and not self.writable:
                a.setEnabled(False)
                a.setToolTip("Dieses Archivformat lässt sich nur lesen.")
            return a
        self.a_extract = act("Entpacken …", self.extract_selected, ["Alt+E", "Alt+F9"], QStyle.SP_DialogSaveButton)
        self.a_open = act("Öffnen", self.open_selected, None, QStyle.SP_FileIcon)
        tb.addSeparator()
        self.a_add = act("Hinzufügen …", self.add_dialog, "Insert", QStyle.SP_FileDialogNewFolder, modifies=True)
        self.a_rename = act("Umbenennen …", self.rename_selected, "F2", modifies=True)
        self.a_delete = act("Löschen", self.delete_selected, "Del", QStyle.SP_TrashIcon, modifies=True)
        tb.addSeparator()
        act("Aktualisieren", self.reload, "Ctrl+R", QStyle.SP_BrowserReload)
        close = QAction("Schließen", self)  # nicht in der Leiste: ausgeblendete Knöpfe reagieren nicht auf Tasten
        close.setShortcut(QKeySequence("Esc"))
        close.triggered.connect(self.close)
        self.addAction(close)

        self.status = QLabel()
        self.statusBar().addWidget(self.status, 1)
        self.entries = []

    def load(self):
        """Inhalt lesen (mit Passwortabfrage). False bei Fehler/Abbruch."""
        res = list_with_password(self, self.path, self.password)
        if res is None:
            return False
        self.entries, enc, self.password = res
        self._fill()
        return True

    def reload(self):
        expanded = {it.data(0, Qt.UserRole) for it in self._all_items() if it.isExpanded()}
        if self.load():
            for it in self._all_items():
                it.setExpanded(it.data(0, Qt.UserRole) in expanded)

    def _all_items(self):
        out, stack = [], [self.tree.invisibleRootItem()]
        while stack:
            it = stack.pop()
            for i in range(it.childCount()):
                out.append(it.child(i))
                stack.append(it.child(i))
        return out

    def _fill(self):
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        items = {}
        st = self.style()
        for e in sorted(self.entries, key=lambda e: e.name.count("/")):
            parent_name, _s, base = e.name.rpartition("/")
            parent = items.get(parent_name, self.tree.invisibleRootItem())
            it = _Item(parent, [base])
            it.setData(0, Qt.UserRole, e.name)
            it.setData(0, Qt.UserRole + 1, e.is_dir)
            it.setIcon(0, st.standardIcon(QStyle.SP_DirIcon if e.is_dir else QStyle.SP_FileIcon))
            if not e.is_dir:
                it.setText(1, human_size(e.size))
                it.setData(1, Qt.UserRole, e.size)
                it.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
                if e.packed is not None:
                    it.setText(2, human_size(e.packed))
                    it.setData(2, Qt.UserRole, e.packed)
                    it.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
            if e.mtime:
                it.setText(3, QDateTime.fromSecsSinceEpoch(int(e.mtime)).toString("dd.MM.yyyy HH:mm"))
                it.setData(3, Qt.UserRole, e.mtime)
            items[e.name] = it
        self.tree.setSortingEnabled(True)
        if self.tree.topLevelItemCount() == 1:
            self.tree.topLevelItem(0).setExpanded(True)
        files = [e for e in self.entries if not e.is_dir]
        size = sum(e.size for e in files)
        packed = os.path.getsize(self.path)
        ratio = f", {packed * 100 // size} %" if size else ""
        ro = "" if self.writable else "  —  nur lesbar"
        self.status.setText(f"{counted(len(files), 'Datei', 'Dateien')}, "
                            f"{counted(len(self.entries) - len(files), 'Verzeichnis', 'Verzeichnisse')} — {human_size(size)} "
                            f"(Archiv {human_size(packed)}{ratio}){ro}")

    # -- Auswahl -------------------------------------------------------------------------------------
    def _selected(self):
        """Ausgewählte Namen ohne solche, die schon über einen ausgewählten Ordner erfasst sind."""
        names = sorted(it.data(0, Qt.UserRole) for it in self.tree.selectedItems())
        out = []
        for n in names:
            if not any(n.startswith(o + "/") for o in out):
                out.append(n)
        return out

    def _current_dir(self):
        it = self.tree.currentItem()
        if it is None:
            return ""
        n = it.data(0, Qt.UserRole)
        return n if it.data(0, Qt.UserRole + 1) else n.rpartition("/")[0]

    # -- Aktionen ------------------------------------------------------------------------------------
    def _changed(self, _pw=None):
        self.reload()
        self.win.refresh_dirs([os.path.dirname(self.path)])

    def extract_selected(self):
        names = self._selected() or None
        dest = self.win.default_extract_dest(self.path)
        dlg = ExtractDialog([self.path], dest, self)
        dlg.subfolder.setChecked(names is None and dlg.subfolder.isChecked())
        if names:
            dlg.setWindowTitle(f"{len(names)} ausgewählte Einträge entpacken")
        if not run_modal(dlg):
            return
        target, overwrite = dlg.target_for(self.path), dlg.overwrite.isChecked()

        def done(pw):
            self.password = pw
            self.win.refresh_dirs([target, os.path.dirname(target)])
            self.statusBar().showMessage(f"Entpackt nach {native(target)}", 5000)
        run(self, "Entpacken", lambda job, pw: A.extract(self.path, target, names, overwrite, job, pw), done,
            self.password)

    def _activated(self, it, _col):
        if not it.data(0, Qt.UserRole + 1):
            self.open_selected()

    def open_selected(self):
        """Datei in einen temporären Ordner entpacken und öffnen (Änderungen daran fließen nicht zurück)."""
        it = self.tree.currentItem()
        if it is None or it.data(0, Qt.UserRole + 1):
            return
        name = it.data(0, Qt.UserRole)
        if self._tmp is None:
            self._tmp = tempfile.mkdtemp(prefix="mhsfm-archiv-")
        target = os.path.join(self._tmp, *name.split("/"))

        def done(pw):
            self.password = pw
            self.win.open_file(target)
        run(self, "Öffnen", lambda job, pw: A.extract(self.path, self._tmp, [name], True, job, pw), done,
            self.password)

    def add_dialog(self):
        files, _f = QFileDialog.getOpenFileNames(self, "Dateien hinzufügen", self.win.active.path or "")
        if files:
            self.add_files(files, self._current_dir())

    def add_files(self, paths, arc_dir=""):
        if not self.writable:
            return
        where = f"„{arc_dir}“" if arc_dir else "die oberste Ebene"
        names = ", ".join(os.path.basename(p) for p in paths[:3]) + (" …" if len(paths) > 3 else "")
        if QMessageBox.question(self, APP_NAME, f"{names} in {where} von {os.path.basename(self.path)} "
                                f"aufnehmen?\nGleichnamige Einträge werden ersetzt.") != QMessageBox.Yes:
            return
        run(self, "Hinzufügen", lambda job, pw: A.add(self.path, paths, arc_dir, job, pw), self._changed,
            self.password)

    def delete_selected(self):
        names = self._selected()
        if not names or not self.writable:
            return
        what = names[0] if len(names) == 1 else f"{len(names)} Einträge"
        if QMessageBox.question(self, APP_NAME, f"{what} aus dem Archiv löschen?") != QMessageBox.Yes:
            return
        run(self, "Löschen", lambda job, pw: A.delete(self.path, names, job, pw), self._changed, self.password)

    def rename_selected(self):
        it = self.tree.currentItem()
        if it is None or not self.writable:
            return
        old = it.data(0, Qt.UserRole)
        parent, _s, base = old.rpartition("/")
        new, ok = QInputDialog.getText(self, "Umbenennen", "Neuer Name:", text=base)
        new = new.strip().strip("/")
        if not ok or not new or new == base or "/" in new:
            return
        full = f"{parent}/{new}" if parent else new
        if any(e.name == full for e in self.entries):
            QMessageBox.warning(self, APP_NAME, f"„{new}“ gibt es dort schon.")
            return
        run(self, "Umbenennen", lambda job, pw: A.rename(self.path, old, full, job, pw), self._changed,
            self.password)

    def _menu(self, pos):
        it = self.tree.itemAt(pos)
        m = QMenu(self)
        if it is not None and not it.data(0, Qt.UserRole + 1):
            m.addAction(self.a_open)
        m.addAction(self.a_extract)
        if self.writable:
            m.addSeparator()
            m.addAction(self.a_add)
            if it is not None:
                m.addAction(self.a_rename)
                m.addAction(self.a_delete)
        run_modal(m, self.tree.viewport().mapToGlobal(pos))

    def closeEvent(self, e):
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)
        super().closeEvent(e)

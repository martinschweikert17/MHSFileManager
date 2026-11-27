"""Hauptfenster von MHSFileManager."""
import json
import os
import sys

from PySide6.QtCore import (QLibraryInfo, QLocale, QMimeData, QObject, QSettings, QTimer, QTranslator, QUrl,
                            Qt, Slot)
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QGuiApplication, QIcon, QKeySequence
from PySide6.QtWidgets import (QApplication, QDockWidget, QInputDialog, QLabel, QListWidget,
                               QLineEdit, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QProgressDialog,
                               QSplitter, QStyle, QToolBar, QVBoxLayout, QWidget, QAbstractItemView)

from . import APP_NAME, __version__
from .fileops import FileOpWorker, is_inside, open_terminal, start_worker, unique_name
from .panel import DirTree, FilePanel, clean, native
from .shell import ShellWidget
from .theme import THEMES, apply_theme

IS_WIN = sys.platform.startswith("win")
CUT_MIME_KDE = "application/x-kde-cutselection"
GNOME_MIME = "x-special/gnome-copied-files"


# ---------------------------------------------------------------------------
class BookmarkList(QListWidget):
    """Lesezeichenliste (per Drag sortierbar, Kontextmenü zum Umbenennen/Entfernen)."""

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.itemClicked.connect(lambda it: self.win.navigate(it.data(Qt.UserRole)))
        self.model().rowsMoved.connect(lambda *_: self.win.save_bookmarks())
        self.setToolTip("Lesezeichen – Klick öffnet im aktiven Fenster")

    def add(self, name, path):
        it = QListWidgetItem(name)
        it.setData(Qt.UserRole, path)
        it.setToolTip(native(path))
        it.setIcon(self.style().standardIcon(QStyle.SP_DirIcon))
        self.addItem(it)

    def items_data(self):
        return [{"name": self.item(i).text(), "path": self.item(i).data(Qt.UserRole)} for i in range(self.count())]

    def _menu(self, pos):
        it = self.itemAt(pos)
        m = QMenu(self)
        if it:
            m.addAction("Im anderen Fenster öffnen", lambda: self.win.other_panel().set_path(it.data(Qt.UserRole)))
            m.addAction("Umbenennen …", lambda: self._rename(it))
            m.addAction("Entfernen", lambda: (self.takeItem(self.row(it)), self.win.save_bookmarks()))
            m.addSeparator()
        m.addAction("Aktuelles Verzeichnis hinzufügen", self.win.add_bookmark)
        m.exec(self.mapToGlobal(pos))

    def _rename(self, it):
        name, ok = QInputDialog.getText(self, "Lesezeichen umbenennen", "Name:", text=it.text())
        if ok and name.strip():
            it.setText(name.strip())
            self.win.save_bookmarks()


# ---------------------------------------------------------------------------
class _OpProgress(QObject):
    """Verbindet Worker-Thread und Fortschrittsdialog (Slots laufen im GUI-Thread)."""
    TITLES = {"copy": "Kopiere", "move": "Verschiebe", "trash": "Papierkorb", "delete": "Lösche"}

    def __init__(self, win, op, jobs, overwrite):
        super().__init__()  # ohne Qt-Parent: Lebensdauer über win.ops (Python) gesteuert
        self.win, self.title = win, self.TITLES[op]
        self.dlg = QProgressDialog(f"{self.title} …", "Abbrechen", 0, 100, win)
        self.dlg.setWindowTitle(APP_NAME)
        self.dlg.setWindowModality(Qt.WindowModal)
        self.dlg.setMinimumDuration(400)
        self.dlg.setAutoClose(False)
        self.dlg.setAutoReset(False)
        self.dlg.setValue(0)
        self.worker = FileOpWorker(op, jobs, overwrite)
        self.worker.progress.connect(self.on_progress, Qt.QueuedConnection)
        self.worker.finished.connect(self.on_finished, Qt.QueuedConnection)
        self.dlg.canceled.connect(self.worker.cancel)
        self.thread = start_worker(self.worker)
        win.ops.append(self)

    @Slot(int, str)
    def on_progress(self, pct, name):
        self.dlg.setValue(pct)
        self.dlg.setLabelText(f"{self.title}: {native(name)}")

    @Slot(str)
    def on_finished(self, errors):
        errors = errors.split("\n") if errors else []
        self.thread.join()
        self.dlg.close()
        self.dlg.deleteLater()
        if self in self.win.ops:
            self.win.ops.remove(self)
        if errors:
            msg = "\n".join(errors[:20]) + ("\n…" if len(errors) > 20 else "")
            QMessageBox.warning(self.win, APP_NAME, f"Es sind Fehler aufgetreten:\n{msg}")

    def stop(self):
        self.worker.cancel()
        self.thread.join(3)


class MainWindow(QMainWindow):
    def __init__(self, start_paths=()):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.settings = QSettings(APP_NAME, APP_NAME)
        self.show_hidden = self.settings.value("show_hidden", False, type=bool)
        self.ops = []

        # -- Widgets --------------------------------------------------------
        self.bookmarks = BookmarkList(self)
        self.tree = DirTree()
        self.tree.set_show_hidden(self.show_hidden)
        self.tree.clicked.connect(lambda idx: self.navigate(self.tree.fs.filePath(idx)))
        self.tree.dropRequested.connect(self.handle_drop)
        self.tree.customContextMenuRequested.connect(self._tree_menu)

        left = QSplitter(Qt.Vertical)
        left.addWidget(self._titled("Lesezeichen", self.bookmarks))
        left.addWidget(self._titled("Verzeichnisse", self.tree))
        left.setStretchFactor(1, 3)
        self.left_split = left

        self.panels = [FilePanel(self.show_hidden), FilePanel(self.show_hidden)]
        for p in self.panels:
            p.activated.connect(self.set_active)
            p.pathChanged.connect(lambda path, p=p: self._on_path_changed(p, path))
            p.openFile.connect(self.open_file)
            p.statusChanged.connect(lambda p=p: self._update_status(p))
            p.view.dropRequested.connect(self.handle_drop)
            p.view.switchPanel.connect(lambda p=p: self._switch_from(p))
            p.view.customContextMenuRequested.connect(lambda pos, p=p: self._file_menu(p, pos))

        self.split = QSplitter(Qt.Horizontal)
        self.split.addWidget(left)
        self.split.addWidget(self.panels[0])
        self.split.addWidget(self.panels[1])
        self.split.setSizes([220, 500, 500])
        self.split.setChildrenCollapsible(False)
        self.setCentralWidget(self.split)

        self.shell = ShellWidget()
        self.shell.cdRequested.connect(lambda path: self.active.set_path(path))
        self.shell.externalRequested.connect(self.open_external_terminal)
        self.shell_dock = QDockWidget("Shell", self)
        self.shell_dock.setObjectName("shell_dock")
        self.shell_dock.setWidget(self.shell)
        self.shell_dock.setAllowedAreas(Qt.BottomDockWidgetArea | Qt.TopDockWidgetArea)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.shell_dock)

        self.status = QLabel()
        self.statusBar().addWidget(self.status, 1)

        self.active = self.panels[0]
        self._build_actions()
        self._load_settings(start_paths)
        self.set_active(self.panels[0])
        self.panels[0].view.setFocus()

    @staticmethod
    def _titled(title, widget):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lbl = QLabel(f" {title}")
        lbl.setStyleSheet("font-weight: bold;")
        lay.addWidget(lbl)
        lay.addWidget(widget, 1)
        return w

    # -- Aktionen & Menüs ---------------------------------------------------
    def _act(self, text, slot, shortcut=None, icon=None, local=False, checkable=False):
        a = QAction(text, self)
        if icon is not None:
            a.setIcon(self.style().standardIcon(icon) if isinstance(icon, QStyle.StandardPixmap) else icon)
        if shortcut:
            a.setShortcuts([QKeySequence(s) for s in (shortcut if isinstance(shortcut, list) else [shortcut])])
        a.setCheckable(checkable)
        a.triggered.connect(slot)
        if local:
            # nur aktiv, wenn eine Dateiansicht/der Baum den Fokus hat – damit z.B. Entf
            # in der Pfadzeile oder Shell keine Dateien löscht.
            a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
            for p in self.panels:
                p.view.addAction(a)
            self.tree.addAction(a)
        else:
            self.addAction(a)
        return a

    def _build_actions(self):
        S = QStyle
        A = self._act
        self.a_back = A("Zurück", lambda: self.active.back(), "Alt+Left", S.SP_ArrowBack)
        self.a_fwd = A("Vor", lambda: self.active.forward(), "Alt+Right", S.SP_ArrowForward)
        self.a_up = A("Übergeordnetes Verzeichnis", lambda: self.active.go_up(), "Alt+Up", S.SP_ArrowUp)
        self.a_home = A("Persönlicher Ordner", lambda: self.navigate(os.path.expanduser("~")), "Alt+Home",
                        S.SP_DirHomeIcon)
        self.a_edit_path = A("Pfad bearbeiten", lambda: self.active.bar.start_edit(), "Ctrl+L")
        self.a_hidden = A("Versteckte Dateien anzeigen", self.toggle_hidden, ["Ctrl+H", "Ctrl+."],
                          checkable=True)
        self.a_hidden.setChecked(self.show_hidden)
        self.a_shell = A("Shellfenster", self.toggle_shell, "F12", checkable=True)
        self.a_term = A("Externes Terminal hier öffnen", self.open_external_terminal, "F9",
                        S.SP_ComputerIcon)
        self.a_tree = A("Baumansicht", lambda on: self.left_split.setVisible(on), "Ctrl+B", checkable=True)
        self.a_tree.setChecked(True)
        self.a_swap = A("Ansichten tauschen", self.swap_panels, "Ctrl+U")
        self.a_same = A("Gleiches Verzeichnis im anderen Fenster", self.same_dir, "Ctrl+=")

        self.a_open = A("Öffnen", self.open_selected, None, local=True)
        self.a_copy_to = A("Kopieren ins andere Fenster", lambda: self.op_to_other("copy"), "F5", local=True)
        self.a_move_to = A("Verschieben ins andere Fenster", lambda: self.op_to_other("move"), "F6", local=True)
        self.a_mkdir = A("Neuer Ordner …", self.mkdir, "F7", S.SP_FileDialogNewFolder, local=True)
        self.a_rename = A("Umbenennen …", self.rename, "F2", local=True)
        self.a_trash = A("In den Papierkorb", lambda: self.delete(False), "Del", S.SP_TrashIcon, local=True)
        self.a_delete = A("Endgültig löschen", lambda: self.delete(True), "Shift+Del", local=True)
        self.a_cb_copy = A("Kopieren", lambda: self.clipboard_put(False), QKeySequence.Copy, local=True)
        self.a_cb_cut = A("Ausschneiden", lambda: self.clipboard_put(True), QKeySequence.Cut, local=True)
        self.a_cb_paste = A("Einfügen", self.clipboard_paste, QKeySequence.Paste, local=True)
        self.a_sel_all = A("Alles auswählen", lambda: self.active.view.selectAll(), "Ctrl+A", local=True)
        self.a_name = A("Kopiere Name", lambda: self.copy_text("name"), "Ctrl+Shift+N", local=True)
        self.a_full = A("Kopiere Name mit Pfad", lambda: self.copy_text("full"), "Ctrl+Shift+C", local=True)
        self.a_dir = A("Kopiere Pfad", lambda: self.copy_text("dir"), "Ctrl+Shift+P", local=True)
        self.a_refresh = A("Aktualisieren", self.refresh, "Ctrl+R", S.SP_BrowserReload)
        self.a_bm_add = A("Aktuelles Verzeichnis als Lesezeichen", self.add_bookmark, "Ctrl+D")
        self.a_quit = A("Beenden", self.close, "Ctrl+Q")
        for i in range(9):
            A(f"Lesezeichen {i + 1}", lambda _=False, i=i: self._open_bookmark(i), f"Ctrl+{i + 1}")

        mb = self.menuBar()
        m = mb.addMenu("&Datei")
        for a in (self.a_open, None, self.a_mkdir, self.a_rename, self.a_copy_to, self.a_move_to, None,
                  self.a_trash, self.a_delete, None, self.a_term, None, self.a_quit):
            m.addSeparator() if a is None else m.addAction(a)
        m = mb.addMenu("&Bearbeiten")
        for a in (self.a_cb_copy, self.a_cb_cut, self.a_cb_paste, None, self.a_name, self.a_full,
                  self.a_dir, None, self.a_sel_all):
            m.addSeparator() if a is None else m.addAction(a)
        m = mb.addMenu("&Ansicht")
        for a in (self.a_hidden, self.a_tree, self.a_shell, None, self.a_edit_path, self.a_back, self.a_fwd,
                  self.a_up, self.a_home, None, self.a_swap, self.a_same, self.a_refresh):
            m.addSeparator() if a is None else m.addAction(a)
        self.bm_menu = mb.addMenu("&Lesezeichen")
        self.bm_menu.aboutToShow.connect(self._fill_bm_menu)

        m = mb.addMenu("&Optionen")
        look = m.addMenu("Erscheinungsbild")
        grp = QActionGroup(self)
        current = self.settings.value("theme", "system")
        for key, title in THEMES.items():
            a = QAction(title, self, checkable=True)
            a.setChecked(key == current)
            a.triggered.connect(lambda _=False, k=key: self.set_theme(k))
            grp.addAction(a)
            look.addAction(a)
        m.addAction("Externes Terminal festlegen …", self.config_terminal)

        m = mb.addMenu("&Hilfe")
        m.addAction("Tastenkürzel", self.show_keys)
        m.addAction(f"Über {APP_NAME}", lambda: QMessageBox.about(
            self, APP_NAME, f"<b>{APP_NAME}</b> {__version__}<br>Einfacher, schneller Dateimanager."))

        tb = QToolBar("Werkzeugleiste")
        tb.setObjectName("toolbar")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        for a in (self.a_back, self.a_fwd, self.a_up, self.a_home, self.a_refresh, None, self.a_hidden,
                  self.a_shell, self.a_term):
            tb.addSeparator() if a is None else tb.addAction(a)
        for a in (self.a_back, self.a_fwd, self.a_up, self.a_home, self.a_refresh):
            tb.widgetForAction(a).setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.a_hidden.setIconText("Versteckte")
        self.a_shell.setIconText("Shell")
        self.a_term.setIconText("Terminal")
        self.addToolBar(tb)

    # -- Panels -------------------------------------------------------------
    def set_active(self, panel):
        self.active = panel
        for p in self.panels:
            p.set_active(p is panel)
        if panel.path is not None:
            self.shell.set_cwd(panel.path)
            self.tree.reveal(panel.path)
            self._update_title()
        self._update_status(panel)

    def other_panel(self):
        return self.panels[1] if self.active is self.panels[0] else self.panels[0]

    def _switch_from(self, p):
        other = self.panels[1] if p is self.panels[0] else self.panels[0]
        other.view.setFocus()

    def _on_path_changed(self, panel, path):
        if panel is self.active:
            self.shell.set_cwd(path)
            self.tree.reveal(path)
            self._update_title()

    def _update_title(self):
        self.setWindowTitle(f"{native(self.active.path)} – {APP_NAME}")

    def _update_status(self, panel):
        if panel is self.active:
            self.status.setText(panel.status_text())

    def navigate(self, path):
        if path is not None and not self.active.set_path(path):
            QMessageBox.warning(self, APP_NAME, f"Verzeichnis nicht gefunden:\n{native(path)}")

    def swap_panels(self):
        a, b = self.panels[0].path, self.panels[1].path
        self.panels[0].set_path(b)
        self.panels[1].set_path(a)

    def same_dir(self):
        self.other_panel().set_path(self.active.path)

    def toggle_hidden(self, on):
        self.show_hidden = on
        for p in self.panels:
            p.set_show_hidden(on)
        self.tree.set_show_hidden(on)
        self.settings.setValue("show_hidden", on)

    def toggle_shell(self, on):
        self.shell_dock.setVisible(on)
        if on:
            self.shell.focus_input()

    def refresh(self):
        for p in self.panels:
            path = p.path
            p.model.setRootPath("")
            p.set_path(path, record=False)

    # -- Öffnen -------------------------------------------------------------
    def open_file(self, path):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            QMessageBox.warning(self, APP_NAME, f"Keine Anwendung zum Öffnen gefunden:\n{native(path)}")

    def open_selected(self):
        idx = self.active.view.currentIndex()
        if idx.isValid():
            self.active.view.openRequested.emit(idx)

    def open_external_terminal(self):
        path = self.active.path or os.path.expanduser("~")
        if not open_terminal(path, self.settings.value("terminal_cmd", "")):
            QMessageBox.warning(self, APP_NAME, "Kein Terminal gefunden. Bitte unter Optionen festlegen.")

    def config_terminal(self):
        cmd, ok = QInputDialog.getText(
            self, "Externes Terminal",
            "Befehl (leer = automatisch). Platzhalter {path} = aktuelles Verzeichnis.\n"
            "Beispiele: konsole --workdir {path}   |   wt -d {path}",
            text=self.settings.value("terminal_cmd", ""))
        if ok:
            self.settings.setValue("terminal_cmd", cmd.strip())

    def set_theme(self, key):
        apply_theme(key)
        self.settings.setValue("theme", key)
        for p in self.panels:
            p.set_active(p is self.active)

    # -- Auswahl / Zwischenablage -------------------------------------------
    def _focused_paths(self):
        """Ausgewählte Pfade der fokussierten Ansicht (Dateiansicht oder Baum)."""
        if self.tree.hasFocus():
            return self.tree.selected_paths()
        return self.active.selected_paths()

    def copy_text(self, mode):
        paths = self._focused_paths()
        if not paths and self.active.path:
            paths = [self.active.path]
        if not paths:
            return
        if mode == "name":
            items = [os.path.basename(p.rstrip("/")) or p for p in paths]
        elif mode == "full":
            items = [native(p) for p in paths]
        else:
            items = sorted({native(os.path.dirname(p)) for p in paths})
        QGuiApplication.clipboard().setText("\n".join(items))
        self.statusBar().showMessage("In Zwischenablage: " + " | ".join(items)[:200], 3000)

    def clipboard_put(self, cut):
        paths = self._focused_paths()
        if not paths:
            return
        mime = QMimeData()
        urls = [QUrl.fromLocalFile(p) for p in paths]
        mime.setUrls(urls)
        mime.setText("\n".join(native(p) for p in paths))
        mime.setData(CUT_MIME_KDE, b"1" if cut else b"0")
        gnome = ("cut" if cut else "copy") + "".join("\n" + u.toString() for u in urls)
        mime.setData(GNOME_MIME, gnome.encode())
        QGuiApplication.clipboard().setMimeData(mime)
        self.statusBar().showMessage(f"{len(paths)} Element(e) {'ausgeschnitten' if cut else 'kopiert'}", 3000)

    def clipboard_paste(self):
        mime = QGuiApplication.clipboard().mimeData()
        if not mime or not mime.hasUrls() or not self.active.path:
            return
        paths = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
        cut = bytes(mime.data(CUT_MIME_KDE)) == b"1" or bytes(mime.data(GNOME_MIME)).startswith(b"cut")
        self.run_op("move" if cut else "copy", paths, self.active.path)
        if cut:
            QGuiApplication.clipboard().clear()

    # -- Dateioperationen ---------------------------------------------------
    def handle_drop(self, paths, target, move):
        self.run_op("move" if move else "copy", paths, target)

    def op_to_other(self, op):
        paths = self._focused_paths()
        dest = self.other_panel().path
        if not paths or not dest:
            return
        verb = "kopieren" if op == "copy" else "verschieben"
        what = native(paths[0]) if len(paths) == 1 else f"{len(paths)} Elemente"
        if QMessageBox.question(self, APP_NAME, f"{what}\nnach {native(dest)} {verb}?") == QMessageBox.Yes:
            self.run_op(op, paths, dest)

    def run_op(self, op, sources, dest):
        dest = clean(dest)
        jobs, conflicts = [], []
        for src in sources:
            src = clean(src)
            name = os.path.basename(src)
            if (op == "move" or os.path.isdir(src)) and is_inside(dest, src):
                QMessageBox.warning(self, APP_NAME, f"„{name}“ kann nicht in sich selbst "
                                    f"{'verschoben' if op == 'move' else 'kopiert'} werden.")
                continue
            if clean(os.path.dirname(src)) == dest:
                if op == "move":
                    continue
                jobs.append((src, os.path.join(dest, unique_name(dest, name))))  # Duplikat im selben Ordner
                continue
            target = os.path.join(dest, name)
            if os.path.lexists(target):
                conflicts.append(name)
            jobs.append((src, target))
        if not jobs:
            return
        overwrite = False
        if conflicts:
            box = QMessageBox(QMessageBox.Question, APP_NAME,
                              f"{len(conflicts)} Element(e) existieren bereits im Ziel:\n"
                              + "\n".join(conflicts[:10]) + ("\n…" if len(conflicts) > 10 else ""), parent=self)
            b_over = box.addButton("Überschreiben", QMessageBox.DestructiveRole)
            b_skip = box.addButton("Vorhandene überspringen", QMessageBox.AcceptRole)
            box.addButton("Abbrechen", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is b_over:
                overwrite = True
            elif box.clickedButton() is not b_skip:
                return
        self._start(op, jobs, overwrite)

    def delete(self, permanent):
        paths = self._focused_paths()
        if not paths:
            return
        what = native(paths[0]) if len(paths) == 1 else f"{len(paths)} Elemente"
        if permanent:
            q = f"{what} endgültig löschen?\nDies kann nicht rückgängig gemacht werden!"
        else:
            q = f"{what} in den Papierkorb verschieben?"
        if QMessageBox.question(self, APP_NAME, q) != QMessageBox.Yes:
            return
        self._start("delete" if permanent else "trash", [(p, None) for p in paths], False)

    def _start(self, op, jobs, overwrite):
        _OpProgress(self, op, jobs, overwrite)

    def mkdir(self):
        base = self.active.path
        if not base:
            return
        name, ok = QInputDialog.getText(self, "Neuer Ordner", "Name:")
        name = name.strip()
        if ok and name:
            try:
                os.makedirs(os.path.join(base, name))
                self.active.select_name(name.split("/")[0])
            except OSError as e:
                QMessageBox.warning(self, APP_NAME, f"Ordner konnte nicht angelegt werden:\n{e}")

    def rename(self):
        path = self.active.current_path() if not self.tree.hasFocus() else (self.tree.selected_paths() or [None])[0]
        if not path:
            return
        old = os.path.basename(path)
        dlg = QInputDialog(self)
        dlg.setWindowTitle("Umbenennen")
        dlg.setLabelText("Neuer Name:")
        dlg.setTextValue(old)
        le = dlg.findChild(QLineEdit)
        if le is not None:  # Namen ohne Endung vorauswählen
            stem = os.path.splitext(old)[0] if not os.path.isdir(path) else old
            QTimer.singleShot(0, lambda: le.setSelection(0, len(stem or old)))
        if not dlg.exec():
            return
        new = dlg.textValue().strip()
        if not new or new == old:
            return
        target = os.path.join(os.path.dirname(path), new)
        if os.path.lexists(target):
            QMessageBox.warning(self, APP_NAME, f"„{new}“ existiert bereits.")
            return
        try:
            os.rename(path, target)
            self.active.select_name(new)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Umbenennen fehlgeschlagen:\n{e}")

    # -- Kontextmenüs -------------------------------------------------------
    def _file_menu(self, panel, pos):
        self.set_active(panel)
        panel.view.setFocus()
        idx = panel.view.indexAt(pos)
        m = QMenu(self)
        if idx.isValid():
            m.addAction(self.a_open)
            if panel.model.isDir(idx):
                path = panel.model.filePath(idx)
                m.addAction("Im anderen Fenster öffnen", lambda: self.other_panel().set_path(path))
                m.addAction("Als Lesezeichen hinzufügen", lambda: self.add_bookmark(path))
            m.addSeparator()
            for a in (self.a_name, self.a_full, self.a_dir):
                m.addAction(a)
            m.addSeparator()
            for a in (self.a_cb_copy, self.a_cb_cut, self.a_cb_paste, None, self.a_copy_to, self.a_move_to,
                      None, self.a_rename, self.a_trash, self.a_delete):
                m.addSeparator() if a is None else m.addAction(a)
        else:
            panel.view.clearSelection()
            m.addAction(self.a_dir)
            m.addAction(self.a_cb_paste)
            m.addAction(self.a_bm_add)
        m.addSeparator()
        m.addAction(self.a_mkdir)
        m.addAction(self.a_term)
        m.exec(panel.view.viewport().mapToGlobal(pos))

    def _tree_menu(self, pos):
        idx = self.tree.indexAt(pos)
        if not idx.isValid():
            return
        path = self.tree.fs.filePath(idx)
        m = QMenu(self)
        m.addAction("Hier öffnen", lambda: self.navigate(path))
        m.addAction("Im anderen Fenster öffnen", lambda: self.other_panel().set_path(path))
        m.addAction("Als Lesezeichen hinzufügen", lambda: self.add_bookmark(path))
        m.addSeparator()
        m.addAction("Kopiere Name", lambda: QGuiApplication.clipboard().setText(os.path.basename(path) or path))
        m.addAction("Kopiere Name mit Pfad", lambda: QGuiApplication.clipboard().setText(native(path)))
        m.addAction("Kopiere Pfad", lambda: QGuiApplication.clipboard().setText(native(os.path.dirname(path))))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    # -- Lesezeichen --------------------------------------------------------
    def add_bookmark(self, path=None):
        path = path if isinstance(path, str) else self.active.path
        if not path:
            return
        name, ok = QInputDialog.getText(self, "Lesezeichen hinzufügen", "Name:",
                                        text=os.path.basename(path) or native(path))
        if ok and name.strip():
            self.bookmarks.add(name.strip(), path)
            self.save_bookmarks()

    def save_bookmarks(self):
        self.settings.setValue("bookmarks", json.dumps(self.bookmarks.items_data()))

    def _fill_bm_menu(self):
        m = self.bm_menu
        m.clear()
        m.addAction(self.a_bm_add)
        m.addSeparator()
        for i, bm in enumerate(self.bookmarks.items_data()):
            a = m.addAction(bm["name"], lambda p=bm["path"]: self.navigate(p))
            a.setToolTip(native(bm["path"]))
            if i < 9:
                a.setShortcut(QKeySequence(f"Ctrl+{i + 1}"))
                a.setShortcutContext(Qt.WidgetShortcut)  # eigentliche Kürzel: siehe _open_bookmark

    def _open_bookmark(self, i):
        data = self.bookmarks.items_data()
        if i < len(data):
            self.navigate(data[i]["path"])

    # -- Einstellungen ------------------------------------------------------
    def _load_settings(self, start_paths):
        s = self.settings
        if s.value("geometry"):
            self.restoreGeometry(s.value("geometry"))
        else:
            self.resize(1300, 800)
        if s.value("state"):
            self.restoreState(s.value("state"))
        if s.value("split"):
            self.split.restoreState(s.value("split"))
        if s.value("left_split"):
            self.left_split.restoreState(s.value("left_split"))
        self.a_shell.setChecked(self.shell_dock.isVisible())
        self.shell_dock.visibilityChanged.connect(self.a_shell.setChecked)
        tree_visible = s.value("tree_visible", True, type=bool)
        self.a_tree.setChecked(tree_visible)
        self.left_split.setVisible(tree_visible)

        try:
            bms = json.loads(s.value("bookmarks", "null"))
        except (TypeError, ValueError):
            bms = None
        if bms is None:
            home = os.path.expanduser("~")
            bms = [{"name": "Home", "path": clean(home)}]
            if IS_WIN:
                bms.append({"name": "C:", "path": "C:/"})
            else:
                bms.append({"name": "/", "path": "/"})
                cfg = os.path.join(home, ".config")
                if os.path.isdir(cfg):
                    bms.append({"name": ".config", "path": clean(cfg)})
        for bm in bms:
            self.bookmarks.add(bm["name"], bm["path"])

        home = os.path.expanduser("~")
        for i, p in enumerate(self.panels):
            path = start_paths[i] if i < len(start_paths) else s.value(f"panel{i}", home)
            if not path or not os.path.isdir(path):
                path = home
            p.set_path(path, record=False)

    def closeEvent(self, e):
        s = self.settings
        s.setValue("geometry", self.saveGeometry())
        s.setValue("state", self.saveState())
        s.setValue("split", self.split.saveState())
        s.setValue("left_split", self.left_split.saveState())
        s.setValue("tree_visible", self.a_tree.isChecked())
        for i, p in enumerate(self.panels):
            s.setValue(f"panel{i}", p.path)
        for op in list(self.ops):
            op.stop()
        super().closeEvent(e)

    def show_keys(self):
        QMessageBox.information(self, "Tastenkürzel", """
Tab\tzwischen den Dateiansichten wechseln
Enter / Doppelklick\töffnen
Backspace / Alt+↑\tübergeordnetes Verzeichnis
Alt+← / Alt+→\tzurück / vor
Strg+L oder Klick auf Pfad\tPfad bearbeiten (z.B. ~/.config)
Strg+H\tversteckte Dateien ein/aus
F5 / F6\tins andere Fenster kopieren / verschieben
Drag & Drop\tkopieren (mit Shift: verschieben)
Strg+C / Strg+X / Strg+V\tZwischenablage
F2\tumbenennen
F7\tneuer Ordner
Entf / Shift+Entf\tPapierkorb / endgültig löschen
Strg+Shift+N / C / P\tKopiere Name / Name mit Pfad / Pfad
Strg+D\tLesezeichen hinzufügen, Strg+1…9 Lesezeichen öffnen
F9\texternes Terminal, F12 Shellfenster
Strg+B\tBaumansicht ein/aus, Strg+U Ansichten tauschen
""".strip())


def main():
    app = QApplication(sys.argv)
    # Qt-eigene Texte (Spaltenköpfe, Standarddialoge) in Systemsprache
    tr = QTranslator(app)
    if tr.load(QLocale(), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(tr)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setWindowIcon(QIcon.fromTheme("system-file-manager", app.style().standardIcon(QStyle.SP_DirIcon)))
    apply_theme(QSettings(APP_NAME, APP_NAME).value("theme", "system"))
    w = MainWindow([p for p in sys.argv[1:] if os.path.isdir(p)])
    w.show()
    rc = app.exec()
    # Geordneter Abbau: erst Fenster, dann QApplication – vermeidet Abstürze beim
    # Beenden, wenn Python Qt-Objekte in beliebiger Reihenfolge freigibt.
    w.deleteLater()
    del w
    app.processEvents()
    if hasattr(app, "shutdown"):
        app.shutdown()
    sys.exit(rc)

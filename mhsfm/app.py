"""Hauptfenster von MHSFileManager."""
import json
import os
import shutil
import subprocess
import sys
import time

from PySide6.QtCore import (QEvent, QLibraryInfo, QLocale, QMimeData, QObject, QSettings, QTimer, QTranslator, QUrl,
                            QSize, Qt, Slot)
from PySide6.QtGui import QAction, QActionGroup, QCursor, QFont, QGuiApplication, QIcon, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDialog, QDialogButtonBox,
                               QDockWidget, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QProgressDialog,
                               QPushButton, QSizePolicy, QSplitter, QStyle, QToolBar, QVBoxLayout, QWidget)

from . import (APP_NAME, AUTHOR, AUTHOR_MAIL, HOMEPAGE, archive, conflict, descriptions, desktop_entry, diff, filetype,
               mounts, remote, scrollbar, unmount_ui)
from .archive_ui import ArchiveWindow, CreateDialog, ExtractDialog, needs_subfolder
from .archive_ui import run as run_archive
from .archive_ui import dispose_progress
from .archive_ui import stop_all as stop_archive_ops
from .connections import ConnectionsDialog, fetch_shares
from .fileops import (NEWER, FileOpWorker, is_inside, make_junction, older_sources, open_terminal, start_worker,
                      unique_name, webserver_command)
from .history import NO_HISTORY, History, excluded_by
from .conflict import ask as ask_conflict
from .childenv import clean_environ
from .license_dialog import LicensesDialog
from .icon import app_icon
from . import openwindows
from .openwith import (INTERNAL, desktop_apps_for, executable_kind, is_desktop_command, load_rules,
                       matching_rules, open_default, open_system_chooser, run_command, run_executable, run_jar, save_rules)
from .multirename import MultiRenameDialog
from .output import OutputDock, OutputLog, add_float_tooltip
from . import panel as panelmod
from .panel import (VIEW_MODES, DirTree, FilePanel, back_icon, clean, eye_icon, fwd_icon, native, net_icon, same_dir,
                    swap_icon, up_icon)
from .properties import PropertiesDialog
from .qtutil import run_modal
from .settings_dialog import SettingsDialog
from .shell import ShellWidget
from .theme import THEMES, apply_theme, style_popup, tint
from .update import load_all_modules
from .update_ui import Updater
from .version import VERSION
from .viewer import Viewer
from .i18n import _, ngettext, qt_locale

IS_WIN = sys.platform.startswith("win")
CUT_MIME_KDE = "application/x-kde-cutselection"
GNOME_MIME = "x-special/gnome-copied-files"


# ---------------------------------------------------------------------------
class BookmarkList(QListWidget):
    """Favoritenliste (per Drag sortierbar, Kontextmenü zum Umbenennen/Entfernen)."""

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.itemClicked.connect(lambda it: self.win.navigate(it.data(Qt.UserRole)))
        self.model().rowsMoved.connect(lambda *_: self.win.save_bookmarks())
        self.setToolTip(_("Favoriten – Klick öffnet im aktiven Fenster"))
        self._tint = None
        self._apply_tint()

    def _apply_tint(self):
        """Zarter Hintergrund (Grundfarbe mit etwas Markierungsfarbe), damit die Leiste sich vom
        Verzeichnisbaum abhebt – passend zum hellen wie zum dunklen Erscheinungsbild."""
        c = tint()
        if c != self._tint:  # setStyleSheet löst selbst Palettenwechsel aus – nur bei echter Änderung setzen
            self._tint = c
            self.setStyleSheet(f"QListWidget {{ background: {c.name()}; }}")

    def changeEvent(self, e):
        if e.type() in (QEvent.PaletteChange, QEvent.ApplicationPaletteChange):
            self._apply_tint()
        super().changeEvent(e)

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
            m.addAction(_("Im anderen Fenster öffnen"), lambda: self.win.other_panel().set_path(it.data(Qt.UserRole)))
            m.addAction(_("Umbenennen …"), lambda: self._rename(it))
            m.addAction(_("Entfernen"), lambda: (self.takeItem(self.row(it)), self.win.save_bookmarks()))
            m.addSeparator()
        m.addAction(_("Aktuelles Verzeichnis hinzufügen"), self.win.add_bookmark)
        run_modal(m, self.mapToGlobal(pos))

    def _rename(self, it):
        name, ok = QInputDialog.getText(self, _("Favorit umbenennen"), _("Name:"), text=it.text())
        if ok and name.strip():
            it.setText(name.strip())
            self.win.save_bookmarks()


class BookmarkEditor(QDialog):
    """Favoriten bearbeiten: Reihenfolge (Drag oder Knöpfe), Name, Pfad, Entfernen."""

    def __init__(self, bookmarks, parent=None, pairs=False):
        super().__init__(parent)
        self.pairs = pairs  # True: Verzeichnispaare (zwei Pfade je Eintrag)
        self.setWindowTitle(_("Verzeichnispaare bearbeiten") if pairs else _("Favoriten bearbeiten"))
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.itemDoubleClicked.connect(lambda _it: self._rename())
        self.list.installEventFilter(self)
        for bm in bookmarks:
            it = QListWidgetItem()
            it.setIcon(self.style().standardIcon(QStyle.SP_DirIcon))
            self._set(it, bm["name"], (bm["left"], bm["right"]) if pairs else bm["path"])
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)

        buttons = QVBoxLayout()
        for text, slot, key in ((_("Nach oben"), lambda: self._move(-1), "Ctrl+Up"),
                                (_("Nach unten"), lambda: self._move(1), "Ctrl+Down"),
                                (None, None, None),
                                (_("Umbenennen …"), self._rename, "F2"),
                                *(((_("Erstes Verzeichnis ändern …"), lambda: self._change_path(0), None),
                                   (_("Zweites Verzeichnis ändern …"), lambda: self._change_path(1), None))
                                  if pairs else ((_("Pfad ändern …"), self._change_path, None),)),
                                (_("Entfernen"), self._remove, "Del")):
            if text is None:
                buttons.addSpacing(10)
                continue
            b = QPushButton(text)
            b.clicked.connect(slot)
            b.setAutoDefault(False)  # Enter bestätigt den Dialog
            if key:
                b.setToolTip(QKeySequence(key).toString(QKeySequence.NativeText))
            buttons.addWidget(b)
        buttons.addStretch(1)

        row = QHBoxLayout()
        row.addWidget(self.list, 1)
        row.addLayout(buttons)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(row)
        lay.addWidget(bb)
        self.resize(620, 400)

    def eventFilter(self, obj, e):
        """Tasten direkt an der Liste auswerten (die Liste würde Strg+↑/↓ sonst selbst verbrauchen)."""
        if obj is self.list and e.type() == QEvent.KeyPress:
            k, ctrl = e.key(), e.modifiers() & Qt.ControlModifier
            if ctrl and k in (Qt.Key_Up, Qt.Key_Down):
                self._move(-1 if k == Qt.Key_Up else 1)
            elif k == Qt.Key_F2:
                self._rename()
            elif k == Qt.Key_Delete:
                self._remove()
            else:
                return False
            return True
        return super().eventFilter(obj, e)

    @staticmethod
    def _set(it, name, path):
        """path: Verzeichnis oder bei Paaren (erstes, zweites)."""
        it.setData(Qt.UserRole, list(path) if isinstance(path, (tuple, list)) else path)
        it.setData(Qt.UserRole + 1, name)
        shown = "  ⇄  ".join(native(p) for p in path) if isinstance(path, (tuple, list)) else native(path)
        it.setText(f"{name}    —    {shown}")
        it.setToolTip(shown.replace("  ⇄  ", "\n"))

    def _move(self, step):
        row = self.list.currentRow()
        new = row + step
        if row < 0 or not 0 <= new < self.list.count():
            return
        it = self.list.takeItem(row)
        self.list.insertItem(new, it)
        self.list.setCurrentRow(new)

    def _rename(self):
        it = self.list.currentItem()
        if it is None:
            return
        name, ok = QInputDialog.getText(self, _("Verzeichnispaare umbenennen") if self.pairs else _("Favoriten umbenennen"), _("Name:"),
                                        text=it.data(Qt.UserRole + 1))
        if ok and name.strip():
            self._set(it, name.strip(), it.data(Qt.UserRole))

    def _change_path(self, which=None):
        it = self.list.currentItem()
        if it is None:
            return
        old = it.data(Qt.UserRole)
        start = old[which] if self.pairs else old
        path = QFileDialog.getExistingDirectory(self, _("Verzeichnis wählen"), start)
        if path:
            if self.pairs:
                old = list(old)
                old[which] = clean(path)
                self._set(it, it.data(Qt.UserRole + 1), old)
            else:
                self._set(it, it.data(Qt.UserRole + 1), clean(path))

    def _remove(self):
        row = self.list.currentRow()
        if row >= 0:
            self.list.takeItem(row)

    def bookmarks(self):
        items = [self.list.item(i) for i in range(self.list.count())]
        if self.pairs:
            return [{"name": it.data(Qt.UserRole + 1), "left": it.data(Qt.UserRole)[0],
                     "right": it.data(Qt.UserRole)[1]} for it in items]
        return [{"name": it.data(Qt.UserRole + 1), "path": it.data(Qt.UserRole)} for it in items]


# ---------------------------------------------------------------------------
class _OpProgress(QObject):
    """Verbindet Worker-Thread und Fortschrittsdialog (Slots laufen im GUI-Thread)."""
    TITLES = {"copy": _("Kopiere"), "move": _("Verschiebe"), "trash": _("Papierkorb"), "delete": _("Lösche")}

    def __init__(self, win, op, jobs, overwrite, on_done=None, force=()):
        super().__init__()  # ohne Qt-Parent: Lebensdauer über win.ops (Python) gesteuert
        self.win, self.title = win, self.TITLES[op]
        self.on_done = on_done
        # betroffene Verzeichnisse: Ziel und (bei Verschieben/Löschen) die Quellordner
        self.dirs = {os.path.dirname(clean(job[0])) for job in jobs}
        self.dirs |= {os.path.dirname(clean(job[1])) for job in jobs if job[1]}
        self.dlg = QProgressDialog(f"{self.title} …", _("Abbrechen"), 0, 100, win)
        self.dlg.setWindowTitle(APP_NAME)
        self.dlg.setWindowModality(Qt.WindowModal)
        self.dlg.setMinimumDuration(400)
        self.dlg.setAutoClose(False)
        self.dlg.setAutoReset(False)
        self.dlg.setValue(0)
        self.worker = FileOpWorker(op, jobs, overwrite)
        self.worker.force = set(force)
        self.log_source = self._network_log(op, jobs)
        if self.log_source:
            self.worker.logged.connect(self.on_logged, Qt.QueuedConnection)
        self.worker.progress.connect(self.on_progress, Qt.QueuedConnection)
        self.worker.finished.connect(self.on_finished, Qt.QueuedConnection)
        self.dlg.canceled.connect(self.worker.cancel)
        self.thread = start_worker(self.worker)
        self._name = ""
        # Hängt das Lesen (z.B. Netzverbindung), meldet der Worker nichts – Rate und Restzeit trotzdem
        # jede Sekunde neu anzeigen
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._refresh)
        self._tick.start(1000)
        win.ops.append(self)

    def _network_log(self, op, jobs):
        """Kopieren/Verschieben von oder zu einem Netzlaufwerk: jede Datei im Ausgabebereich protokollieren
        (hochgeladen, heruntergeladen, übersprungen). Rückgabe: Herkunft für die Zeilen oder None."""
        if op not in ("copy", "move") or not jobs:
            return None
        src, dst = jobs[0][0], jobs[0][1]
        to_net, from_net = remote.entry_for(dst), remote.entry_for(src)
        if to_net and from_net and to_net[0] == from_net[0]:
            verb, entry = (_("kopiert") if op == "copy" else _("verschoben")), to_net
        elif to_net:
            verb, entry = _("hochgeladen"), to_net
        elif from_net:
            verb, entry = _("heruntergeladen"), from_net
        else:
            return None
        self.worker.log_verb = verb
        where = native(os.path.dirname(dst))
        self.win.output.write(entry[1], _("{title} nach {dir}").format(title=self.title, dir=where))
        return entry[1]

    @Slot(str)
    def on_logged(self, text):
        self.win.output.write(self.log_source, text)

    @Slot(int, str, str)
    def on_progress(self, pct, name, status):
        self.dlg.setValue(pct)
        self._name = name
        self.dlg.setLabelText(f"{self.title}: {native(name)}" + (f"\n{status}" if status else ""))

    def _refresh(self):
        if self._name and time.monotonic() - self.worker._last_emit > 1.5:
            status = self.worker.status()
            if status:
                self.dlg.setLabelText(f"{self.title}: {native(self._name)}\n{status}")

    @Slot(str)
    def on_finished(self, errors):
        self._tick.stop()
        errors = errors.split("\n") if errors else []
        self.thread.join()
        self.dlg.close()
        self.dlg.deleteLater()
        if self in self.win.ops:
            self.win.ops.remove(self)
        self.win.refresh_dirs(self.dirs)
        if self.on_done:
            self.on_done()
        if errors:
            msg = "\n".join(errors[:20]) + ("\n…" if len(errors) > 20 else "")
            QMessageBox.warning(self.win, APP_NAME, _("Es sind Fehler aufgetreten:\n{msg}").format(msg=msg))

    def stop(self):
        """Beim Beenden: abbrechen, warten und sofort abräumen (siehe archive_ui.dispose_progress)."""
        self._tick.stop()
        self.worker.cancel()
        self.thread.join(3)
        dispose_progress(self.dlg, (self.worker.progress, self.worker.finished, self.worker.logged))
        if self in self.win.ops:
            self.win.ops.remove(self)


class MainWindow(QMainWindow):
    def __init__(self, start_paths=()):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.settings = QSettings(APP_NAME, APP_NAME)
        self.show_hidden = self.settings.value("show_hidden", False, type=bool)
        if IS_WIN:  # unter Linux sind Punkt-Dateien immer versteckt
            panelmod.set_dot_hidden(self.settings.value("dot_hidden", False, type=bool))
        panelmod.set_sort_options(self.settings.value("sort_case", not IS_WIN, type=bool),
                                  self.settings.value("dirs_first", True, type=bool))
        scrollbar.set_fast(self.settings.value("drag_fast", scrollbar.FAST, type=int))
        self.ops = []
        self.updater = Updater(self)
        self._fit_pending = []
        self.history = History(self.settings, self)

        # -- Widgets --------------------------------------------------------
        self.bookmarks = BookmarkList(self)
        self.tree = DirTree()
        self.tree.set_show_hidden(self.show_hidden)
        self.tree.clicked.connect(lambda idx: self.navigate(self.tree.fs.filePath(idx)))
        self.tree.dropRequested.connect(self.handle_drop)
        self.tree.customContextMenuRequested.connect(self._tree_menu)

        left = QSplitter(Qt.Vertical)
        self.bm_box = self._titled(_("Favoriten"), self.bookmarks)
        left.addWidget(self.bm_box)
        self.tree_box = self._titled(_("Verzeichnisse"), self.tree)
        left.addWidget(self.tree_box)
        left.setStretchFactor(1, 3)
        self.left_split = left

        self.auto_refresh = self.settings.value("auto_refresh", True, type=bool)
        self.tree.set_auto_refresh(self.auto_refresh)
        self.panels = [FilePanel(self.show_hidden, self.auto_refresh) for _i in range(2)]
        descriptions.mode = self.settings.value("desc_mode", "auto")
        show_desc = self.settings.value("show_descriptions", False, type=bool)
        for p in self.panels:
            p.set_show_descriptions(show_desc, fit=False)
        for p in self.panels:
            p.activated.connect(self.set_active)
            p.pathChanged.connect(lambda path, p=p: self._on_path_changed(p, path))
            p.openFile.connect(self.open_file)
            p.statusChanged.connect(lambda p=p: self._update_status(p))
            p.historyChanged.connect(lambda p=p: self._update_history_actions(p))
            p.dropRequested.connect(self.handle_drop)
            p.drive.unmountRequested.connect(self.unmount_volume)
            p.drive.busyRequested.connect(self.show_busy)
            p.switchRequested.connect(lambda p=p: self._switch_from(p))
            p.menuRequested.connect(lambda pos, p=p: self._file_menu(p, pos))
            p.hist_menu.aboutToShow.connect(lambda p=p: self._fill_panel_history(p))

        # Dateilisten nebeneinander (Standard) oder untereinander, siehe set_panels_vertical
        self.panel_split = QSplitter(Qt.Horizontal)
        self.panel_split.addWidget(self.panels[0])
        self.panel_split.addWidget(self.panels[1])
        self.panel_split.setChildrenCollapsible(False)
        self.split = QSplitter(Qt.Horizontal)
        self.split.addWidget(left)
        self.split.addWidget(self.panel_split)
        self.split.setSizes([220, 1000])
        self.split.setChildrenCollapsible(False)
        self.setCentralWidget(self.split)

        self.shell = ShellWidget()
        self.shell.cdRequested.connect(lambda path: self.active.set_path(path))
        self.shell.externalRequested.connect(self.open_external_terminal)
        self.shell_dock = QDockWidget(_("Shell"), self)
        self.shell_dock.setObjectName("shell_dock")
        self.shell_dock.setWidget(self.shell)
        add_float_tooltip(self.shell_dock)
        self.shell_dock.setAllowedAreas(Qt.BottomDockWidgetArea | Qt.TopDockWidgetArea)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.shell_dock)

        # Ausgaben gestarteter Programme und von Netzwerkverbindungen
        self.output = OutputLog(self)
        self.output_dock = OutputDock(self.output, self,
                                      auto_show=self.settings.value("output_auto_show", True, type=bool))
        self.output_dock.autoShowChanged.connect(lambda on: self.settings.setValue("output_auto_show", on))
        self.addDockWidget(Qt.BottomDockWidgetArea, self.output_dock)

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
                p.add_view_action(a)
            self.tree.addAction(a)
        else:
            self.addAction(a)
        return a

    def _build_actions(self):
        S = QStyle
        A = self._act
        self.a_back = A(_("Zurück"), lambda: self.active.back(), "Alt+Left")
        self.a_fwd = A(_("Vor"), lambda: self.active.forward(), "Alt+Right")
        self.a_up = A(_("Übergeordnetes Verzeichnis"), lambda: self.active.go_up(), "Alt+Up")
        self._nav_icons()
        self.a_home = A(_("Home-Verzeichnis"), lambda: self.navigate(os.path.expanduser("~")), "Alt+Home",
                        S.SP_DirHomeIcon)
        self.a_edit_path = A(_("Pfad bearbeiten"), lambda: self.active.bar.start_edit(), "Ctrl+L")
        self.a_desc_col = A(_("Spalte Beschreibung"), self.set_show_descriptions, checkable=True)
        self.a_desc_col.setChecked(self.settings.value("show_descriptions", False, type=bool))
        self.a_desc = A(_("Beschreibung …"), self.edit_description, "Ctrl+Z", local=True)
        # Beschriftung sagt, was ein Klick bewirkt („Versteckte anzeigen“ / „… ausblenden“), siehe _label_hidden
        self.a_hidden = A(_("Versteckte anzeigen"), lambda: self.toggle_hidden(not self.show_hidden),
                          ["Ctrl+H", "Ctrl+."])
        # Werkzeugleiste: Auge als einrastender Knopf – eingedrückt (offenes Auge) = versteckte sichtbar
        self.a_hidden_btn = QAction(eye_icon(self.palette()), _("Versteckte anzeigen"), self, checkable=True)
        self.a_hidden_btn.triggered.connect(self.toggle_hidden)
        self.a_shell = A(_("Shellfenster"), self.toggle_shell, "F12", checkable=True)
        self.a_term = A(_("Externes Terminal hier öffnen"), self.open_external_terminal, "F9",
                        S.SP_ComputerIcon)
        self.a_claude = A(_("Claude Code hier starten"), self.open_claude_terminal, "Shift+F9")
        self.a_webserver = A(_("Webserver hier starten"), self.open_webserver_terminal, "Ctrl+F9")
        self.a_search = A(_("Dateien suchen …"), self.show_search, "Alt+F7")
        self.a_tree = A(_("Baumansicht"), self.set_tree_visible, "Ctrl+B", checkable=True)
        self.a_bm_panel = A(_("Favoritenleiste"), self.set_bookmarks_visible, "Ctrl+F", checkable=True)
        self.a_vertical = A(_("Dateilisten untereinander"), self.set_panels_vertical, "Ctrl+Shift+L",
                            checkable=True)
        self.a_vertical.setToolTip(_("Dateilisten untereinander statt nebeneinander anordnen (Strg+Shift+L)"))
        self.mode_group = QActionGroup(self)
        self.mode_actions = {}
        tips = {"full": _("Name, Größe, Typ, Datum (und Beschreibung)"),
                "long": _("Name, Größe, Datum, Rechte, Eigentümer, Gruppe (wie ls -l)"),
                "brief": _("nur Namen, in mehreren Spalten"),
                "tiles": _("große Symbole mit Name, Typ, Größe und Datum")}
        for n, (key, title) in enumerate(VIEW_MODES.items()):
            a = A(title, lambda _c=False, k=key: self.set_view_mode(k), f"Ctrl+F{n + 1}", checkable=True)
            a.setToolTip(_("{title}: {tip} (Strg+F{n})").format(title=title, tip=tips[key], n=n + 1))
            a.setStatusTip(tips[key])
            self.mode_group.addAction(a)
            self.mode_actions[key] = a
        self.a_swap = A(_("Ansichten tauschen"), self.swap_panels, "Ctrl+U", swap_icon(self.palette()))
        self.a_swap.setToolTip(_("Verzeichnisse der beiden Dateilisten vertauschen (Strg+U)"))
        self.a_same = A(_("Gleiches Verzeichnis im anderen Fenster"), self.same_dir, "Ctrl+=")

        self.a_open = A(_("Öffnen"), self.open_selected, None, local=True)
        self.a_copy_to = A(_("Kopieren ins andere Fenster"), lambda: self.op_to_other("copy"), "F5", local=True)
        self.a_copy_newer = A(_("Kopieren ins andere Fenster (nur neue und geänderte)"),
                              lambda: self.op_to_other("copy", newer=True), None, local=True)
        self.a_compare = A(_("Markierte vergleichen"), self.compare_marked, None, local=True)
        self.a_move_to = A(_("Verschieben ins andere Fenster"), lambda: self.op_to_other("move"), "F6", local=True)
        self.a_mkdir = A(_("Neues Verzeichnis …"), self.mkdir, "F7", S.SP_FileDialogNewFolder, local=True)
        # ein Eintrag: Name eingeben; mehrere markiert: Dialog „Markierte umbenennen“ (Shift+F2 wie früher)
        self.a_rename = A(_("Umbenennen …"), self.rename, ["F2", "Shift+F2"], local=True)
        self.a_duplicate = A(_("Duplizieren"), self.duplicate, "Ctrl+Shift+D", local=True)
        self.a_trash = A(_("In den Papierkorb"), lambda: self.delete(False), ["Del", "F8"], S.SP_TrashIcon,
                         local=True)
        self.a_view = A(_("Ansehen (interner Viewer)"), self.view_selected, "F3", local=True)
        self.a_edit = A(_("Bearbeiten"), self.edit_selected, "F4", local=True)
        self.a_delete = A(_("Endgültig löschen"), lambda: self.delete(True), "Alt+Del", local=True)
        self.a_cb_copy = A(_("Kopieren"), lambda: self.clipboard_put(False), QKeySequence.Copy, local=True)
        self.a_cb_cut = A(_("Ausschneiden"), lambda: self.clipboard_put(True), QKeySequence.Cut, local=True)
        self.a_cb_paste = A(_("Einfügen"), self.clipboard_paste, QKeySequence.Paste, local=True)
        self.a_sel_all = A(_("Alles auswählen"), lambda: self.active.view.selectAll(), "Ctrl+A", local=True)
        self.a_clear_marks = A(_("Alle Markierungen löschen"), lambda: self.active.clear_marks(), "Ctrl+Shift+A")
        self.a_name = A(_("Kopiere Name"), lambda: self.copy_text("name"), "Ctrl+Shift+N", local=True)
        self.a_full = A(_("Kopiere Name mit Pfad"), lambda: self.copy_text("full"), "Ctrl+Shift+C", local=True)
        self.a_dir = A(_("Kopiere Pfad"), lambda: self.copy_text("dir"), "Ctrl+Shift+P", local=True)
        self.a_props = A(_("Eigenschaften"), lambda: self.show_properties(), "Alt+Return", local=True)
        # Alt+F5 belegen manche Desktops selbst (Cinnamon: Fenster wiederherstellen) – daher zusätzlich Alt+P/Alt+E
        self.a_pack = A(_("Archiv erstellen …"), self.pack_selected, ["Alt+P", "Alt+F5"], local=True)
        self.a_unpack = A(_("Entpacken …"), lambda: self.unpack_selected(), ["Alt+E", "Alt+F9"], local=True)
        self.a_refresh = A(_("Aktualisieren"), self.refresh, "Ctrl+R", S.SP_BrowserReload)
        self.a_auto = A(_("Bei Änderungen automatisch neu anzeigen"), self.set_auto_refresh, None, checkable=True)
        self.a_auto.setChecked(self.auto_refresh)
        self.a_bm_add = A(_("Aktuelles Verzeichnis zu den Favoriten hinzufügen …"), self.add_bookmark)
        self.a_bm_edit = A(_("Favoriten bearbeiten …"), self.edit_bookmarks)
        self.a_bm_popup = A(_("Favoriten-Auswahl"), self.show_bookmark_popup, "Ctrl+D")
        self.a_pair_add = A(_("Aktuelles Verzeichnispaar speichern …"), self.add_pair)
        self.a_pair_edit = A(_("Verzeichnispaare bearbeiten …"), self.edit_pairs)
        self.a_pair_popup = A(_("Verzeichnispaar-Auswahl"), self.show_pair_popup, "Ctrl+Shift+F")
        self.a_quit = A(_("Beenden"), self.close, "Ctrl+Q")
        self.a_settings = A(_("Einstellungen …"), self.show_settings, "Ctrl+,")
        for i in range(9):
            A(_("Favorit {n}").format(n=i + 1), lambda _c=False, i=i: self._open_bookmark(i), f"Ctrl+{i + 1}")

        mb = self.menuBar()
        m = mb.addMenu(_("&Datei"))
        for a in (self.a_open, self.a_view, self.a_edit, None, self.a_mkdir, self.a_rename,
                  self.a_duplicate, self.a_desc, self.a_copy_to, self.a_copy_newer, self.a_move_to, self.a_compare,
                  None, self.a_pack, self.a_unpack, None,
                  self.a_trash, self.a_delete, None, self.a_props, None, self.a_term, self.a_claude, self.a_webserver, None,
                  self.a_quit):
            m.addSeparator() if a is None else m.addAction(a)
        m = mb.addMenu(_("&Bearbeiten"))
        for a in (self.a_cb_copy, self.a_cb_cut, self.a_cb_paste, self.a_duplicate, None, self.a_name, self.a_full,
                  self.a_dir, None, self.a_sel_all, self.a_clear_marks):
            m.addSeparator() if a is None else m.addAction(a)
        m = mb.addMenu(_("&Suche"))
        m.addAction(self.a_search)
        m = mb.addMenu(_("&Ansicht"))
        for a in (self.a_hidden, self.a_desc_col, self.a_tree, self.a_bm_panel, self.a_shell, None, self.a_vertical,
                  None, self.a_edit_path, self.a_back, self.a_fwd,
                  self.a_up, self.a_home, None, self.a_swap, self.a_same, self.a_refresh, self.a_auto):
            m.addSeparator() if a is None else m.addAction(a)
        self.view_menu = m
        mm = QMenu(_("Darstellung"), self)
        mm.setToolTipsVisible(True)
        for a in self.mode_actions.values():
            mm.addAction(a)
        self.mode_menu = mm
        m.insertMenu(self.a_vertical, mm)
        self.bm_menu = mb.addMenu(_("&Favoriten"))
        self.bm_menu.aboutToShow.connect(self._fill_bm_menu)
        if remote.available():
            self.net_menu = mb.addMenu(_("&Netzwerk"))
            self.net_menu.aboutToShow.connect(self._fill_net_menu)
            self.net_menu.setToolTipsVisible(True)
        self.hist_menu = mb.addMenu(_("&Verlauf"))
        self.hist_menu.aboutToShow.connect(self._fill_history_menu)

        m = mb.addMenu(_("&Optionen"))
        look = m.addMenu(_("Erscheinungsbild"))
        grp = QActionGroup(self)
        current = self.settings.value("theme", "system")
        self.theme_actions = {}
        for key, title in THEMES.items():
            a = QAction(title, self, checkable=True)
            a.setChecked(key == current)
            a.triggered.connect(lambda _c=False, k=key: self.set_theme(k))
            grp.addAction(a)
            look.addAction(a)
            self.theme_actions[key] = a
        m.addSeparator()
        menu_entry = m.addMenu(_("Startmenü-Eintrag"))
        menu_entry.addAction(_("Anlegen / aktualisieren"), self.install_menu_entry)
        a_rm = menu_entry.addAction(_("Entfernen"), self.remove_menu_entry)
        a_def = a_undef = None
        if not IS_WIN:
            menu_entry.addSeparator()
            a_def = menu_entry.addAction(_("Als Standard-Dateimanager festlegen"), self.make_default_fm)
            a_undef = menu_entry.addAction(_("Standard-Dateimanager zurücksetzen"), self.unset_default_fm)

        def update_entry_menu():
            a_rm.setEnabled(desktop_entry.installed())
            if a_def:
                default = desktop_entry.is_default()
                a_def.setEnabled(not default)
                a_undef.setEnabled(default)
                a_undef.setText(_("Standard-Dateimanager zurücksetzen auf {name}").format(
                    name=desktop_entry.previous_file_manager() or "nemo.desktop"))
        menu_entry.aboutToShow.connect(update_entry_menu)
        m.addSeparator()
        m.addAction(self.a_settings)

        m = mb.addMenu(_("&Hilfe"))
        m.addAction(_("Tastenkürzel"), self.show_keys)
        m.addAction(_("Nach Updates suchen …"), lambda: self.updater.check(manual=True))
        m.addAction(_("Lizenzen …"), self.show_licenses)
        m.addAction(_("Über Qt"), lambda: QMessageBox.aboutQt(self, _("Über Qt")))
        m.addAction(_("Über {APP_NAME}").format(APP_NAME=APP_NAME), self.show_about)

        tb = QToolBar(_("Werkzeugleiste"))
        self.toolbar = tb
        tb.setObjectName("toolbar")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        # Darstellung, Anordnung, Shell und Terminal gibt es im Menü Ansicht bzw. Datei und über Tasten
        for a in (self.a_back, self.a_fwd, self.a_up, self.a_home, self.a_refresh, None, self.a_swap, self.a_hidden_btn):
            tb.addSeparator() if a is None else tb.addAction(a)
        for a in (self.a_back, self.a_fwd, self.a_up, self.a_home, self.a_refresh, self.a_swap, self.a_hidden_btn):
            tb.widgetForAction(a).setToolButtonStyle(Qt.ToolButtonIconOnly)
        self._label_hidden()
        self.addToolBar(tb)
        self._build_fkey_bar()

    def _build_fkey_bar(self):
        """Funktionstastenleiste unten (wie Double Commander)."""
        bar = QToolBar(_("Funktionstastenleiste"))
        bar.setObjectName("fkeys")
        bar.setMovable(False)
        bar.setFloatable(False)
        w = QWidget()
        w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(3)
        for key, text, act in (("F2", _("Umbenennen"), self.a_rename), ("F3", _("Ansehen"), self.a_view),
                               ("F4", _("Bearbeiten"), self.a_edit), ("F5", _("Kopieren"), self.a_copy_to),
                               ("F6", _("Verschieben"), self.a_move_to), ("F7", _("Neues Verzeichnis"), self.a_mkdir),
                               ("F8", _("Löschen"), self.a_trash), ("F9", _("Terminal"), self.a_term)):
            b = QPushButton(f"{key} {text}")
            b.setFocusPolicy(Qt.NoFocus)  # Fokus bleibt in der Dateiansicht
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setToolTip(act.text())
            if act is self.a_term:
                # Shift+Klick startet wie Shift+F9 ein Terminal mit Claude Code
                b.setToolTip(_("Shift+F9: Claude Code"))
                b.clicked.connect(lambda: (self.a_claude if QApplication.keyboardModifiers() & Qt.ShiftModifier
                                           else self.a_term).trigger())
            else:
                b.clicked.connect(act.trigger)
            lay.addWidget(b)
        bar.addWidget(w)
        self.addToolBar(Qt.BottomToolBarArea, bar)
        self.fkey_bar = bar
        self.a_fkeys = bar.toggleViewAction()
        self.a_fkeys.setText(_("Funktionstastenleiste"))
        self.view_menu.insertAction(self.a_shell, self.a_fkeys)
        self.a_output = self.output_dock.toggleViewAction()
        self.a_output.setText(_("Ausgabebereich"))
        self.a_output.setShortcut("Ctrl+Shift+O")
        self.addAction(self.a_output)
        self.view_menu.insertAction(self.a_shell, self.a_output)

    # -- Panels -------------------------------------------------------------
    def set_active(self, panel):
        self.active = panel
        for p in self.panels:
            p.set_active(p is panel)
        self._show_view_mode()
        self._update_history_actions(panel)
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
        self.history.add_dir(path)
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
            QMessageBox.warning(self, APP_NAME, _("Verzeichnis nicht gefunden:\n{native}").format(native=native(path)))

    def _update_history_actions(self, panel):
        """Zurück/Vor in Werkzeugleiste und Menü: aktiv nur mit Ziel, Tooltip nennt das Verzeichnis."""
        if panel is not self.active or not hasattr(self, "a_back"):
            return
        self.a_back.setEnabled(bool(panel._back))
        self.a_fwd.setEnabled(bool(panel._fwd))
        self.a_back.setToolTip(panel.history_tip(False))
        self.a_fwd.setToolTip(panel.history_tip(True))

    def _nav_icons(self):
        """Zurück/Vor/Hoch im Stil der Knöpfe über den Dateilisten (Kästchen mit Dreieck) statt der
        Symbole des Themes; neu gezeichnet bei einem Wechsel des Erscheinungsbilds."""
        pal = self.palette()
        self.a_back.setIcon(back_icon(pal))
        self.a_fwd.setIcon(fwd_icon(pal))
        self.a_up.setIcon(up_icon(pal))

    def changeEvent(self, e):
        if e.type() == QEvent.PaletteChange and hasattr(self, "a_swap"):
            self.a_swap.setIcon(swap_icon(self.palette(), self.a_vertical.isChecked()))
            self.a_hidden_btn.setIcon(eye_icon(self.palette()))
            self._nav_icons()
        super().changeEvent(e)

    def set_view_mode(self, mode, panel=None):
        """Darstellung einer Ansicht (Standard: der aktiven) ändern und merken."""
        panel = panel or self.active
        panel.set_view_mode(mode)
        self.settings.setValue(f"view_mode{self.panels.index(panel)}", panel.view_mode)
        self._show_view_mode()

    def _show_view_mode(self):
        self.mode_actions[self.active.view_mode].setChecked(True)

    def apply_look(self):
        """Schrift und Symbolgrößen aus den Einstellungen auf Dateilisten, Baum und Favoriten anwenden."""
        s = self.settings
        font = None
        if s.value("list_font", ""):
            font = QFont()
            if not font.fromString(s.value("list_font")):
                font = None
        icon = s.value("icon_size", 16, type=int)
        tile = s.value("tile_icon_size", 48, type=int)
        for p in self.panels:
            p.set_look(font, icon, tile)
        for w in (self.tree, self.bookmarks):
            w.setFont(font if font is not None else QFont())
            w.setIconSize(QSize(icon, icon))

    def set_panels_vertical(self, on):
        """Dateilisten untereinander (on) oder nebeneinander anordnen; wird gespeichert."""
        on = bool(on)
        self.a_vertical.setChecked(on)
        self.settings.setValue("panels_vertical", on)
        self.a_swap.setIcon(swap_icon(self.palette(), on))
        orient = Qt.Vertical if on else Qt.Horizontal
        if self.panel_split.orientation() != orient:
            self.panel_split.setOrientation(orient)
            total = sum(self.panel_split.sizes()) or 1000
            self.panel_split.setSizes([total // 2, total - total // 2])

    def swap_panels(self):
        a, b = self.panels[0].path, self.panels[1].path
        self.panels[0].set_path(b)
        self.panels[1].set_path(a)

    def same_dir(self):
        self.other_panel().set_path(self.active.path)

    def set_dot_hidden(self, on):
        """Einstellung (Windows): Dateien mit Punkt am Anfang als versteckt behandeln."""
        self.settings.setValue("dot_hidden", bool(on))
        if on == panelmod.DOT_HIDDEN:
            return
        panelmod.set_dot_hidden(on)
        for p in self.panels:
            p.refilter()
        if self.tree.fs.filtering:
            self.tree.fs.refilter()

    def set_sort_options(self, case, dirs_first):
        """Einstellungen: Groß-/Kleinschreibung beim Sortieren beachten, Ordner vor Dateien."""
        self.settings.setValue("sort_case", bool(case))
        self.settings.setValue("dirs_first", bool(dirs_first))
        if (bool(case), bool(dirs_first)) == (panelmod.SORT_CASE, panelmod.DIRS_FIRST):
            return
        panelmod.set_sort_options(case, dirs_first)
        for p in self.panels:
            p.model.resort()
        self.tree.fs.resort()

    def _label_hidden(self):
        text = _("Versteckte ausblenden") if self.show_hidden else _("Versteckte anzeigen")
        self.a_hidden.setText(text)
        self.a_hidden.setIconText(text)
        self.a_hidden.setToolTip(_("{text} (Strg+H)").format(text=text))
        self.a_hidden_btn.setChecked(self.show_hidden)
        self.a_hidden_btn.setToolTip(_("{text} (Strg+H)").format(text=text))

    def toggle_hidden(self, on):
        self.show_hidden = on
        self._label_hidden()
        for p in self.panels:
            p.set_show_hidden(on)
        self.tree.set_show_hidden(on)
        self.settings.setValue("show_hidden", on)

    def toggle_shell(self, on):
        self.shell_dock.setVisible(on)
        if on:
            self.shell.focus_input()

    def set_shell_enabled(self, on):
        """Shellbereich ganz ab- bzw. zuschalten (Standard: aus). Ausgeschaltet verschwinden
        Dock, Menüpunkt, Werkzeugleisten-Knopf und das Tastenkürzel F12."""
        self.shell_enabled = on
        self.settings.setValue("shell_enabled", on)
        self.a_shell.setVisible(on)
        self.a_shell.setEnabled(on)
        self.shell_dock.toggleViewAction().setVisible(on)
        btn = self.toolbar.widgetForAction(self.a_shell)
        if btn is not None:  # Qt blendet den Knopf nach Hin- und Herschalten nicht zuverlässig aus
            btn.setVisible(on)
        if not on:
            self.shell.stop()
            self.shell_dock.hide()

    def refresh(self):
        for p in self.panels:
            p.reload()
        self.tree.reload()

    def refresh_dirs(self, dirs):
        """Ansichten neu einlesen, die eines der Verzeichnisse zeigen (nach einer Dateioperation)."""
        dirs = {clean(d) for d in dirs if d}
        for p in self.panels:
            if p.path and any(same_dir(p.path, d) for d in dirs):
                p.reload()
        if dirs:
            self.tree.reload()

    def set_auto_refresh(self, on):
        """Neuanzeige bei geändertem Verzeichnisinhalt ein/aus (für beide Ansichten und den Baum)."""
        self.auto_refresh = on
        self.settings.setValue("auto_refresh", on)
        self.a_auto.setChecked(on)
        self.tree.set_auto_refresh(on)
        for p in self.panels:
            p.set_auto_refresh(on)
        self.statusBar().showMessage(
            _("Automatische Neuanzeige ein") if on else _("Automatische Neuanzeige aus – aktualisieren mit Strg+R"), 4000)

    # -- Öffnen -------------------------------------------------------------
    def open_file(self, path):
        """Enter/Doppelklick: Programme starten (Skripte nach Rückfrage), sonst erste passende
        'Öffnen mit'-Regel, sonst System-Standard. Java-Archive (.jar) ohne eigene Regel: Rückfrage,
        ob mit 'java -jar' ausführen oder als Archiv öffnen."""
        if not self.confirm_file_type(path):
            return
        rules = matching_rules(load_rules(self.settings), path)
        if not rules and path.lower().endswith(".jar") and os.path.isfile(path):
            self.open_jar(path)
            return
        kind = executable_kind(path)
        if kind == "script":
            box = QMessageBox(QMessageBox.Question, APP_NAME,
                              _("„{basename}“ ist eine ausführbare Textdatei.\nSoll sie ausgeführt oder geöffnet werden?").format(basename=os.path.basename(path)), parent=self)
            b_run = box.addButton(_("Ausführen"), QMessageBox.AcceptRole)
            b_open = box.addButton(_("Öffnen"), QMessageBox.ActionRole)
            box.addButton(QMessageBox.Cancel)
            box.setDefaultButton(b_open)
            run_modal(box)
            if box.clickedButton() is b_run:
                kind = "binary"
            elif box.clickedButton() is not b_open:
                return
        if kind == "binary":
            if not run_executable(path, self.output.start):
                QMessageBox.warning(self, APP_NAME, _("Programm konnte nicht gestartet werden:\n{native}").format(native=native(path)))
            return
        if rules:
            self.open_with(rules[0]["command"], path, checked=True)
        elif archive.is_archive(path):
            self.open_archive(path)
        else:
            self.open_default(path, checked=True)

    def open_jar(self, path):
        """Java-Archiv: ausführen (java -jar, Ausgabe im Ausgabebereich) oder im Archivfenster öffnen."""
        box = QMessageBox(QMessageBox.Question, APP_NAME,
                          _("„{basename}“ ist ein Java-Archiv.\nSoll es ausgeführt (java -jar) oder als Archiv geöffnet werden?").format(basename=os.path.basename(path)), parent=self)
        b_run = box.addButton(_("Ausführen"), QMessageBox.AcceptRole)
        b_open = box.addButton(_("Als Archiv öffnen"), QMessageBox.ActionRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(b_run)
        run_modal(box)
        if box.clickedButton() is b_open:
            self.open_archive(path)
        elif box.clickedButton() is b_run:
            self.history.add_file(path)
            ok = run_jar(path, self.output.start)
            if ok is None:
                QMessageBox.warning(self, APP_NAME, _("Keine Java-Laufzeit gefunden (java im PATH oder unter JAVA_HOME)."))
            elif not ok:
                QMessageBox.warning(self, APP_NAME, _("Programm konnte nicht gestartet werden:\n{native}").format(native=native(path)))

    def confirm_file_type(self, path):
        """Passt die Endung nicht zum Inhalt (oder würde Windows die Datei wegen ihrer Endung ausführen),
        vor dem Öffnen nachfragen. True = öffnen."""
        if not os.path.isfile(path):
            return True
        ft = filetype.detect(path)
        if not ft.warning(path):
            return True
        box = QMessageBox(QMessageBox.Warning, APP_NAME, ft.warning(path) + _("\n\nTrotzdem öffnen?"), parent=self)
        b_open = box.addButton(_("Trotzdem öffnen"), QMessageBox.DestructiveRole)
        cancel = box.addButton(_("Abbrechen"), QMessageBox.RejectRole)
        box.setDefaultButton(cancel)
        run_modal(box)
        return box.clickedButton() is b_open

    def focus_open_window(self, path):
        """Ist die Datei schon in einem Fenster offen (X11), zu dessen Arbeitsfläche wechseln und es nach vorn
        holen statt die Datei noch einmal zu öffnen. True = gewechselt."""
        win = openwindows.find_window(path) if os.path.isfile(path) else None
        if not win or not openwindows.activate(win):
            return False
        self.history.add_file(path)
        where = win.desktop_name or (_("Arbeitsfläche {n}").format(n=win.desktop + 1) if win.desktop < 0xFFFFFFFF else "")
        self.statusBar().showMessage(
            _("„{basename}“ ist schon geöffnet: {title}{where}").format(
                basename=os.path.basename(path), title=win.title, where=f" ({where})" if where else ""), 8000)
        return True

    def open_default(self, path, checked=False):
        if self.focus_open_window(path):
            return
        if not checked and not self.confirm_file_type(path):
            return
        self.history.add_file(path)
        if not open_default(path):
            QMessageBox.warning(self, APP_NAME, _("Keine Anwendung zum Öffnen gefunden:\n{native}").format(native=native(path)))

    def open_with(self, cmd, path, checked=False):
        if cmd.strip().lower() == INTERNAL:
            self.view_file(path)
            return
        if self.focus_open_window(path):
            return
        if not checked and not self.confirm_file_type(path):
            return
        self.history.add_file(path)
        start = self.output.start_quiet if is_desktop_command(cmd) else self.output.start
        if not run_command(cmd, path, start):
            QMessageBox.warning(self, APP_NAME, _("Programm konnte nicht gestartet werden:\n{cmd}").format(cmd=cmd))

    def view_file(self, path, files=None, marked=None):
        """Interner Viewer. files/marked: wohin im Viewer geblättert wird (z.B. die Treffer einer Suche);
        ohne Angabe die Dateien der Ansicht, aus der die Datei stammt, in deren Reihenfolge."""
        if archive.is_archive(path):
            self.open_archive(path)
        elif os.path.isfile(path):
            if files is None:
                panel = next((p for p in [self.active, *self.panels] if p.path
                              and same_dir(p.path, os.path.dirname(path))), None)
                files = panel.displayed_files() if panel else None
                marked = panel.marked_files() if panel else None
            Viewer(path, self, self.history, files=files, marked=marked).show()

    # -- Archive ------------------------------------------------------------
    def open_archive(self, path):
        """Archivfenster: Inhalt ansehen, entpacken, ändern."""
        self.history.add_file(path)
        w = ArchiveWindow(path, self)
        if w.load():
            w.show()
        else:
            w.deleteLater()

    def default_extract_dest(self, path):
        """Vorschlag zum Entpacken: Verzeichnis der anderen Ansicht, sonst das des Archivs."""
        other = self.other_panel().path
        return other if other and os.path.isdir(other) else os.path.dirname(path)

    def pack_selected(self):
        paths = self._focused_paths()
        if not paths:
            self.statusBar().showMessage(_("Bitte Dateien oder Verzeichnisse auswählen."), 3000)
            return
        dlg = CreateDialog(paths, os.path.dirname(paths[0]), self, fmt=self.settings.value("archive_format", "zip"),
                           level=self.settings.value("archive_level", "normal"))
        if not run_modal(dlg):
            return
        target, fmt, level, password = dlg.target(), dlg.fmt_key(), dlg.level_key(), dlg.password()
        self.settings.setValue("archive_format", fmt)  # Passwort wird nicht gemerkt
        self.settings.setValue("archive_level", level)

        def done(_pw):
            self.refresh_dirs([os.path.dirname(target)])
            if self.active.path and clean(self.active.path) == clean(os.path.dirname(target)):
                self.active.select_name(os.path.basename(target))
            note = ""
            if any(descriptions.get(p) for p in paths):
                note = _(" – Hinweis: Beschreibungen werden nicht ins Archiv übernommen")
            self.statusBar().showMessage(_("Archiv erstellt: {native}{note}").format(native=native(target), note=note), 8000)
        run_archive(self, _("Archiv erstellen"), lambda job, _pw: archive.create(target, fmt, paths, job, level, password), done)

    def unpack_selected(self, paths=None, here=False):
        """Ausgewählte Archive entpacken: mit Zielauswahl oder (here) neben das Archiv."""
        paths = [p for p in (paths or self._focused_paths()) if archive.is_archive(p)]
        if not paths:
            self.statusBar().showMessage(_("Bitte ein Archiv auswählen."), 3000)
            return
        if here:
            jobs = [(p, os.path.join(os.path.dirname(p), archive.stem(p)) if needs_subfolder(p)
                     else os.path.dirname(p), False) for p in paths]
        else:
            dlg = ExtractDialog(paths, self.default_extract_dest(paths[0]), self)
            if not run_modal(dlg):
                return
            jobs = [(p, dlg.target_for(p), dlg.overwrite.isChecked()) for p in paths]
        self._unpack_next(jobs)

    def _unpack_next(self, jobs):
        if not jobs:
            return
        (src, dest, overwrite), rest = jobs[0], jobs[1:]

        def done(_pw):
            self.refresh_dirs([dest, os.path.dirname(dest)])
            self.statusBar().showMessage(_("Entpackt nach {native}").format(native=native(dest)), 5000)
            self._unpack_next(rest)
        run_archive(self, _("Entpacken: {basename}").format(basename=os.path.basename(src)),
                    lambda job, pw: archive.extract(src, dest, None, overwrite, job, pw), done)

    def _selected_file(self):
        """Datei für F3/F4: die unter dem Cursor, wenn sie markiert ist oder nichts markiert ist – sonst die
        erste markierte Datei (der Cursor kann nach dem Markieren woanders stehen, z.B. auf einem Ordner)."""
        path = self.active.current_path()
        marked = self.active.marked_files()
        if marked and path not in marked:
            path = marked[0]
        if not path or os.path.isdir(path):
            self.statusBar().showMessage(_("Bitte eine Datei auswählen oder markieren."), 3000)
            return None
        return path

    def view_selected(self):
        path = self._selected_file()
        if path:
            self.view_file(path)

    def edit_selected(self):
        path = self._selected_file()
        if path:
            self.edit_file(path)

    def edit_file(self, path):
        """F4: eingestellter Editor, sonst das Standardprogramm."""
        cmd = self.settings.value("editor_cmd", "")
        if cmd:  # eigener Editor zeigt den Inhalt nur an: keine Rückfrage wegen des Typs
            self.open_with(cmd, path, checked=True)
        else:
            self.open_default(path)

    def open_with_dialog(self, path):
        """Beliebiges Programm wählen, optional als Standard für die Endung merken."""
        ext = os.path.splitext(path)[1].lower()
        dlg = QDialog(self)
        dlg.setWindowTitle(_("Öffnen mit"))
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(_("Programm für „{basename}“ (optional mit {{file}}):").format(basename=os.path.basename(path))))
        row = QHBoxLayout()
        edit = QLineEdit()
        edit.setMinimumWidth(380)
        browse = QPushButton(_("Durchsuchen …"))

        def pick():
            f, _flt = QFileDialog.getOpenFileName(dlg, _("Programm wählen"), "C:/Program Files" if IS_WIN else "/usr/bin")
            if f:
                edit.setText(f'"{native(f)}"' if " " in f else native(f))
        browse.clicked.connect(pick)
        row.addWidget(edit, 1)
        row.addWidget(browse)
        lay.addLayout(row)
        remember = QCheckBox(_("Immer für *{ext}-Dateien verwenden").format(ext=ext))
        remember.setVisible(bool(ext))
        lay.addWidget(remember)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if run_modal(dlg) != QDialog.Accepted or not edit.text().strip():
            return
        cmd = edit.text().strip()
        if remember.isChecked() and ext:
            self.set_default_program(f"*{ext}", cmd)
        self.open_with(cmd, path)

    def set_default_program(self, pattern, cmd):
        rules = [r for r in load_rules(self.settings) if r["patterns"].lower() != pattern.lower()]
        rules.insert(0, {"patterns": pattern, "command": cmd})
        save_rules(self.settings, rules)
        self.statusBar().showMessage(_("{pattern} wird jetzt mit „{cmd}“ geöffnet.").format(pattern=pattern, cmd=cmd), 4000)

    def _open_with_menu(self, menu, path):
        sub = menu.addMenu(_("Öffnen mit"))
        ext = os.path.splitext(path)[1].lower()
        sub.addAction(_("System-Standard"), lambda: self.open_default(path))
        sub.addAction(_("Interner Viewer\tF3"), lambda: self.view_file(path))
        rules = matching_rules(load_rules(self.settings), path)
        if rules:
            sub.addSection(_("Eigene Regeln"))
            for r in rules:
                sub.addAction(r["command"], lambda c=r["command"]: self.open_with(c, path))
        try:
            apps = desktop_apps_for(path)
        except Exception:  # defekte .desktop-Dateien sollen das Menü nicht verhindern
            apps = []
        if apps:
            sub.addSection(_("Anwendungen"))
            for app in apps[:25]:
                icon = QIcon(app["icon"]) if os.path.isabs(app["icon"]) else QIcon.fromTheme(app["icon"])
                a = sub.addAction(icon, app["name"], lambda e=app["exec"]: self.open_with(e, path))
                a.setToolTip(app["exec"])
            if ext:
                std = sub.addMenu(_("Als Standard für *{ext} festlegen").format(ext=ext))
                for app in apps[:25]:
                    std.addAction(app["name"], lambda e=app["exec"]: self.set_default_program(f"*{ext}", e))
                std.addAction(_("Interner Viewer"), lambda: self.set_default_program(f"*{ext}", INTERNAL))
        sub.addSeparator()
        sub.addAction(_("Anderes Programm …"), lambda: self.open_with_dialog(path))
        if IS_WIN:
            sub.addAction(_("Windows-Auswahldialog …"), lambda: open_system_chooser(path))

    def open_selected(self):
        idx = self.active.view.currentIndex()
        if idx.isValid():
            self.active.view.openRequested.emit(idx)

    def open_external_terminal(self):
        path = self.active.path or os.path.expanduser("~")
        if not open_terminal(path, self.settings.value("terminal_cmd", "")):
            QMessageBox.warning(self, APP_NAME, _("Kein Terminal gefunden. Bitte unter Optionen festlegen."))

    def open_claude_terminal(self):
        """Shift+F9: Terminal im aktuellen Verzeichnis, darin läuft gleich `claude` (einstellbar)."""
        path = self.active.path or os.path.expanduser("~")
        cmd = self.settings.value("claude_cmd", "") or "claude"
        if not open_terminal(path, self.settings.value("terminal_cmd", ""), cmd):
            QMessageBox.warning(self, APP_NAME, _("Kein Terminal gefunden. Bitte unter Optionen festlegen."))

    def open_webserver_terminal(self):
        """Strg+F9: Terminal im aktuellen Verzeichnis, darin läuft Pythons Webserver (einstellbar).
        Beenden mit Strg+C oder durch Schließen des Terminals."""
        path = self.active.path or os.path.expanduser("~")
        if not open_terminal(path, self.settings.value("terminal_cmd", ""), webserver_command(self.settings)):
            QMessageBox.warning(self, APP_NAME, _("Kein Terminal gefunden. Bitte unter Optionen festlegen."))

    def show_search(self):
        """Suchfenster (nicht modal; bleibt mit Einstellungen und Treffern bis zum Beenden erhalten)."""
        if getattr(self, "search_dlg", None) is None:
            from .search_ui import SearchDialog
            self.search_dlg = SearchDialog(self)
        self.search_dlg.open_at(self.active.path)

    def show_settings(self):
        run_modal(SettingsDialog(self))

    def set_theme(self, key):
        apply_theme(key)
        self.settings.setValue("theme", key)
        if key in self.theme_actions:
            self.theme_actions[key].setChecked(True)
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
        self.statusBar().showMessage(_("In Zwischenablage: ") + " | ".join(items)[:200], 3000)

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
        self.statusBar().showMessage((ngettext("{n} Element ausgeschnitten", "{n} Elemente ausgeschnitten", len(paths)) if cut
                                     else ngettext("{n} Element kopiert", "{n} Elemente kopiert", len(paths))).format(
            n=len(paths)), 3000)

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
    def handle_drop(self, paths, target, shift):
        """Drag & Drop: nachfragen (Standard) oder direkt kopieren bzw. mit Shift verschieben."""
        if not self.settings.value("drop_ask", True, type=bool):
            self.run_op("move" if shift else "copy", paths, target)
            return
        m = QMenu(self)
        a_move = m.addAction(_("Hierher verschieben"), lambda: self.run_op("move", paths, target))
        a_copy = m.addAction(_("Hierher kopieren"), lambda: self.run_op("copy", paths, target))
        m.addAction(_("Hierher kopieren (nur neue und geänderte)"),
                    lambda: self.run_op("copy", paths, target, newer=True))
        m.addAction(_("Hierher verknüpfen"), lambda: self.link(paths, target))
        m.addSeparator()
        m.addAction(_("Abbrechen"))
        m.setActiveAction(a_move if shift else a_copy)
        run_modal(m, QCursor.pos(), a_move if shift else a_copy)

    def link(self, paths, target):
        """Symbolische Verknüpfungen im Zielverzeichnis anlegen."""
        errors = []
        for src in paths:
            name = os.path.basename(src.rstrip("/\\")) or src
            dst = os.path.join(target, name)
            if os.path.lexists(dst):
                dst = os.path.join(target, unique_name(target, name, _("Verknüpfung"), os.path.isdir(src)))
            try:
                os.symlink(src, dst, target_is_directory=os.path.isdir(src))
            except (OSError, NotImplementedError) as e:
                if IS_WIN and os.path.isdir(src) and make_junction(src, dst):
                    continue
                errors.append(f"{native(src)}: {getattr(e, 'strerror', None) or e}")
        self.refresh_dirs([target])
        if errors:
            hint = (_("\n\nUnter Windows sind für Verknüpfungen auf Dateien Administratorrechte oder der "
                    "Entwicklermodus nötig.")) if IS_WIN else ""
            QMessageBox.warning(self, APP_NAME, _("Verknüpfung fehlgeschlagen:\n") + "\n".join(errors) + hint)

    def op_to_other(self, op, newer=False):
        """F5/F6: nachfragen und ins andere Fenster kopieren bzw. verschieben. F5 bietet zusätzlich „Nur neue und
        geänderte“ an; aus dem Menü (newer=True) geht es ohne Rückfrage los."""
        paths = self._focused_paths()
        dest = self.other_panel().path
        if not paths or not dest:
            return
        if newer:
            self.run_op(op, paths, dest, newer=True)
            return
        self.confirm_op(op, paths, dest)

    def confirm_op(self, op, paths, dest, on_done=None, parent=None):
        """Rückfrage wie bei F5/F6, dann kopieren bzw. verschieben (auch aus dem Suchfenster)."""
        what = native(paths[0]) if len(paths) == 1 else _("{n} Elemente").format(n=len(paths))
        q = _("{what}\nnach {dest} kopieren?") if op == "copy" else _("{what}\nnach {dest} verschieben?")
        box = QMessageBox(QMessageBox.Question, APP_NAME, q.format(what=what, dest=native(dest)),
                          parent=parent or self)
        yes = box.addButton(_("Kopieren") if op == "copy" else _("Verschieben"), QMessageBox.YesRole)
        only_new = box.addButton(_("Nur neue und geänderte"), QMessageBox.YesRole) if op == "copy" else None
        box.addButton(_("Abbrechen"), QMessageBox.RejectRole)
        box.setDefaultButton(yes)
        run_modal(box)
        if box.clickedButton() in (yes, only_new):
            self.run_op(op, paths, dest, newer=box.clickedButton() is only_new, on_done=on_done)

    def compare_pair(self):
        """Zwei markierte Textdateien – beide in der aktiven Liste oder je eine in beiden Listen – sonst None.
        Reihenfolge: links/oben bzw. in der Liste weiter oben zuerst."""
        mine, other = self.active.marked_files(), self.other_panel().marked_files()
        if len(mine) == 2 and len(other) != 1:
            pair = mine
        elif len(mine) == 1 and len(other) == 1:
            pair = [mine[0], other[0]] if self.active is self.panels[0] else [other[0], mine[0]]
        else:
            return None
        return pair if all(diff.is_text(p) for p in pair) else None

    def compare_marked(self):
        pair = self.compare_pair()
        if not pair:
            QMessageBox.information(self, APP_NAME, _("Bitte genau zwei Textdateien markieren – in einer Liste "
                                    "oder je eine in beiden Listen."))
            return
        diff.compare(pair[0], pair[1], self.settings, self, native(pair[0]), native(pair[1]))

    def run_op(self, op, sources, dest, newer=False, on_done=None):
        """newer: „nur neue und geänderte“ – ohne Konfliktdialog loslegen; vorhandene Dateien nur ersetzen,
        wenn die Quelle neuer ist oder bei gleichem Datum eine andere Größe hat. Nur wenn im Ziel Dateien
        neuer sind als die Quelle, wird einmal nachgefragt."""
        dest = clean(dest)
        jobs, conflicts = [], []
        for src in sources:
            src = clean(src)
            name = os.path.basename(src)
            if (op == "move" or os.path.isdir(src)) and is_inside(dest, src):
                QMessageBox.warning(self, APP_NAME, (_("„{name}“ kann nicht in sich selbst verschoben werden.") if op == "move" else
                                     _("„{name}“ kann nicht in sich selbst kopiert werden.")).format(name=name))
                continue
            if clean(os.path.dirname(src)) == dest:
                if op == "move" or newer:  # in sich selbst: nichts neu oder geändert
                    continue
                jobs.append((src, os.path.join(dest, unique_name(dest, name))))  # Duplikat im selben Ordner
                continue
            target = os.path.join(dest, name)
            if newer:
                jobs.append((src, target, NEWER))
            elif os.path.lexists(target):
                conflicts.append((src, target))
            else:
                jobs.append((src, target, False))
        # vorhandene Ziele: je Element nachfragen (mit Vorschau), Antwort auf Wunsch für alle gleicher Art
        def is_dir_pair(s, t):
            return os.path.isdir(s) and os.path.isdir(t) and not os.path.islink(s) and not os.path.islink(t)
        force = []
        if newer:
            older = [pair for job in jobs for pair in older_sources(job[0], job[1])]
            if older:
                force = conflict.ask_older(older, dest, self.settings, self)
                if force is None:
                    return
        remembered = {}  # Art (Ordner/Datei) → Entscheidung für alle weiteren
        for i, (src, target) in enumerate(conflicts):
            kind = is_dir_pair(src, target)
            choice = remembered.get(kind)
            if choice is None:
                left = sum(1 for s, t in conflicts[i + 1:] if is_dir_pair(s, t) == kind)
                choice, for_all = ask_conflict(src, target, op, left, self)
                if choice == conflict.CANCEL:
                    return
                if for_all:
                    remembered[kind] = choice
            if choice in (conflict.REPLACE, conflict.MERGE_REPLACE):
                jobs.append((src, target, True))
            elif choice == conflict.MERGE_KEEP:
                jobs.append((src, target, False))
            elif choice == conflict.RENAME:
                new = conflict.free_name(dest, os.path.basename(target), os.path.isdir(src))
                jobs.append((src, os.path.join(dest, new), False))
        if not jobs:
            return
        self._start(op, jobs, False, on_done=on_done, force=force)

    def delete(self, permanent):
        paths = self._focused_paths()
        if not paths:
            return
        what = native(paths[0]) if len(paths) == 1 else _("{n} Elemente").format(n=len(paths))
        if permanent:
            q = _("{what} endgültig löschen?\nDies kann nicht rückgängig gemacht werden!").format(what=what)
        else:
            q = _("{what} in den Papierkorb verschieben?").format(what=what)
        if QMessageBox.question(self, APP_NAME, q) != QMessageBox.Yes:
            return
        self._start("delete" if permanent else "trash", [(p, None) for p in paths], False)

    def _start(self, op, jobs, overwrite, on_done=None, force=()):
        _OpProgress(self, op, jobs, overwrite, on_done, force)

    def duplicate(self):
        """Markierte Einträge (sonst den unter dem Cursor) im selben Ordner kopieren – wie Kopieren und
        Einfügen: „name (Kopie).txt“, „name (Kopie 2).txt“ … Danach sind die Kopien markiert."""
        paths = self._focused_paths()
        if not paths and not self.tree.hasFocus():
            cur = self.active.current_path()
            paths = [cur] if cur else []
        jobs, taken = [], set()
        for src in paths:
            src = clean(src)
            d, name = os.path.dirname(src), os.path.basename(src)
            if not name or d == src:  # Laufwerk/Wurzel
                continue
            is_dir, n = os.path.isdir(src), 2
            new = unique_name(d, name, _("Kopie"), is_dir)
            while os.path.join(d, new) in taken:  # zwei Quellen ergäben denselben Namen
                new = unique_name(d, name, _("Kopie {n}").format(n=n), is_dir)
                n += 1
            taken.add(os.path.join(d, new))
            jobs.append((src, os.path.join(d, new)))
        if not jobs:
            return
        panel = self.active
        here = [os.path.basename(dst) for _src, dst in jobs if same_dir(os.path.dirname(dst), panel.path)]
        self._start("copy", jobs, False, on_done=(lambda: panel.select_names(here)) if here else None)

    def mkdir(self):
        base = self.active.path
        if not base:
            return
        name, ok = QInputDialog.getText(self, _("Neues Verzeichnis"), _("Name:"))
        name = name.strip()
        if ok and name:
            try:
                os.makedirs(os.path.join(base, name))
                self._after_own_change(self.active, base, name.split("/")[0])
            except OSError as e:
                QMessageBox.warning(self, APP_NAME, _("Verzeichnis konnte nicht angelegt werden:\n{e}").format(e=e))

    def rename(self):
        """F2: Sind in der Dateiansicht mehrere Einträge markiert, der Dialog „Markierte umbenennen“; sonst
        den einen markierten Eintrag (im Markierungsmodus kann der Cursor woanders stehen) bzw. den unter
        dem Cursor umbenennen."""
        if self.tree.hasFocus():
            path = (self.tree.selected_paths() or [None])[0]
        else:
            marked = self.active.selected_paths()
            if len(marked) > 1:
                self.multi_rename()
                return
            path = marked[0] if marked else self.active.current_path()
        if not path:
            return
        old = os.path.basename(path)
        dlg = QInputDialog(self)
        dlg.setWindowTitle(_("Umbenennen"))
        dlg.setLabelText(_("Neuer Name:"))
        dlg.setTextValue(old)
        le = dlg.findChild(QLineEdit)
        if le is not None:  # Namen ohne Endung vorauswählen
            stem = os.path.splitext(old)[0] if not os.path.isdir(path) else old
            QTimer.singleShot(0, lambda: le.setSelection(0, len(stem or old)))
        if not run_modal(dlg):
            return
        new = dlg.textValue().strip()
        if not new or new == old:
            return
        target = os.path.join(os.path.dirname(path), new)
        if os.path.lexists(target):
            QMessageBox.warning(self, APP_NAME, _("„{new}“ existiert bereits.").format(new=new))
            return
        try:
            os.rename(path, target)
            descriptions.renamed([(path, target)])
            self._after_own_change(self.active, os.path.dirname(path), new)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, _("Umbenennen fehlgeschlagen:\n{e}").format(e=e))

    def _after_own_change(self, panel, directory, name):
        """Nach Umbenennen/Neuer Ordner: Ohne automatische Neuanzeige bekommt die Ansicht die Änderung nicht
        mit, also neu einlesen; dann den neuen Eintrag markieren. Ist er versteckt (z.B. „.nohistory“), aber
        versteckte Dateien sind ausgeblendet, nur Bescheid geben."""
        if not self.auto_refresh:
            self.refresh_dirs([directory])
        if panel.is_hidden_now(os.path.join(directory, name)):
            self.statusBar().showMessage(_("„{name}“ ist versteckt – anzeigen mit Strg+H").format(name=name), 6000)
        else:
            panel.select_name(name)

    def set_show_descriptions(self, on):
        self.settings.setValue("show_descriptions", on)
        self.a_desc_col.setChecked(on)
        for p in self.panels:
            p.set_show_descriptions(on)

    def edit_description(self):
        """Beschreibung der markierten Einträge (bzw. des Eintrags unter dem Cursor) bearbeiten."""
        paths = self._focused_paths()
        if not paths and not self.tree.hasFocus() and self.active.current_path():
            paths = [self.active.current_path()]
        if not paths:
            return
        texts = {descriptions.get(p) for p in paths}
        if len(paths) == 1:
            label = _("Beschreibung für „{x}“:").format(x=os.path.basename(paths[0].rstrip('/')) or paths[0])
        else:
            label = (_("Beschreibung für {n} Einträge (bisher unterschiedlich):") if len(texts) > 1
                     else _("Beschreibung für {n} Einträge:")).format(n=len(paths))
        dlg = QInputDialog(self)
        dlg.setWindowTitle(_("Beschreibung"))
        dlg.setLabelText(label + _("\n(leer lassen = Beschreibung entfernen)"))
        dlg.setTextValue(texts.pop() if len(texts) == 1 else "")
        dlg.resize(520, dlg.sizeHint().height())
        if not run_modal(dlg):
            return
        text = dlg.textValue()
        errors, where = [], set()
        for p in paths:
            try:
                where.add(descriptions.put(p, text))
            except OSError as e:
                errors.append(f"{os.path.basename(p)}: {e.strerror or e}")
        for panel in self.panels:
            panel.model.refresh_descriptions(paths)
            panel.fit_desc_column()
        if errors:
            QMessageBox.warning(self, APP_NAME, _("Beschreibung konnte nicht gespeichert werden:\n\n")
                                + "\n".join(errors[:20]))
            return
        place = {"xattr": _("am Objekt (Dateiattribut)"), "descript": _("in descript.ion"), "": ""}
        if where == {""}:
            msg = _("Beschreibung entfernt")
        else:
            msg = _("Beschreibung gespeichert ") + _(" und ").join(place[w] for w in sorted(where) if w)
            if not self.a_desc_col.isChecked():
                msg += _(" – sichtbar über Ansicht → Spalte Beschreibung oder als Tooltip")
        self.statusBar().showMessage(msg, 6000)

    def multi_rename(self):
        """Markierte Einträge der aktiven Ansicht gemeinsam umbenennen (Reihenfolge wie angezeigt)."""
        panel = self.active
        rows = sorted(panel.view.selectionModel().selectedRows(0), key=lambda i: i.row())
        paths = [panel.model.filePath(i) for i in rows]
        if len(paths) < 2:
            self.statusBar().showMessage(_("Bitte mindestens zwei Einträge markieren."), 4000)
            return
        dlg = MultiRenameDialog(paths, self.settings, self)
        if not run_modal(dlg):
            return
        self.refresh_dirs([panel.path])
        names = dlg.result_names()
        if dlg.errors:
            QMessageBox.warning(self, APP_NAME, _("{n} umbenannt, Fehler:\n\n").format(n=dlg.renamed) + "\n".join(dlg.errors[:20]))
        else:
            self.statusBar().showMessage(_("{n} Einträge umbenannt").format(n=dlg.renamed), 5000)
        if names:
            QTimer.singleShot(300, lambda: panel.select_names(names))

    def show_properties(self, paths=None):
        """Eigenschaften der Auswahl (bzw. des aktuellen Verzeichnisses, wenn nichts ausgewählt ist)."""
        paths = [p for p in (paths or self._focused_paths() or [self.active.path]) if p]
        if not paths:
            return
        dlg = PropertiesDialog(paths, self)
        dlg.changed.connect(self.refresh_dirs)
        dlg.show()

    # -- Kontextmenüs -------------------------------------------------------
    def _file_menu(self, panel, pos):
        self.set_active(panel)
        panel.view.setFocus()
        idx = panel.view.indexAt(pos)
        m = QMenu(self)
        if idx.isValid():
            m.addAction(self.a_open)
            if not panel.model.isDir(idx):
                m.addAction(self.a_view)
                m.addAction(self.a_edit)
                self._open_with_menu(m, panel.model.filePath(idx))
                fpath = panel.model.filePath(idx)
                if archive.is_archive(fpath):
                    m.addSeparator()
                    m.addAction(_("Archiv öffnen"), lambda: self.open_archive(fpath))
                    m.addAction(self.a_unpack)
                    m.addAction(_("Hier entpacken"), lambda: self.unpack_selected(here=True))
            if panel.model.isDir(idx):
                path = panel.model.filePath(idx)
                m.addAction(_("Im anderen Fenster öffnen"), lambda: self.other_panel().set_path(path))
                m.addAction(_("Zu den Favoriten hinzufügen"), lambda: self.add_bookmark(path))
                self._mount_actions(m, path)
            m.addSeparator()
            if self.compare_pair():
                m.addAction(self.a_compare)
            for a in (self.a_cb_copy, self.a_cb_cut, self.a_cb_paste, self.a_duplicate, self.a_rename,
                      self.a_trash, self.a_delete,
                      None, self.a_name, self.a_full, self.a_dir,
                      None, self.a_copy_to, self.a_copy_newer, self.a_move_to, self.a_pack):
                m.addSeparator() if a is None else m.addAction(a)
        else:
            if not panel.mark_mode:  # im Markierungsmodus bleiben die Markierungen stehen
                panel.view.clearSelection()
            m.addAction(self.a_dir)
            m.addAction(self.a_cb_paste)
            m.addAction(self.a_bm_add)
            m.addSeparator()
            m.addMenu(self.mode_menu)
        m.addSeparator()
        self.a_clear_marks.setEnabled(panel.view.selectionModel().hasSelection())
        m.addAction(self.a_clear_marks)
        m.addSeparator()
        m.addAction(self.a_refresh)
        m.addAction(self.a_auto)
        m.addAction(self.a_mkdir)
        m.addAction(self.a_term)
        m.addAction(self.a_claude)
        m.addAction(self.a_webserver)
        m.addSeparator()
        if idx.isValid():
            m.addAction(self.a_desc)
            m.addAction(self.a_props)
        elif panel.path:
            m.addAction(_("Eigenschaften dieses Verzeichnisses"), lambda: self.show_properties([panel.path]))
        run_modal(m, panel.view.viewport().mapToGlobal(pos))
        self.a_clear_marks.setEnabled(True)  # im Menü Bearbeiten immer verfügbar

    def _mount_actions(self, m, path):
        """Ist path ein Einhängepunkt (z.B. /media/<Stick>): Aushängen, Wer belegt es? usw."""
        info = panelmod.mount_info(path)
        if info:
            m.addSeparator()
            panelmod.add_mount_actions(m, info, self.unmount_volume, self.show_busy)

    def _tree_menu(self, pos):
        idx = self.tree.indexAt(pos)
        if not idx.isValid():
            return
        path = self.tree.fs.filePath(idx)
        m = QMenu(self)
        m.addAction(_("Hier öffnen"), lambda: self.navigate(path))
        m.addAction(_("Im anderen Fenster öffnen"), lambda: self.other_panel().set_path(path))
        m.addAction(_("Zu den Favoriten hinzufügen"), lambda: self.add_bookmark(path))
        self._mount_actions(m, path)
        m.addSeparator()
        m.addAction(_("Kopiere Name"), lambda: QGuiApplication.clipboard().setText(os.path.basename(path) or path))
        m.addAction(_("Kopiere Name mit Pfad"), lambda: QGuiApplication.clipboard().setText(native(path)))
        m.addAction(_("Kopiere Pfad"), lambda: QGuiApplication.clipboard().setText(native(os.path.dirname(path))))
        m.addSeparator()
        m.addAction(_("Eigenschaften"), lambda: self.show_properties([path]))
        run_modal(m, self.tree.viewport().mapToGlobal(pos))

    # -- Favoriten ----------------------------------------------------------
    def add_bookmark(self, path=None):
        path = path if isinstance(path, str) else self.active.path
        if not path:
            return
        name, ok = QInputDialog.getText(self, _("Zu den Favoriten hinzufügen"), _("Name:"),
                                        text=os.path.basename(path) or native(path))
        if ok and name.strip():
            self.bookmarks.add(name.strip(), path)
            self.save_bookmarks()

    def save_bookmarks(self):
        self.settings.setValue("bookmarks", json.dumps(self.bookmarks.items_data()))

    def set_bookmarks_visible(self, on):
        self.bm_box.setVisible(on)
        self.a_bm_panel.setChecked(on)
        self.settings.setValue("bookmarks_visible", on)
        self._update_left()

    def set_tree_visible(self, on):
        """Baumansicht ein/aus; wird nicht gespeichert, beim Start ist sie immer aus."""
        self.tree_box.setVisible(on)
        self.a_tree.setChecked(on)
        self._update_left()

    def _update_left(self):
        """Linke Spalte nur zeigen, wenn Baumansicht oder Favoritenleiste eingeschaltet ist."""
        self.left_split.setVisible(self.a_tree.isChecked() or self.a_bm_panel.isChecked())

    def edit_bookmarks(self):
        dlg = BookmarkEditor(self.bookmarks.items_data(), self)
        if run_modal(dlg):
            self.bookmarks.clear()
            for bm in dlg.bookmarks():
                self.bookmarks.add(bm["name"], bm["path"])
            self.save_bookmarks()

    def show_bookmark_popup(self):
        """Strg+D: Favoriten und Verzeichnispaare als Auswahlliste an der aktiven Ansicht;
        1…9 wählen einen Favoriten, a…z ein Verzeichnispaar direkt."""
        m = QMenu(self)
        m.setToolTipsVisible(True)
        style_popup(m)
        data = self.bookmarks.items_data()
        for i, bm in enumerate(data):
            name = bm["name"].replace("&", "&&")
            a = m.addAction(self.style().standardIcon(QStyle.SP_DirIcon),
                            f"&{i + 1}  {name}" if i < 9 else f"    {name}", lambda p=bm["path"]: self.navigate(p))
            a.setToolTip(native(bm["path"]))
        if not data:
            m.addAction(_("(keine Favoriten)")).setEnabled(False)
        m.addSeparator()
        m.addAction(self.a_bm_add)
        m.addAction(self.a_bm_edit)
        pairs = self.pairs()
        if pairs:  # Verzeichnispaare darunter, mit a…z direkt wählbar
            m.addSection(_("Verzeichnispaare"))
            for i, pair in enumerate(pairs):
                name = pair["name"].replace("&", "&&")
                a = m.addAction(swap_icon(self.palette()), f"&{chr(97 + i)}  {name}" if i < 26 else f"    {name}",
                                lambda _c=False, pr=pair: self.open_pair(pr))
                a.setToolTip(self.pair_tip(pair))
        if data or pairs:
            m.setActiveAction(next(a for a in m.actions() if a.isEnabled() and not a.isSeparator()))
        view = self.active.view
        run_modal(m, view.viewport().mapToGlobal(view.viewport().rect().topLeft()))

    def _fill_bm_menu(self):
        m = self.bm_menu
        m.clear()
        m.addAction(self.a_bm_popup)
        m.addAction(self.a_bm_add)
        m.addAction(self.a_bm_edit)
        pm = m.addMenu(_("Verzeichnispaare"))
        pm.setToolTipsVisible(True)
        pm.addAction(self.a_pair_popup)
        pm.addAction(self.a_pair_add)
        pm.addAction(self.a_pair_edit)
        pm.addSeparator()
        self._pair_actions(pm)
        m.addSeparator()
        for i, bm in enumerate(self.bookmarks.items_data()):
            a = m.addAction(bm["name"], lambda p=bm["path"]: self.navigate(p))
            a.setToolTip(native(bm["path"]))
            if i < 9:
                a.setShortcut(QKeySequence(f"Ctrl+{i + 1}"))
                a.setShortcutContext(Qt.WidgetShortcut)  # eigentliche Kürzel: siehe _open_bookmark

    # -- Verzeichnispaare ---------------------------------------------------
    def pairs(self):
        try:
            data = json.loads(self.settings.value("dir_pairs", "[]")) or []
        except (TypeError, ValueError):
            return []
        return [d for d in data if isinstance(d, dict) and d.get("left") and d.get("right")]

    def save_pairs(self, pairs):
        self.settings.setValue("dir_pairs", json.dumps(pairs))

    @staticmethod
    def pair_tip(pair):
        return f"{native(pair['left'])}\n{native(pair['right'])}"

    def add_pair(self):
        left, right = self.panels[0].path, self.panels[1].path
        if not left or not right:
            return
        default = f"{os.path.basename(left) or native(left)} ⇄ {os.path.basename(right) or native(right)}"
        name, ok = QInputDialog.getText(self, _("Verzeichnispaar speichern"),
                                        _("Name für das Paar\n{native}\n{native2}").format(native=native(left), native2=native(right)), text=default)
        if ok and name.strip():
            self.save_pairs(self.pairs() + [{"name": name.strip(), "left": left, "right": right}])
            self.statusBar().showMessage(_("Verzeichnispaar „{strip}“ gespeichert").format(strip=name.strip()), 4000)

    def edit_pairs(self):
        dlg = BookmarkEditor(self.pairs(), self, pairs=True)
        if run_modal(dlg):
            self.save_pairs(dlg.bookmarks())

    def open_pair(self, pair):
        """Beide Ansichten auf das gespeicherte Paar setzen (erstes Verzeichnis links bzw. oben)."""
        missing = []
        for p, path in zip(self.panels, (pair["left"], pair["right"])):
            if not p.set_path(path):
                missing.append(native(path))
        if missing:
            QMessageBox.warning(self, APP_NAME, _("Verzeichnis nicht gefunden:\n") + "\n".join(missing))

    def _pair_actions(self, m, numbered=False):
        data = self.pairs()
        for i, pair in enumerate(data):
            name = pair["name"].replace("&", "&&")
            a = m.addAction(f"&{i + 1}  {name}" if numbered and i < 9 else name,
                            lambda _c=False, pr=pair: self.open_pair(pr))
            a.setToolTip(self.pair_tip(pair))
        if not data:
            m.addAction(_("(keine Verzeichnispaare)")).setEnabled(False)
        return data

    def show_pair_popup(self):
        """Strg+Shift+F: gespeicherte Verzeichnispaare als Auswahlliste; 1…9 wählen direkt."""
        m = QMenu(self)
        m.setToolTipsVisible(True)
        style_popup(m)
        data = self._pair_actions(m, numbered=True)
        m.addSeparator()
        m.addAction(self.a_pair_add)
        m.addAction(self.a_pair_edit)
        if data:
            m.setActiveAction(m.actions()[0])
        view = self.active.view
        run_modal(m, view.viewport().mapToGlobal(view.viewport().rect().topLeft()))

    # -- Netzwerk -----------------------------------------------------------
    def _connections(self):
        try:
            return json.loads(self.settings.value("connections", "[]")) or []
        except (TypeError, ValueError):
            return []

    def _fill_net_menu(self):
        m = self.net_menu
        m.clear()
        m.addAction(_("Verbindungen …"), self.edit_connections)
        conns = self._connections()
        if conns:
            m.addSection(_("Verbinden und öffnen"))
            for c in conns:
                a = m.addAction(net_icon(), remote.connection_title(c), lambda c=c: self.connect_remote(c))
                a.setToolTip(remote.build_url(c))
        net = remote.mounted()
        if net:
            m.addSection(_("Verbunden"))
            for root, title, _url in net:
                m.addAction(net_icon(), title, lambda r=root: self.navigate(r))
            sub = m.addMenu(_("Trennen"))
            for root, title, url in net:
                sub.addAction(title, lambda r=root, u=url, t=title: self.disconnect_remote(r, u, t))

    def edit_connections(self, select=None):
        dlg = ConnectionsDialog(self._connections(), self, select)
        if run_modal(dlg):
            self.settings.setValue("connections", json.dumps(dlg.connections()))
            if dlg.result_connect:
                self.connect_remote(dlg.result_connect)

    def connect_remote(self, conn, repaired=False, restarted=False):
        """Verbindung herstellen (gio mount) und in der aktiven Ansicht öffnen; SSH öffnet ein Terminal.
        Ist die Verbindung da, ihr Verzeichnis unter gvfs aber kaputt, wird einmal getrennt und neu verbunden.
        Hilft das nicht, wird angeboten, die gvfs-Dienste neu zu starten (restarted: ist schon geschehen)."""
        if conn.get("scheme") == "ssh":
            self.open_ssh_terminal(conn)
            return
        # Passwort vom Abrufen der Freigaben bzw. aus dem Schlüsselbund – wird zuerst versucht
        known_pw = None
        if conn.get("scheme") == "smb" and not conn.get("path", "").strip("/"):
            conn, known_pw = self._choose_share(conn)
            if conn is None:
                return
        if known_pw is None:
            known_pw = remote.saved_password(conn)
        typed_pw = None  # von Hand eingegeben: nach Erfolg im Schlüsselbund aktualisieren
        url = remote.build_url(conn)
        src = conn.get("name") or conn.get("host") or _("Netzwerk")
        path = remote.local_path(url)
        if path:  # schon verbunden
            self.navigate(path)
            return
        if not repaired and self._repair_stale(src, url):
            repaired = True
        who = f"{conn.get('user')}@{conn.get('host')}" if conn.get("user") else conn.get("host", "")
        busy = False

        def set_busy(on):
            """Sanduhr, solange die Verbindung aufgebaut wird – nicht während Rückfragen."""
            nonlocal busy
            if on and not busy:
                QApplication.setOverrideCursor(Qt.WaitCursor)
            elif busy and not on:
                QApplication.restoreOverrideCursor()
            busy = on

        def ask_password(retry):
            nonlocal known_pw, typed_pw
            if known_pw is not None and not retry:
                pw, known_pw = known_pw, None
                return pw
            text = (_("Anmeldung fehlgeschlagen. Passwort für {who} erneut eingeben:").format(who=who) if retry
                    else _("Passwort für {who}:").format(who=who))
            set_busy(False)
            pw, ok = QInputDialog.getText(self, conn.get("name", APP_NAME), text, QLineEdit.Password)
            set_busy(ok)
            typed_pw = pw if ok else None
            return typed_pw

        def ask_choice(text, choices):
            if not choices:
                return None
            box = QMessageBox(QMessageBox.Question, conn.get("name", APP_NAME), text or _("Bitte auswählen:"),
                              parent=self)
            buttons = [box.addButton(c, QMessageBox.ActionRole) for c in choices]
            set_busy(False)
            run_modal(box)
            set_busy(True)
            return buttons.index(box.clickedButton()) if box.clickedButton() in buttons else None

        target = self.active
        progress = QProgressDialog(_("Verbinde mit {x} …").format(x=conn.get('name') or url), _("Abbrechen"), 0, 0, self)
        progress.setWindowTitle(APP_NAME)
        progress.setMinimumDuration(400)
        mounter = remote.Mounter(url, conn, ask_password, ask_choice, self)
        progress.canceled.connect(mounter.cancel)

        def done(ok, msg):
            progress.reset()
            progress.deleteLater()
            mounter.deleteLater()
            if ok and typed_pw and conn.get("save_password"):  # z.B. Passwort auf dem Server geändert
                remote.store_password(remote.secret_id(conn), typed_pw)
            if ok:
                open_when_ready(30)
                return
            set_busy(False)
            if msg and not repaired and self._repair_stale(src, url):  # „schon eingehängt“, aber kaputt
                self.connect_remote(conn, repaired=True)
                return
            self.output.write(src, _("Verbindung fehlgeschlagen: {msg}").format(msg=msg) if msg else _("Abgebrochen"))
            if msg:
                QMessageBox.warning(self, APP_NAME, _("Verbindung zu {url} fehlgeschlagen:\n\n{msg}").format(url=url, msg=msg))

        def open_when_ready(tries):
            """gio meldet Erfolg, kurz bevor das Verzeichnis unter gvfs erscheint – bis zu 3 s warten."""
            p = remote.local_path(url)
            if p:
                self.output.write(src, _("Verbunden: {native}").format(native=native(p)))
                try:
                    target.set_path(p)  # das erste Einlesen über das Netz dauert auch noch etwas
                    target.view.setFocus()
                finally:
                    QTimer.singleShot(0, lambda: set_busy(False))
            elif tries > 0:
                QTimer.singleShot(100, lambda: open_when_ready(tries - 1))
            elif not repaired and remote.is_stale(url):
                set_busy(False)
                if self._repair_stale(src, url):
                    self.connect_remote(conn, repaired=True)
            elif remote.is_stale(url):  # auch nach dem Neuverbinden unlesbar
                set_busy(False)
                self._offer_gvfs_restart(conn, src, url, restarted)
            else:
                set_busy(False)
                why = "" if IS_WIN else _(" (läuft gvfsd-fuse?)")
                QMessageBox.warning(self, APP_NAME, _("Verbunden mit {url}, aber das Verzeichnis dazu ist nicht erschienen{why}.").format(url=url, why=why))
        mounter.output.connect(lambda text: self.output.write(src, text))
        mounter.finished.connect(done)
        set_busy(True)
        mounter.start()

    def _offer_gvfs_restart(self, conn, src, url, restarted):
        """Verzeichnis bleibt auch nach dem Neuverbinden unlesbar: gvfsd-fuse ordnet es vermutlich noch einer
        alten, abgerissenen Verbindung zu. Anbieten, die gvfs-Dienste neu zu starten, dann neu verbinden."""
        cmd = " ".join(remote.GVFS_RESTART)
        self.output.write(src, _("Verzeichnis auch nach dem Neuverbinden nicht lesbar – gvfsd-fuse verweist "
                               "vermutlich noch auf eine alte Verbindung"))
        if restarted:  # schon versucht – nicht im Kreis drehen
            QMessageBox.warning(self, APP_NAME, _("Verbunden mit {url}, aber das Verzeichnis dazu ist auch nach dem "
                                                  "Neuverbinden nicht lesbar (Ein-/Ausgabefehler), auch nach dem "
                                                  "Neustart der gvfs-Dienste.").format(url=url))
            return
        text = _("Verbunden mit {url}, aber das Verzeichnis dazu ist auch nach dem Neuverbinden nicht lesbar "
                 "(Ein-/Ausgabefehler).\n\nVermutlich verweist gvfsd-fuse noch auf eine alte, abgerissene Verbindung. "
                 "Abhilfe: die gvfs-Dienste neu starten ({cmd}) oder ab- und wieder anmelden.\n\nDas trennt alle "
                 "Netzwerkverbindungen; Übertragungen, die gerade darüber laufen, brechen ab.").format(url=url, cmd=cmd)
        if not self._ask_gvfs_restart(text):
            return
        err = remote.restart_gvfs()
        if err:
            self.output.write(src, _("Neustart der gvfs-Dienste fehlgeschlagen: {err}").format(err=err))
            QMessageBox.warning(self, APP_NAME, _("Neustart der gvfs-Dienste fehlgeschlagen:\n\n{err}").format(err=err))
            return
        self.output.write(src, _("gvfs-Dienste neu gestartet ({cmd}) – verbinde neu").format(cmd=cmd))
        QTimer.singleShot(1500, lambda: self.connect_remote(conn, repaired=True, restarted=True))

    def _ask_gvfs_restart(self, text):
        box = QMessageBox(QMessageBox.Warning, APP_NAME, text, parent=self)
        yes = box.addButton(_("gvfs neu starten und verbinden"), QMessageBox.AcceptRole)
        box.addButton(_("Schließen"), QMessageBox.RejectRole)
        box.setDefaultButton(yes)
        run_modal(box)
        return box.clickedButton() is yes

    def _repair_stale(self, src, url):
        """Kaputtes gvfs-Verzeichnis einer bestehenden Verbindung: trennen, damit neu verbunden werden kann.
        Rückgabe: True, wenn getrennt wurde."""
        if not remote.is_stale(url):
            return False
        self.output.write(src, _("Verbindung besteht, aber ihr Verzeichnis ist nicht lesbar (Sitzung abgerissen?) "
                               "– trenne und verbinde neu"))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            err = remote.unmount(url)
        finally:
            QApplication.restoreOverrideCursor()
        if err:
            self.output.write(src, _("Trennen fehlgeschlagen: {err}").format(err=err))
            return False
        return True

    def open_ssh_terminal(self, conn):
        """Externes Terminal mit `ssh` zum Server; Passwort/Passphrase fragt ssh dort selbst ab."""
        src = conn.get("name") or conn.get("host") or "SSH"
        if not shutil.which("ssh"):
            QMessageBox.warning(self, APP_NAME, _("Das Programm „ssh“ wurde nicht gefunden.\n\n")
                                + (_("Unter Windows: Einstellungen → Optionale Features → OpenSSH-Client.")
                                   if IS_WIN else _("Bitte den OpenSSH-Client installieren (Paket openssh-client).")))
            return
        self.output.write(src, remote.build_url(conn))
        if not open_terminal(os.path.expanduser("~"), self.settings.value("terminal_cmd", ""),
                             remote.ssh_command(conn)):
            QMessageBox.warning(self, APP_NAME, _("Kein Terminal gefunden. Bitte unter Optionen festlegen."))

    def _choose_share(self, conn):
        """SMB ohne Freigabe: Freigaben des Servers abrufen und eine wählen lassen (wird gespeichert).
        Rückgabe: (Verbindung mit Freigabe, beim Abrufen eingegebenes Passwort) oder (None, None)."""
        shares, password = fetch_shares(self, conn)
        if not shares:
            return None, None
        share, ok = QInputDialog.getItem(self, conn.get("name", APP_NAME),
                                         _("Freigabe auf {host} wählen:").format(host=conn.get('host')), shares, 0, False)
        if not ok:
            return None, None
        conns = self._connections()
        conn = dict(conn, path=share)
        for c in conns:  # in der gespeicherten Verbindung merken
            if c.get("name") == conn.get("name") and c.get("host") == conn.get("host") and not c.get("path"):
                c["path"] = share
                self.settings.setValue("connections", json.dumps(conns))
                self.statusBar().showMessage(_("Freigabe „{share}“ in „{x}“ gespeichert").format(share=share, x=c['name']), 5000)
                break
        return conn, password

    def disconnect_remote(self, root, url, title):
        self._unmount(root, title, lambda: remote.unmount(url) if url else _("Adresse unbekannt"), "disconnect")

    def unmount_volume(self, info):
        """Aus dem Laufwerksmenü (Rechtsklick oder Untermenü „Aushängen“): Netzlaufwerk trennen oder
        Dateisystem aushängen."""
        if info["url"]:
            self.disconnect_remote(info["root"], info["url"], info["title"])
        elif info["refusal"]:
            QMessageBox.information(self, APP_NAME, _("{x} wird nicht ausgehängt: {x2}.").format(x=info['title'], x2=info['refusal']))
        else:
            ok = self._unmount(info["root"], info["title"],
                               lambda: mounts.unmount(info["root"], info["fstype"], info["device"]),
                               "unmount")
            if ok and info.get("power_off"):
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                    err = mounts.power_off(info["device"])
                finally:
                    QApplication.restoreOverrideCursor()
                if err:
                    self.output.write(info["title"], _("Ausschalten fehlgeschlagen: {err}").format(err=err))
                    QMessageBox.warning(self, APP_NAME, _("{x} ist ausgehängt, das Gerät ließ sich aber nicht ausschalten:\n\n{err}").format(x=info['title'], err=err))
                else:
                    self.output.write(info["title"], _("Gerät ausgeschaltet – kann entfernt werden"))
                    self.statusBar().showMessage(_("{x}: Gerät ausgeschaltet, kann entfernt werden").format(x=info['title']), 6000)

    def show_busy(self, info):
        """Rechtsklick → „Wer belegt es?“: Prozesse im Dateisystem zeigen und auf Wunsch beenden. Gedacht
        für Dateisysteme, die ein anderes Programm trennt („das Ziel wird gerade benutzt“)."""
        note = ""
        if info.get("refusal") == mounts.CONTAINER:
            note = _("Danach den Container im Programm trennen, das ihn geöffnet hat.")
        elif info.get("refusal"):
            note = _("Aushängen hier nicht möglich: {x}.").format(x=info['refusal'])
        unmount_ui.inspect(self, info["title"], info["root"], note)

    def _unmount(self, root, title, do, kind):
        """Ansichten aus root herausholen, aushängen (do() → Fehlermeldung oder ''); ist es belegt, die
        Prozesse zeigen, die es festhalten, und anbieten, sie zu beenden. Misslingt es endgültig, kehren
        die Ansichten zurück. Rückgabe: True, wenn ausgehängt."""
        root = root.rstrip("/") or "/"
        moved = []
        for p in self.panels:  # Ansichten, die darin stehen, nach Hause schicken
            if p.path and (p.path == root or p.path.startswith(root + "/")):
                moved.append((p, p.path))
                p.set_path(os.path.expanduser("~"))
        try:
            if os.path.realpath(os.getcwd()).startswith(root + "/") or os.path.realpath(os.getcwd()) == root:
                os.chdir(os.path.expanduser("~"))  # eigenes Arbeitsverzeichnis würde es ebenfalls belegen
        except OSError:
            pass
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            err = do()
        finally:
            QApplication.restoreOverrideCursor()
        if err:
            t = unmount_ui.texts(kind)
            self.output.write(title, t["failed"].format(err=err))
            if mounts.busy_message(err) or remote.busy_processes(root):
                ok = unmount_ui.ask(self, title, root, err, do, kind)
            else:
                QMessageBox.warning(self, APP_NAME, t["failed_box"].format(title=title, err=err))
                ok = False
        else:
            ok = True
        if ok:
            t = unmount_ui.texts(kind)
            self.output.write(title, t["done"])
            self.statusBar().showMessage(t["status"].format(title=title), 4000)
        else:
            for p, path in moved:
                if os.path.isdir(path):
                    p.set_path(path)
        for p in self.panels:
            p.drive.set_path(p.path)
        return ok

    # -- Verlauf ------------------------------------------------------------
    def _history_off(self, menu):
        a = menu.addAction(_("Verlauf ist ausgeschaltet (Optionen → Einstellungen)"))
        a.setEnabled(False)

    def _fill_history_menu(self):
        m = self.hist_menu
        m.clear()
        h = self.history
        if not h.enabled:
            self._history_off(m)
            m.addAction(self.a_settings)
            return
        m.addSection(_("Verzeichnisse"))
        for d in h.dirs[:25]:
            m.addAction(native(d), lambda d=d: self.navigate(d))
        m.addSection(_("Dateien"))
        for f in h.files[:25]:
            a = m.addAction(os.path.basename(f), lambda f=f: self._open_recent_file(f))
            a.setToolTip(native(f))
        m.setToolTipsVisible(True)
        m.addSeparator()
        self._add_exclude_action(m)
        m.addAction(_("Verlauf löschen"), h.clear)

    def _add_exclude_action(self, menu):
        """„Dieses Verzeichnis ausnehmen“ (legt .nohistory an) bzw. „… wieder aufnehmen“ (löscht sie)."""
        d = self.active.path
        if not d:
            return
        marker = excluded_by(d)
        own = os.path.join(d, NO_HISTORY)
        if marker is None:
            a = menu.addAction(_("Dieses Verzeichnis ausnehmen"), lambda: self.set_history_excluded(d, True))
            a.setToolTip(_("Legt {native} an: {native2} und alle Unterverzeichnisse kommen nicht mehr in den Verlauf").format(native=native(own), native2=native(d)))
        elif os.path.normcase(marker) == os.path.normcase(own):
            a = menu.addAction(_("Dieses Verzeichnis wieder aufnehmen"), lambda: self.set_history_excluded(d, False))
            a.setToolTip(_("Löscht {native}").format(native=native(own)))
        else:
            a = menu.addAction(_("Ausgenommen über {native}").format(native=native(os.path.dirname(marker))))
            a.setEnabled(False)

    def set_history_excluded(self, directory, on):
        marker = os.path.join(directory, NO_HISTORY)
        try:
            if on:
                with open(marker, "x", encoding="utf-8"):
                    pass
                if IS_WIN:  # wie unter Linux (Punkt am Anfang) versteckt
                    import ctypes
                    ctypes.windll.kernel32.SetFileAttributesW(marker, 0x2)
                self.history.forget_under(directory)
                msg = _("{native} wird nicht mehr in den Verlauf aufgenommen").format(native=native(directory))
            else:
                if os.path.getsize(marker) > 0:  # z.B. eine umbenannte Datei mit Inhalt: nicht ungefragt löschen
                    q = (_("{native} ist nicht leer ({getsize} Bytes).\nTrotzdem löschen?").format(native=native(marker), getsize=os.path.getsize(marker)))
                    if QMessageBox.question(self, APP_NAME, q, QMessageBox.Yes | QMessageBox.No,
                                            QMessageBox.No) != QMessageBox.Yes:
                        return
                os.remove(marker)
                msg = _("{native} wird wieder in den Verlauf aufgenommen").format(native=native(directory))
        except FileExistsError:
            msg = _("{native} gibt es schon").format(native=native(marker))
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, _("Das ging nicht:\n{native}\n{x}").format(native=native(marker), x=e.strerror or e))
            return
        if not self.auto_refresh:
            self.refresh_dirs([directory])
        if on is False:
            self.history.add_dir(directory)
        self.statusBar().showMessage(msg, 6000)

    def _fill_panel_history(self, panel):
        m = panel.hist_menu
        m.clear()
        if not self.history.enabled:
            self._history_off(m)
            return
        for d in self.history.dirs[:25]:
            if d != panel.path:
                m.addAction(native(d), lambda d=d: self._goto(panel, d))
        if m.isEmpty():
            m.addAction(_("(noch kein Verlauf)")).setEnabled(False)

    def _goto(self, panel, path):
        if not panel.set_path(path):
            QMessageBox.warning(self, APP_NAME, _("Verzeichnis nicht gefunden:\n{native}").format(native=native(path)))

    def _open_recent_file(self, path):
        if not os.path.isfile(path):
            QMessageBox.warning(self, APP_NAME, _("Datei nicht gefunden:\n{native}").format(native=native(path)))
            return
        self.open_file(path)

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
        self.output_dock.hide()  # Ausgabebereich beim Start immer zu (Höhe/Position bleiben); öffnet bei Ausgabe
        if s.value("main_split"):
            self.split.restoreState(s.value("main_split"))
        if s.value("panel_split"):
            self.panel_split.restoreState(s.value("panel_split"))
        self.set_panels_vertical(s.value("panels_vertical", False, type=bool))
        if s.value("left_split"):
            self.left_split.restoreState(s.value("left_split"))
        self.a_shell.setChecked(self.shell_dock.isVisible())
        self.shell_dock.visibilityChanged.connect(self.a_shell.setChecked)
        self.set_shell_enabled(s.value("shell_enabled", False, type=bool))
        self.set_tree_visible(False)
        self.set_bookmarks_visible(s.value("bookmarks_visible", False, type=bool))
        self.apply_look()

        try:
            bms = json.loads(s.value("bookmarks", "null"))
        except (TypeError, ValueError):
            bms = None
        if bms is None:
            home = os.path.expanduser("~")
            bms = [{"name": _("Home"), "path": clean(home)}]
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
            if i < len(start_paths):
                path = start_paths[i]
            elif s.value("restore_dirs", False, type=bool):
                path = s.value(f"panel{i}", home)
                if path and excluded_by(path):  # .nohistory (auch darüber): nicht wieder zeigen
                    path = home
            else:
                path = home
            if not path or not os.path.isdir(path):
                path = home
            p.set_path(path, record=False)
            p.set_view_mode(s.value(f"view_mode{i}", "full"))
            if not p.restore_header(s.value(f"header{i}")):
                # erster Start: Namensspalte füllt die Ansicht, sobald das Fenster steht
                self._fit_pending.append(p)

    def showEvent(self, e):
        super().showEvent(e)
        if self._fit_pending:
            QTimer.singleShot(50, self._fit_columns)

    def _fit_columns(self):
        for p in self._fit_pending:
            p.fit_name_column()
        self._fit_pending.clear()

    def closeEvent(self, e):
        s = self.settings
        s.setValue("geometry", self.saveGeometry())
        s.setValue("state", self.saveState())
        s.setValue("main_split", self.split.saveState())
        s.setValue("panel_split", self.panel_split.saveState())
        s.setValue("left_split", self.left_split.saveState())
        for i, p in enumerate(self.panels):
            # unter .nohistory: Pfad gar nicht erst in die Einstellungen schreiben
            s.setValue(f"panel{i}", "" if p.path and excluded_by(p.path) else p.path)
            s.setValue(f"header{i}", p.header_state())
        for op in list(self.ops):
            op.stop()
        stop_archive_ops()
        self.output.stop()
        super().closeEvent(e)

    def install_menu_entry(self):
        try:
            path = desktop_entry.install()
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, _("Startmenü-Eintrag konnte nicht angelegt werden:\n\n{e}").format(e=e))
            return
        self.output.write(_("Startmenü"), _("Eintrag: {native}").format(native=native(path)))
        self.output.write(_("Startmenü"), _("startet: {cmd}").format(cmd=desktop_entry.describe()))
        QMessageBox.information(self, APP_NAME, _("Startmenü-Eintrag angelegt:\n{native}\n\nEr startet:\n{describe}").format(native=native(path), describe=desktop_entry.describe()))

    def make_default_fm(self):
        try:
            prev = desktop_entry.set_default()
        except (OSError, subprocess.SubprocessError) as e:
            QMessageBox.warning(self, APP_NAME, _("Konnte nicht als Standard-Dateimanager festgelegt werden:\n\n{e}").format(e=e))
            return
        self.output.write(_("Standard-Dateimanager"), _("{app} (vorher: {prev})").format(app=APP_NAME, prev=prev or _("keiner")))
        QMessageBox.information(self, APP_NAME, _("{APP_NAME} öffnet jetzt Verzeichnisse (z.B. vom Schreibtisch, aus „Im Ordner anzeigen“ oder Downloads).\n\nVorher: {x} – zurück über Optionen → Startmenü-Eintrag.").format(APP_NAME=APP_NAME, x=prev or _("keiner")))

    def unset_default_fm(self):
        try:
            prev = desktop_entry.unset_default()
        except (OSError, subprocess.SubprocessError) as e:
            QMessageBox.warning(self, APP_NAME, _("Zurücksetzen fehlgeschlagen:\n\n{e}").format(e=e))
            return
        self.output.write(_("Standard-Dateimanager"), prev)
        self.statusBar().showMessage(_("Standard-Dateimanager: {prev}").format(prev=prev), 5000)

    def remove_menu_entry(self):
        try:
            desktop_entry.uninstall()
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, _("Startmenü-Eintrag konnte nicht entfernt werden:\n\n{e}").format(e=e))
            return
        self.statusBar().showMessage(_("Startmenü-Eintrag entfernt"), 4000)

    def show_about(self):
        box = QMessageBox(self)
        box.setWindowTitle(_("Über {APP_NAME}").format(APP_NAME=APP_NAME))
        box.setIconPixmap(app_icon().pixmap(64, 64))
        box.setTextFormat(Qt.RichText)
        box.setText(
            _('<b>{APP_NAME}</b> {VERSION}<br>Einfacher, schneller Dateimanager.<br><br>Von {AUTHOR}<br><a href="mailto:{AUTHOR_MAIL}">{AUTHOR_MAIL}</a><br><a href="{HOMEPAGE}">{x}</a><br><br>Freie Software unter der MIT-Lizenz.<br>Verwendet Qt und Qt for Python (PySide6) unter der LGPL-3.0.<br>Details: <i>Hilfe → Lizenzen</i>, <i>Hilfe → Über Qt</i>').format(APP_NAME=APP_NAME, VERSION=VERSION, AUTHOR=AUTHOR, AUTHOR_MAIL=AUTHOR_MAIL, HOMEPAGE=HOMEPAGE, x=HOMEPAGE.split("//", 1)[1]))
        box.setTextInteractionFlags(Qt.TextBrowserInteraction)
        box.setStandardButtons(QMessageBox.Ok)
        run_modal(box)

    def show_licenses(self):
        run_modal(LicensesDialog(self))

    def show_keys(self):
        QMessageBox.information(self, _("Tastenkürzel"), _("""
Tab\tzwischen den Dateiansichten wechseln
Enter / Doppelklick\töffnen
Backspace / Alt+↑\tübergeordnetes Verzeichnis
Alt+← / Alt+→\tzurück / vor
Strg+L oder Klick auf Pfad\tPfad bearbeiten (z.B. ~/.config)
Strg+H\tversteckte Dateien ein/aus
Strg+Z\tBeschreibung der markierten Einträge bearbeiten
Strg+Shift+A\talle Markierungen löschen
Strg+Shift+D\tmarkierte Einträge duplizieren (Kopie im selben Verzeichnis)
Strg+Shift+O\tAusgabebereich ein/aus
F5 / F6\tins andere Fenster kopieren (auch „nur neue und geänderte“) / verschieben
Drag & Drop\tkopieren (mit Shift: verschieben)
Strg+C / Strg+X / Strg+V\tZwischenablage
F2\tumbenennen (sind mehrere markiert: alle gemeinsam)
Alt+Enter\tEigenschaften (unter Linux mit Zugriffsrechten)
Alt+P / Alt+E\tArchiv erstellen / entpacken (auch Alt+F5 / Alt+F9; Enter öffnet ein Archiv)
F7\tneues Verzeichnis
Entf, F8 / Alt+Entf\tPapierkorb / endgültig löschen
F3 / F4\tinterner Viewer / Bearbeiten
  im Viewer\t→ / ↓ / Leertaste nächste Datei, ← / ↑ / Rücktaste vorige
Strg+Shift+N / C / P\tKopiere Name / Name mit Pfad / Pfad
Strg+D\tFavoriten-Auswahl (dort 1…9) und Verzeichnispaare (dort a…z), Strg+1…9 Favoriten direkt öffnen
Strg+Shift+F\tVerzeichnispaar-Auswahl (beide Ansichten auf einmal setzen)
Strg+Shift+L\tDateilisten untereinander / nebeneinander
Strg+F1 … F4\tDarstellung: Details, Lang, Kurz, Kacheln
Alt+F7\tDateien suchen
F9\texternes Terminal, Shift+F9 Terminal mit Claude Code, Strg+F9 Webserver, F12 Shellfenster (falls eingeschaltet)
Strg+B\tBaumansicht ein/aus, Strg+F Favoritenleiste ein/aus, Strg+U Ansichten tauschen
""").strip())


def _timing(step):
    """Startzeiten protokollieren, wenn MHSFM_TIMING eine Datei nennt (CI-Starttest unter Windows).
    MHSFM_T0: Startzeitpunkt (Unix-Zeit) des Aufrufers – so zählt auch das Laden von Python und Qt mit."""
    path = os.environ.get("MHSFM_TIMING")
    if path:
        import time
        t0 = float(os.environ.get("MHSFM_T0") or time.time())
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{time.time() - t0:7.2f} s  {step}\n")


def main():
    _timing("main() erreicht (Python und Module geladen)")
    clean_environ()  # gestartete Programme sollen nichts von PyInstaller erben (siehe childenv.py)
    if "--version" in sys.argv[1:]:  # ohne Fenster; so prüft auch update.py eine geladene Programmdatei
        print(APP_NAME, VERSION)
        sys.exit(0)
    # Testweise: Maus unter X11 ohne XInput2 abfragen. Nach dem Standby schließen sich in Qt-6-Programmen
    # sonst manchmal alle Menüs sofort und das Rollrad ist ohne Wirkung, bis das Programm neu startet
    # (ähnlich QTBUG-98720). MHSFM_XI2=1 schaltet die Umgehung ab.
    no_xi2 = sys.platform.startswith("linux") and "QT_XCB_NO_XI2" not in os.environ \
        and os.environ.get("MHSFM_XI2") != "1"
    if no_xi2:
        os.environ["QT_XCB_NO_XI2"] = "1"
    app = QApplication(sys.argv)
    if no_xi2:  # wirkt nur beim Start; gestartete Programme sollen es nicht erben
        del os.environ["QT_XCB_NO_XI2"]
    # Sanduhr, bis das Fenster steht – der Start kann unter Windows einige Sekunden dauern
    QApplication.setOverrideCursor(Qt.WaitCursor)
    _timing("QApplication")
    # Qt-eigene Texte (Spaltenköpfe, Standarddialoge, Typbezeichnungen) in der Sprache der Oberfläche
    loc = qt_locale()
    QLocale.setDefault(loc)
    tr = QTranslator(app)
    if tr.load(loc, "qtbase", "_", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(tr)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setDesktopFileName(APP_NAME)  # Wayland: ordnet das Fenster einer MHSFileManager.desktop zu
    app.setWindowIcon(app_icon())
    flags = {"--install-desktop", "--set-default", "--unset-default", "--uninstall-desktop"} & set(sys.argv[1:])
    if flags:  # Startmenü-Eintrag / Standard-Dateimanager ohne Fenster
        try:
            if "--install-desktop" in flags:
                print(_("Startmenü-Eintrag angelegt: {install}\nstartet: {describe}").format(install=desktop_entry.install(), describe=desktop_entry.describe()))
            if "--set-default" in flags:
                print(_("Standard-Dateimanager: {app} (vorher: {prev})").format(
                    app=APP_NAME, prev=desktop_entry.set_default() or _("keiner")))
            if "--unset-default" in flags:
                print(_("Standard-Dateimanager: {prev}").format(prev=desktop_entry.unset_default()))
            if "--uninstall-desktop" in flags:
                desktop_entry.uninstall()
                print(_("Startmenü-Eintrag entfernt"))
        except (OSError, subprocess.SubprocessError) as e:
            print(_("Fehler: {e}").format(e=e), file=sys.stderr)
            sys.exit(1)
        sys.exit(0)
    apply_theme(QSettings(APP_NAME, APP_NAME).value("theme", "system"))
    _timing("Erscheinungsbild")
    w = MainWindow([p for p in sys.argv[1:] if os.path.isdir(p)])
    _timing("Hauptfenster aufgebaut")
    w.show()

    def started():
        QApplication.restoreOverrideCursor()
        _timing("Fenster angezeigt, Sanduhr aus")
    QTimer.singleShot(0, started)  # erst, wenn die Ereignisschleife läuft und das Fenster gezeichnet ist
    if os.environ.get("MHSFM_QUIT_AFTER", "").isdigit():  # Starttest der gebauten Programmdatei (CI)
        QTimer.singleShot(int(os.environ["MHSFM_QUIT_AFTER"]), app.quit)
    elif w.settings.value("update_check", True, type=bool):
        QTimer.singleShot(3000, w.updater.check)  # erst, wenn das Fenster steht; läuft im Hintergrund
    if getattr(sys, "frozen", False) and not IS_WIN:  # die Programmdatei kann im Betrieb ersetzt werden
        QTimer.singleShot(5000, load_all_modules)
    rc = app.exec()
    # Geordneter Abbau: erst Fenster, dann QApplication – vermeidet Abstürze beim
    # Beenden, wenn Python Qt-Objekte in beliebiger Reihenfolge freigibt.
    w.deleteLater()
    del w
    app.processEvents()
    if hasattr(app, "shutdown"):
        app.shutdown()
    sys.exit(rc)

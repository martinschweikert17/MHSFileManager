"""Dateiansicht mit editierbarer Pfadzeile, Verlauf und Drag & Drop."""
import os
import sys
import time

from PySide6.QtCore import (QDir, QEvent, QFileInfo, QItemSelectionModel, QLocale, QMimeData, QModelIndex, QPointF,
                            QRectF, QStorageInfo, QStringListModel, QTimer, QUrl, Qt, Signal)
from PySide6.QtGui import (QColor, QDrag, QGuiApplication, QIcon, QKeyEvent, QMouseEvent, QPainter, QPainterPath, QPalette,
                           QPen, QPixmap, QPolygonF)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCompleter, QFileSystemModel, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMenu, QSizePolicy, QStackedWidget, QStyle,
                               QToolButton, QTreeView, QVBoxLayout, QWidget)

from . import descriptions, filetype, remote
from .theme import style_popup
from .qtutil import run_modal

IS_WIN = sys.platform.startswith("win")


def native(path: str) -> str:
    return QDir.toNativeSeparators(path) if path else ("Dieser PC" if IS_WIN else "/")


def clean(path: str) -> str:
    """Normalisierter Pfad mit '/' (Qt-Konvention). '' = Laufwerksübersicht (Windows)."""
    if not path:
        return ""
    return QDir.cleanPath(QDir.fromNativeSeparators(os.path.abspath(path)))


def same_dir(a, b):
    """Dasselbe Verzeichnis? Unter Windows auch bei anderer Schreibweise (Groß/klein, Kurznamen wie
    RUNNER~1, die Qt und Python unterschiedlich liefern können)."""
    if not a or not b:
        return a == b
    if clean(a) == clean(b):
        return True
    if not IS_WIN:
        return False
    if os.path.normcase(clean(a)) == os.path.normcase(clean(b)):
        return True
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def base_filter(show_hidden: bool, dirs_only=False) -> QDir.Filter:
    f = QDir.AllDirs | QDir.NoDotAndDotDot | QDir.Drives
    if not dirs_only:
        f |= QDir.Files | QDir.System
    if show_hidden:
        f |= QDir.Hidden
    return f


# ---------------------------------------------------------------------------
# Drag & Drop: Drag = kopieren, Shift+Drag = verschieben
# ---------------------------------------------------------------------------
# Läuft gerade ein Drag, der in diesem Programm gestartet wurde? Dann darf ein Drop erst
# nach dem Ende von QDrag.exec() ausgewertet werden: solange hält der Drag die Maus fest
# und das Rückfrage-Menü ("Hierher verschieben" …) bekäme keine Klicks.
_drag_active = False
_pending_drops = []


def _flush_drops():
    while _pending_drops:
        _pending_drops.pop(0)()


class DropMixin:
    """Für QAbstractItemView-Unterklassen. Erwartet self.drop_dir_at(pos) und Signal dropRequested."""

    def _init_dnd(self):
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setDragDropMode(QAbstractItemView.DragDrop)

    @staticmethod
    def _wants_move(e) -> bool:
        mods = e.modifiers() | QGuiApplication.queryKeyboardModifiers()
        return bool(mods & Qt.ShiftModifier)

    def _drop_target(self, e):
        return self.drop_dir_at(e.position().toPoint())

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.setDropAction(Qt.MoveAction if self._wants_move(e) else Qt.CopyAction)
            e.accept()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        target = self._drop_target(e)
        if not e.mimeData().hasUrls() or not target:
            e.ignore()
            return
        e.setDropAction(Qt.MoveAction if self._wants_move(e) else Qt.CopyAction)
        e.accept()

    def dropEvent(self, e):
        target = self._drop_target(e)
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if not target or not paths:
            e.ignore()
            return
        move = self._wants_move(e)
        # Der Quelle immer "Kopieren" melden: verschoben wird ggf. von uns selbst,
        # sonst löscht z.B. ein anderer Dateimanager die Quelle, bevor wir gefragt haben.
        e.setDropAction(Qt.CopyAction)
        e.accept()
        # Ablegen auf sich selbst bzw. im selben Verzeichnis ignorieren
        paths = [p for p in paths if clean(p) != target and clean(os.path.dirname(p)) != target]
        if paths:
            # erst nach Ende des Drag-Vorgangs ausführen (Menü/Dialoge sonst blockiert)
            job = lambda: self.dropRequested.emit(paths, target, move)  # noqa: E731
            if _drag_active:
                _pending_drops.append(job)
            else:
                QTimer.singleShot(0, job)

    def startDrag(self, _actions):
        paths = self.selected_paths()
        if not paths:
            return
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
        drag = QDrag(self)
        drag.setMimeData(mime)
        idx = self.currentIndex()
        icon = self.model().data(idx, Qt.DecorationRole) if idx.isValid() else None
        if icon is not None and hasattr(icon, "pixmap"):
            drag.setPixmap(icon.pixmap(32, 32))
        # Bewusst kein super().startDrag(): das würde bei MoveAction Zeilen
        # (= Dateien!) aus dem Modell entfernen.
        global _drag_active
        _drag_active = True
        try:
            run_modal(drag, Qt.CopyAction | Qt.MoveAction, Qt.CopyAction)
        finally:
            _drag_active = False
        # Drop aus dem eigenen Programm erst jetzt auswerten (Maus ist wieder frei)
        QTimer.singleShot(0, _flush_drops)


class FileView(DropMixin, QTreeView):
    dropRequested = Signal(list, str, bool)
    openRequested = Signal(QModelIndex)
    upRequested = Signal()
    switchPanel = Signal()
    focused = Signal()

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setUniformRowHeights(True)
        self.setSortingEnabled(True)
        self.setAllColumnsShowFocus(True)
        self.setAlternatingRowColors(True)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self._init_dnd()
        self.doubleClicked.connect(self.openRequested.emit)
        self.mark_mode = False

    _NAV_KEYS = {Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp,
                 Qt.Key_PageDown}

    def selectionCommand(self, index, event=None):
        """Markierungsmodus: Mausklicks wirken wie mit gedrückter Strg-Taste (einzeln umschalten,
        Shift+Klick fügt einen Bereich hinzu), Pfeiltasten bewegen nur den Cursor, Leertaste markiert."""
        if not self.mark_mode or event is None:
            return super().selectionCommand(index, event)
        t = event.type()
        sm = self.selectionModel()
        if t in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseMove):
            if event.button() == Qt.RightButton or event.buttons() & Qt.RightButton:
                # Rechtsklick: Eintrag dazunehmen, die übrigen Markierungen bleiben
                if t == QEvent.MouseButtonPress and index.isValid() and not sm.isSelected(index):
                    return QItemSelectionModel.Select | QItemSelectionModel.Rows
                return QItemSelectionModel.NoUpdate
            event = QMouseEvent(t, event.position(), event.globalPosition(), event.button(), event.buttons(),
                                event.modifiers() | Qt.ControlModifier)
        elif t == QEvent.KeyPress:
            k, mods = event.key(), event.modifiers()
            if k == Qt.Key_Space or (k in self._NAV_KEYS and not mods & Qt.ShiftModifier):
                event = QKeyEvent(t, k, mods | Qt.ControlModifier, event.text())
        return super().selectionCommand(index, event)

    def selected_paths(self):
        m = self.model()
        return [m.filePath(i) for i in self.selectionModel().selectedRows(0)]

    def drop_dir_at(self, pos):
        idx = self.indexAt(pos)
        m = self.model()
        if idx.isValid() and m.isDir(idx):
            return clean(m.filePath(idx))
        return self.panel.path or None

    def keyPressEvent(self, e):
        k, mods = e.key(), e.modifiers()
        if k in (Qt.Key_Return, Qt.Key_Enter) and not mods & (Qt.AltModifier | Qt.ControlModifier):
            if self.currentIndex().isValid():
                self.openRequested.emit(self.currentIndex())
            return
        if k == Qt.Key_Backspace:
            self.upRequested.emit()
            return
        if k == Qt.Key_Tab and not mods:
            self.switchPanel.emit()
            return
        super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.focused.emit()


class DirTree(DropMixin, QTreeView):
    """Verzeichnisbaum links."""
    dropRequested = Signal(list, str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fs = None
        self._install_model(base_filter(False, dirs_only=True), True)
        self.setHeaderHidden(True)
        self.setUniformRowHeights(True)
        self.setAnimated(False)
        self.setSortingEnabled(True)
        self.sortByColumn(0, Qt.AscendingOrder)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        # Spalte so breit wie der Inhalt → bei langen Namen horizontaler Rollbalken
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self._init_dnd()

    def _install_model(self, filt, watch):
        old, old_sel = self.fs, self.selectionModel()
        self.fs = QFileSystemModel(self)
        self.fs.setReadOnly(True)
        self.fs.setOption(QFileSystemModel.DontWatchForChanges, not watch)
        self.fs.setFilter(filt)
        self.fs.setRootPath("")
        self.setModel(self.fs)
        for c in (1, 2, 3):
            self.hideColumn(c)
        if old is not None:
            self.sortByColumn(0, Qt.AscendingOrder)
            self.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
            old.deleteLater()
            if old_sel is not None:
                old_sel.deleteLater()

    def _expanded_paths(self):
        out, stack = [], [QModelIndex()]
        while stack:
            parent = stack.pop()
            for r in range(self.fs.rowCount(parent)):
                idx = self.fs.index(r, 0, parent)
                if self.isExpanded(idx):
                    out.append(self.fs.filePath(idx))
                    stack.append(idx)
        return out

    def reload(self):
        """Baum neu einlesen; aufgeklappte Zweige, Auswahl und Rollposition bleiben erhalten."""
        expanded = self._expanded_paths()
        cur = self.currentIndex()
        cur = self.fs.filePath(cur) if cur.isValid() else None
        hpos, vpos = self.horizontalScrollBar().value(), self.verticalScrollBar().value()
        watch = not self.fs.testOption(QFileSystemModel.DontWatchForChanges)
        self._install_model(self.fs.filter(), watch)
        for p in sorted(expanded, key=len):
            if os.path.isdir(p):
                self.setExpanded(self.fs.index(p), True)
        if cur and os.path.isdir(cur):
            self.setCurrentIndex(self.fs.index(cur))
        def restore():
            self.horizontalScrollBar().setValue(hpos)
            self.verticalScrollBar().setValue(vpos)
        # mit self als Kontext: entfällt, wenn der Baum vorher gelöscht wird (Fenster geschlossen)
        QTimer.singleShot(0, self, restore)
        QTimer.singleShot(300, self, restore)  # nach dem (asynchronen) Einlesen der Zweige

    def set_show_hidden(self, on):
        self.fs.setFilter(base_filter(on, dirs_only=True))

    def set_auto_refresh(self, on):
        self.fs.setOption(QFileSystemModel.DontWatchForChanges, not on)

    def selected_paths(self):
        return [self.fs.filePath(i) for i in self.selectionModel().selectedRows(0)]

    def drop_dir_at(self, pos):
        idx = self.indexAt(pos)
        return clean(self.fs.filePath(idx)) if idx.isValid() else None

    def reveal(self, path):
        idx = self.fs.index(path) if path else QModelIndex()
        if idx.isValid():
            self.selectionModel().setCurrentIndex(idx, QItemSelectionModel.ClearAndSelect)
            self.scrollTo(idx)


# ---------------------------------------------------------------------------
# Pfadzeile: Anzeige, per Klick editierbar (auch für versteckte Verzeichnisse)
# ---------------------------------------------------------------------------
def _split_dir(text):
    """'~/Doku' → ('~/', 'Doku'): Verzeichnisteil (wie getippt) und angefangener Name."""
    i = max(text.rfind("/"), text.rfind(os.sep))
    return text[:i + 1], text[i + 1:]


def _expand(path):
    return os.path.expandvars(os.path.expanduser(path))


def dir_candidates(text, limit=200):
    """Unterverzeichnisse, die zum angefangenen Namen passen (Groß-/Kleinschreibung wie im System,
    sonst ersatzweise ohne). Versteckte nur, wenn der Name mit '.' beginnt."""
    head, prefix = _split_dir(text)
    if not head:
        return head, []
    base = _expand(head)
    try:
        with os.scandir(base) as it:
            names = [e.name for e in it if e.is_dir()]
    except OSError:
        return head, []
    if not prefix.startswith("."):
        names = [n for n in names if not n.startswith(".")]
    hits = [n for n in names if n.startswith(prefix)] if not IS_WIN else []
    if not hits:
        low = prefix.lower()
        hits = [n for n in names if n.lower().startswith(low)]
    return head, sorted(hits, key=str.lower)[:limit]


class PathEdit(QLineEdit):
    """Pfadzeile mit Vervollständigung beim Tippen: der Rest des ersten passenden Ordners wird markiert
    eingefüllt, darunter erscheint die Liste aller passenden. Tab/→ übernimmt den Vorschlag."""
    cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model = QStringListModel(self)
        self._comp = QCompleter(self._model, self)
        self._comp.setWidget(self)
        self._comp.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
        self._comp.setMaxVisibleItems(12)
        self._comp.activated.connect(self._chosen)
        self.textEdited.connect(self._edited)
        self._last = ""

    def reset(self, text):
        self.setText(text)
        self._last = text
        self._comp.popup().hide()

    def _edited(self, text):
        grew = len(text) > len(self._last)  # beim Löschen nicht wieder auffüllen
        self._last = text
        self._update(text, inline=grew and self.cursorPosition() == len(text))

    def _show_list(self, typed):
        """Liste der passenden Ordner für den getippten Teil; Rückgabe: (Verzeichnisteil, Namen)."""
        head, hits = dir_candidates(typed)
        if not hits:
            self._comp.popup().hide()
            return head, hits
        self._model.setStringList([head + n + "/" for n in hits])
        self._comp.complete()
        return head, hits

    def _update(self, text, inline):
        head, hits = self._show_list(text)
        if not hits:
            return
        _h, prefix = _split_dir(text)
        if inline and prefix:
            rest = hits[0][len(prefix):]
            if rest:
                # Namen in seiner echten Schreibweise einsetzen (bei 'dow' → 'Downloads'), den Rest
                # markieren; Weitertippen überschreibt ihn
                self.setText(head + hits[0])
                self.setSelection(len(head + prefix), len(rest))
                self._last = head + prefix  # nur der getippte Teil zählt (sonst wirkt das nächste Zeichen wie Löschen)

    def _accept_inline(self):
        """Markierten Vorschlag übernehmen, '/' anhängen und Unterordner zeigen."""
        text = self.text()
        if not text:
            return False
        if not self.hasSelectedText() and self._comp.popup().isVisible():
            cur = self._comp.popup().currentIndex()  # in der Liste ausgewählter Eintrag
            if cur.isValid():
                text = cur.data()
        if self.hasSelectedText():
            self.deselect()
        if os.path.isdir(_expand(text)) and not text.endswith(("/", os.sep)):
            text += "/" if "/" in text or not IS_WIN else os.sep
        self.setText(text)
        self.setCursorPosition(len(text))
        self._last = text
        self._update(text, inline=False)
        return True

    def _chosen(self, text):
        self.setText(text)
        self._last = text
        self.setCursorPosition(len(text))
        QTimer.singleShot(0, lambda: self._update(text, inline=False))

    def event(self, e):
        # Tab gehört hier der Vervollständigung, nicht dem Fokuswechsel
        if e.type() == QEvent.KeyPress and e.key() == Qt.Key_Tab and not e.modifiers() & Qt.ControlModifier:
            self._accept_inline()
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        k, text = e.key(), e.text()
        if k == Qt.Key_Escape:
            self.cancelled.emit()
            return
        at_end = (self.selectionEnd() if self.hasSelectedText() else self.cursorPosition()) == len(self.text())
        if k in (Qt.Key_Right, Qt.Key_End) and at_end and not e.modifiers() & Qt.ShiftModifier:
            self._accept_inline()
            return
        sel = self.selectedText()
        if text and sel and self.selectionEnd() == len(self.text()) and sel.lower().startswith(text.lower()) \
                and text.isprintable():
            # getipptes Zeichen stimmt mit dem Vorschlag überein: übernehmen statt überschreiben
            start = self.selectionStart() + 1
            self.setSelection(start, len(self.text()) - start)
            self._last = self.text()[:start]
            self._show_list(self._last)
            return
        super().keyPressEvent(e)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        if e.reason() != Qt.PopupFocusReason:
            self.cancelled.emit()


class ClickLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(e)


class PathBar(QStackedWidget):
    pathEntered = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path = ""
        self.label = ClickLabel()
        self.label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.label.setCursor(Qt.IBeamCursor)
        self.label.setToolTip("Klicken zum Bearbeiten (Strg+L)")
        self.label.clicked.connect(self.start_edit)
        self.edit = PathEdit()
        self.edit.returnPressed.connect(self._commit)
        self.edit.cancelled.connect(self._cancel)

        self.addWidget(self.label)
        self.addWidget(self.edit)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.set_active(False)

    def sizeHint(self):
        return self.edit.sizeHint()

    def set_path(self, path):
        self._path = path
        self.label.setText(" " + native(path))

    def set_active(self, active):
        if active:
            self.label.setStyleSheet("QLabel { background: palette(highlight); color: palette(highlighted-text);"
                                     " padding: 3px; border-radius: 3px; font-weight: bold; }")
        else:
            self.label.setStyleSheet("QLabel { background: palette(button); padding: 3px; border-radius: 3px; }")

    def start_edit(self):
        text = native(self._path) if self._path else ""
        if text and not text.endswith(os.sep):
            text += os.sep
        self.edit.reset(text)
        self.setCurrentWidget(self.edit)
        self.edit.setFocus(Qt.ShortcutFocusReason)
        self.edit.end(False)

    def _commit(self):
        text = self.edit.text()
        self.setCurrentWidget(self.label)
        self.pathEntered.emit(text)

    def _cancel(self):
        if self.currentWidget() is self.edit:
            self.setCurrentWidget(self.label)


# ---------------------------------------------------------------------------
# Laufwerks-/Dateisystemauswahl über der Pfadzeile
# ---------------------------------------------------------------------------
_NET_FS = {"nfs", "nfs4", "cifs", "smb3", "smbfs", "9p", "davfs", "afs"}
# FUSE-Dateisysteme, die keine Benutzerdaten enthalten
_SKIP_FUSE = {"fuse.gvfsd-fuse", "fuse.portal", "fuse.snapfuse", "fuse.lxcfs", "fuse.appimagefuse",
              "fuse.doc", "fuse.xdg-document-portal", "fusectl"}


def _fs_type(v):
    return bytes(v.fileSystemType()).decode(errors="replace")


def _is_network(v):
    """Netzlaufwerk oder FUSE-Dateisystem ohne lokales Gerät (sshfs, rclone, Google Drive …)."""
    t = _fs_type(v)
    return t in _NET_FS or (t.startswith("fuse.") and not bytes(v.device()).startswith(b"/dev/"))


def _user_volume(v) -> bool:
    """Echte Datenträger, Netz- und FUSE-Laufwerke; keine tmpfs/proc/Snap-Images usw."""
    if not v.isValid() or not v.isReady():
        return False
    if IS_WIN:
        return True
    dev, t = bytes(v.device()).decode(errors="replace"), _fs_type(v)
    if t == "squashfs" or dev.startswith("/dev/loop") or t in _SKIP_FUSE:
        return False
    return dev.startswith("/dev/") or t in _NET_FS or t.startswith("fuse.")


def mounted_volumes():
    vols = [v for v in QStorageInfo.mountedVolumes() if _user_volume(v)]
    return sorted(vols, key=lambda v: v.rootPath().lower())


def fmt_size(n: int) -> str:
    return QLocale().formattedDataSize(n, 1)


def volume_icon(v):
    st = QApplication.style()
    root = v.rootPath()
    if _is_network(v):
        return QIcon.fromTheme("folder-remote", st.standardIcon(QStyle.SP_DriveNetIcon))
    if root.startswith(("/media/", "/run/media/", "/mnt/")):
        return QIcon.fromTheme("drive-removable-media", st.standardIcon(QStyle.SP_DriveHDIcon))
    return QIcon.fromTheme("drive-harddisk", st.standardIcon(QStyle.SP_DriveHDIcon))


def net_icon():
    return QIcon.fromTheme("folder-remote", QApplication.style().standardIcon(QStyle.SP_DriveNetIcon))


def volume_title(v) -> str:
    """Windows: 'Daten (D:)'; sonst Einhängepunkt, ggf. mit Bezeichnung: '/boot/efi [SYSTEM]'."""
    root = QDir.toNativeSeparators(v.rootPath())
    name = v.name()
    if IS_WIN:
        return f"{name} ({root.rstrip(os.sep)})" if name else root.rstrip(os.sep)
    return f"{root} [{name}]" if name and name != root else root


class DriveButton(QToolButton):
    """Zeigt das Dateisystem des aktuellen Verzeichnisses mit freiem Platz; Klick öffnet die Auswahl."""
    driveSelected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.setPopupMode(QToolButton.InstantPopup)
        self.setAutoRaise(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setStyleSheet("QToolButton { text-align: left; } QToolButton::menu-indicator { image: none; }")
        self.setToolTip("Laufwerke" if IS_WIN else "Dateisysteme")
        self._menu = QMenu(self)
        self._menu.aboutToShow.connect(self._fill)
        self.setMenu(self._menu)
        self._root = None

    def set_path(self, path):
        if not path:  # Windows-Laufwerksübersicht
            self._root = None
            self.setIcon(QApplication.style().standardIcon(QStyle.SP_ComputerIcon))
            self.setText("Dieser PC")
            return
        net = remote.entry_for(path)
        if net:  # Netzlaufwerk (gvfs): keine Größenabfrage, die ginge jedes Mal übers Netz
            self._root, title = net
            self.setIcon(net_icon())
            self.setText(title)
            return
        v = QStorageInfo(path)
        if not v.isValid():
            self._root = None
            self.setText("")
            return
        v.refresh()
        self._root = v.rootPath()
        self.setIcon(volume_icon(v))
        self.setText(f"{volume_title(v)}:  {fmt_size(v.bytesAvailable())} von {fmt_size(v.bytesTotal())} frei")

    @staticmethod
    def _mark_current(action, current):
        """Aktuelles Dateisystem fett (Häkchen zeichnet Qt bei Menüs mit Stylesheet nicht)."""
        if current:
            f = action.font()
            f.setBold(True)
            action.setFont(f)

    def _fill(self):
        m = self._menu
        m.clear()
        style_popup(m)
        for v in mounted_volumes():
            total = v.bytesTotal()
            text = volume_title(v)
            if total:
                text += f"\t{fmt_size(v.bytesAvailable())} frei von {fmt_size(total)}"
            a = m.addAction(volume_icon(v), text)
            self._mark_current(a, v.rootPath() == self._root)
            a.triggered.connect(lambda _=False, r=v.rootPath(): self.driveSelected.emit(r))
        net = remote.mounted() if remote.available() else []
        if net:
            m.addSeparator()
            m.addAction("Netzwerk").setEnabled(False)  # Überschrift (addSection zeigt mit Stylesheet keinen Text)
            for root, title, _url in net:
                a = m.addAction(net_icon(), title)
                self._mark_current(a, root == self._root)
                a.triggered.connect(lambda _=False, r=root: self.driveSelected.emit(r))
        if IS_WIN:
            m.addSeparator()
            m.addAction(QApplication.style().standardIcon(QStyle.SP_ComputerIcon), "Dieser PC",
                        lambda: self.driveSelected.emit(""))
        if not m.actions():
            m.addAction("(keine gefunden)").setEnabled(False)


def _box_icon(palette: QPalette, draw, states=((QIcon.Off, False),)) -> QIcon:
    """Symbol im abgerundeten Kästchen (Farben aus der Palette). draw(p, fg, bg) zeichnet den Inhalt
    in Koordinaten 0…16; je Zustand ist das Kästchen hohl oder (filled) in der Markierungsfarbe gefüllt."""
    icon = QIcon()
    for size in (16, 20, 24, 32, 48):
        for state, filled in states:
            pm = QPixmap(size, size)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(size / 16, size / 16)
            if filled:
                hl = palette.color(QPalette.Highlight)
                p.setPen(QPen(hl, 1.2))
                p.setBrush(hl)
                fg, bg = hl, palette.color(QPalette.HighlightedText)
            else:
                fg = palette.color(QPalette.WindowText)
                p.setPen(QPen(fg, 1.2))
                p.setBrush(Qt.NoBrush)
                bg = palette.color(QPalette.Window)
            p.drawRoundedRect(QRectF(1.5, 1.5, 13, 13), 2.5, 2.5)
            draw(p, fg, bg)
            p.end()
            icon.addPixmap(pm, QIcon.Normal, state)
    return icon


def _draw_cursor(p, fg, bg):
    arrow = QPolygonF([QPointF(x, y) for x, y in
                       ((5, 3.5), (5, 12), (7.1, 10), (8.6, 13.2), (10, 12.6), (8.6, 9.5), (11.4, 9.4))])
    path = QPainterPath()
    path.addPolygon(arrow)
    path.closeSubpath()
    p.setPen(QPen(fg, 0.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(bg)
    p.drawPath(path)


def _draw_dotdot(p, fg, _bg):
    p.setPen(Qt.NoPen)
    p.setBrush(fg)
    for x in (5.6, 10.4):
        p.drawEllipse(QPointF(x, 10), 1.5, 1.5)


def mark_mode_icon(palette: QPalette) -> QIcon:
    """Kästchen mit Mauszeiger: hohl = normale Auswahl, ausgefüllt = Markierungsmodus."""
    return _box_icon(palette, _draw_cursor, ((QIcon.Off, False), (QIcon.On, True)))


def up_icon(palette: QPalette) -> QIcon:
    """Kästchen mit „..“: eine Ebene höher."""
    return _box_icon(palette, _draw_dotdot)


class BoxButton(QToolButton):
    """Kleiner Knopf mit Kästchen-Symbol, das bei einem Wechsel des Erscheinungsbilds neu gezeichnet wird."""

    def __init__(self, icon_factory, tooltip, checkable=False, parent=None):
        super().__init__(parent)
        self._factory = icon_factory
        self.setCheckable(checkable)
        self.setAutoRaise(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setIcon(icon_factory(self.palette()))
        self.setToolTip(tooltip)

    def changeEvent(self, e):
        if e.type() == QEvent.PaletteChange:
            self.setIcon(self._factory(self.palette()))
        super().changeEvent(e)


class MarkButton(BoxButton):
    """Schalter für den Markierungsmodus. Strg+Klick bei eingeschaltetem Modus schaltet nicht um, sondern
    meldet ctrlClicked (hebt alle Markierungen auf)."""
    ctrlClicked = Signal()

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self._ctrl_press = False

    def mousePressEvent(self, e):
        self._ctrl_press = (e.button() == Qt.LeftButton and e.modifiers() & Qt.ControlModifier
                            and self.isChecked())
        if self._ctrl_press:
            e.accept()
        else:
            super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        if self._ctrl_press:
            self._ctrl_press = False
            e.accept()
            if self.rect().contains(e.position().toPoint()):
                self.ctrlClicked.emit()
        else:
            super().mouseReleaseEvent(e)


DESC_COL = 4  # Spalte „Beschreibung“ hinter Name, Größe, Typ, Datum
TYPE_COL = 2
WARN_COLOR = "#d08000"


class DescFileModel(QFileSystemModel):
    """QFileSystemModel mit einer zusätzlichen Spalte „Beschreibung“ (siehe descriptions.py).

    Gelesen wird nur für tatsächlich angezeigte Zeilen und nur, solange die Spalte eingeblendet ist; der
    Tooltip über dem Namen zeigt eine Beschreibung immer. Nach der Spalte lässt sich nicht sortieren – die
    Sortierung macht QFileSystemModel intern."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.show_desc = False
        self._desc = {}

    def columnCount(self, parent=QModelIndex()):
        # wird sehr oft aufgerufen (große Ordner): ohne Umweg über die Basisklasse, die immer 4 liefert
        return 0 if parent.column() > 0 else 5

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if section == DESC_COL and orientation == Qt.Horizontal:
            return "Beschreibung" if role == Qt.DisplayRole else None
        return super().headerData(section, orientation, role)

    def description(self, index):
        path = self.filePath(index.siblingAtColumn(0))
        if path not in self._desc:
            self._desc[path] = descriptions.get(path)
        return self._desc[path]

    def data(self, index, role=Qt.DisplayRole):
        if index.column() == DESC_COL:
            if role in (Qt.DisplayRole, Qt.ToolTipRole) and self.show_desc:
                return self.description(index) or None
            return None
        if index.column() == TYPE_COL and role in (Qt.DisplayRole, Qt.ToolTipRole, Qt.ForegroundRole):
            if IS_WIN and role == Qt.DisplayRole:  # Qt liefert dort Englisch („File Folder“, „Drive“)
                info = self.fileInfo(index.siblingAtColumn(0))
                if info.isRoot():
                    return "Laufwerk"
                if info.isDir():
                    return "Ordner"
            ft = self.file_type(index)
            if ft is not None:
                path = self.filePath(index)
                if role == Qt.DisplayRole:
                    return ft.label(path)
                if role == Qt.ToolTipRole:
                    w = ft.warning(path)
                    src = {"content": "aus dem Inhalt", "refined": "aus dem Inhalt, verfeinert durch die Endung",
                           "extension": "nur aus der Endung (Inhalt unbekannt)"}[ft.source]
                    return f"{ft.comment()} ({ft.mime.name()}) – ermittelt {src}" + (f"\n\n⚠ {w}" if w else "")
                if ft.mismatch or ft.executes:
                    return QColor(WARN_COLOR)
                return None
        if role == Qt.ToolTipRole and index.column() == 0:
            d = self.description(index)
            ft = self.file_type(index)
            w = ft.warning(self.filePath(index)) if ft is not None else ""
            tip = "\n".join(t for t in (d, f"⚠ {w}" if w else "") if t)
            if tip:
                return f"{self.fileName(index)}\n{tip}"
        return super().data(index, role)

    def file_type(self, index):
        """Typ aus dem Inhalt (filetype.py) – nur für Dateien, Ordner behalten Qts Bezeichnung."""
        info = self.fileInfo(index.siblingAtColumn(0))
        if not info.isFile():
            return None
        return filetype.detect(info.absoluteFilePath())

    def sort(self, column, order=Qt.AscendingOrder):
        if column != DESC_COL:
            super().sort(column, order)

    def refresh_descriptions(self, paths=None):
        """Nach dem Bearbeiten: Zwischenspeicher leeren und neu anzeigen lassen."""
        if paths is None:
            self._desc.clear()
        hidden_ok = bool(self.filter() & QDir.Hidden)
        for p in paths or []:
            self._desc.pop(p, None)
            if not hidden_ok and QFileInfo(p).isHidden():
                continue  # index() würde den versteckten Eintrag in die Liste holen
            idx = self.index(p)
            if idx.isValid():
                self.dataChanged.emit(idx.siblingAtColumn(0), idx.siblingAtColumn(DESC_COL))


# ---------------------------------------------------------------------------
class FilePanel(QWidget):
    pathChanged = Signal(str)
    activated = Signal(object)
    openFile = Signal(str)
    statusChanged = Signal()

    def __init__(self, show_hidden=False, auto_refresh=True, parent=None):
        super().__init__(parent)
        self.show_desc = False
        self.path = None
        # Statuszeile gesammelt aktualisieren: in großen Ordnern kommen beim Laden, Löschen oder Kopieren
        # tausende Zeilen-Änderungen, jede einzeln neu zu zählen würde die Oberfläche einfrieren
        self._counts = None  # (Ordner, Dateien) bis sich die Zeilen ändern
        self._status_timer = QTimer(self, singleShot=True, interval=100)
        self._status_timer.timeout.connect(self.statusChanged.emit)
        self._back, self._fwd = [], []
        self._select_after_load = None
        self.show_hidden = show_hidden
        self.auto_refresh = auto_refresh

        self.drive = DriveButton()
        self.drive.driveSelected.connect(self._on_drive_selected)
        self.bar = PathBar()
        self.bar.pathEntered.connect(self._on_path_entered)
        self.view = FileView(self)
        self._install_model()
        self.view.sortByColumn(0, Qt.AscendingOrder)
        hdr = self.view.header()
        # Alle Spalten (auch "Name") per Maus verstellbar; passt die Summe nicht in die
        # Ansicht, erscheint unten ein Rollbalken.
        hdr.setStretchLastSection(False)
        hdr.setMinimumSectionSize(40)
        for c in range(4):
            hdr.setSectionResizeMode(c, QHeaderView.Interactive)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.view.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        hdr.resizeSection(0, 300)
        hdr.resizeSection(1, 90)
        hdr.resizeSection(2, 110)
        hdr.resizeSection(3, 140)
        self.view.openRequested.connect(self._open_index)
        self.view.upRequested.connect(self.go_up)
        self.view.focused.connect(lambda: self.activated.emit(self))

        # Verlaufs-Knopf rechts neben der Pfadzeile (Menü wird vom Hauptfenster gefüllt)
        self.hist_menu = QMenu(self)
        self.hist_btn = QToolButton(text="▾", toolTip="Zuletzt besuchte Verzeichnisse")
        self.hist_btn.setPopupMode(QToolButton.InstantPopup)
        self.hist_btn.setMenu(self.hist_menu)
        self.hist_btn.setAutoRaise(True)
        self.hist_btn.setFocusPolicy(Qt.NoFocus)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(2)
        top.addWidget(self.bar, 1)
        top.addWidget(self.hist_btn)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.up_btn = BoxButton(up_icon, "Eine Ebene höher (Alt+↑, Rücktaste)")
        self.up_btn.clicked.connect(self._up_clicked)
        self.mark_btn = MarkButton(
            mark_mode_icon, "<b>Markierungsmodus</b><br>Ein Klick markiert einen Eintrag oder hebt die Markierung "
            "auf, ohne andere Markierungen zu ändern. Shift+Klick markiert einen Bereich dazu, die Leertaste den "
            "Eintrag unter dem Cursor.<br>Strg+Klick auf diesen Knopf (bei eingeschaltetem Modus): alle "
            "Markierungen löschen.", checkable=True)
        self.mark_btn.toggled.connect(self.set_mark_mode)
        self.mark_btn.ctrlClicked.connect(self.clear_marks)
        drive_row = QHBoxLayout()
        drive_row.setContentsMargins(0, 0, 0, 0)
        drive_row.setSpacing(2)
        drive_row.addWidget(self.drive, 1)
        drive_row.addWidget(self.up_btn)
        drive_row.addWidget(self.mark_btn)
        lay.addLayout(drive_row)
        lay.addLayout(top)
        lay.addWidget(self.view, 1)

    def _install_model(self):
        """(Neues) Dateisystem-Modell an die Ansicht hängen. Wird auch zum vollständigen
        Neueinlesen benutzt – ohne Überwachung erkennt QFileSystemModel keine Änderungen."""
        old = getattr(self, "model", None)
        m = DescFileModel(self)
        m.show_desc = self.show_desc
        m.setReadOnly(True)
        m.setOption(QFileSystemModel.DontWatchForChanges, not self.auto_refresh)
        m.setFilter(base_filter(self.show_hidden))
        m.directoryLoaded.connect(self._on_loaded)
        m.rowsInserted.connect(lambda *_: self._status_soon(rows=True))
        m.rowsRemoved.connect(lambda *_: self._status_soon(rows=True))
        self.model = m
        hdr = self.view.header()
        state = hdr.saveState() if old is not None else None  # Spaltenbreiten, Sortierung
        old_sel = self.view.selectionModel()
        self.view.setModel(m)
        if old is not None:
            hdr.restoreState(state)
            self.view.sortByColumn(hdr.sortIndicatorSection(), hdr.sortIndicatorOrder())
            old.deleteLater()
            if old_sel is not None:
                old_sel.deleteLater()
        self.view.selectionModel().selectionChanged.connect(lambda *_: self._status_soon())
        self._counts = None
        hdr.setSectionHidden(DESC_COL, not self.show_desc)
        if old is None:
            hdr.resizeSection(DESC_COL, 260)
            self._sort_guard = (0, Qt.AscendingOrder)
            hdr.sortIndicatorChanged.connect(self._sort_changed)

    def _sort_changed(self, section, order):
        """Nach der Beschreibung lässt sich nicht sortieren: Anzeige auf die bisherige Sortierung zurück."""
        hdr = self.view.header()
        if section == DESC_COL:
            col, o = self._sort_guard
            hdr.blockSignals(True)
            hdr.setSortIndicator(col, o)
            hdr.blockSignals(False)
        else:
            self._sort_guard = (section, order)

    def set_show_descriptions(self, on, fit=True):
        """Spalte „Beschreibung“ ein-/ausblenden; fit: Namensspalte an die neue Breite anpassen (nicht beim
        Start, da gilt die gespeicherte Spaltenanordnung)."""
        self.show_desc = on
        self.model.show_desc = on
        hdr = self.view.header()
        hdr.setSectionHidden(DESC_COL, not on)
        if on and hdr.sectionSize(DESC_COL) < 40:
            hdr.resizeSection(DESC_COL, 260)
        self.model.refresh_descriptions()
        self.view.viewport().update()
        if on:
            self.fit_desc_column()
        if fit:
            QTimer.singleShot(0, self.fit_name_column)

    def fit_desc_column(self):
        """Spalte „Beschreibung“ so breit wie die längste Beschreibung im Ordner (mindestens 120 Pixel) –
        ist das breiter als die Ansicht, erscheint unten der Rollbalken statt abgeschnittenem Text."""
        if not self.show_desc:
            return
        root = self.view.rootIndex()
        fm = self.view.fontMetrics()
        widest = 0
        # Zeitlimit: auf langsamen Netzlaufwerken kostet jede Beschreibung einen Zugriff; was in 0,3 s nicht
        # gelesen ist, kommt beim Anzeigen dran (die Spalte ist dann evtl. etwas zu schmal)
        deadline = time.monotonic() + 0.3
        for r in range(self.model.rowCount(root)):
            d = self.model.description(self.model.index(r, 0, root))
            if d:
                widest = max(widest, fm.horizontalAdvance(d))
            if not r % 200 and time.monotonic() > deadline:
                break
        header_w = self.view.header().sectionSizeFromContents(DESC_COL).width()
        self.view.header().resizeSection(DESC_COL, max(120, header_w, widest + 24))

    def fit_name_column(self):
        """Namensspalte so breit machen, dass die Spalten die Ansicht genau füllen."""
        hdr = self.view.header()
        others = sum(hdr.sectionSize(c) for c in range(1, hdr.count()) if not hdr.isSectionHidden(c))
        hdr.resizeSection(0, max(150, self.view.viewport().width() - others))

    def header_state(self):
        return self.view.header().saveState()

    def restore_header(self, state):
        hdr = self.view.header()
        if state and hdr.restoreState(state):
            for c in range(hdr.count()):  # ältere Zustände hatten "Name" auf Stretch
                hdr.setSectionResizeMode(c, QHeaderView.Interactive)
            hdr.setStretchLastSection(False)
            if hdr.sortIndicatorSection() == DESC_COL:
                hdr.setSortIndicator(0, Qt.AscendingOrder)
            self._sort_guard = (hdr.sortIndicatorSection(), hdr.sortIndicatorOrder())
            self.view.sortByColumn(hdr.sortIndicatorSection(), hdr.sortIndicatorOrder())
            hdr.setSectionHidden(DESC_COL, not self.show_desc)  # gilt die Ansicht-Einstellung
            if hdr.sectionSize(DESC_COL) < 40:
                hdr.resizeSection(DESC_COL, 260)
            return True
        return False

    def reload(self):
        """Verzeichnis neu einlesen, aktuelle Datei bleibt ausgewählt."""
        if self.path is None:
            return
        cur = self.current_path()
        self._install_model()
        self.set_path(self.path, record=False, select=os.path.basename(cur) if cur else None)

    def set_auto_refresh(self, on):
        self.auto_refresh = on
        self.reload()

    @property
    def mark_mode(self):
        return self.view.mark_mode

    def set_mark_mode(self, on):
        """Markierungsmodus ein/aus; vorhandene Markierungen bleiben erhalten."""
        self.view.mark_mode = on
        if self.mark_btn.isChecked() != on:
            self.mark_btn.setChecked(on)

    def clear_marks(self):
        """Alle Markierungen aufheben (der Cursor bleibt, wo er ist)."""
        self.view.clearSelection()

    # -- Navigation ---------------------------------------------------------
    def set_path(self, path, record=True, select=None):
        path = clean(path)
        if path and not os.path.isdir(path):
            return False
        if record and self.path is not None and self.path != path:
            self._back.append(self.path)
            self._fwd.clear()
        self.path = path
        self.model.setRootPath(path)
        self.view.setRootIndex(self.model.index(path) if path else QModelIndex())
        self.view.clearSelection()
        self.bar.set_path(path)
        self.drive.set_path(path)
        self.up_btn.setEnabled(bool(path) and (IS_WIN or clean(os.path.dirname(path)) != path))
        self._select_after_load = select
        QTimer.singleShot(0, self._apply_selection)
        self.pathChanged.emit(path)
        self._counts = None
        self.statusChanged.emit()
        return True

    def _on_drive_selected(self, root):
        self.set_path(root)
        self.view.setFocus()  # macht diese Ansicht zur aktiven

    def _on_path_entered(self, text):
        text = text.strip()
        if not text:
            self.view.setFocus()
            return
        p = os.path.expandvars(os.path.expanduser(text))
        if not os.path.isabs(p) and self.path:
            p = os.path.join(self.path, p)
        if os.path.isdir(p):
            self.set_path(p)
        elif os.path.exists(p):
            self.set_path(os.path.dirname(p), select=os.path.basename(p))
        else:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Pfad nicht gefunden", f"„{text}“ existiert nicht.")
        self.view.setFocus()

    def _on_loaded(self, loaded):
        if self.path is not None and clean(loaded) == self.path:
            hdr = self.view.header()
            self.model.sort(hdr.sortIndicatorSection(), hdr.sortIndicatorOrder())
            self.fit_desc_column()
            self._apply_selection()
            self._counts = None
            self.statusChanged.emit()

    def _apply_selection(self):
        name = self._select_after_load
        if isinstance(name, list):  # mehrere Einträge (select_names)
            self._select_list(name)
            return
        if not name or self.path is None:
            if not self.view.currentIndex().isValid() or self.view.currentIndex().parent() != self.view.rootIndex():
                first = self.model.index(0, 0, self.view.rootIndex())
                if first.isValid():
                    self.view.setCurrentIndex(first)
                    self.view.clearSelection()
            return
        idx = self.lookup(os.path.join(self.path, name) if self.path else name)
        if idx.isValid() and idx.parent() == self.view.rootIndex():
            self.view.setCurrentIndex(idx)
            self.view.scrollTo(idx)
            self._select_after_load = None

    def select_names(self, names, tries=20):
        """Mehrere Einträge markieren (z.B. nach dem Umbenennen oder Duplizieren). Sie bleiben vorgemerkt, bis
        sie alle in der Ansicht stehen – auch über ein Neueinlesen des Verzeichnisses hinweg (das sonst die
        Markierung durch den vorherigen Cursor-Eintrag ersetzen würde)."""
        if self.path is None or not names:
            return
        self._select_after_load = list(names)
        self._retry_select(tries)

    def _retry_select(self, tries):
        if isinstance(self._select_after_load, list) and not self._select_list(self._select_after_load) \
                and tries > 0:
            QTimer.singleShot(100, lambda: self._retry_select(tries - 1))

    def _select_list(self, names):
        """True, wenn alle Namen gefunden und markiert sind (dann ist die Vormerkung erledigt)."""
        names = [n for n in names if not self.is_hidden_now(os.path.join(self.path, n))]
        idxs = [self.lookup(os.path.join(self.path, n)) for n in names]
        idxs = [i for i in idxs if i.isValid() and i.parent() == self.view.rootIndex()]
        if len(idxs) < len(names):
            return False
        if not idxs:
            self._select_after_load = None
            return True
        self._select_after_load = None
        sm = self.view.selectionModel()
        sm.clearSelection()
        for i in idxs:
            sm.select(i, QItemSelectionModel.Select | QItemSelectionModel.Rows)
        first = min(idxs, key=lambda i: i.row())
        sm.setCurrentIndex(first, QItemSelectionModel.NoUpdate)
        self.view.scrollTo(first)
        return True

    def _up_clicked(self):
        self.go_up()
        self.view.setFocus()  # macht diese Ansicht zur aktiven

    def go_up(self):
        if self.path is None or self.path == "":
            return
        parent = clean(os.path.dirname(self.path))
        if parent == self.path:  # Wurzel
            if IS_WIN:
                self.set_path("", select=self.path)
            return
        self.set_path(parent, select=os.path.basename(self.path))

    def back(self):
        if self._back:
            self._fwd.append(self.path)
            p = self._back.pop()
            self.set_path(p, record=False)

    def forward(self):
        if self._fwd:
            self._back.append(self.path)
            self.set_path(self._fwd.pop(), record=False)

    def _open_index(self, idx):
        idx = idx.siblingAtColumn(0)
        path = self.model.filePath(idx)
        if self.model.isDir(idx):
            self.set_path(path)
        else:
            self.openFile.emit(path)

    # -- Sonstiges ----------------------------------------------------------
    def set_show_hidden(self, on):
        self.show_hidden = on
        self.model.setFilter(base_filter(on))
        self._status_soon(rows=True)

    def set_active(self, on):
        self.bar.set_active(on)

    def selected_paths(self):
        return self.view.selected_paths()

    def current_path(self):
        idx = self.view.currentIndex()
        return self.model.filePath(idx) if idx.isValid() else None

    def is_hidden_now(self, path):
        """Versteckt (Punkt am Anfang bzw. Windows-Attribut), während versteckte Dateien ausgeblendet sind."""
        return not self.show_hidden and QFileInfo(path).isHidden()

    def lookup(self, path):
        """Index eines Eintrags – aber nie für einen gerade versteckten: QFileSystemModel.index(Pfad) legt
        den Eintrag sonst am Filter vorbei an, und er bliebe sichtbar, bis der Ordner neu eingelesen wird."""
        if self.is_hidden_now(path):
            return QModelIndex()
        return self.model.index(path)

    def select_name(self, name):
        self._select_after_load = name
        QTimer.singleShot(100, self._apply_selection)

    def _status_soon(self, rows=False):
        if rows:
            self._counts = None
        if not self._status_timer.isActive():
            self._status_timer.start()

    def status_text(self):
        if self._counts is None:
            root = self.view.rootIndex()
            m = self.model
            n = m.rowCount(root)
            dirs = sum(1 for r in range(n) if m.isDir(m.index(r, 0, root)))
            self._counts = (dirs, n - dirs)
        dirs, files = self._counts
        sel = self.view.selectionModel().selectedRows(0)
        text = f"{dirs} Ordner, {files} Dateien"
        if sel:
            size = sum(self.model.size(i) for i in sel if not self.model.isDir(i))
            text += f" — {len(sel)} ausgewählt ({human_size(size)})"
        return text


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024

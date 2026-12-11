"""Dateiansicht mit editierbarer Pfadzeile, Verlauf und Drag & Drop."""
import os
import stat
import sys
import time
import unicodedata
from functools import lru_cache

from PySide6.QtCore import (QDateTime, QDir, QEvent, QFileInfo, QItemSelection, QItemSelectionModel, QLocale, QMimeData, QModelIndex, QPersistentModelIndex, QPoint,
                            QPointF, QRect, QRectF, QSize, QSortFilterProxyModel, QStorageInfo, QStringListModel, QTimer,
                            QUrl, Qt, Signal, SignalInstance)
from PySide6.QtGui import (QColor, QDrag, QFont, QFontMetrics, QGuiApplication, QIcon, QKeyEvent, QMouseEvent,
                           QPainter, QPainterPath, QPalette, QPen, QPixmap, QPolygonF)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCompleter, QFileSystemModel, QHBoxLayout,
                               QHeaderView, QLineEdit, QListView, QMenu, QMessageBox, QSizePolicy, QStackedWidget,
                               QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolButton, QTreeView,
                               QVBoxLayout, QWidget)

from . import descriptions, filetype, mounts, remote
from .scrollbar import DragScrollBar
from .theme import style_popup
from .qtutil import run_modal
from .i18n import _, n_dirs, n_files

IS_WIN = sys.platform.startswith("win")


def native(path: str) -> str:
    return QDir.toNativeSeparators(path) if path else (_("Dieser PC") if IS_WIN else "/")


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


# ---------------------------------------------------------------------------
# Versteckte Dateien. Unter Linux: Name mit Punkt am Anfang (so macht es auch Qt). Unter Windows zählt für
# Qt nur das Attribut „versteckt“ – das setzen aber z.B. Samba-Server („hide dot files“) auch bei
# Punkt-Dateien. Einstellbar (dot_hidden): Punkt-Dateien immer als versteckt behandeln oder nie, auch mit
# Attribut. Andere Dateien richten sich weiter nach dem Attribut. Dafür liegt unter Windows ein eigener
# Filter (FileProxy) zwischen Dateimodell und Ansicht.
# ---------------------------------------------------------------------------
DOT_HIDDEN = not IS_WIN
USE_HIDDEN_FILTER = IS_WIN or os.environ.get("MHSFM_HIDDEN_FILTER") == "1"  # Linux: nur für Tests


def set_dot_hidden(on: bool):
    """Einstellung „Dateien mit Punkt am Anfang sind versteckt“ (nur unter Windows wählbar)."""
    global DOT_HIDDEN
    DOT_HIDDEN = bool(on)


# Sortierung (Einstellungen sort_case, dirs_first): Groß-/Kleinschreibung beachten – unter Linux üblich
# (wie ls: Zebra vor apfel), unter Windows nicht; Ordner vor Dateien – anfangs an
SORT_CASE = not IS_WIN
DIRS_FIRST = True


def set_sort_options(case: bool, dirs_first: bool):
    global SORT_CASE, DIRS_FIRST
    SORT_CASE, DIRS_FIRST = bool(case), bool(dirs_first)


def name_key(name: str, case=None):
    """Rein lexikalische Sortierung, Zahlen werden nicht bewertet: Bild001, Bild002, Bild1, Bild10, Bild2.
    Groß-/Kleinschreibung nach Einstellung (SORT_CASE): beachtet stehen Großbuchstaben vor allen kleinen
    (Zebra vor apfel), sonst zählt sie nicht. Umlaute stehen bei ihrem Grundbuchstaben (Äpfel bei Apfel);
    bei sonst gleichem Namen entscheidet die genaue Schreibweise."""
    if case is None:
        case = SORT_CASE
    folded = name if case else name.casefold()
    if folded.isascii():  # der Normalfall, schnell
        return folded, folded, name
    plain = "".join(c for c in unicodedata.normalize("NFKD", folded) if not unicodedata.combining(c))
    return plain, folded, name


def is_hidden(path_or_info) -> bool:
    """Gilt der Eintrag als versteckt? Punkt am Anfang nach Einstellung, sonst das System (Attribut)."""
    info = path_or_info if isinstance(path_or_info, QFileInfo) else QFileInfo(path_or_info)
    if info.fileName().startswith("."):
        return DOT_HIDDEN
    return info.isHidden()


class FileProxy(QSortFilterProxyModel):
    """Liegt zwischen QFileSystemModel und Ansicht und sieht nach außen aus wie das Dateimodell darunter:
    filePath(), isDir(), index(pfad) … nehmen und liefern Indizes dieses Modells.

    - Sortiert selbst, nach allen Spalten: nach Namen rein lexikalisch (name_key), bei Größe, Typ und Datum
      bei Gleichstand nach Namen; Ordner auf Wunsch zuerst (DIRS_FIRST), auch absteigend. Das
      QFileSystemModel sortiert fest „natürlich“ (Bild2 vor Bild10) und Ordner immer zuerst – es sortiert
      hier gar nicht (DescFileModel.sort).
    - HiddenFileProxy (Windows) filtert zusätzlich versteckte Einträge nach is_hidden(), siehe oben."""

    filtering = False

    def __init__(self, source, show_hidden, parent=None):
        super().__init__(parent)
        source.setParent(self)  # wird mit dem Proxy gelöscht
        self._src = source
        self.show_hidden = show_hidden
        self.pinned = ""  # dieses Verzeichnis und seine Eltern immer zeigen (auch wenn versteckt) …
        self._pinned_chain = []  # … als Einträge des Dateimodells (QPersistentModelIndex)
        self._keys = {}  # Sortierschlüssel je Eintrag (internalId des Dateimodells) für die aktuelle Sortierung
        self.setSourceModel(source)
        source.dataChanged.connect(self._forget_keys)
        source.rowsAboutToBeRemoved.connect(lambda parent, first, last: self._forget_keys(
            source.index(first, 0, parent), source.index(last, 0, parent)))
        for sig in (source.modelAboutToBeReset, source.layoutAboutToBeChanged):
            sig.connect(self._keys.clear)

    def _forget_keys(self, top, bottom, *_):
        if not top.isValid():
            self._keys.clear()
            return
        parent = top.parent()
        for r in range(top.row(), bottom.row() + 1):
            self._keys.pop(self._src.index(r, 0, parent).internalId(), None)

    def _key(self, idx):
        src = self._src
        info = src.fileInfo(idx)
        is_dir = info.isDir()
        name = name_key(info.fileName())
        col = idx.column()
        if col == 0:
            k = (name,)
        elif col == 1:  # Ordner haben keine Größe
            k = (-1 if is_dir else info.size(), name)
        elif col == 2:  # Typ wie Qt ihn kennt (aus der Endung) – den Inhalt zu lesen wäre zu langsam
            k = (QFileSystemModel.type(src, idx).casefold(), name)
        else:
            k = (info.lastModified().toMSecsSinceEpoch(), name)
        if DIRS_FIRST:  # absteigend kehrt Qt die Reihenfolge um – Ordner bleiben trotzdem vorn
            k = ((not is_dir) if self.sortOrder() == Qt.AscendingOrder else is_dir,) + k
        self._keys[idx.internalId()] = k
        return k

    def lessThan(self, left, right):
        # sehr oft aufgerufen (große Ordner: hunderttausende Male) – deshalb ohne Umwege
        keys = self._keys
        a = keys.get(left.internalId()) or self._key(left)
        b = keys.get(right.internalId()) or self._key(right)
        return a < b

    def sort(self, column, order=Qt.AscendingOrder):
        if column >= DESC_COL:  # Beschreibung, Rechte …: nicht sortierbar
            return
        self._keys.clear()
        super().sort(column, order)

    def resort(self):
        """Nach geänderter Einstellung (Groß-/Kleinschreibung, Ordner zuerst) neu sortieren."""
        self._keys.clear()
        self.invalidate()

    @property
    def show_desc(self):
        return self._src.show_desc

    @show_desc.setter
    def show_desc(self, on):
        self._src.show_desc = on

    def source(self):
        return self._src

    def pin(self, path):
        """Verzeichnis, das angezeigt wird: bleibt samt Eltern sichtbar – wie beim QFileSystemModel, dessen
        index(pfad) auch versteckte Verzeichnisse liefert. Neu gefiltert wird nur, wenn ein versteckter Teil
        im alten oder neuen Pfad steckt."""
        path = QDir.fromNativeSeparators(path or "").rstrip("/")
        if not self.filtering or path == self.pinned:
            return
        old, self.pinned = self.pinned, path
        chain = []
        idx = self._src.index(path) if path else QModelIndex()
        while idx.isValid():
            chain.append(QPersistentModelIndex(idx))
            idx = idx.parent()
        self._pinned_chain = chain
        if not self.show_hidden and (_has_hidden_part(old) or _has_hidden_part(path)):
            self.invalidateFilter()

    def refilter(self, show_hidden=None):
        if show_hidden is not None:
            self.show_hidden = show_hidden
        self.invalidateFilter()

    def index(self, *args):
        if args and isinstance(args[0], str):  # index(pfad[, spalte]) wie beim QFileSystemModel
            return self.mapFromSource(self._src.index(*args))
        return super().index(*args)

    def __getattr__(self, name):
        # alles Übrige vom QFileSystemModel; Indizes hin- und zurückübersetzen
        src = self.__dict__.get("_src")
        if src is None:
            raise AttributeError(name)
        attr = getattr(src, name)
        if not callable(attr) or isinstance(attr, SignalInstance):
            return attr

        def call(*args, **kw):
            args = [self.mapToSource(a) if isinstance(a, QModelIndex) else a for a in args]
            res = attr(*args, **kw)
            return self.mapFromSource(res) if isinstance(res, QModelIndex) else res
        return call


class HiddenFileProxy(FileProxy):
    """FileProxy, der zusätzlich versteckte Einträge filtert (Windows). Eigene Klasse, damit unter Linux
    nicht für jede Zeile filterAcceptsRow in Python aufgerufen wird."""
    filtering = True

    def filterAcceptsRow(self, row, parent):
        if self.show_hidden:
            return True
        idx = self._src.index(row, 0, parent)
        if not is_hidden(self._src.fileInfo(idx)):
            return True
        # ein verstecktes Verzeichnis, das gerade angezeigt wird oder auf dem Weg dorthin liegt (Windows: der
        # Temp-Ordner liegt unter dem versteckten AppData). Verglichen werden Einträge des Modells, nicht
        # Pfadtexte – unter Windows gibt es Kurznamen (RUNNER~1) und Groß-/Kleinschreibung.
        return any(p == idx for p in self._pinned_chain)


def _has_hidden_part(path):
    while path and path not in ("/",) and not path.endswith(":"):
        if is_hidden(path):
            return True
        parent = os.path.dirname(path)
        if parent == path:
            break
        path = parent
    return False


def wrap_model(model, show_hidden):
    """Dateimodell für eine Ansicht: mit FileProxy (Sortierung; unter Windows auch der Filter)."""
    return (HiddenFileProxy if USE_HIDDEN_FILTER else FileProxy)(model, show_hidden)


def base_filter(show_hidden: bool, dirs_only=False) -> QDir.Filter:
    f = QDir.AllDirs | QDir.NoDotAndDotDot | QDir.Drives
    if not dirs_only:
        f |= QDir.Files | QDir.System
    if show_hidden or USE_HIDDEN_FILTER:  # mit FileProxy-Filter liefert das Modell alles, der Filter blendet aus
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


class _FileViewMixin(DropMixin):
    """Gemeinsames Verhalten der Dateiansichten (Liste mit Spalten und QListView für Kurz/Kacheln):
    Markierungsmodus, Tasten, Drag & Drop. Erwartet die Signale der Unterklasse."""
    _add_rows = False  # QListView wählt nur Spalte 0 – für selectedRows() ganze Zeilen markieren

    def _init_view(self, panel):
        self.panel = panel
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self._init_dnd()
        self.doubleClicked.connect(self.openRequested.emit)
        self.mark_mode = False

    _NAV_KEYS = {Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp,
                 Qt.Key_PageDown}

    def selectionCommand(self, index, event=None):
        cmd = self._selection_command(index, event)
        if self._add_rows and cmd != QItemSelectionModel.NoUpdate:
            cmd |= QItemSelectionModel.Rows
        return cmd

    def _selection_command(self, index, event):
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


class FileView(_FileViewMixin, QTreeView):
    """Darstellungen „Details“ und „Lang“ (Spalten)."""
    dropRequested = Signal(list, str, bool)
    openRequested = Signal(QModelIndex)
    upRequested = Signal()
    switchPanel = Signal()
    focused = Signal()

    def __init__(self, panel):
        super().__init__(panel)
        self._init_view(panel)
        self.setRootIsDecorated(False)
        self.setItemsExpandable(False)
        self.setUniformRowHeights(True)
        self.setSortingEnabled(True)
        self.setAllColumnsShowFocus(True)
        self.setAlternatingRowColors(True)


class _BriefDelegate(QStyledItemDelegate):
    """Kurz: alle Einträge gleich breit (Breite aus dem längsten Namen, siehe FilePanel._fit_brief)."""

    def __init__(self, view):
        super().__init__(view)
        self.width = 200

    def sizeHint(self, option, index):
        h = super().sizeHint(option, index).height()
        return QSize(self.width, h)


class _TileDelegate(QStyledItemDelegate):
    """Kacheln: großes Symbol links, rechts Name (fett), Typ und Größe/Datum."""
    CHARS = 28  # Textbreite in Zeichen

    def __init__(self, view):
        super().__init__(view)
        self.view = view

    def sizeHint(self, option, index):
        fm = QFontMetrics(self.view.font())
        icon = self.view.iconSize().width()
        return QSize(icon + 18 + fm.averageCharWidth() * self.CHARS, max(icon, fm.height() * 3) + 12)

    def paint(self, p, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        style = self.view.style()
        text, opt.text, opt.icon = opt.text, "", QIcon()
        style.drawPrimitive(QStyle.PE_PanelItemViewItem, opt, p, self.view)
        r = option.rect.adjusted(6, 6, -6, -6)
        size = self.view.iconSize()
        icon = index.data(Qt.DecorationRole)
        if isinstance(icon, QIcon):
            pm = icon.pixmap(size)
            dpr = pm.devicePixelRatio() or 1
            w, h = pm.width() / dpr, pm.height() / dpr
            p.drawPixmap(QPointF(r.left() + (size.width() - w) / 2, r.top() + (r.height() - h) / 2), pm)
        m = index.model()
        selected = option.state & QStyle.State_Selected
        pal = option.palette
        fg = pal.color(QPalette.HighlightedText if selected else QPalette.Text)
        dim = QColor(fg)
        dim.setAlphaF(0.65)
        type_idx = index.siblingAtColumn(TYPE_COL)
        if m.isDir(index):
            info = m.data(type_idx)
            details = m.data(index.siblingAtColumn(3))
        else:
            info = m.data(type_idx)
            nbytes = m.data(index.siblingAtColumn(1)) and human_size(max(0, m.size(index)))
            details = ", ".join(t for t in (nbytes, m.data(index.siblingAtColumn(3))) if t)
        warn = m.data(type_idx, Qt.ForegroundRole)
        tx = r.left() + size.width() + 8
        tw = r.right() - tx
        bold = QFont(self.view.font())
        bold.setBold(True)
        name_fg = m.data(index, Qt.ForegroundRole)  # z.B. rot bei einem Link ins Leere
        if not isinstance(name_fg, QColor) or selected:
            name_fg = fg
        if selected or not isinstance(warn, QColor):
            warn = dim
        lines = [(text, bold, name_fg), (info or "", self.view.font(), warn),
                 (details or "", self.view.font(), dim)]
        fm = QFontMetrics(self.view.font())
        y = r.top() + (r.height() - 3 * fm.height()) / 2
        p.save()
        for t, font, color in lines:
            p.setFont(font)
            p.setPen(color)
            line = QFontMetrics(font).elidedText(t, Qt.ElideMiddle if font is bold else Qt.ElideRight, tw)
            p.drawText(QRectF(tx, y, tw, fm.height()), Qt.AlignLeft | Qt.AlignVCenter, line)
            y += fm.height()
        p.restore()


class FileListView(_FileViewMixin, QListView):
    """Darstellungen „Kurz“ (nur Namen, mehrere Spalten) und „Kacheln“."""
    dropRequested = Signal(list, str, bool)
    openRequested = Signal(QModelIndex)
    upRequested = Signal()
    switchPanel = Signal()
    focused = Signal()
    _add_rows = True

    def __init__(self, panel):
        super().__init__(panel)
        self._init_view(panel)
        self.setUniformItemSizes(True)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setLayoutMode(QListView.Batched)  # große Ordner: in Portionen anordnen
        self.setBatchSize(500)
        self.setWrapping(True)
        self.setSelectionRectVisible(True)
        self.brief = _BriefDelegate(self)
        self.tiles = _TileDelegate(self)
        self.mode = None

    def set_mode(self, mode):
        """'brief': Namen spaltenweise von oben nach unten; 'tiles': Kacheln zeilenweise."""
        self.mode = mode
        if mode == "brief":
            self.setFlow(QListView.TopToBottom)
            self.setItemDelegate(self.brief)
            self.setSpacing(0)
        else:
            self.setFlow(QListView.LeftToRight)
            self.setItemDelegate(self.tiles)
            self.setSpacing(3)
        self.setWrapping(True)

    def selectAll(self):
        root = self.rootIndex()
        m = self.model()
        n = m.rowCount(root) if m is not None else 0
        if n:
            sel = QItemSelection(m.index(0, 0, root), m.index(n - 1, 0, root))
            self.selectionModel().select(sel, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)


class DirTree(DropMixin, QTreeView):
    """Verzeichnisbaum links."""
    dropRequested = Signal(list, str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fs = None
        self.show_hidden = False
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
        fs = QFileSystemModel()
        fs.setReadOnly(True)
        fs.setOption(QFileSystemModel.DontWatchForChanges, not watch)
        fs.setFilter(filt)
        fs.setRootPath("")
        self.fs = wrap_model(fs, self.show_hidden)
        self.fs.setParent(self)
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
        pinned = getattr(self.fs, "pinned", "")
        self._install_model(self.fs.filter(), watch)
        self.fs.pin(pinned)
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
        self.show_hidden = on
        if self.fs.filtering:
            self.fs.refilter(on)
        else:
            self.fs.setFilter(base_filter(on, dirs_only=True))

    def set_auto_refresh(self, on):
        self.fs.setOption(QFileSystemModel.DontWatchForChanges, not on)

    def selected_paths(self):
        return [self.fs.filePath(i) for i in self.selectionModel().selectedRows(0)]

    def drop_dir_at(self, pos):
        idx = self.indexAt(pos)
        return clean(self.fs.filePath(idx)) if idx.isValid() else None

    def reveal(self, path):
        self.fs.pin(path)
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
    if not prefix.startswith(".") and DOT_HIDDEN:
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


class PathCrumbs(QWidget):
    """Pfadanzeige: Klick auf einen Teil des Pfads wechselt in dieses Verzeichnis, Klick hinter den Pfad
    (oder Strg+L) macht ihn editierbar."""
    dirClicked = Signal(str)
    editRequested = Signal()
    PAD = 4

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path = ""
        self._active = False
        self._hover = -1
        self._pieces = []  # [(QRect, Text, Ziel oder None, ist Trenner)]
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setCursor(Qt.IBeamCursor)
        self.setToolTip(_("Klick auf einen Teil des Pfads: dorthin wechseln\n"
                        "Klick hinter den Pfad: Pfad bearbeiten (Strg+L)"))

    def _font(self):
        f = QFont(self.font())
        f.setBold(self._active)
        return f

    def sizeHint(self):
        return QSize(100, QFontMetrics(self._font()).height() + 2 * self.PAD + 2)

    minimumSizeHint = sizeHint

    @staticmethod
    def segments(path):
        """[(Anzeigetext, Zielpfad)] von der Wurzel bis zum Verzeichnis selbst."""
        if not path:
            return [(native(path), None)]
        out = []
        p = clean(path)
        while True:
            parent = clean(os.path.dirname(p))
            if not parent or parent == p:
                out.append((native(p), p))
                break
            out.append((os.path.basename(p), p))
            p = parent
        out.reverse()
        return out

    def set_path(self, path):
        self._path = path
        self._hover = -1
        self._relayout()
        self.update()

    def set_active(self, active):
        self._active = active
        self.updateGeometry()
        self._relayout()
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._relayout()

    def _relayout(self):
        fm = QFontMetrics(self._font())
        segs = self.segments(self._path)
        items = []  # (Text, Ziel, Trenner?)
        for i, (text, target) in enumerate(segs):
            if i and not items[-1][0].endswith(os.sep):
                items.append((os.sep, segs[i - 1][1], True))
            items.append((text, target, False))
        avail = self.width() - 2 * self.PAD
        widths = [fm.horizontalAdvance(t) for t, _p, _s in items]
        dropped = None
        # zu lang: vorne kürzen („…“ führt in das letzte ausgeblendete Verzeichnis)
        while len(items) > 1 and sum(widths) + fm.horizontalAdvance("…" + os.sep) > avail and sum(widths) > avail:
            t, target, sep = items.pop(0)
            widths.pop(0)
            if not sep:
                dropped = target
        if dropped is not None:
            if items and items[0][2]:
                items.pop(0)
                widths.pop(0)
            items.insert(0, (os.sep, dropped, True))
            widths.insert(0, fm.horizontalAdvance(os.sep))
            items.insert(0, ("…", dropped, False))
            widths.insert(0, fm.horizontalAdvance("…"))
        x = self.PAD
        self._pieces = []
        for (t, target, sep), w in zip(items, widths):
            self._pieces.append((QRect(x, 0, w, self.height()), t, target, sep))
            x += w

    def _piece_at(self, pos):
        for i, (r, _t, target, _sep) in enumerate(self._pieces):
            if r.left() <= pos.x() < r.right() + 1 and target is not None:
                return i
        return -1

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = self.palette()
        bg = pal.color(QPalette.Highlight if self._active else QPalette.Button)
        fg = pal.color(QPalette.HighlightedText if self._active else QPalette.ButtonText)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(self.rect()), 3, 3)
        font = self._font()
        for i, (r, t, _target, sep) in enumerate(self._pieces):
            f = QFont(font)
            if i == self._hover and not sep:
                f.setUnderline(True)
            p.setFont(f)
            p.setPen(fg)
            p.drawText(r, Qt.AlignLeft | Qt.AlignVCenter, t)

    def mouseMoveEvent(self, e):
        i = self._piece_at(e.position().toPoint())
        if i >= 0 and self._pieces[i][3]:
            i = -1  # Trenner: kein Unterstrich, aber klickbar wie der Teil davor
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.setCursor(Qt.PointingHandCursor if i >= 0 else Qt.IBeamCursor)
        if i != self._hover:
            self._hover = i
            self.update()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        if self._hover != -1:
            self._hover = -1
            self.update()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return super().mousePressEvent(e)
        i = self._piece_at(e.position().toPoint())
        if i >= 0:
            self.dirClicked.emit(self._pieces[i][2])
        else:
            self.editRequested.emit()


class PathBar(QStackedWidget):
    pathEntered = Signal(str)
    dirClicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path = ""
        self.label = PathCrumbs()
        self.label.editRequested.connect(self.start_edit)
        self.label.dirClicked.connect(self.dirClicked.emit)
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
        self.label.set_path(path)

    def set_active(self, active):
        self.label.set_active(active)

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


def volume_info(v) -> dict:
    """Angaben zum Aushängen: root, title, fstype, device, refusal (Grund, warum nicht – '' = erlaubt)."""
    root, t, dev = v.rootPath(), _fs_type(v), bytes(v.device()).decode(errors="replace")
    return dict(root=root, title=volume_title(v), fstype=t, device=dev, url="",
                refusal=mounts.refusal(root, t, dev), power_off=False,
                can_power_off=mounts.can_power_off(root, t, dev))


class DriveButton(QToolButton):
    """Zeigt das Dateisystem des aktuellen Verzeichnisses mit freiem Platz; Klick öffnet die Auswahl.
    Rechtsklick auf einen Eintrag (oder das Untermenü „Aushängen“) hängt Dateisysteme aus."""
    driveSelected = Signal(str)
    unmountRequested = Signal(object)  # volume_info() bzw. Netzlaufwerk mit url
    busyRequested = Signal(object)  # „Wer belegt es?“ – volume_info()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.setPopupMode(QToolButton.InstantPopup)
        self.setAutoRaise(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setStyleSheet("QToolButton { text-align: left; } QToolButton::menu-indicator { image: none; }")
        self.setToolTip(_("Laufwerke") if IS_WIN else _("Dateisysteme"))
        self._menu = QMenu(self)
        self._menu.aboutToShow.connect(self._fill)
        self._menu.installEventFilter(self)
        self._menu.setToolTipsVisible(True)
        self.setMenu(self._menu)
        self._root = None

    def set_path(self, path):
        if not path:  # Windows-Laufwerksübersicht
            self._root = None
            self.setIcon(QApplication.style().standardIcon(QStyle.SP_ComputerIcon))
            self.setText(_("Dieser PC"))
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
        self.setText(_("{title}:  {free} von {total} frei").format(title=volume_title(v), free=fmt_size(v.bytesAvailable()), total=fmt_size(v.bytesTotal())))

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
        removable = []  # (Symbol, Angaben) für das Untermenü „Aushängen“
        for v in mounted_volumes():
            total = v.bytesTotal()
            text = volume_title(v)
            if total:
                text += _("\t{free} frei von {total}").format(free=fmt_size(v.bytesAvailable()), total=fmt_size(total))
            a = m.addAction(volume_icon(v), text)
            self._mark_current(a, v.rootPath() == self._root)
            a.triggered.connect(lambda _c=False, r=v.rootPath(): self.driveSelected.emit(r))
            info = volume_info(v)
            a.setData(info)
            if not info["refusal"]:
                removable.append((volume_icon(v), info))
        net = remote.mounted() if remote.available() else []
        if net:
            m.addSeparator()
            m.addAction(_("Netzwerk")).setEnabled(False)  # Überschrift (addSection zeigt mit Stylesheet keinen Text)
            for root, title, url in net:
                a = m.addAction(net_icon(), title)
                self._mark_current(a, root == self._root)
                a.triggered.connect(lambda _c=False, r=root: self.driveSelected.emit(r))
                info = dict(root=root, title=title, fstype="", device="", url=url, refusal="", power_off=False,
                            can_power_off=False)
                a.setData(info)
                removable.append((net_icon(), info))
        if IS_WIN:
            m.addSeparator()
            m.addAction(QApplication.style().standardIcon(QStyle.SP_ComputerIcon), _("Dieser PC"),
                        lambda: self.driveSelected.emit(""))
        if not m.actions():
            m.addAction(_("(keine gefunden)")).setEnabled(False)
        if removable:
            m.addSeparator()
            sub = m.addMenu(_("Aushängen") if not IS_WIN else _("Trennen"))
            style_popup(sub)
            for icon, info in removable:
                sub.addAction(icon, info["title"], lambda i=info: self.unmountRequested.emit(i))
            off = [(icon, info) for icon, info in removable if info["can_power_off"]]
            if off:
                sub.addSeparator()
                for icon, info in off:
                    sub.addAction(icon, _("{title} – und Gerät ausschalten").format(title=info['title']),
                                  lambda i=info: self.unmountRequested.emit(dict(i, power_off=True)))

    def eventFilter(self, obj, ev):
        """Rechtsklick auf einen Eintrag im Menü: kleines Menü mit „Öffnen“ und „Aushängen“."""
        if obj is self._menu and ev.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease) \
                and ev.button() == Qt.RightButton:
            if ev.type() == QEvent.MouseButtonPress:
                a = self._menu.actionAt(ev.position().toPoint())
                info = a.data() if a else None
                if isinstance(info, dict):
                    self._entry_menu(info, ev.globalPosition().toPoint())
            return True  # sonst löst Qt den Eintrag beim Loslassen aus
        return super().eventFilter(obj, ev)

    def _entry_menu(self, info, pos):
        cm = QMenu(self._menu)
        style_popup(cm)
        cm.addAction(_("Öffnen"), lambda: (self._menu.close(), self.driveSelected.emit(info["root"])))

        def later(signal):  # erst das Laufwerksmenü schließen, dann handeln
            return lambda i: (self._menu.close(), signal.emit(i))
        add_mount_actions(cm, info, later(self.unmountRequested), later(self.busyRequested))
        run_modal(cm, pos)


def mount_info(path):
    """Angaben wie volume_info(), wenn path selbst ein Einhängepunkt aus der Laufwerksauswahl ist
    (Datenträger, FUSE, Netzlaufwerk), sonst None. Liest nur die Liste der Dateisysteme, greift nicht auf
    path zu – hängende Netzlaufwerke bremsen das Kontextmenü also nicht."""
    if not path:
        return None
    path = path.rstrip("/") or "/"
    for root, title, url in (remote.mounted() if remote.available() else []):
        if root.rstrip("/") == path:
            return dict(root=root, title=title, fstype="", device="", url=url, refusal="", power_off=False,
                        can_power_off=False)
    for v in mounted_volumes():
        if (v.rootPath().rstrip("/") or "/") == path:
            return volume_info(v)
    return None


def add_mount_actions(menu, info, on_unmount, on_busy):
    """Aushängen/Trennen (gesperrt mit Grund), „… und Gerät ausschalten“, „Wer belegt es?“ – für das
    Rechtsklick-Menü der Laufwerksauswahl und das Kontextmenü der Dateiliste."""
    if info["url"]:
        text, why = _("Trennen"), ""
    else:
        text, why = _("Aushängen"), info["refusal"]
    a = menu.addAction(text if not why else f"{text} – {why}", lambda: on_unmount(info))
    a.setEnabled(not why)
    if info.get("can_power_off"):
        menu.addAction(_("Aushängen und Gerät ausschalten"), lambda: on_unmount(dict(info, power_off=True)))
    if not IS_WIN and info["root"].rstrip("/"):  # unter / läuft immer alles
        menu.addAction(_("Wer belegt es? …"), lambda: on_busy(info))


def _box_icon(palette: QPalette, draw, states=((QIcon.Off, False),), fill=None) -> QIcon:
    """Symbol im abgerundeten Kästchen (Farben aus der Palette). draw(p, fg, bg) zeichnet den Inhalt
    in Koordinaten 0…16; je Zustand ist das Kästchen hohl oder (filled) gefüllt: in fill, sonst in der
    Markierungsfarbe."""
    icon = QIcon()
    for size in (16, 20, 24, 32, 48):
        for state, filled in states:
            pm = QPixmap(size, size)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(size / 16, size / 16)
            if filled:
                hl = QColor(fill) if fill else palette.color(QPalette.Highlight)
                p.setPen(QPen(hl, 1.2))
                p.setBrush(hl)
                fg, bg = hl, QColor("#ffffff") if fill else palette.color(QPalette.HighlightedText)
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


# Markierungsmodus: Warnfarbe für markierte Einträge und den Schalter (orange statt der üblichen
# Markierungsfarbe), damit man ihn nicht versehentlich eingeschaltet lässt
MARK_MODE_HIGHLIGHT = "#d35400"


def mark_mode_icon(palette: QPalette) -> QIcon:
    """Kästchen mit Mauszeiger: hohl = normale Auswahl, orange ausgefüllt = Markierungsmodus."""
    return _box_icon(palette, _draw_cursor, ((QIcon.Off, False), (QIcon.On, True)), fill=MARK_MODE_HIGHLIGHT)


def _draw_arrow(direction):
    """Gefülltes Dreieck nach links, rechts oder oben."""
    pts = {"left": ((10.5, 4.5), (5, 8), (10.5, 11.5)), "right": ((5.5, 4.5), (11, 8), (5.5, 11.5)),
           "up": ((4.5, 10.5), (8, 5), (11.5, 10.5))}[direction]

    def draw(p, fg, _bg):
        p.setPen(Qt.NoPen)
        p.setBrush(fg)
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
    return draw


def back_icon(palette: QPalette) -> QIcon:
    return _box_icon(palette, _draw_arrow("left"))


def fwd_icon(palette: QPalette) -> QIcon:
    return _box_icon(palette, _draw_arrow("right"))




def swap_icon(palette: QPalette, vertical=False) -> QIcon:
    """Zwei gegenläufige Pfeile (⇄, untereinander ⇅) für „Ansichten tauschen“."""
    icon = QIcon()
    for size in (16, 22, 24, 32, 48):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(size / 16, size / 16)
        if vertical:  # um 90° gedreht
            p.translate(16, 0)
            p.rotate(90)
        fg = palette.color(QPalette.WindowText)
        p.setPen(QPen(fg, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(QPointF(2.5, 5), QPointF(12, 5))
        p.drawLine(QPointF(13.5, 11), QPointF(4, 11))
        p.setPen(Qt.NoPen)
        p.setBrush(fg)
        p.drawPolygon(QPolygonF([QPointF(14, 5), QPointF(10.5, 2), QPointF(10.5, 8)]))
        p.drawPolygon(QPolygonF([QPointF(2, 11), QPointF(5.5, 8), QPointF(5.5, 14)]))
        p.end()
        icon.addPixmap(pm)
    return icon


def eye_icon(palette: QPalette) -> QIcon:
    """Auge für „Versteckte anzeigen“: offen (Zustand On, Knopf eingedrückt) = versteckte Dateien sichtbar,
    durchgestrichen (Off) = ausgeblendet. Selbst gezeichnet, damit es überall gleich aussieht."""
    icon = QIcon()
    fg = palette.color(QPalette.WindowText)
    for size in (16, 22, 24, 32, 48):
        for shown in (False, True):
            pm = QPixmap(size, size)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(size / 24, size / 24)
            p.setPen(QPen(fg, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            lid = QPainterPath()
            lid.moveTo(2, 12)
            lid.quadTo(12, 2, 22, 12)
            lid.quadTo(12, 22, 2, 12)
            p.drawPath(lid)
            p.setBrush(fg if shown else Qt.NoBrush)
            p.drawEllipse(QPointF(12, 12), 3.5, 3.5)
            if not shown:
                p.setPen(QPen(fg, 1.9, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(4, 20), QPointF(20, 4))
            p.end()
            icon.addPixmap(pm, QIcon.Normal, QIcon.On if shown else QIcon.Off)
    return icon


def up_icon(palette: QPalette) -> QIcon:
    """Kästchen mit ▲: eine Ebene höher (über den Dateilisten und in der Werkzeugleiste)."""
    return _box_icon(palette, _draw_arrow("up"))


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
PERM_COL, OWNER_COL, GROUP_COL = 5, 6, 7  # nur in der Darstellung „Lang“ (wie ls -l)
COLS = 8
# Darstellungen: Schlüssel → Bezeichnung
VIEW_MODES = {"full": _("Details"), "long": _("Lang"), "brief": _("Kurz"), "tiles": _("Kacheln")}


@lru_cache(maxsize=256)
def _user_name(uid):
    try:
        import pwd
        return pwd.getpwuid(uid).pw_name
    except (ImportError, KeyError):
        return str(uid)


@lru_cache(maxsize=256)
def _group_name(gid):
    try:
        import grp
        return grp.getgrgid(gid).gr_name
    except (ImportError, KeyError):
        return str(gid)


_WIN_ATTRS = (("R", 0x1), ("H", 0x2), ("S", 0x4), ("A", 0x20), ("C", 0x800), ("E", 0x4000))


def long_info(path):
    """(Rechte bzw. Attribute, Eigentümer, Gruppe) für die Darstellung „Lang“."""
    try:
        st = os.lstat(path)
    except OSError:
        return "", "", ""
    if IS_WIN:
        attrs = getattr(st, "st_file_attributes", 0)
        text = "".join(c if attrs & bit else "-" for c, bit in _WIN_ATTRS)
        return text, QFileInfo(path).owner(), ""
    return stat.filemode(st.st_mode), _user_name(st.st_uid), _group_name(st.st_gid)
TYPE_COL = 2
WARN_COLOR = "#d08000"
BROKEN_COLOR = "#e03c3c"  # symbolischer Link, dessen Ziel nicht (mehr) existiert
BROKEN_TYPE = _("Symbolischer Link auf gelöschte Datei")
LINK_MARK = "→ "  # vor dem Typ: Links sehen sonst aus wie das, worauf sie zeigen


class DescFileModel(QFileSystemModel):
    """QFileSystemModel mit einer zusätzlichen Spalte „Beschreibung“ (siehe descriptions.py).

    Gelesen wird nur für tatsächlich angezeigte Zeilen und nur, solange die Spalte eingeblendet ist; der
    Tooltip über dem Namen zeigt eine Beschreibung immer. Nach der Spalte lässt sich nicht sortieren – die
    Sortierung macht QFileSystemModel intern."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.show_desc = False
        self._desc = {}
        # Größe und Datum formatiert QFileSystemModel in der Systemsprache; weicht die gewählte Sprache
        # davon ab (QLocale.setDefault beim Start), formatieren wir selbst
        self._own_locale = QLocale().name() != QLocale.system().name()

    def columnCount(self, parent=QModelIndex()):
        # wird sehr oft aufgerufen (große Ordner): ohne Umweg über die Basisklasse, die immer 4 liefert
        return 0 if parent.column() > 0 else COLS

    HEADERS = {DESC_COL: _("Beschreibung"), PERM_COL: _("Attribute") if IS_WIN else _("Rechte"), OWNER_COL: _("Eigentümer"),
               GROUP_COL: _("Gruppe")}

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if section in self.HEADERS and orientation == Qt.Horizontal:
            return self.HEADERS[section] if role == Qt.DisplayRole else None
        return super().headerData(section, orientation, role)

    def description(self, index):
        path = self.filePath(index.siblingAtColumn(0))
        if path not in self._desc:
            self._desc[path] = descriptions.get(path)
        return self._desc[path]

    def data(self, index, role=Qt.DisplayRole):
        if index.column() > DESC_COL:
            if role == Qt.DisplayRole:
                return long_info(self.filePath(index.siblingAtColumn(0)))[index.column() - PERM_COL] or None
            if role == Qt.FontRole and index.column() == PERM_COL:
                return QFont("monospace")
            if role == Qt.ToolTipRole and index.column() == PERM_COL and IS_WIN:
                return _("R schreibgeschützt, H versteckt, S System, A Archiv, C komprimiert, E verschlüsselt")
            if role == Qt.ForegroundRole and self.is_broken_link(index):
                return QColor(BROKEN_COLOR)
            return None
        if role in (Qt.DisplayRole, Qt.ToolTipRole, Qt.ForegroundRole) and index.column() <= 3 \
                and self.is_broken_link(index):
            # Link ins Leere: rot, ohne Größe (Qt zeigt sonst -1), eigener Typ, Ziel im Tooltip
            if role == Qt.ForegroundRole:
                return QColor(BROKEN_COLOR)
            if role == Qt.ToolTipRole:
                target = self.fileInfo(index.siblingAtColumn(0)).symLinkTarget()
                return f"{self.fileName(index)}\n{BROKEN_TYPE}\n" + _("Ziel: {target}").format(target=native(target) if target else '?')
            if index.column() == 1:
                return None
            if index.column() == TYPE_COL:
                return LINK_MARK + BROKEN_TYPE
            if index.column() == 3:  # Qt kennt kein Datum (Ziel fehlt): das des Links selbst
                try:
                    t = os.lstat(self.filePath(index.siblingAtColumn(0))).st_mtime
                except OSError:
                    return None
                return QLocale().toString(QDateTime.fromSecsSinceEpoch(int(t)), QLocale.ShortFormat)
        if self._own_locale and role == Qt.DisplayRole and index.column() in (1, 3):
            info = self.fileInfo(index.siblingAtColumn(0))
            if index.column() == 3:
                return QLocale().toString(info.lastModified(), QLocale.ShortFormat)
            if info.isFile():
                return QLocale().formattedDataSize(info.size())
        if index.column() == DESC_COL:
            if role in (Qt.DisplayRole, Qt.ToolTipRole) and self.show_desc:
                return self.description(index) or None
            return None
        if index.column() == TYPE_COL and role in (Qt.DisplayRole, Qt.ToolTipRole, Qt.ForegroundRole):
            info = self.fileInfo(index.siblingAtColumn(0))
            link = info.isSymLink() or info.isJunction()
            if role == Qt.DisplayRole:
                text = self._type_text(index, info)
                return LINK_MARK + text if link and text else text
            ft = self.file_type(index)
            if role == Qt.ToolTipRole:
                tip = ""
                if ft is not None:
                    w = ft.warning(self.filePath(index))
                    src = {"content": _("aus dem Inhalt"), "refined": _("aus dem Inhalt, verfeinert durch die Endung"),
                           "extension": _("nur aus der Endung (Inhalt unbekannt)")}[ft.source]
                    tip = _("{comment} ({name}) – ermittelt {src}").format(comment=ft.comment(), name=ft.mime.name(), src=src) + (f"\n\n⚠ {w}" if w else "")
                if link:
                    target = info.symLinkTarget() or info.junctionTarget()
                    tip = _("Symbolischer Link auf {target}").format(target=native(target) if target else '?') + (f"\n{tip}" if tip else "")
                return tip or None
            if role == Qt.ForegroundRole and ft is not None and (ft.mismatch or ft.executes):
                return QColor(WARN_COLOR)
            if ft is not None:
                return None
        if role == Qt.ToolTipRole and index.column() == 0:
            d = self.description(index)
            ft = self.file_type(index)
            w = ft.warning(self.filePath(index)) if ft is not None else ""
            tip = "\n".join(t for t in (d, f"⚠ {w}" if w else "") if t)
            if tip:
                return f"{self.fileName(index)}\n{tip}"
        return super().data(index, role)

    def _type_text(self, index, info):
        """Inhalt der Spalte Typ ohne Link-Pfeil. Qt sagt unter Windows Englisch („File Folder“, „Drive“),
        sonst „Ordner“."""
        if IS_WIN and info.isRoot():
            return _("Laufwerk")
        if info.isDir():
            return _("Verzeichnis")
        ft = self.file_type(index)
        if ft is not None:
            return ft.label(self.filePath(index))
        return super().data(index, Qt.DisplayRole)

    def is_broken_link(self, index):
        """Symbolischer Link, dessen Ziel nicht existiert (gelöscht, verschoben, nicht eingehängt)."""
        info = self.fileInfo(index.siblingAtColumn(0))
        # isSymLink() kommt aus Qts Zwischenspeicher; ob das Ziel fehlt, prüft Python (Qts exists() verhält
        # sich unter Windows bei Links anders) – nur für Links, also kaum zusätzliche Zugriffe
        return info.isSymLink() and not os.path.exists(info.absoluteFilePath())

    def file_type(self, index):
        """Typ aus dem Inhalt (filetype.py) – nur für Dateien; Verzeichnisse siehe data()."""
        info = self.fileInfo(index.siblingAtColumn(0))
        if not info.isFile():
            return None
        return filetype.detect(info.absoluteFilePath())

    def sort(self, column, order=Qt.AscendingOrder):
        """Die angezeigte Reihenfolge macht der FileProxy darüber. Ganz weglassen darf man das Sortieren hier
        aber nicht: QFileSystemModel baut erst dabei die Liste der sichtbaren Einträge neu auf – nach
        setFilter (versteckte Dateien ein/aus) blieb sie sonst unverändert. Spalte 0 ist die günstigste."""
        super().sort(0, Qt.AscendingOrder)

    def refresh_descriptions(self, paths=None):
        """Nach dem Bearbeiten: Zwischenspeicher leeren und neu anzeigen lassen."""
        if paths is None:
            self._desc.clear()
        hidden_ok = bool(self.filter() & QDir.Hidden)
        for p in paths or []:
            self._desc.pop(p, None)
            if not hidden_ok and is_hidden(p):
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
    historyChanged = Signal()  # Zurück/Vor möglich oder nicht
    # von der jeweils sichtbaren Ansicht weitergereicht
    dropRequested = Signal(list, str, bool)
    switchRequested = Signal()
    menuRequested = Signal(QPoint)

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
        self._reselect = None  # zuletzt markierte Namen (select_names), siehe _select_list
        self.show_hidden = show_hidden
        self.auto_refresh = auto_refresh
        self.view_mode = "full"
        self.icon_size, self.tile_icon_size = 16, 48

        self.drive = DriveButton()
        self.drive.driveSelected.connect(self._on_drive_selected)
        self.bar = PathBar()
        self.bar.pathEntered.connect(self._on_path_entered)
        self.bar.dirClicked.connect(self._on_crumb)
        # Details/Lang: Liste mit Spalten; Kurz/Kacheln: QListView – beide am selben Modell und mit derselben
        # Auswahl, self.view ist die gerade sichtbare
        self.tree_view = FileView(self)
        self.list_view = FileListView(self)
        self.view = self.tree_view
        self.stack = QStackedWidget()
        for v in (self.tree_view, self.list_view):
            self.stack.addWidget(v)
            v.openRequested.connect(self._open_index)
            v.upRequested.connect(self.go_up)
            v.setVerticalScrollBar(DragScrollBar(Qt.Vertical, v))  # langsam ziehen: zeilenweise
            v.focused.connect(lambda: self.activated.emit(self))
            v.dropRequested.connect(self.dropRequested.emit)
            v.switchPanel.connect(self.switchRequested.emit)
            v.customContextMenuRequested.connect(self.menuRequested.emit)
        self._install_model()
        self.tree_view.sortByColumn(0, Qt.AscendingOrder)
        hdr = self.tree_view.header()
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
        for c, w in ((PERM_COL, 100), (OWNER_COL, 90), (GROUP_COL, 90)):
            hdr.resizeSection(c, w)
        self._apply_columns()

        # Verlaufs-Knopf rechts neben der Pfadzeile (Menü wird vom Hauptfenster gefüllt)
        self.hist_menu = QMenu(self)
        self.hist_btn = QToolButton(text="▾", toolTip=_("Zuletzt besuchte Verzeichnisse"))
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
        self.back_btn = BoxButton(back_icon, "")
        self.back_btn.clicked.connect(lambda: (self.back(), self.view.setFocus()))
        self.fwd_btn = BoxButton(fwd_icon, "")
        self.fwd_btn.clicked.connect(lambda: (self.forward(), self.view.setFocus()))
        self.up_btn = BoxButton(up_icon, _("Eine Ebene höher (Alt+↑, Rücktaste)"))
        self.up_btn.clicked.connect(self._up_clicked)
        self.mark_btn = MarkButton(
            mark_mode_icon, _("<b>Markierungsmodus</b><br>Ein Klick markiert einen Eintrag oder hebt die Markierung "
            "auf, ohne andere Markierungen zu ändern. Shift+Klick markiert einen Bereich dazu, die Leertaste den "
            "Eintrag unter dem Cursor.<br>Strg+Klick auf diesen Knopf (bei eingeschaltetem Modus): alle "
            "Markierungen löschen.<br><br><b>Achtung, gefährlich!</b> Leicht hat man nicht alle markierten "
            "Dateien im Blick und löscht oder verschiebt etwas, das man gar nicht will. Am besten immer die "
            "Anzahl der selektierten Dateien vergleichen. Immer sofort wieder ausschalten, wenn der "
            "Markierungsmodus nicht mehr benötigt wird!"), checkable=True)
        self.mark_btn.toggled.connect(self.set_mark_mode)
        self.mark_btn.ctrlClicked.connect(self.clear_marks)
        drive_row = QHBoxLayout()
        drive_row.setContentsMargins(0, 0, 0, 0)
        drive_row.setSpacing(2)
        drive_row.addWidget(self.drive, 1)
        drive_row.addWidget(self.back_btn)
        drive_row.addWidget(self.fwd_btn)
        drive_row.addWidget(self.up_btn)
        drive_row.addWidget(self.mark_btn)
        lay.addLayout(drive_row)
        lay.addLayout(top)
        lay.addWidget(self.stack, 1)

    def _install_model(self):
        """(Neues) Dateisystem-Modell an die Ansicht hängen. Wird auch zum vollständigen
        Neueinlesen benutzt – ohne Überwachung erkennt QFileSystemModel keine Änderungen."""
        old = getattr(self, "model", None)
        m = DescFileModel()
        m.show_desc = self.show_desc
        m.setReadOnly(True)
        m.setOption(QFileSystemModel.DontWatchForChanges, not self.auto_refresh)
        m.setFilter(base_filter(self.show_hidden))
        m.directoryLoaded.connect(self._on_loaded)
        src = m
        m = wrap_model(src, self.show_hidden)
        m.setParent(self)
        m.rowsInserted.connect(lambda *_: self._status_soon(rows=True))
        m.rowsRemoved.connect(lambda *_: self._status_soon(rows=True))
        if m.filtering:  # Filter neu angewandt (versteckt ein/aus): Zahlen in der Statuszeile neu
            m.layoutChanged.connect(lambda *_: self._status_soon(rows=True))
        self.model = m
        tv, lv = self.tree_view, self.list_view
        hdr = tv.header()
        state = hdr.saveState() if old is not None else None  # Spaltenbreiten, Sortierung
        old_sel = tv.selectionModel()
        # Wurzel (angezeigtes Verzeichnis) des alten Modells vorher lösen: sonst reicht Qt beim Modellwechsel
        # deren Index an das neue Modell weiter („QSortFilterProxyModel: index from wrong model passed to
        # mapToSource“). set_path() setzt die Wurzel danach im neuen Modell.
        for v in (tv, lv):
            v.setRootIndex(QModelIndex())
        tv.setModel(m)
        lv.setModel(m)
        own = lv.selectionModel()
        lv.setSelectionModel(tv.selectionModel())  # eine Auswahl für beide Ansichten
        own.deleteLater()
        if old is not None:
            hdr.restoreState(state)
            tv.sortByColumn(hdr.sortIndicatorSection(), hdr.sortIndicatorOrder())
            old.deleteLater()
            if old_sel is not None:
                old_sel.deleteLater()
        tv.selectionModel().selectionChanged.connect(lambda *_: self._status_soon())
        self._counts = None
        self._apply_columns()
        if old is None:
            hdr.resizeSection(DESC_COL, 260)
            self._sort_guard = (0, Qt.AscendingOrder)
            hdr.sortIndicatorChanged.connect(self._sort_changed)

    def _sort_changed(self, section, order):
        """Nach Beschreibung, Rechten, Eigentümer, Gruppe lässt sich nicht sortieren: Anzeige auf die bisherige
        Sortierung zurück."""
        hdr = self.tree_view.header()
        if section >= DESC_COL:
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
        self._apply_columns()
        self.model.refresh_descriptions()
        self.view.viewport().update()
        if on:
            self.fit_desc_column()
        if fit:
            QTimer.singleShot(0, self.fit_name_column)

    def _apply_columns(self):
        """Sichtbare Spalten je Darstellung: Details mit Typ, Lang mit Rechten/Eigentümer/Gruppe
        (unter Windows Attribute/Eigentümer); Beschreibung nach Ansicht-Einstellung."""
        hdr = self.tree_view.header()
        long = self.view_mode == "long"
        shown = {0, 1, 3}
        shown |= {PERM_COL, OWNER_COL} | (set() if IS_WIN else {GROUP_COL}) if long else {TYPE_COL}
        if self.show_desc:
            shown.add(DESC_COL)
        for c in range(1, COLS):
            hdr.setSectionHidden(c, c not in shown)
        for c in (DESC_COL, PERM_COL, OWNER_COL, GROUP_COL):
            if c in shown and hdr.sectionSize(c) < 40:
                hdr.resizeSection(c, 260 if c == DESC_COL else 90)

    # -- Darstellung --------------------------------------------------------
    def set_view_mode(self, mode):
        """Details (Standard), Lang, Kurz oder Kacheln. Auswahl, Cursor und Fokus bleiben erhalten."""
        if mode not in VIEW_MODES:
            mode = "full"
        had_focus = self.view.hasFocus()
        self.view_mode = mode
        new = self.tree_view if mode in ("full", "long") else self.list_view
        if new is self.list_view:
            new.set_mode(mode)
            self._apply_icon_sizes()
            if mode == "brief":
                self._fit_brief()
        else:
            self._apply_columns()
        self.view = new
        self.stack.setCurrentWidget(new)
        cur = new.currentIndex()
        if cur.isValid():
            QTimer.singleShot(0, lambda: new.scrollTo(new.currentIndex()))
        if had_focus:
            new.setFocus()
        if mode in ("full", "long"):
            QTimer.singleShot(0, self.fit_name_column)

    def set_look(self, font=None, icon_size=16, tile_icon_size=48):
        """Schrift (None = Standard) und Symbolgrößen der Dateilisten."""
        old_h = self.tree_view.fontMetrics().height()
        self.icon_size, self.tile_icon_size = icon_size, tile_icon_size
        for v in (self.tree_view, self.list_view):
            v.setFont(font if font is not None else QFont())
        self.tree_view.setIconSize(QSize(icon_size, icon_size))
        new_h = self.tree_view.fontMetrics().height()
        if new_h != old_h and self.path is not None:
            # andere Schriftgröße: Spaltenbreiten im selben Verhältnis mitwachsen bzw. schrumpfen lassen
            hdr = self.tree_view.header()
            for c in range(COLS):
                hdr.resizeSection(c, max(40, round(hdr.sectionSize(c) * new_h / old_h)))
        self._apply_icon_sizes()
        if self.view_mode == "brief":
            self._fit_brief()

    def _apply_icon_sizes(self):
        n = self.tile_icon_size if self.view_mode == "tiles" else self.icon_size
        self.list_view.setIconSize(QSize(n, n))
        self.list_view.doItemsLayout()

    def _fit_brief(self):
        """Kurz: Spaltenbreite nach dem längsten Namen (höchstens 60 Zeichen), damit nichts abgeschnitten wird."""
        if self.view_mode != "brief":
            return
        fm = QFontMetrics(self.list_view.font())
        root = self.list_view.rootIndex()
        m = self.model
        widest = fm.averageCharWidth() * 12
        limit = fm.averageCharWidth() * 60
        deadline = time.monotonic() + 0.2
        for r in range(m.rowCount(root)):
            widest = max(widest, fm.horizontalAdvance(m.fileName(m.index(r, 0, root))))
            if widest >= limit or (not r % 500 and time.monotonic() > deadline):
                break
        width = min(widest, limit) + self.icon_size + 20
        if width != self.list_view.brief.width:
            self.list_view.brief.width = width
            self.list_view.doItemsLayout()

    def fit_desc_column(self):
        """Spalte „Beschreibung“ so breit wie die längste Beschreibung im Ordner (mindestens 120 Pixel) –
        ist das breiter als die Ansicht, erscheint unten der Rollbalken statt abgeschnittenem Text."""
        if not self.show_desc:
            return
        root = self.view.rootIndex()
        fm = self.tree_view.fontMetrics()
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
        header_w = self.tree_view.header().sectionSizeFromContents(DESC_COL).width()
        self.tree_view.header().resizeSection(DESC_COL, max(120, header_w, widest + 24))

    def fit_name_column(self):
        """Namensspalte so breit machen, dass die Spalten die Ansicht genau füllen."""
        hdr = self.tree_view.header()
        others = sum(hdr.sectionSize(c) for c in range(1, hdr.count()) if not hdr.isSectionHidden(c))
        hdr.resizeSection(0, max(150, self.tree_view.viewport().width() - others))

    def header_state(self):
        return self.tree_view.header().saveState()

    def restore_header(self, state):
        hdr = self.tree_view.header()
        if state and hdr.restoreState(state):
            for c in range(hdr.count()):  # ältere Zustände hatten "Name" auf Stretch
                hdr.setSectionResizeMode(c, QHeaderView.Interactive)
            hdr.setStretchLastSection(False)
            if hdr.sortIndicatorSection() >= DESC_COL:
                hdr.setSortIndicator(0, Qt.AscendingOrder)
            self._sort_guard = (hdr.sortIndicatorSection(), hdr.sortIndicatorOrder())
            self.tree_view.sortByColumn(hdr.sortIndicatorSection(), hdr.sortIndicatorOrder())
            self._apply_columns()  # sichtbare Spalten bestimmt die Darstellung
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
        """Markierungsmodus ein/aus. Im Modus sind markierte Einträge orange hinterlegt statt in der üblichen
        (blauen) Markierungsfarbe. Beim Ausschalten mit bestehenden Markierungen wird gefragt, ob sie
        aufgehoben werden sollen; sonst bleiben sie erhalten und sind danach wieder blau."""
        if not on and self.mark_mode and self.view.selectionModel().hasSelection():
            if QMessageBox.question(
                    self, _("Markierungsmodus"),
                    _("Markierungsmodus ausschalten: Sollen die bestehenden Markierungen aufgehoben werden?"),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) == QMessageBox.Yes:
                self.clear_marks()
        self.tree_view.mark_mode = self.list_view.mark_mode = on
        for v in (self.tree_view, self.list_view):
            if on:
                pal = v.palette()
                pal.setColor(QPalette.Highlight, QColor(MARK_MODE_HIGHLIGHT))
                pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
                v.setPalette(pal)
            else:
                v.setPalette(QPalette())  # wieder alles von der Anwendung (auch nach Wechsel des Erscheinungsbilds)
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
        self._reselect = None
        self.model.pin(path)
        self.model.setRootPath(path)
        root = self.model.index(path) if path else QModelIndex()
        self.tree_view.setRootIndex(root)
        self.list_view.setRootIndex(root)
        self.view.clearSelection()
        self.bar.set_path(path)
        self.drive.set_path(path)
        self.up_btn.setEnabled(bool(path) and (IS_WIN or clean(os.path.dirname(path)) != path))
        self._update_history_buttons()
        self._select_after_load = select
        QTimer.singleShot(0, self._apply_selection)
        self.pathChanged.emit(path)
        self._counts = None
        self.statusChanged.emit()
        return True

    def _on_crumb(self, path):
        """Klick auf einen Teil der Pfadanzeige: dorthin wechseln, der bisherige Ordner wird markiert."""
        cur = self.path
        if path != cur:
            sub = None
            if cur and cur.startswith(path.rstrip("/") + "/"):
                sub = cur[len(path.rstrip("/")) + 1:].split("/")[0]
            self.set_path(path, select=sub)
        self.view.setFocus()  # macht diese Ansicht zur aktiven

    def add_view_action(self, action):
        """Tastenkürzel, die nur gelten, wenn eine Dateiansicht den Fokus hat (beide Darstellungsarten)."""
        self.tree_view.addAction(action)
        self.list_view.addAction(action)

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
            QMessageBox.warning(self, _("Pfad nicht gefunden"), _("„{text}“ existiert nicht.").format(text=text))
        self.view.setFocus()

    def _on_loaded(self, loaded):
        # Pfadtext oder Modell-Eintrag vergleichen: unter Windows meldet Qt den Langnamen, auch wenn der Pfad
        # mit Kurznamen (RUNNER~1) oder anderer Groß-/Kleinschreibung geöffnet wurde
        if self.path is not None and (clean(loaded) == self.path
                                      or (self.path and self.model.index(loaded) == self.view.rootIndex())):
            hdr = self.tree_view.header()
            self.model.sort(hdr.sortIndicatorSection(), hdr.sortIndicatorOrder())
            self.fit_desc_column()
            self._fit_brief()
            if self._reselect and self._select_after_load is None:
                names, self._reselect = self._reselect, None
                self._select_list(names)
                self._reselect = None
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
        # Wird das Verzeichnis gerade eingelesen, kann Qt beim Einsortieren weiterer Einträge eine Markierung
        # verlieren (sortierender Proxy) – nach dem Einlesen (_on_loaded) deshalb noch einmal setzen
        self._reselect = list(names)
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

    def history_tip(self, forward):
        """Tooltip für Zurück/Vor mit dem Zielverzeichnis."""
        stack = self._fwd if forward else self._back
        word, key = (_("Vor"), "Alt+→") if forward else (_("Zurück"), "Alt+←")
        if not stack:
            return (_("{word} ({key}) – kein späteres Verzeichnis") if forward else
                    _("{word} ({key}) – kein vorheriges Verzeichnis")).format(word=word, key=key)
        return _("{word} zu {path} ({key})").format(word=word, path=native(stack[-1]), key=key)

    def _update_history_buttons(self):
        self.back_btn.setEnabled(bool(self._back))
        self.fwd_btn.setEnabled(bool(self._fwd))
        self.back_btn.setToolTip(self.history_tip(False))
        self.fwd_btn.setToolTip(self.history_tip(True))
        self.historyChanged.emit()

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
        if self.model.filtering:
            self.model.refilter(on)
        else:
            self.model.setFilter(base_filter(on))
        self._status_soon(rows=True)

    def refilter(self):
        """Nach geänderter Einstellung „Punkt-Dateien sind versteckt“."""
        if self.model.filtering:
            self.model.refilter()
        self._status_soon(rows=True)

    def set_active(self, on):
        self.bar.set_active(on)

    def selected_paths(self):
        return self.view.selected_paths()

    def current_path(self):
        idx = self.view.currentIndex()
        return self.model.filePath(idx) if idx.isValid() else None

    def displayed_files(self):
        """Dateien (ohne Ordner) in der angezeigten Reihenfolge."""
        root = self.view.rootIndex()
        m = self.model
        out = []
        for r in range(m.rowCount(root)):
            i = m.index(r, 0, root)
            if not m.isDir(i):
                out.append(m.filePath(i))
        return out

    def marked_files(self):
        """Markierte Dateien (ohne Ordner) in der angezeigten Reihenfolge."""
        rows = sorted(self.view.selectionModel().selectedRows(0), key=lambda i: i.row())
        return [self.model.filePath(i) for i in rows if not self.model.isDir(i)]

    def is_hidden_now(self, path):
        """Versteckt (Punkt am Anfang bzw. Windows-Attribut), während versteckte Dateien ausgeblendet sind."""
        return not self.show_hidden and is_hidden(path)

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
            src, to_src = m.source(), m.mapToSource  # ohne den Umweg über FileProxy.__getattr__
            dirs = sum(1 for r in range(n) if src.isDir(to_src(m.index(r, 0, root))))
            self._counts = (dirs, n - dirs)
        dirs, files = self._counts
        sel = self.view.selectionModel().selectedRows(0)
        text = f"{n_dirs(dirs)}, {n_files(files)}"
        if sel:
            size = sum(max(0, self.model.size(i)) for i in sel if not self.model.isDir(i))
            text += _(" — {n} ausgewählt ({size})").format(n=len(sel), size=human_size(size))
        return text


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024

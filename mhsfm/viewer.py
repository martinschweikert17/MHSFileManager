"""Interner Viewer (F3): Text, Hex und Bilder.

Tasten: 1 = Text, 2 = Hex, 3 = Bild, W = Zeilenumbruch, Strg+F = Suchen,
F3 / Shift+F3 = weitersuchen, → / ↓ / Leertaste / N / Alt+→ = nächste, ← / ↑ / Rücktaste / P / Alt+← =
vorige Datei in der Reihenfolge der
Dateiliste – sind dort mehrere Dateien markiert, nur durch die markierten,
+ / - / 0 = Zoom bzw. Bild einpassen, Esc = schließen.
"""
import codecs
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QFontDatabase, QImageReader, QKeySequence, QPixmap, QTextCursor, QTextDocument
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPlainTextEdit,
                               QScrollArea, QStackedWidget, QToolBar, QToolButton, QVBoxLayout, QWidget)
from .i18n import _

TEXT_LIMIT = 32 * 1024 * 1024   # Text: höchstens so viel lesen
HEX_LIMIT = 2 * 1024 * 1024     # Hex: höchstens so viel anzeigen
IMAGE_EXT = {bytes(f).decode().lower() for f in QImageReader.supportedImageFormats()}


def human(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024


def decode(data: bytes, truncated=False):
    """Liefert (text, kodierung)."""
    for bom, enc in ((codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF16_LE, "utf-16"),
                     (codecs.BOM_UTF16_BE, "utf-16")):
        if data.startswith(bom):
            return data.decode(enc, "replace"), enc.upper()
    try:
        return data.decode("utf-8"), "UTF-8"
    except UnicodeDecodeError as e:
        if truncated and e.start >= len(data) - 3:  # nur am abgeschnittenen Ende kaputt
            return data[:e.start].decode("utf-8"), "UTF-8"
    return data.decode("cp1252", "replace"), "Windows-1252"


def hexdump(data: bytes) -> str:
    lines = []
    for off in range(0, len(data), 16):
        chunk = data[off:off + 16]
        hx = " ".join(f"{b:02x}" for b in chunk)
        hx = hx[:23] + " " + hx[23:] if len(chunk) > 8 else hx
        txt = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{off:08x}  {hx:<48}  {txt}")
    return "\n".join(lines)


def looks_binary(data: bytes) -> bool:
    sample = data[:8192]
    if not sample:
        return False
    if b"\0" in sample and not (sample.startswith(codecs.BOM_UTF16_LE) or sample.startswith(codecs.BOM_UTF16_BE)):
        return True
    ctrl = sum(1 for b in sample if b < 32 and b not in (9, 10, 12, 13, 27))
    return ctrl / len(sample) > 0.1


class ImageView(QScrollArea):
    def __init__(self):
        super().__init__()
        self.label = QLabel(alignment=Qt.AlignCenter)
        self.setWidget(self.label)
        self.setWidgetResizable(True)
        self.setAlignment(Qt.AlignCenter)
        self.pix = QPixmap()
        self.zoom = None  # None = einpassen

    def set_pixmap(self, pix):
        self.pix, self.zoom = pix, None
        self._update()

    def set_zoom(self, z):
        self.zoom = z
        self._update()

    def _update(self):
        if self.pix.isNull():
            self.label.clear()
            return
        if self.zoom is None:
            area = self.viewport().size()
            if self.pix.width() <= area.width() and self.pix.height() <= area.height():
                p = self.pix
            else:
                p = self.pix.scaled(area, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        else:
            p = self.pix.scaled(self.pix.size() * self.zoom, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.label.setPixmap(p)

    def current_zoom(self):
        if self.zoom is not None:
            return self.zoom
        lp = self.label.pixmap()
        return lp.width() / self.pix.width() if lp and not self.pix.isNull() and self.pix.width() else 1.0

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.zoom is None:
            self._update()


class Viewer(QMainWindow):
    def __init__(self, path, parent=None, history=None, files=None, marked=None):
        """files: Dateien in der Reihenfolge der Dateiliste (None: Verzeichnis alphabetisch);
        marked: markierte Dateien – sind es mindestens zwei, blättert der Viewer nur durch diese."""
        super().__init__(parent, Qt.Window)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.history = history
        self.files = list(files) if files else None
        self.marked = list(marked) if marked and len(marked) >= 2 else None
        self.resize(1000, 750)
        self.path = None
        self.data = b""
        self.mode = "text"

        mono = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        self.text = QPlainTextEdit(readOnly=True)
        self.text.setFont(mono)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.image = ImageView()
        self.stack = QStackedWidget()
        self.stack.addWidget(self.text)
        self.stack.addWidget(self.image)

        # Suchleiste
        self.find_edit = QLineEdit(placeholderText=_("Suchen …"))
        self.find_edit.returnPressed.connect(lambda: self.find(False))
        self.find_case = QCheckBox(_("Groß/klein"))
        self.find_info = QLabel()
        close_btn = QToolButton(text="✕")
        close_btn.clicked.connect(self._hide_find)
        fb = QHBoxLayout()
        fb.setContentsMargins(2, 2, 2, 2)
        fb.addWidget(QLabel(_("Suchen:")))
        fb.addWidget(self.find_edit, 1)
        for text, back in (("▲", True), ("▼", False)):
            b = QToolButton(text=text)
            b.clicked.connect(lambda _c=False, back=back: self.find(back))
            fb.addWidget(b)
        fb.addWidget(self.find_case)
        fb.addWidget(self.find_info)
        fb.addWidget(close_btn)
        self.find_bar = QWidget()
        self.find_bar.setLayout(fb)
        self.find_bar.hide()

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.stack, 1)
        lay.addWidget(self.find_bar)
        self.setCentralWidget(central)
        self.info = QLabel()
        self.statusBar().addWidget(self.info, 1)
        self._build_menu()
        self.load(path)

    # -- Menü / Tasten ----------------------------------------------------
    def _act(self, menu, text, slot, keys=(), checkable=False):
        a = QAction(text, self, checkable=checkable)
        a.setShortcuts([QKeySequence(k) for k in keys])
        a.triggered.connect(slot)
        menu.addAction(a)
        self.addAction(a)
        return a

    def _build_menu(self):
        mb = self.menuBar()
        m = mb.addMenu(_("&Datei"))
        self.a_next = self._act(m, _("Nächste Datei"), lambda: self.step(1), ["Right", "Down", "Space", "N", "Alt+Right"])
        self.a_prev = self._act(m, _("Vorige Datei"), lambda: self.step(-1), ["Left", "Up", "Backspace", "P", "Alt+Left"])
        tb = QToolBar(_("Blättern"))
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.a_prev.setIconText(_("◀ Vorige"))
        self.a_next.setIconText(_("Nächste ▶"))
        tb.addAction(self.a_prev)
        tb.addAction(self.a_next)
        self.pos_label = QLabel()
        self.pos_label.setContentsMargins(8, 0, 8, 0)
        tb.addWidget(self.pos_label)
        self.addToolBar(tb)
        m.addSeparator()
        self._act(m, _("Schließen"), self._escape, ["Esc", "Q"])
        m = mb.addMenu(_("&Ansicht"))
        self.a_text = self._act(m, _("Text"), lambda: self.set_mode("text"), ["1"], True)
        self.a_hex = self._act(m, _("Hex"), lambda: self.set_mode("hex"), ["2"], True)
        self.a_img = self._act(m, _("Bild"), lambda: self.set_mode("image"), ["3"], True)
        m.addSeparator()
        self.a_wrap = self._act(m, _("Zeilenumbruch"), self.toggle_wrap, ["W"], True)
        self._act(m, _("Größer"), lambda: self.zoom(1), ["+", "Ctrl++", "Ctrl+="])
        self._act(m, _("Kleiner"), lambda: self.zoom(-1), ["-", "Ctrl+-"])
        self._act(m, _("Originalgröße / Einpassen"), lambda: self.zoom(0), ["0", "Ctrl+0"])
        m = mb.addMenu(_("&Suchen"))
        self._act(m, _("Suchen …"), self._show_find, ["Ctrl+F", "/"])
        self._act(m, _("Weitersuchen"), lambda: self.find(False), ["F3"])
        self._act(m, _("Rückwärts suchen"), lambda: self.find(True), ["Shift+F3"])

    def _escape(self):
        if self.find_bar.isVisible():
            self._hide_find()
        else:
            self.close()

    # -- Laden ------------------------------------------------------------
    def load(self, path):
        self.path = path
        size = os.path.getsize(path)
        try:
            with open(path, "rb") as f:
                self.data = f.read(TEXT_LIMIT)
        except OSError as e:
            self.data = b""
            self.text.setPlainText(_("Datei kann nicht gelesen werden:\n{e}").format(e=e))
            self.set_mode("text", render=False)
            self.info.setText(path)
            return
        self.size = size
        self.truncated = size > len(self.data)
        self.pix = QPixmap()
        ext = os.path.splitext(path)[1][1:].lower()
        if ext in IMAGE_EXT or QImageReader.imageFormat(path):
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            img = reader.read()
            if not img.isNull():
                self.pix = QPixmap.fromImage(img)
        self.a_img.setEnabled(not self.pix.isNull())
        if not self.pix.isNull():
            mode = "image"
        else:
            mode = "hex" if looks_binary(self.data) else "text"
        self.set_mode(mode)
        self._update_position()
        if self.history is not None:
            self.history.add_file(path)

    def set_mode(self, mode, render=True):
        if mode == "image" and self.pix.isNull():
            return
        self.mode = mode
        for a, m in ((self.a_text, "text"), (self.a_hex, "hex"), (self.a_img, "image")):
            a.setChecked(m == mode)
        extra = ""
        if mode == "image":
            self.image.set_pixmap(self.pix)
            self.stack.setCurrentWidget(self.image)
            extra = _("{w} × {h} Pixel").format(w=self.pix.width(), h=self.pix.height())
        elif render:
            self.stack.setCurrentWidget(self.text)
            if mode == "hex":
                self.text.setPlainText(hexdump(self.data[:HEX_LIMIT]))
                extra = _("Hex") + (_(" – nur die ersten {size}").format(size=human(HEX_LIMIT)) if len(self.data) > HEX_LIMIT
                                 or self.truncated else "")
            else:
                txt, enc = decode(self.data, self.truncated)
                self.text.setPlainText(txt)
                extra = enc + (_(" – nur die ersten {size}").format(size=human(len(self.data))) if self.truncated else "")
        self.setWindowTitle(_("{name} – Viewer").format(name=os.path.basename(self.path)))
        self.info.setText(f"{human(self.size)}   |   {extra}   |   {self.path}")

    def _order(self):
        """Alle Dateien in Anzeigereihenfolge (Liste der Dateiansicht, sonst das Verzeichnis alphabetisch)."""
        if self.files is not None:
            return self.files
        d = os.path.dirname(self.path)
        try:
            return [os.path.join(d, n) for n in sorted((e.name for e in os.scandir(d) if e.is_file()),
                                                        key=str.lower)]
        except OSError:
            return [self.path]

    def _targets(self, delta):
        """Mögliche Ziele in Blätterrichtung: die markierten (falls vorhanden), sonst alle Dateien – ab der
        Position der aktuellen Datei in der Anzeigereihenfolge (sie selbst muss nicht markiert sein)."""
        order = self._order()
        rank = {p: i for i, p in enumerate(order)}
        here = rank.get(self.path, -1)
        pool = self.marked if self.marked is not None else order
        pool = [p for p in pool if p in rank and p != self.path]
        if delta > 0:
            return sorted((p for p in pool if rank[p] > here), key=rank.get)
        return sorted((p for p in pool if rank[p] < here), key=rank.get, reverse=True)

    def step(self, delta):
        for p in self._targets(delta):
            if os.path.isfile(p):  # inzwischen gelöschte überspringen
                self.load(p)
                return

    def _update_position(self):
        pool = self.marked if self.marked is not None else self._order()
        marked = self.marked is not None
        if self.path in pool:
            self.pos_label.setText((_("{i} / {n} markierte Dateien") if marked else _("{i} / {n} Dateien")).format(
                i=pool.index(self.path) + 1, n=len(pool)))
        else:
            self.pos_label.setText(_("{n} markierte Dateien (diese ist nicht markiert)").format(n=len(pool)) if marked
                                   else _("{n} Dateien").format(n=len(pool)))
        self.a_prev.setEnabled(bool(self._targets(-1)))
        self.a_next.setEnabled(bool(self._targets(1)))

    # -- Ansicht ----------------------------------------------------------
    def toggle_wrap(self, on):
        self.text.setLineWrapMode(QPlainTextEdit.WidgetWidth if on else QPlainTextEdit.NoWrap)

    def zoom(self, direction):
        if self.mode == "image":
            if direction == 0:
                self.image.set_zoom(None if self.image.zoom is not None else 1.0)
            else:
                z = self.image.current_zoom() * (1.25 if direction > 0 else 0.8)
                self.image.set_zoom(max(0.05, min(z, 20)))
        elif direction == 0:
            self.text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        else:
            self.text.zoomIn(direction)

    # -- Suchen -----------------------------------------------------------
    def _show_find(self):
        if self.mode == "image":
            return
        self.find_bar.show()
        self.find_edit.setFocus()
        self.find_edit.selectAll()

    def _hide_find(self):
        self.find_bar.hide()
        self.text.setFocus()

    def find(self, backward=False):
        term = self.find_edit.text()
        if not term or self.mode == "image":
            if not self.find_bar.isVisible():
                self._show_find()
            return
        flags = QTextDocument.FindFlag(0)
        if backward:
            flags |= QTextDocument.FindBackward
        if self.find_case.isChecked():
            flags |= QTextDocument.FindCaseSensitively
        if self.text.find(term, flags):
            self.find_info.setText("")
            return
        # am Ende angekommen: von vorne bzw. hinten weitersuchen
        cur = self.text.textCursor()
        cur.movePosition(QTextCursor.End if backward else QTextCursor.Start)
        self.text.setTextCursor(cur)
        self.find_info.setText(_("nicht gefunden") if not self.text.find(term, flags) else _("(umgebrochen)"))

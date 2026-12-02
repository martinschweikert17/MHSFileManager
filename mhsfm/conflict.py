"""Rückfrage, wenn beim Kopieren/Verschieben (Drag & Drop, F5/F6, Einfügen) das Ziel schon existiert.

Zeigt vorhandene und neue Datei nebeneinander (Vorschaubild bei Bildern, sonst Symbol; Größe, Datum,
welche neuer ist) und fragt: ersetzen, überspringen, beide behalten – bei Ordnern zusammenführen.
Die Antwort lässt sich für alle weiteren Konflikte derselben Art (Datei bzw. Ordner) übernehmen.
"""
import os

from PySide6.QtCore import QFileInfo, QLocale, QSize, Qt
from PySide6.QtGui import QImageReader, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileIconProvider, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QSizePolicy, QVBoxLayout)

from .qtutil import run_modal

PREVIEW = 160  # Kantenlänge der Vorschau in Pixel

# Entscheidungen
REPLACE, SKIP, RENAME, MERGE_REPLACE, MERGE_KEEP, CANCEL = ("replace", "skip", "rename", "merge_replace",
                                                            "merge_keep", "cancel")


def _native(path):
    from .panel import native
    return native(path)


def human_size(n):
    for unit in ("Bytes", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n} Bytes" if unit == "Bytes" else f"{n:.1f} {unit}".replace(".", ",")
        n /= 1024


def free_name(dest_dir, name, is_dir=False):
    """„bild (2).jpg“, „bild (3).jpg“ … – freier Name für „Beide behalten“."""
    base, ext = (name, "") if is_dir else os.path.splitext(name)
    n = 2
    while os.path.lexists(os.path.join(dest_dir, f"{base} ({n}){ext}")):
        n += 1
    return f"{base} ({n}){ext}"


def preview(path):
    """(QPixmap, Bildmaße oder '') – verkleinertes Bild, sonst das Dateisymbol."""
    if os.path.isfile(path):
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        if reader.canRead():
            size = reader.size()
            if size.isValid() and (size.width() > PREVIEW or size.height() > PREVIEW):
                reader.setScaledSize(size.scaled(PREVIEW, PREVIEW, Qt.KeepAspectRatio))
            img = reader.read()
            if not img.isNull():
                dims = f"{size.width()} × {size.height()} Pixel" if size.isValid() else ""
                return QPixmap.fromImage(img), dims
    icon = QFileIconProvider().icon(QFileInfo(path))
    return icon.pixmap(QSize(64, 64)), ""


def _side(title, where, path, other):
    """Spalte mit Vorschau und Angaben zu einer Seite; other: die Gegenseite für den Vergleich."""
    box = QFrame()
    box.setFrameShape(QFrame.StyledPanel)
    box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)  # beide Spalten gleich breit
    lay = QVBoxLayout(box)
    head = QLabel(f"<b>{title}</b>")
    lay.addWidget(head)
    loc_label = QLabel(where)
    loc_label.setWordWrap(True)
    loc_label.setToolTip(where)
    lay.addWidget(loc_label)
    pix, dims = preview(path)
    img = QLabel()
    img.setPixmap(pix)
    img.setAlignment(Qt.AlignCenter)
    img.setMinimumSize(PREVIEW, PREVIEW)
    lay.addWidget(img)
    info = QFileInfo(path)
    other_info = QFileInfo(other)
    loc = QLocale()
    lines = []
    if info.isDir() and not info.isSymLink():
        try:
            n = len(os.listdir(path))
            lines.append(f"Ordner mit {n} {'Eintrag' if n == 1 else 'Einträgen'}")
        except OSError:
            lines.append("Ordner")
    else:
        size = info.size()
        cmp = ""
        if other_info.exists() and not other_info.isDir():
            if size > other_info.size():
                cmp = " (größer)"
            elif size < other_info.size():
                cmp = " (kleiner)"
            else:
                cmp = " (gleich groß)"
        lines.append(f"{human_size(size)}{cmp}")
    if dims:
        lines.append(dims)
    mtime = info.lastModified()
    cmp = ""
    if other_info.exists():
        delta = other_info.lastModified().secsTo(mtime)
        cmp = " (neuer)" if delta > 1 else " (älter)" if delta < -1 else " (gleich alt)"
    lines.append("geändert " + loc.toString(mtime, QLocale.ShortFormat) + cmp)
    text = QLabel("<br>".join(lines))
    text.setTextInteractionFlags(Qt.TextSelectableByMouse)
    lay.addWidget(text)
    lay.addStretch(1)
    return box


class ConflictDialog(QDialog):
    """Eine Rückfrage für ein vorhandenes Ziel. Ergebnis in .choice und .apply_all."""

    def __init__(self, src, dst, op="copy", remaining=0, parent=None):
        super().__init__(parent)
        self.choice, self.apply_all = CANCEL, False
        name = os.path.basename(dst)
        dirs = os.path.isdir(src) and os.path.isdir(dst) and not os.path.islink(src) and not os.path.islink(dst)
        self.setWindowTitle("Ordner existiert bereits" if dirs else "Datei existiert bereits")
        verb = "verschoben" if op == "move" else "kopiert"

        lay = QVBoxLayout(self)
        msg = QLabel(f"⚠ Im Ziel <b>{_native(os.path.dirname(dst))}</b> gibt es "
                     f"{'den Ordner ' if dirs else ''}<b>„{name}“</b> bereits.<br>Was soll mit dem "
                     f"{'Ordner' if dirs else 'Element'} geschehen, das {verb} wird?")
        msg.setWordWrap(True)
        self.setMinimumWidth(640)
        lay.addWidget(msg)
        row = QHBoxLayout()
        row.addWidget(_side("Vorhanden", "im Ziel", dst, src), 1)
        row.addWidget(_side(f"Neu ({verb})", f"aus {_native(os.path.dirname(src))}", src, dst), 1)
        lay.addLayout(row)

        new_name = free_name(os.path.dirname(dst), name, os.path.isdir(src))
        if dirs:
            options = [(MERGE_REPLACE, "Zusammenführen, gleichnamige Dateien ersetzen"),
                       (MERGE_KEEP, "Zusammenführen, vorhandene Dateien behalten"),
                       (RENAME, f"Beide behalten (neu als „{new_name}“)"),
                       (SKIP, "Überspringen"), (CANCEL, "Abbrechen")]
        else:
            options = [(REPLACE, "Ersetzen"), (RENAME, f"Beide behalten (neu als „{new_name}“)"),
                       (SKIP, "Überspringen"), (CANCEL, "Abbrechen")]
        self.all_box = QCheckBox(f"Für alle weiteren {remaining} {'Ordner' if dirs else 'Dateien'} "
                                 "mit vorhandenem Ziel übernehmen")
        self.all_box.setVisible(remaining > 0)
        lay.addWidget(self.all_box)
        grid = QGridLayout()
        self.buttons = {}
        for i, (key, text) in enumerate(options):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, k=key: self._choose(k))
            b.setAutoDefault(False)
            grid.addWidget(b, i // 2, i % 2)  # zwei Spalten, damit lange Beschriftungen ganz zu lesen sind
            self.buttons[key] = b
        # Vorauswahl ist das Ungefährliche: nichts überschreiben
        self.buttons[SKIP].setDefault(True)
        self.buttons[SKIP].setFocus()
        lay.addLayout(grid)

    def _choose(self, key):
        self.choice = key
        self.apply_all = self.all_box.isChecked() and key != CANCEL
        self.accept() if key != CANCEL else self.reject()

    def reject(self):  # Esc / Fenster schließen = Abbrechen
        if self.choice not in (REPLACE, SKIP, RENAME, MERGE_REPLACE, MERGE_KEEP):
            self.choice = CANCEL
        super().reject()


def ask(src, dst, op, remaining, parent):
    """Fragt nach und liefert (Entscheidung, für alle übernehmen)."""
    dlg = ConflictDialog(src, dst, op, remaining, parent)
    run_modal(dlg)
    return dlg.choice, dlg.apply_all


class OlderDialog(QDialog):
    """„Hierher kopieren (nur neue und geänderte)“: Im Ziel sind Dateien neuer als die Quelle. Liste mit einer
    Entscheidung je Datei (Haken = durch die ältere Quelle ersetzen), bei Textdateien mit „Unterschiede …“."""

    def __init__(self, pairs, dest, settings, parent=None):
        from PySide6.QtWidgets import QDialogButtonBox, QHeaderView, QTreeWidget, QTreeWidgetItem
        from . import diff
        super().__init__(parent)
        self.pairs = pairs
        self.setWindowTitle("Ziel ist neuer")
        self.setSizeGripEnabled(True)
        lay = QVBoxLayout(self)
        n = len(pairs)
        msg = QLabel((f"Im Ziel <b>{_native(dest)}</b> ist eine Datei neuer als die Quelle." if n == 1 else
                      f"Im Ziel <b>{_native(dest)}</b> sind <b>{n} Dateien</b> neuer als die Quelle.")
                     + "<br>Angehakte werden durch die ältere Quelle ersetzt, die übrigen bleiben, wie sie sind. "
                     "Alle anderen neuen und geänderten Dateien werden auf jeden Fall kopiert.")
        msg.setWordWrap(True)
        lay.addWidget(msg)
        self.tree = QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setHeaderLabels(["Datei", "Im Ziel", "Quelle", ""])
        self.tree.setSelectionMode(QTreeWidget.NoSelection)
        loc = QLocale()

        def when(p):
            info = QFileInfo(p)
            return f"{loc.toString(info.lastModified(), QLocale.ShortFormat)}, {human_size(info.size())}"
        self.items = []
        for src, dst in pairs:
            try:
                rel = os.sep + os.path.relpath(dst, dest)
            except ValueError:
                rel = dst
            it = QTreeWidgetItem([rel, when(dst), when(src), ""])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(0, Qt.Unchecked)
            it.setToolTip(0, _native(dst))
            self.tree.addTopLevelItem(it)
            self.items.append(it)
            if diff.is_text(src) and diff.is_text(dst):
                b = QPushButton("Unterschiede …")
                b.setAutoDefault(False)
                b.clicked.connect(lambda _=False, s=src, d=dst, r=rel: diff.compare(
                    d, s, settings, self, f"Ziel {r}", f"Quelle {_native(s)}"))
                self.tree.setItemWidget(it, 3, b)
        h = self.tree.header()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        lay.addWidget(self.tree, 1)
        row = QHBoxLayout()
        for text, state in (("Alle ersetzen", Qt.Checked), ("Keine ersetzen", Qt.Unchecked)):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, st=state: [i.setCheckState(0, st) for i in self.items])
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        buttons = QDialogButtonBox()
        ok = buttons.addButton("Kopieren", QDialogButtonBox.AcceptRole)
        ok.setDefault(True)
        buttons.addButton("Abbrechen", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.resize(820, min(640, 220 + 30 * n))

    def chosen(self):
        """Ziele, die trotzdem ersetzt werden sollen."""
        return [dst for (_src, dst), it in zip(self.pairs, self.items) if it.checkState(0) == Qt.Checked]


def ask_older(pairs, dest, settings, parent):
    """Fragt je Datei nach. Rückgabe: Liste der trotzdem zu ersetzenden Ziele, None = abbrechen."""
    dlg = OlderDialog(pairs, dest, settings, parent)
    ok = run_modal(dlg)
    return dlg.chosen() if ok else None

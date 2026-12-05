"""Einstellungsdialog: Erscheinungsbild, Verlauf, Programme (Öffnen mit, Editor, Terminal)."""
import sys

from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFontComboBox,
                               QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QSpinBox,
                               QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from . import descriptions
from .openwith import INTERNAL, load_rules, save_rules
from .theme import THEMES


class SettingsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        s = win.settings
        self.setWindowTitle("Einstellungen")
        self.resize(720, 500)
        tabs = QTabWidget()

        # -- Allgemein ------------------------------------------------------
        gen = QWidget()
        form = QFormLayout(gen)
        self.theme = QComboBox()
        for key, title in THEMES.items():
            self.theme.addItem(title, key)
        self.theme.setCurrentIndex(max(0, self.theme.findData(s.value("theme", "system"))))
        form.addRow("Erscheinungsbild:", self.theme)
        self.layout_box = QComboBox()
        self.layout_box.addItem("nebeneinander", False)
        self.layout_box.addItem("untereinander", True)
        self.layout_box.setCurrentIndex(1 if win.a_vertical.isChecked() else 0)
        self.layout_box.setToolTip("Umschalten auch mit dem Knopf „Untereinander“ / „Nebeneinander“ in der Werkzeugleiste "
                                   "oder Strg+Shift+L")
        form.addRow("Dateilisten anordnen:", self.layout_box)

        look = QGroupBox("Schrift und Symbole der Dateilisten (auch Verzeichnisbaum und Lesezeichen)")
        ll = QFormLayout(look)
        self.own_font = QCheckBox("Eigene Schrift")
        self.font_box = QFontComboBox()
        self.font_size = QSpinBox(minimum=6, maximum=48, suffix=" pt")
        font = QFont()
        if s.value("list_font", "") and font.fromString(s.value("list_font")):
            self.own_font.setChecked(True)
        else:
            font = QFont()  # Standardschrift des Systems als Vorschlag
        self.font_box.setCurrentFont(font)
        self.font_size.setValue(max(6, round(font.pointSizeF())) if font.pointSizeF() > 0 else 10)
        row = QHBoxLayout()
        row.addWidget(self.font_box, 1)
        row.addWidget(self.font_size)
        self.own_font.toggled.connect(self.font_box.setEnabled)
        self.own_font.toggled.connect(self.font_size.setEnabled)
        self.font_box.setEnabled(self.own_font.isChecked())
        self.font_size.setEnabled(self.own_font.isChecked())
        ll.addRow(self.own_font, row)
        self.icon_size = QComboBox()
        for n in (16, 20, 24, 32, 48):
            self.icon_size.addItem(f"{n} Pixel", n)
        self.icon_size.setCurrentIndex(max(0, self.icon_size.findData(s.value("icon_size", 16, type=int))))
        ll.addRow("Symbole in Listen:", self.icon_size)
        self.tile_size = QComboBox()
        for n in (32, 48, 64, 96, 128):
            self.tile_size.addItem(f"{n} Pixel", n)
        self.tile_size.setCurrentIndex(max(0, self.tile_size.findData(s.value("tile_icon_size", 48, type=int))))
        ll.addRow("Symbole bei Kacheln:", self.tile_size)
        form.addRow(look)
        self.fkeys = QCheckBox("Funktionstastenleiste anzeigen (F2 … F9)")
        self.fkeys.setChecked(not win.fkey_bar.isHidden())
        form.addRow("", self.fkeys)
        self.auto = QCheckBox("Bei geändertem Verzeichnisinhalt automatisch neu anzeigen")
        self.auto.setChecked(win.auto_refresh)
        form.addRow("", self.auto)
        self.drop_ask = QCheckBox("Bei Drag && Drop nachfragen (verschieben / kopieren / verknüpfen)")
        self.drop_ask.setToolTip("Ausgeschaltet: Drag && Drop kopiert, mit Shift wird verschoben.")
        self.drop_ask.setChecked(s.value("drop_ask", True, type=bool))
        form.addRow("", self.drop_ask)
        self.restore_dirs = QCheckBox("Beim Start die zuletzt angezeigten Verzeichnisse öffnen")
        self.restore_dirs.setToolTip("Ausgeschaltet: Beide Ansichten starten im Home-Verzeichnis.")
        self.restore_dirs.setChecked(s.value("restore_dirs", False, type=bool))
        form.addRow("", self.restore_dirs)
        from . import panel as _panel
        self.sort_case = QCheckBox("Beim Sortieren nach Namen Groß-/Kleinschreibung beachten")
        self.sort_case.setToolTip("Eingeschaltet (unter Linux üblich, wie ls): Großbuchstaben vor allen kleinen – "
                                  "Zebra vor apfel.\nAusgeschaltet (unter Windows üblich): apfel vor Zebra.")
        self.sort_case.setChecked(_panel.SORT_CASE)
        form.addRow("", self.sort_case)
        self.dirs_first = QCheckBox("Verzeichnisse vor Dateien anzeigen")
        self.dirs_first.setToolTip("Eingeschaltet: erst die Verzeichnisse, dann die Dateien – nach jeder Spalte, auch "
                                   "absteigend.\nAusgeschaltet: Verzeichnisse und Dateien gemischt in einer Reihenfolge "
                                   "(wie ls).")
        self.dirs_first.setChecked(_panel.DIRS_FIRST)
        form.addRow("", self.dirs_first)
        from . import scrollbar as _sb
        self.drag_fast = QSpinBox()
        self.drag_fast.setRange(0, 10000)
        self.drag_fast.setSingleStep(100)
        self.drag_fast.setSuffix(" Pixel/s")
        self.drag_fast.setSpecialValueText("aus (immer ganze Liste über die Bahn)")
        self.drag_fast.setValue(_sb.FAST)
        self.drag_fast.setToolTip("Rollbalken langsam ziehen: eine Zeile pro Pixel, auch bei sehr vielen Dateien.\n"
                                  "Ab dieser Mausgeschwindigkeit zieht er wieder normal; das Listenende ist am Ende "
                                  "der Bahn immer erreicht.\nUnter einem Viertel davon: zeilenweise. 0: aus.")
        form.addRow("Rollbalken normal ab:", self.drag_fast)
        self.dot_hidden = None
        if sys.platform.startswith("win"):
            from . import panel
            self.dot_hidden = QCheckBox("Dateien mit Punkt am Anfang (.foo) als versteckt behandeln")
            self.dot_hidden.setToolTip(
                "Eingeschaltet: wie unter Linux – .foo erscheint nur, wenn „Versteckte“ an ist.\n"
                "Ausgeschaltet: .foo wird immer gezeigt, auch wenn Windows sie als versteckt markiert (das tun "
                "z.B. Samba-Server).\nAndere Dateien richten sich nach dem Windows-Attribut „Versteckt“.")
            self.dot_hidden.setChecked(panel.DOT_HIDDEN)
            form.addRow("", self.dot_hidden)
        self.shell_on = QCheckBox("Shellbereich verfügbar machen (F12)")
        self.shell_on.setChecked(win.shell_enabled)
        form.addRow("", self.shell_on)
        self.desc_mode = QComboBox()
        for key, title in descriptions.MODES:
            self.desc_mode.addItem(title, key)
        self.desc_mode.setCurrentIndex(max(0, self.desc_mode.findData(s.value("desc_mode", "auto"))))
        self.desc_mode.setToolTip("Dateiattribut: wandert mit der Datei, auch wenn andere Programme sie verschieben; "
                                  "geht nicht auf FAT/exFAT und manchen Netzlaufwerken.\n"
                                  "descript.ion: Textdatei im Verzeichnis, geht überall, kompatibel mit Total "
                                  "Commander und Double Commander.")
        form.addRow("Beschreibungen speichern:", self.desc_mode)

        hist = QGroupBox("Verlauf")
        hl = QFormLayout(hist)
        self.hist_on = QCheckBox("Besuchte Verzeichnisse und geöffnete Dateien merken")
        self.hist_on.setChecked(win.history.enabled)
        self.hist_max = QSpinBox(minimum=5, maximum=500)
        self.hist_max.setValue(win.history.max)
        self.hist_on.toggled.connect(self.hist_max.setEnabled)
        self.hist_max.setEnabled(win.history.enabled)
        clear = QPushButton("Verlauf jetzt löschen")
        clear.clicked.connect(lambda: (win.history.clear(), clear.setText("Verlauf gelöscht")))
        hl.addRow(self.hist_on)
        hl.addRow("Maximale Einträge:", self.hist_max)
        hl.addRow("", clear)
        hl.addRow(QLabel("Ist der Verlauf ausgeschaltet, wird nichts gespeichert und der "
                         "vorhandene Verlauf gelöscht.\nEinzelne Verzeichnisse ausnehmen: dort eine (leere) Datei "
                         ".nohistory anlegen – gilt auch für alle Unterverzeichnisse."))
        form.addRow(hist)
        tabs.addTab(gen, "Allgemein")

        # -- Programme ------------------------------------------------------
        prog = QWidget()
        pl = QVBoxLayout(prog)
        f2 = QFormLayout()
        self.editor = QLineEdit(s.value("editor_cmd", ""))
        self.editor.setPlaceholderText("leer = System-Standard   (z.B. kate, gedit, notepad++)")
        self.terminal = QLineEdit(s.value("terminal_cmd", ""))
        self.terminal.setPlaceholderText("leer = automatisch   (z.B. konsole --workdir {path} -e {cmd}, "
                                         "wt -d {path})")
        f2.addRow("Editor (F4):", self.editor)
        self.claude = QLineEdit(s.value("claude_cmd", ""))
        self.claude.setPlaceholderText("leer = claude   (z.B. claude --continue)")
        f2.addRow("Externes Terminal (F9):", self.terminal)
        f2.addRow("Befehl im Terminal (Shift+F9):", self.claude)
        from .diff import diff_command
        self.diff = QLineEdit(diff_command(s))
        self.diff.setPlaceholderText("leer = eingebauter Vergleich   (z.B. diff -u, meld, kdiff3, WinMergeU)")
        self.diff.setToolTip("Programm für „Markierte vergleichen“. Die beiden Dateien werden angehängt, oder an "
                             "den Stellen {a} und {b} eingesetzt.\nTextausgabe (diff) erscheint farbig in einem "
                             "Fenster, grafische Programme zeigen ihr eigenes.")
        f2.addRow("Vergleichen (diff):", self.diff)
        pl.addLayout(f2)

        box = QGroupBox("Öffnen mit (Enter / Doppelklick)")
        bl = QVBoxLayout(box)
        bl.addWidget(QLabel(
            "Die erste passende Regel wird verwendet, sonst die System-Standardanwendung.\n"
            "Muster durch ; trennen (z.B. *.txt;*.md). Befehl: Programm mit optionalem {file};\n"
            f"„{INTERNAL}“ öffnet den internen Viewer."))
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Dateimuster", "Befehl"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 180)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        for r in load_rules(s):
            self._add_row(r["patterns"], r["command"])
        bl.addWidget(self.table, 1)
        row = QHBoxLayout()
        for text, slot in (("Hinzufügen", lambda: self._add_row("*.", "", edit=True)),
                           ("Entfernen", self._remove_row),
                           ("▲", lambda: self._move(-1)), ("▼", lambda: self._move(1))):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        bl.addLayout(row)
        pl.addWidget(box, 1)
        tabs.addTab(prog, "Programme")

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs, 1)
        lay.addWidget(buttons)

    def _add_row(self, patterns, command, edit=False):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(patterns))
        self.table.setItem(r, 1, QTableWidgetItem(command))
        if edit:
            self.table.setCurrentCell(r, 0)
            self.table.editItem(self.table.item(r, 0))

    def _remove_row(self):
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)

    def _move(self, d):
        r = self.table.currentRow()
        t = r + d
        if r < 0 or not 0 <= t < self.table.rowCount():
            return
        a = [self.table.takeItem(r, c) for c in range(2)]
        b = [self.table.takeItem(t, c) for c in range(2)]
        for c in range(2):
            self.table.setItem(r, c, b[c])
            self.table.setItem(t, c, a[c])
        self.table.setCurrentCell(t, self.table.currentColumn())

    def rules(self):
        out = []
        for r in range(self.table.rowCount()):
            p = (self.table.item(r, 0).text() if self.table.item(r, 0) else "").strip()
            c = (self.table.item(r, 1).text() if self.table.item(r, 1) else "").strip()
            if p and c:
                out.append({"patterns": p, "command": c})
        return out

    def accept(self):
        w, s = self.win, self.win.settings
        w.set_theme(self.theme.currentData())
        w.fkey_bar.setVisible(self.fkeys.isChecked())
        w.set_panels_vertical(self.layout_box.currentData())
        if self.own_font.isChecked():
            f = QFont(self.font_box.currentFont())
            f.setPointSize(self.font_size.value())
            s.setValue("list_font", f.toString())
        else:
            s.setValue("list_font", "")
        s.setValue("icon_size", self.icon_size.currentData())
        s.setValue("tile_icon_size", self.tile_size.currentData())
        w.apply_look()
        if self.auto.isChecked() != w.auto_refresh:
            w.set_auto_refresh(self.auto.isChecked())
        s.setValue("drop_ask", self.drop_ask.isChecked())
        if self.dot_hidden is not None:
            w.set_dot_hidden(self.dot_hidden.isChecked())
        w.set_sort_options(self.sort_case.isChecked(), self.dirs_first.isChecked())
        from . import scrollbar as _sb
        _sb.set_fast(self.drag_fast.value())
        s.setValue("drag_fast", _sb.FAST)
        s.setValue("restore_dirs", self.restore_dirs.isChecked())
        s.setValue("desc_mode", self.desc_mode.currentData())
        descriptions.mode = self.desc_mode.currentData()
        if self.shell_on.isChecked() != w.shell_enabled:
            w.set_shell_enabled(self.shell_on.isChecked())
        w.history.configure(self.hist_on.isChecked(), self.hist_max.value())
        s.setValue("editor_cmd", self.editor.text().strip())
        s.setValue("terminal_cmd", self.terminal.text().strip())
        s.setValue("claude_cmd", self.claude.text().strip())
        s.setValue("diff_cmd", self.diff.text().strip())
        save_rules(s, self.rules())
        super().accept()

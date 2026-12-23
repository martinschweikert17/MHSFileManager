"""Suchfenster (Suche → Dateien suchen …, Alt+F7). Der Suchkern steht in search.py."""
import os
import re
import sys

from PySide6.QtCore import QDateTime, QEvent, QLocale, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDateTimeEdit,
                               QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QRadioButton,
                               QSpinBox, QTabWidget, QToolButton, QToolTip, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

from . import diff
from . import search as S
from .fileops import human_size
from .panel import clean, native
from .qtutil import pick_dir, run_modal
from .i18n import _, n_dirs, n_files

IS_WIN = sys.platform.startswith("win")
COL_NAME, COL_DIR, COL_SIZE, COL_DATE, COL_GROUP = range(5)

# Begriffe je System: Unter Windows verhalten sich Junctions (Verzeichnisverknüpfungen) wie symbolische Links
# (siehe search.py). „Verknüpfung“ allein hieße dort .lnk-Datei – die sind hier nicht gemeint.
if IS_WIN:
    LINKS = _("symbolische Links und Junctions")
    FOLLOW = _("Symbolischen Links und Junctions folgen")
    FILE_LINKS = _("Symbolische und harte Links")
    UP_EXAMPLE = _("z.B. eine Junction auf C:\\")
    MOUNTS = _("In Verzeichnisse eingebundene Laufwerke durchsuchen")
    MOUNTS_TIP = (_("Aus: nur das Laufwerk des Startverzeichnisses – auch wenn ein anderes Laufwerk\n"
                  "als Verzeichnis darin eingebunden ist (Datenträgerverwaltung: „In leeren Ordner bereitstellen“)."))
else:
    LINKS = _("symbolische Links")
    FOLLOW = _("Symbolischen Links folgen")
    FILE_LINKS = _("Symbolische und harte Links")
    UP_EXAMPLE = _("z.B. Wines ~/.wine/dosdevices/z: → /")
    MOUNTS = _("Eingehängte Dateisysteme durchsuchen (z.B. Google Drive, USB-Stick, Netzlaufwerk)")
    MOUNTS_TIP = (_("Aus: wie „find -xdev“ – nur das Dateisystem des Startverzeichnisses.\n"
                  "Netzlaufwerke können eine Suche sehr langsam machen."))

DIRS = "\x00dirs"  # Eintrag „Nur Verzeichnisse“ in der Auswahl Dateitypen


class _Item(QTreeWidgetItem):
    """Sortiert Größe und Datum nach Zahl, nicht nach Text."""

    def __init__(self, hit: S.Hit):
        name, folder = os.path.basename(hit.path), os.path.dirname(hit.path)
        date = QLocale().toString(QDateTime.fromSecsSinceEpoch(int(hit.mtime)), QLocale.ShortFormat)
        if hit.target is not None:
            name += f"  →  {hit.target}"
        super().__init__([name + ("/" if hit.is_dir else ""), native(folder),
                          "" if hit.is_dir else human_size(hit.size), date, str(hit.group or "")])
        self.hit = hit
        self.setTextAlignment(COL_SIZE, Qt.AlignRight | Qt.AlignVCenter)
        self.setToolTip(COL_NAME, native(hit.path))

    def _key(self, col):
        h = self.hit
        if col == COL_SIZE:
            return (h.is_dir, h.size)
        if col == COL_DATE:
            return h.mtime
        if col == COL_GROUP:
            return (h.group, h.path)
        return self.text(col).casefold()

    def __lt__(self, other):
        col = self.treeWidget().sortColumn() if self.treeWidget() else COL_NAME
        return self._key(col) < other._key(col)


class SearchDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.worker = None
        self.setWindowTitle(_("Dateien suchen"))
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.resize(820, 680)
        lay = QVBoxLayout(self)

        top = QFormLayout()
        row = QHBoxLayout()
        self.root = QLineEdit()
        browse = QToolButton(text="…", toolTip=_("Verzeichnis wählen"))
        browse.clicked.connect(self._browse)
        row.addWidget(self.root, 1)
        row.addWidget(browse)
        top.addRow(_("Suchen in:"), row)
        self.name = QLineEdit(placeholderText=_("z.B. rechnung   *.pdf   ^IMG_\\d+\\.jpg$   (leer: alle)"))
        self.name.textEdited.connect(self._auto_regex)
        top.addRow(_("Name:"), self.name)
        lay.addLayout(top)

        tabs = self.tabs = QTabWidget()
        lay.addWidget(tabs)
        tabs.addTab(self._general_tab(), _("Allgemein"))
        tabs.addTab(self._advanced_tab(), _("Erweitert"))
        self.special_index = tabs.addTab(self._special_tab(), _("Spezial"))
        self._update_filters()

        buttons = QHBoxLayout()
        self.b_start = QPushButton(_("Suchen"))
        self.b_start.setDefault(True)
        self.b_start.clicked.connect(self.start)
        self.b_stop = QPushButton(_("Abbrechen"), enabled=False, toolTip=_("Laufende Suche beenden (Esc)"))
        self.b_stop.clicked.connect(self.stop)
        self.status = QLabel()
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.b_reset = QPushButton(_("Felder leeren"), autoDefault=False)
        self.b_reset.setToolTip(_("Alle Eingabefelder außer „Suchen in“ leeren und alle Häkchen auf die Vorgaben setzen"))
        self.b_reset.clicked.connect(self.reset_fields)
        buttons.addWidget(self.status, 1)  # Statuszeile links, Knöpfe rechts
        buttons.addWidget(self.b_reset)
        buttons.addWidget(self.b_stop)
        buttons.addWidget(self.b_start)
        lay.addLayout(buttons)

        self.results = QTreeWidget()
        self.results.setHeaderLabels([_("Name"), _("Verzeichnis"), _("Größe"), _("Geändert"), _("Gruppe")])
        self.results.setRootIsDecorated(False)
        self.results.setUniformRowHeights(True)
        self.results.setTextElideMode(Qt.ElideMiddle)  # lange Ordnerpfade: Anfang und Ende bleiben sichtbar
        self.results.viewport().installEventFilter(self)  # gekürzter Ordner: voller Pfad als Tooltip
        self.results.setSortingEnabled(True)
        self.results.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.results.setContextMenuPolicy(Qt.CustomContextMenu)
        self.results.customContextMenuRequested.connect(self._menu)
        self.results.itemActivated.connect(lambda it, _c: self.show_in_panel(it))
        hdr = self.results.header()
        for c, w in ((COL_NAME, 240), (COL_DIR, 320), (COL_SIZE, 80), (COL_DATE, 130), (COL_GROUP, 60)):
            hdr.resizeSection(c, w)
        self.results.setColumnHidden(COL_GROUP, True)
        hdr.moveSection(hdr.visualIndex(COL_DIR), 0)  # Ordner vor Name (nur die Anzeige, Spaltennummern bleiben)
        lay.addWidget(self.results, 1)
        self._make_actions()
        hint = QLabel(_("Doppelklick/Enter: in der aktiven Ansicht zeigen · F3 ansehen · F4 bearbeiten · "
                      "F5/F6 kopieren/verschieben · Rechtsklick: mehr"))
        hint.setStyleSheet("color: gray")
        lay.addWidget(hint)
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.close)
        lay.addWidget(close)

    # --- Aufbau ----------------------------------------------------------------------------------------------
    def _general_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.subdirs = QCheckBox(_("Unterverzeichnisse einschließen"), checked=True)
        self.follow = QCheckBox(FOLLOW, checked=True)
        self.follow.setToolTip(_("{Links} auf Verzeichnisse werden durchsucht; Schleifen werden erkannt.\n{Links} auf ein Verzeichnis "
                               "über dem Startverzeichnis ({example}) werden\nnicht verfolgt – sonst würde alles "
                               "darüber mit durchsucht.").format(Links=LINKS[0].upper() + LINKS[1:], example=UP_EXAMPLE))
        self.mounts = QCheckBox(MOUNTS)
        self.mounts.setToolTip(MOUNTS_TIP)
        self.case = QCheckBox(_("Groß-/Kleinschreibung beachten (Name und Inhalt)"), checked=not IS_WIN)
        self.part = QCheckBox(_("Namensteil genügt"), checked=True)
        self.part.setToolTip(_("An: „rech“ findet „Rechnung.pdf“, „*.pdf“ auch „a.pdf.bak“.\n"
                             "Aus: der ganze Name muss passen."))
        self.regex = QCheckBox(_("Regulärer Ausdruck"))
        self.regex.setToolTip(_("Wird beim Tippen automatisch gesetzt, wenn der Name typische Zeichen enthält "
                              "(\\ ^ $ | ( ) + { } .* .+);\nvon Hand umgeschaltet, bleibt die Wahl. "
                              "* ? [ ] ohne diese Zeichen gelten als Muster wie in der Shell (*.pdf)."))
        self.regex.clicked.connect(lambda: setattr(self, "_regex_manual", True))
        self._regex_manual = False
        for c in (self.subdirs, self.follow, self.mounts, self.case, self.part, self.regex):
            lay.addWidget(c)
        row = QHBoxLayout()
        self.exclude = QLineEdit(placeholderText=_("z.B. /timeshift; .git; node_modules; ~/tmp"))
        self.exclude.setToolTip(_("Verzeichnisse, die nicht durchsucht werden, durch ; getrennt.\n"
                                  "Mit / (oder ~ am Anfang): genau dieses Verzeichnis samt Inhalt.\n"
                                  "Ohne /: jedes Verzeichnis mit diesem Namen, auch mit * und ? (z.B. *.bak)."))
        pick = QToolButton(text="…", toolTip=_("Verzeichnis auswählen und an die Liste anhängen"))
        pick.clicked.connect(self._pick_exclude)
        row.addWidget(QLabel(_("Verzeichnisse ausnehmen:")))
        row.addWidget(self.exclude, 1)
        row.addWidget(pick)
        lay.addLayout(row)
        row = QHBoxLayout()
        self.types = QComboBox()
        self.types.addItem(_("Alle Dateitypen"), "")
        for g in S.TYPE_GROUPS:
            self.types.addItem(g, g)
        self.types.insertSeparator(self.types.count())
        self.dirs_index = self.types.count()
        self.types.addItem(_("Nur Verzeichnisse"), DIRS)
        self.types.setToolTip("\n".join(f"{g}: {' '.join(sorted(e))}" for g, e in S.TYPE_GROUPS.items())
                              + _("\nNur Verzeichnisse: keine Dateien (wie find -type d); Name und Datum gelten "
                                "weiter, Endungen, Inhalt, Größe und Doubletten nicht"))
        self.exts = QLineEdit(placeholderText=_("weitere Endungen, z.B. pdf, odt"))
        row.addWidget(QLabel(_("Dateitypen:")))
        row.addWidget(self.types)
        row.addWidget(self.exts, 1)
        lay.addLayout(row)

        box = self.content_box = QGroupBox(_("In Dateien suchen"))
        bl = QVBoxLayout(box)
        self.content = QLineEdit(placeholderText=_('Wörter, "Wortgruppe in Anführungszeichen"'))
        bl.addWidget(self.content)
        row = QHBoxLayout()
        self.any_word = QRadioButton(_("eines der Wörter (oder)"), checked=True)
        self.all_words = QRadioButton(_("alle Wörter (und)"))
        grp = QButtonGroup(box)
        grp.addButton(self.any_word)
        grp.addButton(self.all_words)
        self.whole = QCheckBox(_("nur ganze Wörter"))
        for x in (self.any_word, self.all_words, self.whole):
            row.addWidget(x)
        row.addStretch(1)
        bl.addLayout(row)
        lay.addSpacing(10)
        lay.addWidget(box)
        self.special_note_general = self._special_note()
        lay.addWidget(self.special_note_general)
        lay.addStretch(1)
        return w

    @staticmethod
    def _special_note():
        """Hinweis, warum Felder grau sind (sichtbar bei Spezial-Suche oder „Nur Verzeichnisse“)."""
        note = QLabel()
        note.setStyleSheet("color: #b35c00")
        note.setVisible(False)
        return note

    def _advanced_tab(self):
        w = QWidget()
        lay = QFormLayout(w)
        self.special_note_advanced = self._special_note()
        lay.addRow(self.special_note_advanced)

        def onoff(widgets, label=None, stretch=True):
            cb = QCheckBox(label or "")
            row = QHBoxLayout()
            row.addWidget(cb)
            for x in widgets:
                row.addWidget(x)
                x.setEnabled(False)
                cb.toggled.connect(x.setEnabled)
            if stretch:
                row.addStretch(1)
            return cb, row

        def age_row(n):
            spin = QSpinBox(minimum=0, maximum=100000, value=n)
            unit = QComboBox()
            unit.addItems(list(S.UNITS))
            unit.setCurrentText(_("Tage"))
            return spin, unit
        self.age_min_n, self.age_min_unit = age_row(7)
        self.age_min_on, row = onoff([self.age_min_n, self.age_min_unit])
        lay.addRow(_("Älter als:"), row)
        self.age_max_n, self.age_max_unit = age_row(30)
        self.age_max_on, row = onoff([self.age_max_n, self.age_max_unit])
        lay.addRow(_("Nicht älter als:"), row)
        hint = QLabel(_("Nach dem Änderungsdatum. Beide angehakt: Bereich, z.B. älter als 7 und nicht älter "
                      "als 30 Tage."))
        hint.setStyleSheet("color: gray")
        lay.addRow(hint)

        def size_row():
            n = QDoubleSpinBox(minimum=0, maximum=1e9, decimals=1, value=1)
            u = QComboBox()
            u.addItems(list(S.SIZE_UNITS))
            u.setCurrentText("MB")
            return n, u
        self.min_n, self.min_unit = size_row()
        self.min_on, row = onoff([self.min_n, self.min_unit])
        lay.addRow(_("Größer als:"), row)
        self.max_n, self.max_unit = size_row()
        self.max_on, row = onoff([self.max_n, self.max_unit])
        lay.addRow(_("Kleiner als:"), row)

        def date_row(label):
            d = QDateTimeEdit(QDateTime.currentDateTime().addDays(-30), calendarPopup=True)
            d.setDisplayFormat(_("dd.MM.yyyy HH:mm"))
            cb, row = onoff([d], label, stretch=False)
            return cb, d, row
        self.c_after_on, self.c_after, r1 = date_row(_("nach"))
        self.c_before_on, self.c_before, r2 = date_row(_("vor"))
        r1.addSpacing(20)
        r1.addLayout(r2)
        r1.addStretch(1)
        lay.addRow(_("Erzeugt:"), r1)
        self.m_after_on, self.m_after, r1 = date_row(_("nach"))
        self.m_before_on, self.m_before, r2 = date_row(_("vor"))
        r1.addSpacing(20)
        r1.addLayout(r2)
        r1.addStretch(1)
        lay.addRow(_("Geändert:"), r1)
        note = QLabel(_("Erzeugungsdatum: unter Linux nur auf manchen Dateisystemen bekannt (ext4, btrfs ja; "
                      "Netzlaufwerke, FAT oft nicht). Dateien ohne Datum zählen dann nicht als Treffer."))
        note.setWordWrap(True)
        note.setStyleSheet("color: gray")
        lay.addRow(note)

        box = self.dupes_box = QGroupBox(_("Doubletten finden – Dateien mit gleichem …"))
        bl = QHBoxLayout(box)
        self.d_name = QCheckBox(_("Namen"))
        self.d_size = QCheckBox(_("Größe"))
        self.d_hash = QCheckBox(_("Inhalt (Prüfsumme)"))
        self.d_hash.setToolTip(_("Prüfsummen werden nur für Dateien gleicher Größe berechnet."))
        for x in (self.d_name, self.d_size, self.d_hash):
            bl.addWidget(x)
        bl.addStretch(1)
        lay.addRow(box)
        hint = QLabel(_("{links} auf dieselbe Datei zählen nicht als Doubletten.").format(links=FILE_LINKS))
        hint.setStyleSheet("color: gray")
        lay.addRow(hint)
        reset = QPushButton(_("Alle Filter zurücksetzen"))
        reset.setToolTip(_("Alter, Größe, Datum und Doubletten ausschalten und auf die Vorgaben setzen"))
        reset.clicked.connect(self.reset_filters)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(reset)
        lay.addRow(row)
        return w

    def reset_filters(self):
        """Knopf auf „Erweitert“: alle Filter dort aus, Werte wie beim Öffnen des Fensters."""
        for cb in (self.age_min_on, self.age_max_on, self.min_on, self.max_on, self.c_after_on, self.c_before_on,
                   self.m_after_on, self.m_before_on, self.d_name, self.d_size, self.d_hash):
            cb.setChecked(False)
        for spin, unit, n in ((self.age_min_n, self.age_min_unit, 7), (self.age_max_n, self.age_max_unit, 30)):
            spin.setValue(n)
            unit.setCurrentText(_("Tage"))
        for spin, unit in ((self.min_n, self.min_unit), (self.max_n, self.max_unit)):
            spin.setValue(1)
            unit.setCurrentText("MB")
        start = QDateTime.currentDateTime().addDays(-30)
        for d in (self.c_after, self.c_before, self.m_after, self.m_before):
            d.setDateTime(start)

    def reset_fields(self):
        """Knopf „Felder leeren“ und jedes Öffnen des Fensters: alles außer „Suchen in“ wie beim ersten Mal.
        Die Trefferliste bleibt."""
        for edit in (self.name, self.exclude, self.exts, self.content):
            edit.clear()
        self.broken.setChecked(False)
        self.types.setCurrentIndex(0)
        for cb, on in ((self.subdirs, True), (self.follow, True), (self.mounts, False), (self.case, not IS_WIN),
                       (self.part, True), (self.regex, False), (self.any_word, True), (self.whole, False)):
            cb.setChecked(on)
        self._regex_manual = False
        self.reset_filters()
        self.name.setFocus()

    def _special_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.broken = QCheckBox(_("Nur {links} suchen, die ins Leere zeigen").format(links=LINKS))
        lay.addWidget(self.broken)
        hint = QLabel(_("Findet {links}, deren Ziel es nicht (mehr) gibt. Name, Dateityp und Datum gelten weiter; Inhalt, "
                        "Größe und Doubletten passen dazu nicht und sind solange abgeschaltet.").format(links=LINKS))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray")
        lay.addWidget(hint)
        lay.addStretch(1)
        self.broken.toggled.connect(self._update_filters)
        self.types.currentIndexChanged.connect(self._update_filters)
        return w

    def _update_filters(self):
        """„Nur Symlinks ins Leere“ und „Nur Verzeichnisse“: Inhalt, Größe und Doubletten passen zu beiden
        nicht, Endungen nicht zu Verzeichnissen. Beide schließen sich aus. Ist eines an, zeigen der Tab
        „Spezial ●“ bzw. die Hinweise auf den anderen Tabs, warum Felder grau sind."""
        broken = self.broken.isChecked()
        dirs = self.types.currentData() == DIRS
        for x in (self.content_box, self.dupes_box, self.min_on, self.max_on):
            x.setEnabled(not (broken or dirs))
        self.exts.setEnabled(not dirs)
        self.broken.setEnabled(not dirs)
        self.types.model().item(self.dirs_index).setEnabled(not broken)
        self.tabs.setTabText(self.special_index, _("Spezial ●") if broken else _("Spezial"))
        why = (_("● Inhalt, Größe und Doubletten: abgeschaltet wegen Spezial-Suche") if broken else
               _("● Inhalt, Größe und Doubletten: abgeschaltet wegen Suche nach Verzeichnissen"))
        for note in (self.special_note_general, self.special_note_advanced):
            note.setText(why)
            note.setVisible(broken or dirs)

    def _pick_exclude(self):
        """Ordner per Dateiauswahl an „Ordner ausnehmen“ anhängen; die Liste bleibt von Hand änderbar."""
        start = os.path.expanduser(self.root.text().strip() or "~")
        d = pick_dir(self, _("Verzeichnis ausnehmen"), start)
        if not d:
            return
        d = native(d)
        home = native(os.path.expanduser("~"))
        if not IS_WIN and (d == home or d.startswith(home + os.sep)):
            d = "~" + d[len(home):]  # kürzer und gilt auch für andere Benutzer
        entries = list(S.split_list(self.exclude.text()))
        if d not in entries:
            entries.append(d)
        self.exclude.setText("; ".join(entries))

    # --- Bedienung -------------------------------------------------------------------------------------------
    def open_at(self, path):
        """Fenster zeigen. War es geschlossen, beginnt es leer – übersehene Angaben aus der letzten Suche
        verfälschen sonst das Ergebnis. Ist es noch offen, bleibt alles stehen."""
        if not self.isVisible():
            self.reset_fields()
            self.tabs.setCurrentIndex(0)
            self.results.clear()
            self.status.clear()
        if self.worker is None:
            self.root.setText(native(path) if path else os.path.expanduser("~"))
        self.show()
        self.raise_()
        self.activateWindow()
        self.name.setFocus()
        self.name.selectAll()

    def _browse(self):
        d = pick_dir(self, _("Suchen in"), self.root.text())
        if d:
            self.root.setText(native(d))

    def _auto_regex(self, text):
        if not self._regex_manual:
            self.regex.setChecked(S.looks_like_regex(text))

    def spec(self) -> S.Spec:
        broken = self.broken.isChecked()
        dirs = self.types.currentData() == DIRS and not broken
        exts = frozenset() if dirs else S.extensions(self.exts.text())
        if self.types.currentData() in S.TYPE_GROUPS:
            exts |= S.TYPE_GROUPS[self.types.currentData()]
        off = broken or dirs  # Inhalt, Größe, Doubletten gelten nicht

        def ts(on, edit):
            return edit.dateTime().toSecsSinceEpoch() if on.isChecked() else None

        def age(on, n, unit):
            return n.value() * S.UNITS[unit.currentText()] if on.isChecked() else None

        def size(on, n, unit):
            return int(n.value() * S.SIZE_UNITS[unit.currentText()]) if on.isChecked() else None
        return S.Spec(
            root=os.path.expanduser(self.root.text().strip()), name=self.name.text(), case=self.case.isChecked(),
            part=self.part.isChecked(), regex=self.regex.isChecked(), subdirs=self.subdirs.isChecked(),
            follow_links=self.follow.isChecked(), cross_mounts=self.mounts.isChecked(), exts=exts,
            content="" if off else self.content.text(), content_all=self.all_words.isChecked(), whole_words=self.whole.isChecked(),
            age_min=age(self.age_min_on, self.age_min_n, self.age_min_unit),
            age_max=age(self.age_max_on, self.age_max_n, self.age_max_unit),
            exclude=S.split_list(self.exclude.text()), broken_links=broken, dirs_only=dirs,
            size_min=None if off else size(self.min_on, self.min_n, self.min_unit),
            size_max=None if off else size(self.max_on, self.max_n, self.max_unit),
            created_after=ts(self.c_after_on, self.c_after), created_before=ts(self.c_before_on, self.c_before),
            modified_after=ts(self.m_after_on, self.m_after), modified_before=ts(self.m_before_on, self.m_before),
            dupes=frozenset() if off else frozenset(k for k, cb in (("name", self.d_name), ("size", self.d_size), ("hash", self.d_hash))
                            if cb.isChecked()))

    def start(self):
        if self.worker is not None:
            return
        spec = self.spec()
        if not os.path.isdir(spec.root):
            QMessageBox.warning(self, self.windowTitle(), _("Verzeichnis nicht gefunden:\n{root}").format(root=spec.root))
            return
        if spec.age_min is not None and spec.age_max is not None and spec.age_min >= spec.age_max:
            QMessageBox.warning(self, self.windowTitle(), _("Der Altersbereich ist leer: „älter als“ muss kleiner "
                                "sein als „nicht älter als“."))
            return
        for lo, hi, what in ((spec.size_min, spec.size_max, _("Größenbereich")),
                             (spec.created_after, spec.created_before, _("Erzeugungsbereich")),
                             (spec.modified_after, spec.modified_before, _("Änderungsbereich"))):
            if lo is not None and hi is not None and lo >= hi:
                QMessageBox.warning(self, self.windowTitle(), _("Der {what} ist leer: die untere Grenze liegt nicht "
                                                                "unter der oberen.").format(what=what))
                return
        try:
            self.worker = S.SearchWorker(spec)
        except re.error as e:
            QMessageBox.warning(self, self.windowTitle(), _("Ungültiger regulärer Ausdruck:\n{e}").format(e=e))
            return
        self.results.clear()
        self.results.setColumnHidden(COL_GROUP, not spec.dupes)
        self.results.setSortingEnabled(False)  # beim Einfügen nicht dauernd umsortieren
        self.worker.hits.connect(self._add)
        self.worker.progress.connect(lambda t: self.status.setText(_("{n} Treffer · {path}").format(
            n=self.results.topLevelItemCount(), path=native(t))))
        self.worker.finished.connect(self._done)
        self.b_start.setEnabled(False)
        self.b_stop.setEnabled(True)
        self.status.setText(_("Suche läuft …"))
        self.worker.start()

    def stop(self):
        if self.worker is not None:
            self.worker.cancel()
            self.status.setText(_("wird abgebrochen …"))

    def _add(self, hits):
        self.results.addTopLevelItems([_Item(h) for h in hits])

    def _done(self, _hits):
        w, self.worker = self.worker, None
        st = w.searcher.stats
        n = self.results.topLevelItemCount()
        parts = [_("{n} Treffer in {groups} Gruppen").format(n=n, groups=len({i.hit.group for i in self._items()}))
                 if w.searcher.spec.dupes and n else _("{n} Treffer").format(n=n),
                 _("{dirs}, {files} durchsucht").format(dirs=n_dirs(st['dirs']), files=n_files(st['files']))]
        if w.searcher.cancelled:
            parts.insert(0, _("Abgebrochen"))
        if st["errors"]:
            parts.append(_("{dirs} nicht lesbar").format(dirs=n_dirs(st['errors'])))
        if st["skipped_mounts"]:
            parts.append(_("{n} eingehängte Dateisysteme übergangen").format(n=st['skipped_mounts']))
        if st["excluded"]:
            parts.append(_("{dirs} ausgenommen").format(dirs=n_dirs(st['excluded'])))
        if st["up_links"]:
            parts.append(_("{n} {links} nach oben nicht verfolgt").format(n=st['up_links'], links=LINKS))
        if st["no_btime"]:
            parts.append(_("{n} ohne Erzeugungsdatum übergangen").format(n=st['no_btime']))
        self.status.setText(" · ".join(parts))
        self.results.setSortingEnabled(True)
        self.results.sortByColumn(COL_GROUP if w.searcher.spec.dupes else COL_DIR, Qt.AscendingOrder)
        self.b_start.setEnabled(True)
        self.b_stop.setEnabled(False)

    def eventFilter(self, obj, e):
        """Tooltip über der Ordnerspalte: der volle Pfad, aber nur wenn er gekürzt dargestellt wird."""
        if e.type() == QEvent.ToolTip and obj is self.results.viewport():
            idx = self.results.indexAt(e.pos())
            if idx.isValid() and idx.column() == COL_DIR:
                text = self.dir_tooltip(idx)
                if text:
                    QToolTip.showText(e.globalPos(), text, self.results.viewport(), self.results.visualRect(idx))
                else:
                    QToolTip.hideText()
                return True
        return super().eventFilter(obj, e)

    def dir_tooltip(self, idx) -> str:
        """Voller Ordnerpfad, wenn er in der Spalte nicht ganz hineinpasst, sonst ""."""
        text = idx.data() or ""
        # Innenabstand der Zelle grob abziehen (stilabhängig, einige Pixel)
        fits = self.results.fontMetrics().horizontalAdvance(text) <= self.results.visualRect(idx).width() - 8
        return "" if fits else text

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.worker is not None:
            self.stop()
            return
        super().keyPressEvent(e)

    def closeEvent(self, e):
        self.stop()
        super().closeEvent(e)

    # --- Treffer verwenden ---------------------------------------------------------------------------------
    def _items(self):
        return [self.results.topLevelItem(i) for i in range(self.results.topLevelItemCount())]

    def _selected_paths(self):
        return [it.hit.path for it in self.results.selectedItems()]

    def show_in_panel(self, item):
        p = item.hit.path
        self.win.active.set_path(os.path.dirname(p), select=os.path.basename(p))
        self.win.active.view.setFocus()
        self.win.activateWindow()
        self.win.raise_()

    def _prune(self):
        """Nach Verschieben/Papierkorb: Treffer entfernen, die es nicht mehr gibt."""
        for it in self._items():
            if not os.path.lexists(it.hit.path):
                self.results.takeTopLevelItem(self.results.indexOfTopLevelItem(it))

    def _make_actions(self):
        """Wie in der Dateiansicht, mit denselben Tasten – gelten, solange die Ergebnisliste den Fokus hat."""
        def act(text, slot, *keys):
            a = QAction(text, self.results)
            a.setShortcuts([QKeySequence(k) for k in keys])
            a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
            a.triggered.connect(lambda _c=False: slot())
            self.results.addAction(a)
            return a
        self.a_view = act(_("Ansehen (interner Viewer)"), self.view_hit, "F3")
        self.a_edit = act(_("Bearbeiten"), self.edit_hit, "F4")
        self.a_copy = act(_("Kopieren in die aktive Ansicht …"), lambda: self.copy_move("copy"), "F5")
        self.a_move = act(_("Verschieben in die aktive Ansicht …"), lambda: self.copy_move("move"), "F6")
        self.a_trash = act(_("In den Papierkorb …"), lambda: self._remove(self._selected_paths(), False), "Del", "F8")
        self.a_delete = act(_("Endgültig löschen …"), lambda: self._remove(self._selected_paths(), True), "Alt+Del")
        self.a_props = act(_("Eigenschaften"), self.properties, "Alt+Return")
        self.a_name = act(_("Kopiere Name"), lambda: self.copy_text("name"), "Ctrl+Shift+N")
        self.a_full = act(_("Kopiere Name mit Pfad"), lambda: self.copy_text("full"), "Ctrl+Shift+C")
        self.a_dir = act(_("Kopiere Pfad"), lambda: self.copy_text("dir"), "Ctrl+Shift+P")

    def _current_file(self):
        """Datei für F3/F4: die unter dem Cursor, wenn sie ausgewählt ist, sonst die erste ausgewählte Datei."""
        sel = [it for it in self.results.selectedItems() if not it.hit.is_dir]
        cur = self.results.currentItem()
        it = cur if cur in sel else (sel[0] if sel else None)
        if it is None:
            self.status.setText(_("Bitte eine Datei auswählen."))
        return it.hit.path if it else None

    def view_hit(self):
        """Interner Viewer; Bild auf/ab blättert durch die Treffer (bei mehreren ausgewählten: durch diese)."""
        path = self._current_file()
        if path:
            files = [it.hit.path for it in self._items() if not it.hit.is_dir]
            marked = [it.hit.path for it in self.results.selectedItems() if not it.hit.is_dir]
            self.win.view_file(path, files=files, marked=marked)

    def edit_hit(self):
        path = self._current_file()
        if path:
            self.win.edit_file(path)

    def copy_move(self, op):
        paths, dest = self._selected_paths(), self.win.active.path
        if paths and dest:
            self.win.confirm_op(op, paths, dest, on_done=self._prune if op == "move" else None, parent=self)

    def properties(self):
        paths = self._selected_paths()
        if paths:
            self.win.show_properties(paths)

    def copy_text(self, what):
        """Wie Strg+Umschalt+N/C/P in der Dateiansicht: Namen, Namen mit Pfad oder Ordner (jeder nur einmal)."""
        paths = self._selected_paths()
        if what == "name":
            lines = [os.path.basename(p) for p in paths]
        elif what == "dir":
            lines = list(dict.fromkeys(native(os.path.dirname(p)) for p in paths))
        else:
            lines = [native(p) for p in paths]
        if lines:
            QApplication.clipboard().setText("\n".join(lines))

    def compare(self, a, b):
        diff.compare(a, b, self.win.settings, self.win, native(a), native(b))

    def _menu(self, pos):
        items = self.results.selectedItems()
        if not items:
            return
        paths = self._selected_paths()
        dest = self.win.active.path
        m = QMenu(self)
        files = [it.hit.path for it in items if not it.hit.is_dir]
        if len(items) == 1:
            h = items[0].hit
            if h.is_dir:
                m.addAction(_("Verzeichnis öffnen"), lambda: self.win.navigate(h.path))
            else:
                m.addAction(_("Öffnen"), lambda: self.win.open_file(h.path))
            m.addAction(_("In der aktiven Ansicht zeigen"), lambda: self.show_in_panel(items[0]))
        if files:
            m.addAction(self.a_view)
            m.addAction(self.a_edit)
            if len(items) == 1:
                self.win._open_with_menu(m, files[0])
        if len(files) == 2 and len(items) == 2 and all(diff.is_text(p) for p in files):
            m.addAction(_("Vergleichen"), lambda: self.compare(*files))
        m.addSeparator()
        if dest:
            # lange Pfade in der Mitte kürzen, sonst rücken die Tastenkürzel aus dem Bild
            shown = m.fontMetrics().elidedText(native(dest), Qt.ElideMiddle, 360).replace("&", "&&")
            self.a_copy.setText(_("Kopieren nach {shown} …").format(shown=shown))
            self.a_move.setText(_("Verschieben nach {shown} …").format(shown=shown))
            m.addAction(self.a_copy)
            m.addAction(self.a_move)
        m.addAction(self.a_trash)
        m.addAction(self.a_delete)
        m.addSeparator()
        m.addAction(self.a_name)
        m.addAction(self.a_full)
        m.addAction(self.a_dir)
        m.addSeparator()
        m.addAction(_("Aus der Liste entfernen"), lambda: [self.results.takeTopLevelItem(
            self.results.indexOfTopLevelItem(it)) for it in items])
        m.addAction(self.a_props)
        run_modal(m, self.results.viewport().mapToGlobal(pos))

    def _remove(self, paths, permanent):
        """Entf/F8: in den Papierkorb, Alt+Entf: endgültig löschen – wie in der Dateiansicht. Gelöschte
        Treffer verschwinden danach aus der Liste."""
        if not paths:
            return
        what = native(paths[0]) if len(paths) == 1 else _("{n} Elemente").format(n=len(paths))
        if permanent:
            q = _("{what} endgültig löschen?\nDies kann nicht rückgängig gemacht werden!").format(what=what)
        else:
            q = _("{what} in den Papierkorb verschieben?").format(what=what)
        if QMessageBox.question(self, self.windowTitle(), q) != QMessageBox.Yes:
            return
        self.win._start("delete" if permanent else "trash", [(clean(p), None) for p in paths], False,
                        on_done=self._prune)

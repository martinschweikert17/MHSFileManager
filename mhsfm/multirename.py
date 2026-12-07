"""Mehrere Dateien auf einmal umbenennen.

Zwei Arten, den neuen Namen zu bilden:
  - Nummerieren: Textanfang + laufende Nummer (Start, Schrittweite, Stellen) + Textende + Endung
  - Suchen & Ersetzen: im Namen (wahlweise ohne Endung), auch als regulärer Ausdruck, dazu Schreibweise

Die Vorschau zeigt jeden neuen Namen und markiert Konflikte (doppelte Namen, vorhandene Dateien, unzulässige
Zeichen) – dann ist „Umbenennen“ gesperrt. Ausgeführt wird in zwei Schritten über temporäre Namen, so gehen
auch Tauschungen (a→b, b→a) und reine Groß-/Kleinschreibungs-Änderungen unter Windows. Bei einem Fehler
wird zurückgerollt, soweit möglich.

Rein rechnende Teile (new_names, conflicts, rename_all) sind ohne Oberfläche testbar.
"""
import os
import re
import sys
import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImageReader, QPalette, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QSpinBox,
                               QStyle, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import descriptions
from .panel import name_key
from .i18n import _, ngettext

IS_WIN = sys.platform == "win32"
_WIN_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WIN_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.I)
THUMB = QSize(240, 180)

ORDERS = [("view", _("wie in der Ansicht")), ("name", _("Name")), ("mtime", _("Änderungsdatum")), ("size", _("Größe"))]
CASES = [("keep", _("unverändert")), ("lower", _("klein")), ("upper", _("GROSS")), ("title", _("Erster Buchstabe groß"))]


# -- Rechnen ---------------------------------------------------------------------------------------
def split_ext(name, is_dir=False):
    """('Urlaub', '.jpg'); Ordner und versteckte Dateien ohne weitere Endung haben keine."""
    if is_dir:
        return name, ""
    stem, ext = os.path.splitext(name)
    return (stem, ext) if stem else (name, "")


def order_paths(paths, order):
    if order == "name":
        return sorted(paths, key=lambda p: name_key(os.path.basename(p)))  # wie die Dateiliste
    if order in ("mtime", "size"):
        def key(p):
            try:
                st = os.stat(p)
            except OSError:
                return 0
            return st.st_mtime if order == "mtime" else st.st_size
        return sorted(paths, key=key)
    return list(paths)


def new_names(paths, opts):
    """Neue Namen (nur Name, ohne Verzeichnis) für paths in dieser Reihenfolge.

    opts['mode'] == 'number': prefix, start, step, digits (0 = so viele wie nötig), suffix,
                              keep_ext (True) bzw. ext (Text, wenn keep_ext False)
    opts['mode'] == 'replace': find, replace, regex, case_sensitive, whole_name (False = Endung bleibt),
                               case ('keep'/'lower'/'upper'/'title')
    Ein ungültiger regulärer Ausdruck wirft re.error."""
    out = []
    if opts.get("mode", "number") == "number":
        start, step = opts.get("start", 1), opts.get("step", 1) or 1
        last = start + step * (len(paths) - 1)
        digits = opts.get("digits", 0) or len(str(max(abs(start), abs(last))))
        for i, p in enumerate(paths):
            name = os.path.basename(p)
            _stem, ext = split_ext(name, os.path.isdir(p))
            n = start + i * step
            num = ("-" if n < 0 else "") + str(abs(n)).zfill(digits)
            end = ext if opts.get("keep_ext", True) else opts.get("ext", "")
            out.append(f"{opts.get('prefix', '')}{num}{opts.get('suffix', '')}{end}")
        return out
    find, repl = opts.get("find", ""), opts.get("replace", "")
    flags = 0 if opts.get("case_sensitive") else re.I
    pattern = re.compile(find if opts.get("regex") else re.escape(find), flags) if find else None
    for p in paths:
        name = os.path.basename(p)
        stem, ext = (name, "") if opts.get("whole_name") else split_ext(name, os.path.isdir(p))
        if pattern is not None:
            stem = pattern.sub(repl if opts.get("regex") else repl.replace("\\", "\\\\"), stem)
        stem = _apply_case(stem, opts.get("case", "keep"))
        out.append(stem + ext)
    return out


def _apply_case(s, case):
    if case == "lower":
        return s.lower()
    if case == "upper":
        return s.upper()
    if case == "title":
        return s[:1].upper() + s[1:].lower()
    return s


def _key(name):
    return name.lower() if IS_WIN else name  # Windows unterscheidet nicht nach Groß-/Kleinschreibung


def invalid_reason(name):
    if not name or name in (".", ".."):
        return _("leerer Name")
    if "/" in name or "\0" in name:
        return _("„/“ ist im Namen nicht erlaubt")
    if IS_WIN:
        if _WIN_BAD.search(name):
            return _('unter Windows nicht erlaubt: < > : " / \\ | ? *')
        if name.rstrip(". ") != name:
            return _("unter Windows nicht erlaubt: Punkt oder Leerzeichen am Ende")
        if _WIN_RESERVED.match(name):
            return _("unter Windows reservierter Name")
    return ""


def ext_change(path, name):
    """Hinweis, wenn sich die Dateiendung ändern würde ('' sonst). Nur die Schreibweise (.JPG → .jpg)
    zählt nicht. Das sperrt das Umbenennen nicht, ist aber meist ein Versehen."""
    is_dir = os.path.isdir(path)
    old, new = split_ext(os.path.basename(path), is_dir)[1], split_ext(name, is_dir)[1]
    if old.lower() == new.lower():
        return ""
    if not new:
        return _("Endung „{old}“ fällt weg").format(old=old)
    if not old:
        return _("bekommt die Endung „{new}“").format(new=new)
    return _("Endung ändert sich: „{old}“ → „{new}“").format(old=old, new=new)


def conflicts(paths, names):
    """Je Eintrag '' (in Ordnung) oder ein Grund, warum nicht umbenannt werden kann."""
    sources = {_key(os.path.join(os.path.dirname(p), os.path.basename(p))) for p in paths}
    seen = {}
    for i, (p, n) in enumerate(zip(paths, names)):
        seen.setdefault(_key(os.path.join(os.path.dirname(p), n)), []).append(i)
    out = []
    for p, n in zip(paths, names):
        why = invalid_reason(n)
        target = os.path.join(os.path.dirname(p), n)
        if not why and len(seen[_key(target)]) > 1:
            why = _("Name kommt mehrfach vor")
        if not why and n != os.path.basename(p) and os.path.lexists(target) and _key(target) not in sources:
            why = _("eine Datei mit diesem Namen gibt es schon")
        out.append(why)
    return out


def rename_all(paths, names):
    """Umbenennen in zwei Schritten (über temporäre Namen). Rückgabe: (umbenannt, Fehlertexte).
    Schlägt der erste Schritt fehl, wird alles zurückgenommen; im zweiten bleibt eine Datei, die nicht an
    ihr Ziel kann, unter ihrem alten Namen."""
    todo = [(p, os.path.join(os.path.dirname(p), n)) for p, n in zip(paths, names) if os.path.basename(p) != n]
    stamp = f".mhsfm-mv-{os.getpid()}-{int(time.time() * 1000) % 100000}"
    staged, errors = [], []
    for i, (src, dst) in enumerate(todo):
        tmp = os.path.join(os.path.dirname(src), f"{stamp}-{i}")
        try:
            os.rename(src, tmp)
        except OSError as e:
            errors.append(f"{os.path.basename(src)}: {e.strerror or e}")
            for s, _d, t in reversed(staged):  # zurücknehmen
                try:
                    os.rename(t, s)
                except OSError as e2:
                    errors.append(_("{basename} liegt noch als {basename2} vor: {strerror}").format(basename=os.path.basename(s), basename2=os.path.basename(t), strerror=e2.strerror))
            return 0, errors
        staged.append((src, dst, tmp))
    done, moved = 0, []
    for src, dst, tmp in staged:
        try:
            if os.path.lexists(dst):  # inzwischen entstanden – nicht überschreiben
                raise FileExistsError(17, _("Ziel existiert bereits"))
            os.rename(tmp, dst)
            done += 1
            moved.append((src, dst))
        except OSError as e:
            errors.append(f"{os.path.basename(src)} → {os.path.basename(dst)}: {e.strerror or e}")
            try:
                os.rename(tmp, src)
            except OSError as e2:
                errors.append(_("{basename} liegt noch als {basename2} vor: {strerror}").format(basename=os.path.basename(src), basename2=os.path.basename(tmp), strerror=e2.strerror))
    descriptions.renamed(moved)  # Beschreibungen in descript.ion mitnehmen (Attribute wandern von selbst)
    return done, errors


# -- Vorschaubild ----------------------------------------------------------------------------------
def thumbnail(path, size=THUMB):
    """(QPixmap oder None, (Breite, Höhe) oder None) – nur für Bilder, die Qt lesen kann. Liest verkleinert
    (schnell auch bei großen Fotos) und dreht nach der EXIF-Ausrichtung."""
    if os.path.isdir(path):
        return None, None
    r = QImageReader(path)
    r.setAutoTransform(True)
    if not r.canRead():
        return None, None
    full = r.size()  # vor dem Drehen
    box = QSize(max(size.width(), size.height()) * 2, max(size.width(), size.height()) * 2)
    if full.isValid() and (full.width() > box.width() or full.height() > box.height()):
        r.setScaledSize(full.scaled(box, Qt.KeepAspectRatio))  # schon beim Lesen verkleinern
    img = r.read()
    if img.isNull():
        return None, None
    dims = None
    if full.isValid():  # gedreht? dann Breite und Höhe tauschen
        rotated = (img.width() > img.height()) != (full.width() > full.height())
        dims = (full.height(), full.width()) if rotated else (full.width(), full.height())
    pm = QPixmap.fromImage(img)
    if pm.width() > size.width() or pm.height() > size.height():
        pm = pm.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return pm, dims


# -- Dialog ----------------------------------------------------------------------------------------
class MultiRenameDialog(QDialog):
    def __init__(self, paths, settings=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_("Markierte umbenennen ({n})").format(n=len(paths)))
        self.paths_view = list(paths)
        self.paths = list(paths)
        self.names = []
        self.reasons = []
        self.warnings = []
        self.settings = settings
        self.renamed, self.errors = 0, []

        # Liste
        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels(["", _("Name"), _("Neuer Name")])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        h = self.tree.header()
        h.setSectionResizeMode(0, QHeaderView.Fixed)
        h.resizeSection(0, 26)
        h.setSectionResizeMode(1, QHeaderView.Interactive)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        h.resizeSection(1, 260)
        self.tree.currentItemChanged.connect(self._show_current)
        self._ok_icon = self.style().standardIcon(QStyle.SP_DialogApplyButton)
        self._bad_icon = self.style().standardIcon(QStyle.SP_MessageBoxCritical)
        self._warn_icon = self.style().standardIcon(QStyle.SP_MessageBoxWarning)
        self._warn_color = QColor("#d08000")
        self._same_icon = QIcon()  # unverändert: kein Symbol, Name grau
        self._grey = self.palette().color(QPalette.Disabled, QPalette.Text)

        self.order = QComboBox()
        for key, title in ORDERS:
            self.order.addItem(title, key)
        self.order.currentIndexChanged.connect(self._reorder)
        self.summary = QLabel()
        top = QHBoxLayout()
        top.addWidget(QLabel(_("<b>Diese Dateien werden umbenannt</b>")))
        top.addStretch(1)
        top.addWidget(QLabel(_("Reihenfolge:")))
        top.addWidget(self.order)

        # Vorschau rechts
        self.thumb = QLabel()
        self.thumb.setFixedSize(THUMB)
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setFrameShape(QFrame.StyledPanel)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.info.setMaximumWidth(THUMB.width())
        side = QVBoxLayout()
        side.addWidget(QLabel(_("<b>Vorschau</b>")))
        side.addWidget(self.thumb)
        side.addWidget(self.info)
        side.addStretch(1)

        mid = QHBoxLayout()
        mid.addWidget(self.tree, 1)
        mid.addLayout(side)

        # Einstellungen
        self.tabs = QTabWidget()
        self.tabs.addTab(self._number_tab(), _("Nummerieren"))
        self.tabs.addTab(self._replace_tab(), _("Suchen && Ersetzen"))
        self.tabs.currentChanged.connect(self._update)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = self.buttons.button(QDialogButtonBox.Ok)
        self.ok.setText(_("Umbenennen"))
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addLayout(mid, 1)
        lay.addWidget(self.tabs)
        bottom = QHBoxLayout()
        bottom.addWidget(self.summary, 1)
        bottom.addWidget(self.buttons)
        lay.addLayout(bottom)

        self._load_settings()
        self._reorder()
        self.resize(900, 640)
        if self.tree.topLevelItemCount():
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        QTimer.singleShot(0, lambda: (self.prefix.setFocus(), self.prefix.selectAll())
                          if self.tabs.currentIndex() == 0 else self.find.setFocus())

    # -- Reiter ---------------------------------------------------------------------------------------
    def _number_tab(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setVerticalSpacing(3)
        self.prefix = QLineEdit()
        self.prefix.setPlaceholderText(_("z.B. Urlaub_"))
        self.start = QSpinBox()
        self.start.setRange(-999999, 999999)
        self.start.setValue(1)
        self.step = QSpinBox()
        self.step.setRange(1, 10000)
        self.digits = QSpinBox()
        self.digits.setRange(0, 12)
        self.digits.setSpecialValueText(_("auto"))
        self.digits.setValue(3)
        self.suffix = QLineEdit()
        self.suffix.setPlaceholderText(_("optional"))
        self.keep_ext = QCheckBox(_("Endung beibehalten"))
        self.keep_ext.setChecked(True)
        self.ext = QLineEdit()
        self.ext.setPlaceholderText(".jpg")
        self.ext.setEnabled(False)
        self.keep_ext.toggled.connect(lambda on: self.ext.setEnabled(not on))
        for col, (label, widget) in enumerate(((_("Textanfang"), self.prefix), ("Start #", self.start),
                                               (_("Schritt"), self.step), (_("Stellen"), self.digits),
                                               (_("Textende"), self.suffix))):
            g.addWidget(QLabel(label), 0, col, Qt.AlignHCenter | Qt.AlignBottom)
            g.addWidget(widget, 1, col)
        g.setColumnStretch(0, 3)
        g.setColumnStretch(4, 2)
        row = QHBoxLayout()
        row.addWidget(self.keep_ext)
        row.addWidget(QLabel("sonst:"))
        row.addWidget(self.ext)
        row.addStretch(1)
        g.addLayout(row, 2, 0, 1, 5)
        g.setRowStretch(3, 1)
        for wdg in (self.prefix, self.suffix, self.ext):
            wdg.textChanged.connect(self._update)
        for wdg in (self.start, self.step, self.digits):
            wdg.valueChanged.connect(self._update)
        self.keep_ext.toggled.connect(self._update)
        return w

    def _replace_tab(self):
        w = QWidget()
        f = QFormLayout(w)
        self.find = QLineEdit()
        self.find.setPlaceholderText(_("Text oder regulärer Ausdruck"))
        self.repl = QLineEdit()
        self.repl.setPlaceholderText(_("leer = entfernen; bei regulären Ausdrücken \\1 für die erste Gruppe"))
        self.regex = QCheckBox(_("Regulärer Ausdruck"))
        self.case_sens = QCheckBox(_("Groß-/Kleinschreibung beachten"))
        self.whole = QCheckBox(_("Auch die Endung ändern"))
        self.case = QComboBox()
        for key, title in CASES:
            self.case.addItem(title, key)
        opts = QHBoxLayout()
        for c in (self.regex, self.case_sens, self.whole):
            opts.addWidget(c)
        opts.addStretch(1)
        f.addRow(_("Suchen:"), self.find)
        f.addRow(_("Ersetzen durch:"), self.repl)
        f.addRow("", opts)
        f.addRow(_("Schreibweise:"), self.case)
        for wdg in (self.find, self.repl):
            wdg.textChanged.connect(self._update)
        for c in (self.regex, self.case_sens, self.whole):
            c.toggled.connect(self._update)
        self.case.currentIndexChanged.connect(self._update)
        return w

    # -- Einstellungen merken -------------------------------------------------------------------------
    # Nur Einstellungen, keine Namen: Präfix, Suffix, Endung, Suchen und Ersetzen sind jedes Mal leer
    _KEYS = ("start", "step", "digits", "keep_ext", "regex", "case_sens", "whole", "case", "order", "tab")
    _FORGET = ("prefix", "suffix", "ext", "find", "repl")  # früher gemerkt: beim Öffnen entfernen

    def _widget_value(self, key):
        w = {"tab": self.tabs}.get(key) or getattr(self, key)
        if isinstance(w, QLineEdit):
            return w.text()
        if isinstance(w, QSpinBox):
            return w.value()
        if isinstance(w, QCheckBox):
            return w.isChecked()
        if isinstance(w, QComboBox):
            return w.currentData()
        return w.currentIndex()

    def _load_settings(self):
        if self.settings is None:
            return
        for key in self._FORGET:
            self.settings.remove(f"multirename/{key}")
        for key in self._KEYS:
            v = self.settings.value(f"multirename/{key}")
            if v is None:
                continue
            w = {"tab": self.tabs}.get(key) or getattr(self, key)
            try:
                if isinstance(w, QLineEdit):
                    w.setText(str(v))
                elif isinstance(w, QSpinBox):
                    w.setValue(int(v))
                elif isinstance(w, QCheckBox):
                    w.setChecked(v in (True, "true", "1", 1))
                elif isinstance(w, QComboBox):
                    i = w.findData(v)
                    if i >= 0:
                        w.setCurrentIndex(i)
                else:
                    w.setCurrentIndex(int(v))
            except (TypeError, ValueError):
                pass

    def _save_settings(self):
        if self.settings is not None:
            for key in self._KEYS:
                self.settings.setValue(f"multirename/{key}", self._widget_value(key))

    # -- Berechnen und anzeigen -----------------------------------------------------------------------
    def options(self):
        if self.tabs.currentIndex() == 0:
            return {"mode": "number", "prefix": self.prefix.text(), "start": self.start.value(),
                    "step": self.step.value(), "digits": self.digits.value(), "suffix": self.suffix.text(),
                    "keep_ext": self.keep_ext.isChecked(), "ext": self.ext.text()}
        return {"mode": "replace", "find": self.find.text(), "replace": self.repl.text(),
                "regex": self.regex.isChecked(), "case_sensitive": self.case_sens.isChecked(),
                "whole_name": self.whole.isChecked(), "case": self.case.currentData()}

    def _reorder(self):
        cur = self.tree.currentItem()
        keep = cur.data(0, Qt.UserRole) if cur else None
        self.paths = order_paths(self.paths_view, self.order.currentData())
        self.tree.clear()
        for p in self.paths:
            it = QTreeWidgetItem(["", os.path.basename(p), ""])
            it.setData(0, Qt.UserRole, p)
            self.tree.addTopLevelItem(it)
            if p == keep:
                self.tree.setCurrentItem(it)
        self._update()

    def _update(self):
        try:
            self.names = new_names(self.paths, self.options())
            regex_error = ""
        except re.error as e:
            self.names = [os.path.basename(p) for p in self.paths]
            regex_error = _("Regulärer Ausdruck fehlerhaft: {e}").format(e=e)
        self.reasons = conflicts(self.paths, self.names)
        self.warnings = [ext_change(p, n) for p, n in zip(self.paths, self.names)]
        changed = bad = warned = 0
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            p, n, why, warn = self.paths[i], self.names[i], self.reasons[i], self.warnings[i]
            same = n == os.path.basename(p)
            it.setText(2, n)
            if why:
                icon, color = self._bad_icon, self.tree.palette().color(QPalette.Text)
            elif same:
                icon, color = self._same_icon, self._grey
            elif warn:
                icon, color = self._warn_icon, self._warn_color
            else:
                icon, color = self._ok_icon, self.tree.palette().color(QPalette.Text)
            it.setIcon(0, icon)
            it.setForeground(2, color)
            tip = why or (_("bleibt unverändert") if same else warn)
            warned += bool(warn) and not why and not same
            for c in range(3):
                it.setToolTip(c, tip)
            bad += bool(why)
            changed += not why and not same
        if regex_error:
            text, ok = regex_error, False
        elif bad:
            text, ok = ngettext("{n} Konflikt – bitte Namen anpassen (Maus über das rote Symbol zeigt den Grund).",
                                  "{n} Konflikte – bitte Namen anpassen (Maus über das rote Symbol zeigt den Grund).",
                                  bad).format(n=bad), False
        else:
            text, ok = _("{changed} von {n} werden umbenannt.").format(changed=changed, n=len(self.paths)), changed > 0
            if warned:
                text += (f" <span style='color:{self._warn_color.name()}'>"
                         + _("Achtung: bei {n} ändert sich die Dateiendung (gelbes Symbol).").format(n=warned)
                         + "</span>")
        self.summary.setText(text)
        self.ok.setEnabled(ok)
        self._show_current(self.tree.currentItem())

    def _show_current(self, item, _prev=None):
        if item is None:
            self.thumb.clear()
            self.info.clear()
            return
        p = item.data(0, Qt.UserRole)
        if getattr(self, "_thumb_for", None) != p:
            self._thumb_for = p
            pm, dims = thumbnail(p)
            self._dims = dims
            if pm is None:
                self.thumb.setPixmap(QPixmap())
                icon = self.style().standardIcon(QStyle.SP_DirIcon if os.path.isdir(p) else QStyle.SP_FileIcon)
                self.thumb.setPixmap(icon.pixmap(64, 64))
            else:
                self.thumb.setPixmap(pm)
        lines = [f"<b>{_esc(os.path.basename(p))}</b>"]
        i = self.tree.indexOfTopLevelItem(item)
        if 0 <= i < len(self.names) and self.names[i] != os.path.basename(p):
            lines.append(f"→ <b>{_esc(self.names[i])}</b>")
        try:
            st = os.stat(p)
            lines.append(time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(st.st_mtime)))
            if not os.path.isdir(p):
                from .panel import human_size
                lines.append(human_size(st.st_size))
        except OSError:
            pass
        if self._dims:
            lines.append(_("{w} × {h} Pixel").format(w=self._dims[0], h=self._dims[1]))
        if 0 <= i < len(self.reasons) and self.reasons[i]:
            lines.append(f"<span style='color:#d33'>{_esc(self.reasons[i])}</span>")
        elif 0 <= i < len(self.warnings) and self.warnings[i] and self.names[i] != os.path.basename(p):
            lines.append(f"<span style='color:{self._warn_color.name()}'>{_esc(self.warnings[i])}</span>")
        self.info.setText("<br>".join(lines))

    def _accept(self):
        self._update()
        if not self.ok.isEnabled():
            return
        self._save_settings()
        self.renamed, self.errors = rename_all(self.paths, self.names)
        self.accept()

    def result_names(self):
        """Neue Namen der tatsächlich umbenannten Einträge (zum Markieren in der Ansicht)."""
        return [n for p, n in zip(self.paths, self.names) if os.path.basename(p) != n]


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

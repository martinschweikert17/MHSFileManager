"""Eigenschaften-Dialog: Angaben zu Dateien und Ordnern, unter Linux/macOS mit Zugriffsrechten (wie chmod)."""
import os
import stat
import sys
import threading
import time

from PySide6.QtCore import QDateTime, QFileInfo, QObject, QRegularExpression, Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication, QRegularExpressionValidator
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileIconProvider, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QTabWidget, QVBoxLayout,
                               QWidget)

from . import APP_NAME, descriptions, filetype
from .panel import human_size, native
from .i18n import _, n_dirs, n_files, num

IS_WIN = sys.platform.startswith("win")

# Zeilen und Spalten der Rechte-Tabelle: (Bezeichnung, (Lesen, Schreiben, Ausführen))
_CLASSES = ((_("Eigentümer"), (stat.S_IRUSR, stat.S_IWUSR, stat.S_IXUSR)),
            (_("Gruppe"), (stat.S_IRGRP, stat.S_IWGRP, stat.S_IXGRP)),
            (_("Andere"), (stat.S_IROTH, stat.S_IWOTH, stat.S_IXOTH)))
_SPECIAL = (("Set-UID", stat.S_ISUID, _("Programm läuft mit den Rechten des Eigentümers")),
            ("Set-GID", stat.S_ISGID, _("Programm läuft mit den Rechten der Gruppe; in Verzeichnissen erben neue "
                                      "Einträge die Gruppe des Verzeichnisses")),
            ("Sticky", stat.S_ISVTX, _("In Verzeichnissen dürfen nur Eigentümer ihre Einträge löschen oder umbenennen "
                                     "(wie bei /tmp)")))


def _user(uid):
    try:
        import pwd
        return pwd.getpwuid(uid).pw_name
    except (ImportError, KeyError):
        return str(uid)


def _group(gid):
    try:
        import grp
        return grp.getgrgid(gid).gr_name
    except (ImportError, KeyError):
        return str(gid)


def _display_name(path):
    return os.path.basename(path.rstrip("/\\")) or native(path)


def _sel(text):
    """Label mit Klartext (kein HTML aus Dateinamen), per Maus markier- und kopierbar."""
    lbl = QLabel(text)
    lbl.setTextFormat(Qt.PlainText)
    lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
    lbl.setWordWrap(True)
    return lbl


def _fmt_time(t):
    return QDateTime.fromSecsSinceEpoch(int(t)).toString(_("dd.MM.yyyy HH:mm:ss"))


def _stat(path):
    """stat() des Ziels (chmod wirkt bei Links auf das Ziel); None bei defektem Link o.ä."""
    try:
        return os.stat(path)
    except OSError:
        return None


class _SizeCounter(QObject):
    """Zählt im Hintergrund Größe und Anzahl der enthaltenen Dateien und Ordner.

    Bewusst ohne Qt-Elternobjekt: Das Objekt muss weiterleben, bis der Thread endet, auch wenn
    der Dialog vorher geschlossen wird."""
    # Bytes als float (exakt bis 2^53 = 8 PiB): int liefe über 2^31 hinaus über
    progress = Signal(float, int, int, bool)  # Bytes, Dateien, Ordner, fertig

    def __init__(self, paths):
        super().__init__()
        self.paths = paths
        self.cancelled = False

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        total = files = dirs = 0
        stack, last = [], 0.0
        for p in self.paths:
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if stat.S_ISDIR(st.st_mode):
                stack.append(p)
            else:
                files += 1
                total += st.st_size
        while stack and not self.cancelled:
            try:
                with os.scandir(stack.pop()) as it:
                    for e in it:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                dirs += 1
                                stack.append(e.path)
                            else:
                                files += 1
                                total += e.stat(follow_symlinks=False).st_size
                        except OSError:
                            pass
            except OSError:
                pass
            now = time.monotonic()
            if now - last > 0.25:
                last = now
                self.progress.emit(total, files, dirs, False)
        if not self.cancelled:
            self.progress.emit(total, files, dirs, True)


class PropertiesDialog(QDialog):
    """Eigenschaften eines oder mehrerer Elemente. changed(dirs) meldet geänderte Verzeichnisse."""
    changed = Signal(list)

    def __init__(self, paths, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.paths = list(paths)
        self._counter = None
        self._sync = False
        single = len(self.paths) == 1
        what = _display_name(self.paths[0]) if single else _("{n} Elemente").format(n=len(self.paths))
        self.setWindowTitle(_("Eigenschaften – {what}").format(what=what))

        tabs = QTabWidget()
        tabs.addTab(self._general_tab(), _("Allgemein"))
        self.perm_checks = {}
        if not IS_WIN:
            tabs.addTab(self._permissions_tab(), _("Berechtigungen"))

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Apply | QDialogButtonBox.Cancel)
        bb.accepted.connect(lambda: self._apply() and self.accept())
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.Apply).clicked.connect(self._apply)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(bb)
        self.resize(460, self.sizeHint().height())

    # -- Allgemein ----------------------------------------------------------
    def _general_tab(self):
        w = QWidget()
        form = QFormLayout(w)
        form.setLabelAlignment(Qt.AlignRight)
        sel = _sel
        paths = self.paths
        first = paths[0]
        icon = QLabel()
        icon.setPixmap(QFileIconProvider().icon(QFileInfo(first)).pixmap(32, 32))
        head = QHBoxLayout()
        head.addWidget(icon)
        title = sel(_display_name(first) if len(paths) == 1 else _("{n} Elemente").format(n=len(paths)))
        f = QFont(title.font())
        f.setBold(True)
        title.setFont(f)
        head.addWidget(title, 1)
        form.addRow(head)

        dir_count = sum(1 for p in paths if os.path.isdir(p))
        if len(paths) == 1:
            p = first
            if os.path.islink(p):
                try:
                    target = os.readlink(p)
                except OSError:
                    target = "?"
                kind = _("Symbolischer Link") + ("" if os.path.exists(p) else _(" (Ziel fehlt)"))
                form.addRow(_("Typ:"), sel(kind))
                form.addRow(_("Ziel:"), sel(target))
            elif dir_count:
                form.addRow(_("Typ:"), sel(_("Verzeichnis")))
            else:
                ft = filetype.detect(p)
                how = {"content": _("aus dem Inhalt"), "refined": _("Inhalt + Endung"),
                       "extension": _("nur Endung, Inhalt unbekannt")}[ft.source]
                form.addRow(_("Typ:"), sel(f"{ft.comment()} ({ft.mime.name()}; {how})"))
                if ft.warning(p):
                    warn = sel("⚠ " + ft.warning(p))
                    warn.setWordWrap(True)
                    warn.setStyleSheet("color: #d08000;")
                    form.addRow(_("Achtung:"), warn)
        else:
            form.addRow(_("Typ:"), sel(f"{n_dirs(dir_count)}, {n_files(len(paths) - dir_count)}"))
        parents = {os.path.dirname(p.rstrip("/\\")) for p in paths}
        form.addRow(_("Ort:"), sel(native(parents.pop()) if len(parents) == 1 else _("verschiedene Orte")))
        if len(paths) == 1 and descriptions.get(first):
            where = {"xattr": _("Dateiattribut"), "descript": "descript.ion"}.get(descriptions.where(first), "")
            form.addRow(_("Beschreibung:"), sel(_("{text}  ({where}; ändern mit Strg+Z)").format(text=descriptions.get(first), where=where)))

        self.size_label = sel(_("wird berechnet …"))
        form.addRow(_("Größe:"), self.size_label)
        if dir_count:
            self.content_label = sel(_("wird berechnet …"))
            form.addRow(_("Inhalt:"), self.content_label)
        else:
            self.content_label = None
        self._counter = _SizeCounter(paths)
        self._counter.progress.connect(self._on_size)
        self._counter.start()

        if len(paths) == 1:
            st = _stat(first) or os.lstat(first)
            birth = QFileInfo(first).birthTime()
            if birth.isValid():
                form.addRow(_("Erstellt:"), sel(birth.toString(_("dd.MM.yyyy HH:mm:ss"))))
            form.addRow(_("Geändert:"), sel(_fmt_time(st.st_mtime)))
            form.addRow(_("Letzter Zugriff:"), sel(_fmt_time(st.st_atime)))
            if not IS_WIN:
                form.addRow(_("Eigentümer:"), sel(_("{user} / Gruppe {group}").format(user=_user(st.st_uid), group=_group(st.st_gid))))

        if IS_WIN:  # unter Windows kennt os.chmod nur das Attribut „Schreibgeschützt“
            self.readonly = QCheckBox(_("Schreibgeschützt"))
            states = {not (s.st_mode & stat.S_IWRITE) for s in map(_stat, paths) if s}
            if len(states) > 1:
                self.readonly.setTristate(True)
                self.readonly.setCheckState(Qt.PartiallyChecked)
            else:
                self.readonly.setChecked(states == {True})
            form.addRow(_("Attribute:"), self.readonly)
        return w

    def _on_size(self, total, files, dirs, done):
        total = int(total)
        more = "" if done else " …"
        self.size_label.setText(f"{human_size(total)} ({num(total)} Bytes){more}")
        if self.content_label is not None:
            self.content_label.setText(f"{n_files(files)}, "
                                       f"{n_dirs(dirs)}{more}")

    # -- Berechtigungen -----------------------------------------------------
    def _permissions_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.targets = [p for p in self.paths if _stat(p)]
        has_dir = any(os.path.isdir(p) for p in self.targets)

        box = QGroupBox(_("Zugriffsrechte"))
        grid = QGridLayout(box)
        for col, text in enumerate((_("Lesen"), _("Schreiben"), _("Ausführen") if not has_dir else _("Ausführen/Betreten"))):
            grid.addWidget(QLabel(f"<b>{text}</b>"), 0, col + 1, Qt.AlignCenter)
        for row, (label, bits) in enumerate(_CLASSES, 1):
            grid.addWidget(QLabel(label), row, 0)
            for col, bit in enumerate(bits):
                cb = QCheckBox()
                grid.addWidget(cb, row, col + 1, Qt.AlignCenter)
                self.perm_checks[bit] = cb
        lay.addWidget(box)

        sbox = QGroupBox(_("Sonderrechte"))
        sl = QHBoxLayout(sbox)
        for label, bit, tip in _SPECIAL:
            cb = QCheckBox(label)
            cb.setToolTip(tip)
            sl.addWidget(cb)
            self.perm_checks[bit] = cb
        sl.addStretch(1)
        lay.addWidget(sbox)

        form = QFormLayout()
        row = QHBoxLayout()
        self.octal = QLineEdit()
        self.octal.setValidator(QRegularExpressionValidator(QRegularExpression("[0-7]{3,4}")))
        self.octal.setMaximumWidth(70)
        self.octal.setToolTip(_("Rechte als Zahl wie bei chmod, z.B. 644 oder 0755"))
        self.octal.textEdited.connect(self._octal_edited)
        self.symbolic = QLabel()
        self.symbolic.setStyleSheet("font-family: monospace;")
        row.addWidget(self.octal)
        row.addWidget(self.symbolic, 1)
        form.addRow(_("Oktal (chmod):"), row)
        lay.addLayout(form)

        self.recursive = QCheckBox(_("Auch auf den gesamten Inhalt der Verzeichnisse anwenden (wie chmod -R)"))
        self.recursive.setToolTip(_("Gilt für alle enthaltenen Dateien und Unterverzeichnisse. Nur die geänderten "
                                  "Rechte werden übertragen; symbolische Links werden übersprungen."))
        self.recursive.setVisible(has_dir)
        lay.addWidget(self.recursive)

        hints = []
        euid = os.geteuid() if hasattr(os, "geteuid") else -1
        if euid != 0 and any(_stat(p).st_uid != euid for p in self.targets):
            hints.append(_("Rechte ändern darf nur der Eigentümer (oder root)."))
        if any(os.path.islink(p) for p in self.targets):
            hints.append(_("Bei symbolischen Links gelten die Rechte des Ziels."))
        if len(self.targets) < len(self.paths):
            hints.append(_("Defekte Links werden übergangen."))
        hint = QLabel(" ".join(hints))
        hint.setWordWrap(True)
        hint.setVisible(bool(hints))
        lay.addWidget(hint)
        lay.addStretch(1)

        for cb in self.perm_checks.values():
            cb.stateChanged.connect(self._checks_changed)
        self._load_modes()
        if not self.targets:
            w.setEnabled(False)
        return w

    def _load_modes(self):
        """Häkchen aus den aktuellen Rechten setzen; uneinheitliche Bits werden „teilweise“ (= unverändert)."""
        modes = [stat.S_IMODE(s.st_mode) for s in map(_stat, self.targets) if s]
        self._sync = True
        for bit, cb in self.perm_checks.items():
            n = sum(1 for m in modes if m & bit)
            mixed = 0 < n < len(modes)
            cb.setTristate(mixed)
            cb.setCheckState(Qt.PartiallyChecked if mixed else (Qt.Checked if n else Qt.Unchecked))
            if mixed:
                cb.setToolTip(_("Uneinheitlich – „teilweise“ lässt dieses Recht unverändert"))
        self._sync = False
        self._checks_changed()

    def _masks(self):
        """(zu setzende Bits, zu löschende Bits, gibt es uneinheitliche Bits)."""
        on = off = 0
        mixed = False
        for bit, cb in self.perm_checks.items():
            s = cb.checkState()
            if s == Qt.Checked:
                on |= bit
            elif s == Qt.Unchecked:
                off |= bit
            else:
                mixed = True
        return on, off, mixed

    def _checks_changed(self, *_):
        if self._sync:
            return
        on, _off, mixed = self._masks()
        self._sync = True
        if mixed:
            self.octal.clear()
            self.octal.setPlaceholderText(_("gemischt"))
        elif self.octal.text() == "" or int(self.octal.text(), 8) != on:
            self.octal.setText(f"{on:04o}" if on & 0o7000 else f"{on:03o}")
        self._sync = False
        self.symbolic.setText(self._symbolic(on, mixed))

    def _octal_edited(self, text):
        if self._sync or len(text) < 3:
            return
        mode = int(text, 8)
        self._sync = True
        for bit, cb in self.perm_checks.items():
            cb.setTristate(False)
            cb.setChecked(bool(mode & bit))
        self._sync = False
        self.symbolic.setText(self._symbolic(mode, False))

    def _symbolic(self, mode, mixed):
        if mixed:
            return ""
        first = "d" if len(self.targets) == 1 and os.path.isdir(self.targets[0]) else "-"
        return first + stat.filemode(mode)[1:]

    # -- Übernehmen ---------------------------------------------------------
    def _apply(self):
        """Änderungen übernehmen. Rückgabe False, wenn Fehler auftraten (Dialog bleibt dann offen)."""
        if IS_WIN:
            return self._apply_readonly()
        if not self.perm_checks or not self.targets:
            return True
        on, off, _mixed = self._masks()
        errors, touched = [], set()

        def chmod(path, st):
            cur = stat.S_IMODE(st.st_mode)
            new = (cur & ~off) | on
            if new != cur:
                try:
                    os.chmod(path, new)
                    touched.add(os.path.dirname(path.rstrip("/")))
                except OSError as e:
                    errors.append(f"{native(path)}: {e.strerror}")

        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for p in self.targets:
                st = _stat(p)
                if st:
                    chmod(p, st)
                if self.recursive.isChecked() and st and stat.S_ISDIR(st.st_mode):
                    for root, dirs, files in os.walk(p, onerror=lambda e: errors.append(str(e))):
                        for n in dirs + files:
                            q = os.path.join(root, n)
                            try:
                                st2 = os.lstat(q)
                            except OSError:
                                continue
                            if not stat.S_ISLNK(st2.st_mode):  # wie chmod -R: Links nicht anfassen
                                chmod(q, st2)
        finally:
            QGuiApplication.restoreOverrideCursor()
        if touched:
            self.changed.emit(sorted(touched))
        self._load_modes()
        if errors:
            more = _("\n… und {n} weitere").format(n=len(errors) - 10) if len(errors) > 10 else ""
            QMessageBox.warning(self, APP_NAME, _("Rechte konnten nicht geändert werden:\n\n")
                                + "\n".join(errors[:10]) + more)
            return False
        return True

    def _apply_readonly(self):
        state = self.readonly.checkState()
        if state == Qt.PartiallyChecked:
            return True
        errors = []
        for p in self.paths:
            st = _stat(p)
            if not st:
                continue
            want = stat.S_IREAD if state == Qt.Checked else stat.S_IREAD | stat.S_IWRITE
            if (st.st_mode & stat.S_IWRITE) != (want & stat.S_IWRITE):
                try:
                    os.chmod(p, want)
                except OSError as e:
                    errors.append(f"{native(p)}: {e.strerror}")
        if errors:
            QMessageBox.warning(self, APP_NAME, _("Attribut konnte nicht geändert werden:\n\n") + "\n".join(errors[:10]))
            return False
        self.changed.emit(sorted({os.path.dirname(p.rstrip("/\\")) for p in self.paths}))
        return True

    def done(self, r):
        if self._counter is not None:
            self._counter.cancelled = True
            try:
                self._counter.progress.disconnect(self._on_size)
            except (RuntimeError, TypeError):
                pass
        super().done(r)

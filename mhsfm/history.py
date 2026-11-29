"""Verlauf besuchter Verzeichnisse und geöffneter Dateien (abschaltbar, Standard: ein).

Ausnahmen ohne Einstellung: Liegt im Verzeichnis selbst oder in einem übergeordneten eine Datei
``.nohistory``, kommt nichts darunter in den Verlauf (z.B. ``touch ~/Privat/.nohistory``).
"""
import json
import os

from PySide6.QtCore import QObject, Signal


class History(QObject):
    changed = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.s = settings
        self.enabled = settings.value("history_enabled", True, type=bool)
        self.max = settings.value("history_max", 50, type=int)
        self.dirs = self._load("history_dirs") if self.enabled else []
        self.files = self._load("history_files") if self.enabled else []

    def _load(self, key):
        try:
            data = json.loads(self.s.value(key, "[]"))
            return [p for p in data if isinstance(p, str)]
        except (TypeError, ValueError):
            return []

    def _save(self):
        self.s.setValue("history_dirs", json.dumps(self.dirs if self.enabled else []))
        self.s.setValue("history_files", json.dumps(self.files if self.enabled else []))
        self.changed.emit()

    @staticmethod
    def _push(lst, path, limit):
        if path in lst:
            lst.remove(path)
        lst.insert(0, path)
        del lst[limit:]

    def add_dir(self, path):
        if not self.enabled or not path:
            return
        if excluded(path):
            self._forget(self.dirs, path)
        elif not self.dirs or self.dirs[0] != path:
            self._push(self.dirs, path, self.max)
            self._save()

    def add_file(self, path):
        if not self.enabled or not path:
            return
        if excluded(os.path.dirname(path)):
            self._forget(self.files, path)
        else:
            self._push(self.files, path, self.max)
            self._save()

    def _forget(self, lst, path):
        """Ein früher gemerkter Eintrag, der jetzt unter .nohistory liegt, verschwindet beim nächsten Besuch."""
        if path in lst:
            lst.remove(path)
            self._save()

    def forget_under(self, directory):
        """Alles unterhalb von `directory` aus dem Verlauf entfernen (nach „Dieses Verzeichnis ausnehmen“)."""
        d = os.path.abspath(directory)
        prefix = d.rstrip(os.sep) + os.sep

        def under(p):
            p = os.path.abspath(p)
            return p == d or p.startswith(prefix)
        before = len(self.dirs) + len(self.files)
        self.dirs[:] = [p for p in self.dirs if not under(p)]
        self.files[:] = [p for p in self.files if not under(p)]
        if len(self.dirs) + len(self.files) != before:
            self._save()

    def clear(self):
        self.dirs.clear()
        self.files.clear()
        self._save()

    def configure(self, enabled, maximum):
        self.enabled, self.max = enabled, max(1, maximum)
        self.s.setValue("history_enabled", enabled)
        self.s.setValue("history_max", self.max)
        if not enabled:
            self.dirs.clear()
            self.files.clear()
        del self.dirs[self.max:]
        del self.files[self.max:]
        self._save()


NO_HISTORY = ".nohistory"


def excluded(directory):
    """True, wenn in `directory` oder einem übergeordneten Verzeichnis eine Datei .nohistory liegt."""
    return excluded_by(directory) is not None


def excluded_by(directory):
    """Pfad der .nohistory, die `directory` ausnimmt (im Verzeichnis selbst oder darüber), sonst None."""
    d = os.path.abspath(directory)
    while True:
        marker = os.path.join(d, NO_HISTORY)
        if os.path.isfile(marker):
            return marker
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent

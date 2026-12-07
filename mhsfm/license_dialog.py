"""Hilfe → Lizenzen: eigene Lizenz, Qt-Hinweis mit LGPL/GPL und die Lizenzen der übrigen Bibliotheken."""
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPlainTextEdit, QTabWidget, QVBoxLayout

from . import APP_NAME, licenses
from .i18n import _


class LicensesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_("Lizenzen"))
        self.resize(760, 600)
        self.tabs = QTabWidget()
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        pages = [
            (APP_NAME + " (MIT)", licenses.own_license()),
            ("Qt / PySide6 (LGPL-3.0)", licenses.qt_notice() + "\n\n" + licenses.lgpl()),
            ("GPL-3.0", licenses.gpl()),
            (_("Weitere Bibliotheken"), licenses.third_party()),
        ]
        for title, text in pages:
            edit = QPlainTextEdit(text or _("(Lizenztext nicht gefunden)"))
            edit.setReadOnly(True)
            edit.setFont(font)
            edit.setLineWrapMode(QPlainTextEdit.NoWrap)
            self.tabs.addTab(edit, title)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.tabs)
        lay.addWidget(buttons)

"""Erscheinungsbild: System, Hell (FlatLaf Light) und Dunkel (FlatLaf Dark)."""
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

THEMES = {
    "system": "System",
    "light": "Hell (FlatLaf Light)",
    "dark": "Dunkel (FlatLaf Dark)",
}

_default_style = None

# Farben angelehnt an FlatLaf (FlatLightLaf / FlatDarkLaf)
_COLORS = {
    "dark": {
        "window": "#3c3f41", "text": "#bbbbbb", "base": "#3c3f41", "alt": "#414446",
        "field": "#45494a", "button": "#4c5052", "border": "#5e6060",
        "highlight": "#4b6eaf", "highlight_text": "#ffffff", "link": "#589df6",
        "disabled": "#777777", "tooltip": "#46484a", "splitter": "#323232",
    },
    "light": {
        "window": "#f2f2f2", "text": "#000000", "base": "#ffffff", "alt": "#f7f7f7",
        "field": "#ffffff", "button": "#ffffff", "border": "#c2c2c2",
        "highlight": "#2675bf", "highlight_text": "#ffffff", "link": "#2470b3",
        "disabled": "#8c8c8c", "tooltip": "#fafafa", "splitter": "#d1d1d1",
    },
}


def _palette(c: dict) -> QPalette:
    p = QPalette()
    col = lambda k: QColor(c[k])  # noqa: E731
    p.setColor(QPalette.Window, col("window"))
    p.setColor(QPalette.WindowText, col("text"))
    p.setColor(QPalette.Base, col("base"))
    p.setColor(QPalette.AlternateBase, col("alt"))
    p.setColor(QPalette.Text, col("text"))
    p.setColor(QPalette.Button, col("button"))
    p.setColor(QPalette.ButtonText, col("text"))
    p.setColor(QPalette.BrightText, QColor("#ff5555"))
    p.setColor(QPalette.Highlight, col("highlight"))
    p.setColor(QPalette.HighlightedText, col("highlight_text"))
    p.setColor(QPalette.Link, col("link"))
    p.setColor(QPalette.ToolTipBase, col("tooltip"))
    p.setColor(QPalette.ToolTipText, col("text"))
    p.setColor(QPalette.PlaceholderText, col("disabled"))
    p.setColor(QPalette.Light, col("button").lighter(130))
    p.setColor(QPalette.Midlight, col("button").lighter(115))
    p.setColor(QPalette.Mid, col("border"))
    p.setColor(QPalette.Dark, col("border").darker(130))
    p.setColor(QPalette.Shadow, QColor("#000000"))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, col("disabled"))
    p.setColor(QPalette.Disabled, QPalette.Highlight, col("border"))
    return p


def _stylesheet(c: dict) -> str:
    return f"""
    QLineEdit, QPlainTextEdit {{
        background: {c['field']}; border: 1px solid {c['border']}; border-radius: 3px; padding: 2px 4px;
    }}
    QLineEdit:focus {{ border: 1px solid {c['highlight']}; }}
    QToolTip {{ color: {c['text']}; background: {c['tooltip']}; border: 1px solid {c['border']}; }}
    QSplitter::handle {{ background: {c['splitter']}; }}
    QTreeView, QListView {{ border: 1px solid {c['border']}; }}
    QMenu::separator {{ height: 1px; background: {c['border']}; margin: 3px 6px; }}
    """


def apply_theme(name: str) -> None:
    global _default_style
    app = QApplication.instance()
    if _default_style is None:
        _default_style = app.style().name()
    if name not in _COLORS:  # "system"
        app.setStyle(_default_style)
        app.setPalette(app.style().standardPalette())
        app.setStyleSheet("")
        return
    c = _COLORS[name]
    app.setStyle("Fusion")
    app.setPalette(_palette(c))
    app.setStyleSheet(_stylesheet(c))

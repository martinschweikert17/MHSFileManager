"""Erscheinungsbild: System, Hell (FlatLaf Light) und Dunkel (FlatLaf Dark)."""
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication
from .i18n import _

THEMES = {
    "system": _("System"),
    "light": _("Hell (FlatLaf Light)"),
    "dark": _("Dunkel (FlatLaf Dark)"),
}

_default_style = None

# Farben angelehnt an FlatLaf (FlatLightLaf / FlatDarkLaf)
_COLORS = {
    "dark": {
        # Schrift heller und Listen dunkler als im Original (#bbbbbb auf #3c3f41): mehr Kontrast
        "window": "#3c3f41", "text": "#e6e6e6", "base": "#2b2b2b", "alt": "#323436",
        "field": "#45494a", "button": "#4c5052", "border": "#5e6060",
        "highlight": "#4b6eaf", "highlight_text": "#ffffff", "link": "#6aaaf8",
        "disabled": "#8a8a8a", "tooltip": "#46484a", "splitter": "#323232",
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
        app.setStyleSheet(popup_rules())  # nur die Menüs, sonst bleibt das Systemaussehen
        return
    c = _COLORS[name]
    app.setStyle("Fusion")
    app.setPalette(_palette(c))
    app.setStyleSheet(_stylesheet(c) + popup_rules())  # nach setPalette: popup_rules liest die Palette


def tint() -> QColor:
    """Zarter Hintergrund für Favoriten und Auswahllisten: Grundfarbe mit etwas Markierungsfarbe."""
    pal = QApplication.palette()
    base, hl = pal.color(QPalette.Base), pal.color(QPalette.Highlight)
    a = 0.07 if base.lightness() > 128 else 0.16  # auf dunklem Grund braucht es mehr Farbe
    return QColor(round(base.red() * (1 - a) + hl.red() * a), round(base.green() * (1 - a) + hl.green() * a),
                  round(base.blue() * (1 - a) + hl.blue() * a))


def style_popup(menu):
    """Auswahlliste wie popup_rules() – für Menüs, die schon vor einem Wechsel des Erscheinungsbilds
    angelegt wurden. Vor jedem Anzeigen aufrufen."""
    menu.setStyleSheet(popup_rules())


def popup_rules():
    """Menüs (Menüleiste, Kontextmenüs, Auswahllisten) mit Rahmen und zartem Hintergrund, damit sie sich
    deutlich von der Dateiansicht darunter abheben. Gilt über das Stylesheet der Anwendung für alle Menüs."""
    pal = QApplication.palette()
    hl, hl_text = pal.color(QPalette.Highlight).name(), pal.color(QPalette.HighlightedText).name()
    text, dis = pal.color(QPalette.Text).name(), pal.color(QPalette.Disabled, QPalette.Text).name()
    return (f"""
        QMenu {{ background: {tint().name()}; border: 2px solid {hl}; border-radius: 4px; padding: 4px; }}
        QMenu::item {{ color: {text}; padding: 4px 24px 4px 6px; border-radius: 3px; }}
        QMenu::item:selected {{ background: {hl}; color: {hl_text}; }}
        QMenu::item:disabled {{ color: {dis}; }}
        QMenu::icon {{ padding-left: 6px; }}
        QMenu::separator {{ height: 1px; background: {hl}; margin: 4px 6px; }}
        """)

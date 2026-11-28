"""Kleine Qt-Hilfen."""


def run_modal(widget, *args):
    """widget.exec(*args) für Dialoge, Meldungsfenster und Kontextmenüs, danach das Objekt löschen.

    Ohne das bleiben solche Objekte (mit Eltern-Fenster, aber ohne Python-Verweis) bis zum Programmende
    hängen. Beim Beenden räumen Python und Qt sie dann in unverträglicher Reihenfolge ab, was zu
    Speicherfehlern führt („shared QObject was deleted directly“). deleteLater() wirkt erst in der nächsten
    Runde der Ereignisschleife – Werte aus dem Dialog lassen sich also direkt danach noch lesen."""
    try:
        return widget.exec(*args)
    finally:
        widget.deleteLater()

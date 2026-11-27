# MHSFileManager

Ein einfacher, schneller Dateimanager in der Art von Konqueror oder Double Commander, nur ohne
den Ballast. Geschrieben in Python mit Qt (PySide6), läuft unter Linux und Windows (macOS
sollte ebenfalls funktionieren).

## Funktionen

- **Baumansicht** (links) mit **Lesezeichen** darüber, daneben **zwei Dateiansichten**
- **Lesezeichen**: Strg+D fügt das aktuelle Verzeichnis hinzu, Strg+1…9 öffnet sie; in der Liste per
  Drag sortierbar, Kontextmenü zum Umbenennen und Entfernen
- **Shellfenster** (F12) im aktuellen Verzeichnis. `cd` wechselt auch die aktive Dateiansicht.
  F9 öffnet ein **externes Terminal** im aktuellen Verzeichnis.
- **Versteckte Dateien** mit Strg+H schnell ein- und ausblenden
- **Pfadzeile** über jeder Dateiansicht: Ein Klick darauf (oder Strg+L) macht sie editierbar, mit
  Vervollständigung, die auch versteckte Verzeichnisse kennt. So kommt man z.B. von `~` nach `.config`,
  auch wenn versteckte Dateien ausgeblendet sind. `~` und Umgebungsvariablen werden aufgelöst.
- **Erscheinungsbild** unter *Optionen → Erscheinungsbild*: System, Hell (FlatLaf Light) oder
  Dunkel (FlatLaf Dark)
- **Kopieren/Verschieben**, auch für mehrere Dateien:
  - Drag & Drop **kopiert**, **Shift** + Drag & Drop **verschiebt**
  - F5 / F6 kopiert bzw. verschiebt ins andere Fenster
  - Strg+C / Strg+X / Strg+V über die Zwischenablage (kompatibel mit KDE/GNOME-Dateimanagern)
  - Fortschrittsanzeige mit Abbrechen; bei bereits vorhandenen Zielen wird gefragt, ob
    überschrieben oder übersprungen werden soll
- **Kontextmenü** mit *Kopiere Name*, *Kopiere Name mit Pfad*, *Kopiere Pfad* sowie den üblichen
  Dateioperationen (Umbenennen, Papierkorb, Löschen, Neuer Ordner …)

## Installation

Voraussetzung ist Python 3.9 oder neuer.

```bash
git clone https://github.com/martinschweikert17/MHSFileManager.git
cd MHSFileManager
python -m venv .venv
# Linux:   source .venv/bin/activate
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py            # oder: python -m mhsfm
```

Optional lassen sich Startverzeichnisse übergeben: `python main.py /pfad/links /pfad/rechts`

## Tastenkürzel

| Taste | Funktion |
|---|---|
| Tab | zwischen den Dateiansichten wechseln |
| Enter / Doppelklick | öffnen (Verzeichnis betreten bzw. Datei mit Standardprogramm öffnen) |
| Backspace, Alt+↑ | übergeordnetes Verzeichnis |
| Alt+← / Alt+→ | zurück / vor |
| Alt+Pos1 | persönlicher Ordner |
| Strg+L, Klick auf Pfad | Pfad bearbeiten |
| Strg+H | versteckte Dateien ein/aus |
| F5 / F6 | ins andere Fenster kopieren / verschieben |
| Strg+C / Strg+X / Strg+V | Zwischenablage |
| F2 | umbenennen |
| F7 | neuer Ordner |
| Entf / Shift+Entf | Papierkorb / endgültig löschen |
| Strg+Shift+N / C / P | Kopiere Name / Name mit Pfad / Pfad |
| Strg+D, Strg+1…9 | Lesezeichen hinzufügen / öffnen |
| F9 | externes Terminal |
| F12 | Shellfenster ein/aus |
| Strg+B | Baumansicht ein/aus |
| Strg+U | Ansichten tauschen |
| Strg+= | gleiches Verzeichnis im anderen Fenster |
| Strg+R | aktualisieren |

## Hinweise

- **Shellfenster:** Jeder Befehl läuft über die System-Shell (`$SHELL -c …` bzw. `cmd /c …`).
  Normale Befehle funktionieren gut. Interaktive Vollbildprogramme (vim, top, less …) brauchen ein
  echtes Terminal, dafür gibt es F9. Solange ein Befehl läuft, gehen Eingaben an dessen
  Standardeingabe. Strg+C oder „Stopp“ bricht ihn ab.
- **Externes Terminal:** wird automatisch gesucht (Windows Terminal/cmd, unter Linux z.B. konsole,
  gnome-terminal, xfce4-terminal, xterm). Unter *Optionen → Externes Terminal festlegen* lässt sich
  ein eigener Befehl eintragen, z.B. `konsole --workdir {path}`.
- **Einstellungen** (Lesezeichen, Fenstergröße, Verzeichnisse, Erscheinungsbild) werden per
  `QSettings` gespeichert, unter Linux in `~/.config/MHSFileManager/`, unter Windows in der
  Registry.

## Projektstruktur

```
main.py              Startskript
mhsfm/app.py         Hauptfenster, Menüs, Aktionen, Lesezeichen
mhsfm/panel.py       Dateiansicht, Pfadzeile, Verzeichnisbaum, Drag & Drop
mhsfm/fileops.py     Kopieren/Verschieben/Löschen im Hintergrund, externes Terminal
mhsfm/shell.py       eingebettetes Shellfenster
mhsfm/theme.py       Erscheinungsbild (System / FlatLaf Light / FlatLaf Dark)
```

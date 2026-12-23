# MHSFileManager

[English](README.md) · **Deutsch**

Ein einfacher, schneller Dateimanager in der Tradition der bekannten Produkte mit "Commander" im Namen. 
Geschrieben in Python mit Qt (PySide6), läuft unter Linux und Windows (macOS sollte ebenfalls funktionieren).

## Download

Immer die neueste Version, direkt:

- **Windows:** [Installer](https://github.com/martinschweikert17/MHSFileManager/releases/latest/download/MHSFileManager-setup.exe)
  (`MHSFileManager-setup.exe`, ohne Administratorrechte) oder
  [ZIP zum Auspacken ohne Installation](https://github.com/martinschweikert17/MHSFileManager/releases/latest/download/MHSFileManager-windows.zip)
- **Linux (x86_64):** [Programmdatei](https://github.com/martinschweikert17/MHSFileManager/releases/latest/download/MHSFileManager-linux-x86_64)
  – eine einzelne Datei, läuft ab Ubuntu 22.04 / Debian 12 / Linux Mint 21. Nach dem Herunterladen:

  ```bash
  mkdir -p ~/bin
  mv ~/Downloads/MHSFileManager-linux-x86_64 ~/bin/MHSFileManager
  chmod +x ~/bin/MHSFileManager
  ~/bin/MHSFileManager --install-desktop   # Eintrag im Anwendungsmenü
  ```

  Statt `~/bin` geht jedes Verzeichnis, das in `$PATH` steht, z.B. `~/.local/bin` oder (mit `sudo`)
  `/usr/local/bin`. Dann startet `MHSFileManager` auch ohne Pfad. Steht `~/bin` noch nicht in `$PATH`
  (prüfen mit `echo $PATH`), ergänze es in `~/.profile` und melde dich neu an:

  ```bash
  echo 'export PATH="$HOME/bin:$PATH"' >> ~/.profile
  ```

  Ubuntu und Linux Mint nehmen `~/bin` nach dem Anlegen bei der nächsten Anmeldung von selbst in
  `$PATH` auf (über `~/.profile`). Der Eintrag im Anwendungsmenü funktioniert unabhängig davon.

  Fehlt beim Start `libxcb-cursor0` (Meldung „Could not load the Qt platform plugin "xcb"“):
  `sudo apt install libxcb-cursor0`.

Alle Dateien und frühere Versionen: [Releases](https://github.com/martinschweikert17/MHSFileManager/releases).
Selbst bauen: siehe [Installation](#installation).

## Funktionen

- **Sprache der Oberfläche**: Deutsch oder Englisch, einstellbar unter *Optionen → Einstellungen →
  Sprache*: *Systemsprache* (Standard; Deutsch, wenn das System deutsch eingestellt ist, sonst Englisch),
  *Deutsch* oder *English*. Die neue Sprache gilt ab dem nächsten Start. Datum, Zahlen und die Dateitypen
  richten sich mit danach, z.B. `07.12.26 09:40` und `1,05 KiB` bzw. `12/7/26 9:40 AM` und `1.05 KiB`.
  Nur für einen Start geht es mit der Umgebungsvariable `MHSFM_LANG` (`de` oder `en`), unter Linux z.B.
  `MHSFM_LANG=en MHSFileManager`, unter Windows in der Eingabeaufforderung erst `set MHSFM_LANG=en`, dann
  `MHSFileManager.exe`.
- **Zwei Dateiansichten**, links davon auf Wunsch eine **Baumansicht** (Strg+B oder *Ansicht → Baumansicht*,
  beim Start immer aus)
- **Anordnung der Dateilisten**: nebeneinander (Standard) oder untereinander. Umschalten mit Strg+Shift+L
  oder über *Ansicht → Dateilisten untereinander*.
  Dauerhaft einstellbar unter *Optionen → Einstellungen → Dateilisten anordnen*. Die Wahl wird gespeichert
  und gilt beim nächsten Start. Untereinander ist praktisch bei sehr langen Dateinamen oder einem
  Hochformat-Bildschirm.
- **Favoriten**:
  - Strg+D zeigt sie als Auswahlliste an der aktiven Ansicht. Die ersten neun lassen sich dort mit 1…9
    wählen, Strg+1…9 öffnet sie direkt. Darunter stehen die Verzeichnispaare, wählbar mit a, b, c …
  - Hinzufügen über das Menü *Favoriten*, die Auswahlliste oder das Kontextmenü eines Verzeichnisses
  - *Favoriten → Favoriten bearbeiten …*: Reihenfolge ändern (per Drag oder Strg+↑/↓), umbenennen, Pfad
    ändern, entfernen
  - Als Leiste über dem Verzeichnisbaum einblendbar über *Ansicht → Favoritenleiste* oder Strg+F (Standard: aus).
    Auch dort per Drag sortierbar, Kontextmenü zum Umbenennen und Entfernen.
- **Verzeichnispaare** (gespeicherte Paare für beide Ansichten auf einmal):
  - *Favoriten → Verzeichnispaare → Aktuelles Verzeichnispaar speichern …* merkt sich die beiden gerade
    angezeigten Verzeichnisse unter einem Namen.
  - Strg+Shift+F zeigt die gespeicherten Paare als Auswahlliste, 1…9 wählen direkt. Ein Paar setzt die
    erste Ansicht (links bzw. oben) und die zweite (rechts bzw. unten) gleichzeitig. Auch Strg+D bietet
    sie an, unter den Favoriten (dort mit a, b, c …).
  - *Verzeichnispaare bearbeiten …*: Reihenfolge, Name, erstes oder zweites Verzeichnis ändern, entfernen
  - Beispiel: Paar „Fotos sichern“ mit `~/Bilder/Import` links und `/media/<Laufwerk>/Fotos` rechts.
    Einmal Strg+Shift+F, 1, schon kann mit F5 kopiert werden.
- **Externes Terminal** (F9) im aktuellen Verzeichnis.
- **Claude Code** (Shift+F9, Shift+Klick auf den Knopf *F9 Terminal*, *Datei* oder Kontextmenü): öffnet
  ein Terminal im aktuellen Verzeichnis und startet darin gleich `claude`. Endet `claude`, bleibt das
  Fenster mit einer normalen Shell im selben Verzeichnis offen. Der Befehl ist einstellbar unter
  *Optionen → Einstellungen → Programme → Befehl im Terminal (Shift+F9)*, z.B. `claude --continue`
  (letzte Unterhaltung fortsetzen) oder `htop`. Ist `claude` nicht installiert, meldet das Terminal
  „command not found“ und bleibt offen.
- **Webserver** (Strg+F9, *Datei* oder Kontextmenü): öffnet ein Terminal im aktuellen Verzeichnis und
  startet darin Pythons eingebauten Webserver, der das Verzeichnis ausliefert. Aufruf im Browser mit
  `http://localhost:8000/`, von anderen Geräten im Netz (etwa dem Handy) mit
  `http://<Rechnername>:8000/` oder `http://<IP-Adresse>:8000/`. Beenden mit Strg+C oder durch Schließen
  des Terminals. Voraussetzung ist ein installiertes Python (unter Windows `py` oder `python`).
  Standardbefehl:
  ```
  python3 -m http.server
  ```
  Solange er läuft, kann jeder im Netz das ganze Verzeichnis lesen, samt Unterverzeichnissen und
  versteckten Dateien. Liegt eine `index.html` im Verzeichnis, zeigt er diese statt der Dateiliste.
  Einstellbar unter *Optionen → Einstellungen → Programme → Webserver (Strg+F9)*, z.B.:
  - `python3 -m http.server 8080` – anderer Port
  - `python3 -m http.server --bind 127.0.0.1` – nur vom eigenen Rechner aus erreichbar

  Zeigt der Browser noch den Inhalt eines früher gestarteten Servers (etwa die Startseite eines anderen
  Verzeichnisses), stammt die Seite aus seinem Zwischenspeicher: Strg+Shift+R lädt sie neu.
- **Shellfenster** (F12) im aktuellen Verzeichnis, `cd` wechselt auch die aktive Dateiansicht.
  Standardmäßig **aus**, einschalten unter *Optionen → Einstellungen*.
- **Versteckte Dateien** mit Strg+H oder dem Auge in der Werkzeugleiste schnell ein- und ausblenden. Ist
  der Knopf eingedrückt (offenes Auge), werden sie angezeigt; durchgestrichen sind sie ausgeblendet. Menü
  und Tooltip sagen, was ein Klick bewirkt: *Versteckte anzeigen* bzw. *Versteckte ausblenden*. Unter Linux sind das Dateien mit Punkt am
  Anfang (`.bashrc`), unter Windows Dateien mit dem Attribut „versteckt“. Für Punkt-Dateien unter Windows gibt
  es eine eigene Einstellung (*Optionen → Einstellungen → Allgemein → Dateien mit Punkt am Anfang (.foo) als
  versteckt behandeln*):
  - aus (Standard): `.foo` wird immer gezeigt, auch wenn Windows sie als versteckt markiert. Das tun z.B.
    Samba-Server (`hide dot files`, dort voreingestellt) und Git bei `.git`.
  - an: wie unter Linux, `.foo` erscheint nur mit Strg+H.

  Andere Dateien richten sich unter Windows weiter nach dem Attribut. Wechselt man in ein verstecktes
  Verzeichnis (z.B. über die Pfadzeile), wird es angezeigt, auch wenn versteckte Dateien ausgeblendet sind.
- **Kontextmenü** per Rechtsklick: Es bleibt offen, auch wenn die Maus beim Klicken etwas verrutscht oder die
  Taste doppelt auslöst. Beispiel: Rechtsklick auf `bericht.txt` mit leichtem Wackeln zeigt das Menü, statt
  die Datei gleich zu öffnen. Rechte Taste länger halten, auf einen Eintrag ziehen und loslassen wählt ihn aus.
- **Menüs und Rollrad nach dem Standby** (Linux/X11, testweise): Qt-6-Programme reagieren nach dem Standby
  manchmal nicht mehr auf das Rollrad, und Menüs schließen sich sofort. Der Dateimanager fragt die Maus deshalb
  ohne XInput2 ab. Scrollt das Touchpad dadurch zu grob, schaltet `MHSFM_XI2=1 MHSFileManager` das ab.
- **Automatische Neuanzeige** bei geändertem Verzeichnisinhalt (Standard: ein). Abschaltbar über das
  Kontextmenü, *Ansicht* oder die Einstellungen. Ist sie aus, aktualisiert Strg+R die Anzeige.
- **Laufwerksauswahl** über jeder Pfadzeile: zeigt das Dateisystem des aktuellen Verzeichnisses mit
  freiem und gesamtem Platz. Ein Klick öffnet die Liste aller Dateisysteme (unter Windows: Laufwerke)
  und wechselt dorthin. Unter Linux erscheinen echte Datenträger sowie Netz- und FUSE-Laufwerke,
  Systemeinträge wie tmpfs oder Snap-Images werden ausgeblendet.
- **Aushängen** (Linux): Rechtsklick auf einen Eintrag der Laufwerksauswahl → *Aushängen*, oder das
  Untermenü *Aushängen* am Ende der Liste (auch per Tastatur). Dieselben Einträge hat das Kontextmenü der
  Dateiliste und des Verzeichnisbaums, wenn das angeklickte Verzeichnis ein Einhängepunkt ist, z.B.
  ein USB-Stick in `/media/<user>` oder `GoogleDrive` im Home-Verzeichnis. Angeboten werden USB-Sticks und Platten unter
  `/media`, `/run/media` und `/mnt`, FUSE-Laufwerke wie Google Drive (google-drive-ocamlfuse, rclone) oder
  sshfs, NFS/CIFS-Freigaben sowie Netzlaufwerke (dort heißt es *Trennen*). Was das System braucht, ist
  gesperrt, der Grund steht im Rechtsklick-Menü, z.B. *Aushängen – wird vom System benötigt* für `/`,
  `/boot/efi` oder ein Dateisystem, das das Home-Verzeichnis enthält.
  - Ausgehängt wird wie vom Desktop: FUSE mit `fusermount -u`, Datenträger mit `udisksctl unmount`
    (fragt bei Bedarf selbst nach dem Administratorpasswort), fstab-Einträge mit Option `user` mit `umount`.
  - **Aushängen und Gerät ausschalten** (wie „Sicher entfernen“): im Rechtsklick-Menü und im Untermenü
    für USB-Sticks, Platten und SD-Karten unter `/media` bzw. `/run/media`. Nach dem Aushängen schaltet
    `udisksctl power-off` das Gerät aus, danach kann es abgezogen werden. Sind noch andere Partitionen
    desselben Sticks eingehängt, lehnt udisks ab und die Meldung sagt das; ausgehängt bleibt der Stick dann.
  - Programme, die der Dateimanager mit einer Datei startet (Doppelklick, *Öffnen mit*), laufen im
    Home-Verzeichnis, nicht im Verzeichnis der Datei. Ein Editor, der eine Datei vom USB-Stick geöffnet
    hat, verhindert das Aushängen also nicht, solange die Datei nicht
    gerade offen ist. Ausführbare Programme und Skripte starten weiterhin in ihrem eigenen Verzeichnis,
    ein Terminal (F9) im aktuellen; solche Terminals zeigt *Wer belegt es?*.
  - **Wer belegt es? …** (Rechtsklick, bei jedem Einhängepunkt außer `/`): zeigt dieselbe Prozessliste, ohne
    selbst auszuhängen, mit *Beenden*, *Abschießen* und *Aktualisieren* – wie `fuser -kvim -TERM <Verzeichnis>`,
    nur ohne Konsole. Gedacht für Dateisysteme, die ein anderes Programm aushängt und dabei „das Ziel wird
    gerade benutzt“ meldet. *Wer belegt es?* zeigt dann z.B.
    `bash  12001  arbeitet darin  bash (gestartet von GNOME Terminal)`, also ein Terminal-Tab, der noch in
    dem Verzeichnis steht. Nach *Beenden* lässt es sich aushängen. Programme, die eine Datei darin nur auf
    Änderungen überwachen (inotify, wie viele Editoren), stehen nicht in der Liste: Das verhindert das
    Aushängen nicht.
  - Ansichten, die im Dateisystem stehen, wechseln vorher ins Home-Verzeichnis. Klappt das Aushängen
    nicht, kehren sie zurück.
  - Ist das Dateisystem belegt, zeigt ein Fenster die Fehlermeldung und die Prozesse, die darin arbeiten,
    Dateien offen haben oder Programme daraus geladen haben, mit Befehl und Herkunft:

    ```
    /media/<user>/STICK konnte nicht ausgehängt werden:
    umount: /media/<user>/STICK: target is busy.

    ☑ vlc     12345  hat eine Datei darin offen   vlc /media/<user>/STICK/film.mp4
    ☑ bash    12001  arbeitet darin               bash   (gestartet von xfce4-terminal)
    ```

    *Beenden und aushängen* schickt den angehakten Prozessen SIGTERM (Programme können noch speichern;
    Shells im Terminal, die SIGTERM ignorieren, bekommen zusätzlich SIGHUP wie beim Schließen des Fensters),
    wartet bis zu 3 Sekunden und hängt erneut aus. *Abschießen und aushängen* (SIGKILL) beendet
    hartnäckige Prozesse sofort, nicht gespeicherte Daten gehen dabei verloren. Den Dateimanager selbst
    beendet das Fenster nie. Prozesse anderer Benutzer und des Systems sind ohne Administratorrechte nicht
    sichtbar; dann sagt das Fenster das und bietet nur *Erneut versuchen*.
- **Eine Ebene höher**: Knopf ▲ rechts neben der Laufwerksauswahl (wie Alt+↑ oder Rücktaste)
- **Markierungsmodus**: Der Schalter rechts neben der Laufwerksauswahl (Kästchen mit Mauszeiger, orange
  ausgefüllt = an) gilt pro Dateiansicht. Markierte Einträge sind dann orange statt blau hinterlegt.
  Ist er an, markiert ein Klick einen Eintrag oder hebt die Markierung auf, ohne die übrigen Markierungen
  zu ändern. Shift+Klick markiert einen Bereich dazu. So lassen sich
  zusammenhängende Bereiche und einzelne Einträge beliebig kombinieren. Die Pfeiltasten bewegen nur den
  Cursor, die Leertaste markiert, ein Rechtsklick nimmt den Eintrag dazu. Beim Start ist der Modus aus.
  Sind beim Ausschalten noch Einträge markiert, fragt der Dateimanager, ob die Markierungen aufgehoben
  werden sollen. *Ja* hebt sie auf, *Nein* lässt sie stehen – sie sind dann wieder blau statt orange.
  Beispiel: im Markierungsmodus `a.txt` und `c.txt` markiert, Schalter aus → *Nein* → beide bleiben
  markiert (blau), F5 kopiert sie wie gewohnt.

  > ⚠️ **Der Markierungsmodus ist gefährlich!** Es passiert leicht, dass man nicht alle markierten Dateien
  > im Blick hat und etwas löscht oder verschiebt, das man gar nicht will. Am besten immer die Anzahl der
  > selektierten Dateien vergleichen. Immer sofort wieder ausschalten, wenn der Markierungsmodus nicht mehr
  > benötigt wird!

- **Beschreibungen** zu Dateien und Verzeichnissen (wie früher bei 4DOS), ohne Datenbank:
  - *Beschreibung …* (Strg+Z, Kontextmenü, *Datei*) bearbeitet die Beschreibung der markierten Einträge
    bzw. des Eintrags unter dem Cursor; bei mehreren bekommen alle dieselbe. Leer lassen entfernt sie.
  - *Ansicht → Spalte Beschreibung* blendet eine Spalte dafür ein (Standard: aus). Sie ist so breit wie die
    längste Beschreibung im Verzeichnis; passt das nicht in die Ansicht, erscheint unten ein Rollbalken. Unabhängig davon zeigt
    der Tooltip über dem Namen eine vorhandene Beschreibung, ebenso der Eigenschaften-Dialog.
  - Gespeichert wird **am Objekt selbst**: unter Linux als erweitertes Attribut `user.xdg.comment`
    (Freedesktop-Standard, zeigt z.B. auch Dolphin), unter Windows als NTFS-Datenstrom `datei:comment`.
    So wandert die Beschreibung mit, auch wenn ein anderes Programm die Datei verschiebt oder umbenennt.
  - Kann das Dateisystem das nicht (FAT/exFAT-USB-Sticks, SFTP und manche Netzlaufwerke, symbolische
    Links), landet sie in **`descript.ion`** im selben Verzeichnis – dem Format von 4DOS, Total Commander und
    Double Commander, die diese Beschreibungen ebenfalls anzeigen. Gelesen werden beide; das Attribut hat
    Vorrang. Wird an einem Ort gespeichert, wird der andere für diesen Eintrag geleert.
  - Einstellbar unter *Optionen → Einstellungen → Beschreibungen speichern*: automatisch (Standard), nur am
    Objekt, nur `descript.ion`.
  - Kopieren, Verschieben, Umbenennen (auch *Markierte umbenennen*), Löschen und Papierkorb nehmen die
    Beschreibungen mit bzw. räumen `descript.ion` auf – auch zwischen den Speicherarten, z.B. von der
    Festplatte (Attribut) auf einen USB-Stick (`descript.ion`). Wird ein vorhandenes Ziel übersprungen,
    behält es seine eigene Beschreibung.
  - Benennt ein *anderes* Programm eine Datei um, deren Beschreibung in `descript.ion` steht, fehlt sie
    danach nur; verwaiste Zeilen werden beim nächsten Speichern in diesem Verzeichnis entfernt.
  - Archive, E-Mail-Anhänge und Cloud-Uploads nehmen Beschreibungen nicht mit; beim Packen weist die
    Statuszeile darauf hin. `cp -a` und `rsync -X` behalten Attribute, ein einfaches `cp` nicht.
  - Nach der Spalte „Beschreibung“ lässt sich nicht sortieren.
  - Beispiele:

    ```
    Projekt-v2.zip     Version 2.1, an Kunde geschickt 14.03.
    Angebot.pdf        Entwurf – Preise noch prüfen
    Fotos-Rom/         Urlaub 2025, noch nicht aussortiert
    ```

    Auf der Kommandozeile (Linux):

    ```bash
    getfattr -n user.xdg.comment --only-values Angebot.pdf     # lesen
    setfattr -n user.xdg.comment -v "Entwurf" Angebot.pdf       # setzen
    cat descript.ion                                           # Ausweichdatei (falls vorhanden)
    ```

- **Umbenennen** (F2, Kontextmenü, *Datei*): Ist ein Eintrag markiert (oder keiner), fragt ein kleines
  Fenster nach dem neuen Namen; der Name ohne Endung ist schon ausgewählt. Sind mehrere markiert, öffnet
  derselbe Befehl den Dialog **Markierte umbenennen** – einen eigenen Menüpunkt dafür gibt es nicht mehr.
  Im Markierungsmodus zählt die Markierung, nicht die Zeile, auf der der Cursor gerade steht.
- **Markierte umbenennen** (F2 bei mindestens zwei markierten Einträgen):
  - Liste mit altem und neuem Namen; ein grünes Häkchen heißt „wird umbenannt“, ein rotes Symbol zeigt
    einen Konflikt (Name doppelt, Datei existiert schon, unzulässige Zeichen) – dann ist *Umbenennen*
    gesperrt, der Grund steht im Tooltip und unter der Vorschau.
  - **Warnung bei geänderter Dateiendung**: Würde sich die Endung ändern (`.jpg` → `.png`, Endung fällt
    weg, Datei ohne Endung bekommt eine), steht ein gelbes Warnsymbol davor, der neue Name ist orange
    und unten steht, bei wie vielen. Umbenennen bleibt möglich, falls es Absicht ist. Nur die
    Schreibweise (`.JPG` → `.jpg`) gilt nicht als Änderung.
  - Rechts eine **Vorschau** des gewählten Eintrags: bei Bildern ein Vorschaubild (richtig gedreht nach
    EXIF), dazu Datum, Größe und Pixelmaße.
  - *Reihenfolge*: wie in der Ansicht (also z.B. nach Datum sortiert), Name (rein lexikalisch wie in der
    Dateiliste, siehe unten), Änderungsdatum oder Größe – bestimmt die Nummerierung.
  - Reiter *Nummerieren*: Textanfang, Start, Schritt, Stellen (auto = so viele wie nötig), Textende;
    Endung beibehalten oder eine neue setzen.
  - Reiter *Suchen & Ersetzen*: Text oder regulärer Ausdruck, wahlweise mit Groß-/Kleinschreibung und
    mit Endung; dazu die Schreibweise (klein, GROSS, Erster Buchstabe groß).
  - Die Einstellungen (Start, Schritt, Stellen, Optionen, Reihenfolge, Reiter) werden gemerkt, die Namen
    nicht: Textanfang, Textende, neue Endung, Suchen und Ersetzen sind jedes Mal leer. Danach sind die
    umbenannten Einträge markiert.
  - Tauschen geht auch (`a.txt` ↔ `b.txt`): umbenannt wird in zwei Schritten über temporäre Namen; bei
    einem Fehler wird zurückgenommen.
  - Beispiele:

    | Ziel | Einstellung | Ergebnis |
    |---|---|---|
    | Urlaubsfotos durchnummerieren | Nummerieren, Reihenfolge *Änderungsdatum*, Textanfang `Rom_2025_`, Stellen 3 | `Rom_2025_001.jpg`, `Rom_2025_002.jpg`, … |
    | Kamera-Präfix ersetzen | Suchen `IMG_`, Ersetzen `Rom_` | `IMG_4711.JPG` → `Rom_4711.JPG` |
    | Zusätze entfernen | Suchen `_.*`, regulärer Ausdruck, Ersetzen leer | `Aby05_Sewande.jpg` → `Aby05.jpg` |
    | Teile vertauschen | Suchen `(\d+)-(\d+)-(\d+)`, regulärer Ausdruck, Ersetzen `\3.\2.\1` | `2025-03-14 Notiz.txt` → `14.03.2025 Notiz.txt` |
    | Endungen vereinheitlichen | Suchen `.JPEG`, *Auch die Endung ändern*, Ersetzen `.jpg` | `a.JPEG` → `a.jpg` |
    | alles klein | Suchen leer, Schreibweise *klein* | `Bericht FINAL.PDF` → `bericht final.PDF` |

- **Alle Markierungen löschen** (Strg+Shift+A): im Kontextmenü der Dateiansicht und unter *Bearbeiten*; bei
  eingeschaltetem Markierungsmodus auch Strg+Klick auf dessen Schalter (der Modus bleibt dabei an).
  Beispiel: im Markierungsmodus verstreut Dateien markiert, F5 kopiert → Strg+Klick auf den Schalter,
  nächste Auswahl beginnen.
- **Pfadzeile** über jeder Dateiansicht:
  - Ein Klick auf einen Teil des Pfads wechselt direkt in dieses Verzeichnis. Beispiel: Die Ansicht zeigt
    `/home/<benutzer>/Projekte/web/css`, ein Klick auf `Projekte` wechselt nach `/home/<benutzer>/Projekte`,
    und das Verzeichnis `web`, aus dem man kam, ist markiert. Unter der Maus wird der Teil unterstrichen.
  - Erst ein Klick hinter den Pfad (auf die freie Fläche rechts) oder Strg+L macht ihn editierbar.
  - Ist der Pfad zu lang, wird er vorne mit `…` gekürzt; ein Klick auf `…` führt in das letzte
    ausgeblendete Verzeichnis.

  Beim Bearbeiten:
  - Beim Tippen wird das erste passende Verzeichnis markiert ergänzt (`~/dow` → `~/Downloads`), darunter
    erscheint die Liste aller passenden. Groß-/Kleinschreibung muss nicht stimmen.
  - Tab oder → übernimmt den Vorschlag samt `/` und zeigt die Unterverzeichnisse, Enter wechselt hin.
  - Versteckte Verzeichnisse erscheinen, sobald man mit `.` beginnt, auch wenn versteckte Dateien
    ausgeblendet sind (z.B. `~/.co` → `~/.config`).
  - `~` und Umgebungsvariablen werden aufgelöst.
- **Zurück / Vor**: Die Knöpfe ◀ ▶ oben an jeder Dateiliste (neben ▲) gehen im Verlauf dieser Ansicht
  einen Schritt zurück bzw. vor, wie Alt+← / Alt+→ und die Pfeile in der Werkzeugleiste. Der Tooltip
  nennt das Ziel (z.B. „Zurück zu /home/<benutzer>/Projekte“); ohne vorheriges bzw. späteres Verzeichnis
  ist der Knopf ausgegraut. Beispiel: `~/Projekte` → `~/Projekte/web` → `~/Projekte/web/css`, zweimal ◀
  führt nach `~/Projekte`, ▶ wieder nach `~/Projekte/web`.
- **Tauschen**: Der Knopf ⇄ (bei untereinander angeordneten Listen ⇅) in der Werkzeugleiste
  oder Strg+U vertauscht die Verzeichnisse der beiden Dateilisten.
- **Darstellung** je Dateiliste, über *Ansicht →
  Darstellung*, das Kontextmenü einer freien Fläche oder Strg+F1 … Strg+F4. Sie gilt für die aktive Ansicht
  und wird für jede Ansicht getrennt gespeichert.

  | Darstellung | Kürzel | Inhalt |
  |---|---|---|
  | Details (Standard) | Strg+F1 | Name, Größe, Typ, Datum, auf Wunsch Beschreibung |
  | Lang | Strg+F2 | Name, Größe, Datum, Rechte, Eigentümer, Gruppe wie `ls -l` (`-rw-r--r--  <benutzer>  <gruppe>`); unter Windows Attribute (`R` schreibgeschützt, `H` versteckt, `S` System, `A` Archiv, `C` komprimiert, `E` verschlüsselt) und Eigentümer |
  | Kurz | Strg+F3 | nur Namen, spaltenweise von oben nach unten (Spaltenbreite nach dem längsten Namen, höchstens 60 Zeichen); ←/→ wechseln die Spalte |
  | Kacheln | Strg+F4 | großes Symbol, daneben Name, Typ, Größe und Datum |

  Auswahl, Markierungsmodus, Tastenkürzel, Drag & Drop und Kontextmenü funktionieren in allen
  Darstellungen gleich. Sortieren geht über die Spaltenköpfe von Details/Lang (nach Name, Größe, Typ,
  Datum); die Sortierung gilt auch für Kurz und Kacheln.

  Nach Namen wird rein lexikalisch sortiert, Zahlen werden nicht bewertet. Umlaute stehen bei ihrem
  Grundbuchstaben (`Äpfel` bei `Apfel`). Beispiel:

  ```
  Lucia001.png
  Lucia002.png
  …
  Lucia008.png
  Lucia2.png
  Lucia3.png
  ```

  Wer Zahlen richtig eingereiht haben will, nummeriert mit führenden Nullen (*Markierte umbenennen*,
  Stellen = 3). Der Verzeichnisbaum sortiert genauso.

  Zwei Einstellungen unter *Optionen → Einstellungen → Allgemein*, sie wirken sofort:
  - *Beim Sortieren nach Namen Groß-/Kleinschreibung beachten* – unter Linux standardmäßig an (wie `ls`:
    Großbuchstaben vor allen kleinen), unter Windows aus.
  - *Verzeichnisse vor Dateien anzeigen* – standardmäßig an: erst die Verzeichnisse, nach jeder Spalte und auch
    absteigend. Ausgeschaltet stehen Verzeichnisse und Dateien gemischt (wie `ls`).

  ```
  beachten, Verz. vorn    nicht beachten, Verz. vorn    beachten, gemischt (wie ls)
  Bilder/                 Bilder/                       Bilder/
  notizen/                notizen/                      Zebra.txt
  Zebra.txt               apfel.txt                     apfel.txt
  apfel.txt               Zebra.txt                     notizen/
  ```

  Nach Größe, Typ oder Datum sortiert stehen gleiche Werte nach Namen geordnet.
- **Rollbalken in langen Listen:** Wer den Griff langsam zieht, rollt die Liste Zeile für Zeile, auch
  bei sehr vielen Dateien. Wer schnell zieht, bewegt die Liste so weit wie bei einem normalen
  Rollbalken. Zwischen langsam und schnell ändert sich die Geschwindigkeit fließend. Am Ende der Bahn
  ist das Listenende immer erreicht, auch wenn vorher langsam gezogen wurde. Beispiel mit 50.000
  Dateien und 800 Pixeln Bahn:

  ```
  langsam (unter 200 Pixel/s)   10 Pixel ziehen → 10 Zeilen weiter
  schnell (ab 800 Pixel/s)      10 Pixel ziehen → etwa 650 Zeilen weiter
  ```

  Den Grenzwert stellst du unter *Optionen → Einstellungen → Allgemein → Rollbalken normal ab* ein
  (Standard 800 Pixel/s). Ein Viertel davon ist die Grenze für zeilenweises Ziehen. 0 schaltet die
  Funktion ab. Bei kurzen Listen verhält sich der Rollbalken wie immer, ebenso das Mausrad
  (3 Zeilen pro Raste).
- **Schrift und Symbolgröße** unter *Optionen → Einstellungen → Schrift und Symbole der Dateilisten*:
  eigene Schriftart und -größe (z.B. „DejaVu Sans Mono, 12 pt“), Symbole in Listen 16 … 48 Pixel, bei
  Kacheln 32 … 128 Pixel. Gilt für beide Dateilisten, den Verzeichnisbaum und die Favoritenleiste;
  Menüs und Dialoge behalten die Systemschrift. Beim Ändern der Schriftgröße wachsen bzw. schrumpfen
  die Spalten im selben Verhältnis.
- **Erscheinungsbild** unter *Optionen → Erscheinungsbild*: System, Hell (FlatLaf Light) oder Dunkel
  (FlatLaf Dark, mit hellerer Schrift und dunkleren Listen für mehr Kontrast). Alle Menüs (Menüleiste,
  Kontextmenüs, Auswahllisten wie Strg+D) haben einen farbigen Rahmen und einen zart getönten
  Hintergrund, damit sie sich von der Dateiliste abheben.
- **Archive** ansehen, entpacken, erzeugen und ändern:
  - ZIP und TAR (`.tar`, `.tar.gz`/`.tgz`, `.tar.bz2`, `.tar.xz`) eingebaut, 7z über das Programm `7z`
    (Paket `p7zip-full` bzw. 7-Zip). RAR, ISO und CAB lassen sich mit `7z` ansehen und entpacken, aber nicht
    ändern. Einzeln gepackte Dateien (`.gz`, `.bz2`, `.xz`) lassen sich entpacken.
  - Enter, Doppelklick oder F3 auf ein Archiv öffnet das **Archivfenster** (eine passende „Öffnen mit“-Regel
    hat Vorrang): Inhalt als Baum, *Entpacken …* (Auswahl oder alles), Datei öffnen per Doppelklick,
    *Hinzufügen …* (auch per Drag & Drop aus den Ansichten auf ein Verzeichnis im Archiv), *Umbenennen* (F2),
    *Löschen* (Entf)
  - **Entpacken** (Alt+E oder Alt+F9, Kontextmenü): Ziel wählbar, vorgeschlagen ist das Verzeichnis der
    anderen Ansicht; auf Wunsch in ein neues Verzeichnis mit dem Archivnamen. *Hier entpacken* legt dieses
    Verzeichnis nur an, wenn das Archiv nicht schon genau ein Verzeichnis enthält.
  - **Archiv erstellen** (Alt+P oder Alt+F5, Kontextmenü) aus der Auswahl: Name, Format, Zielverzeichnis und
    - *Kompression*: Ohne (am schnellsten), Schnell, Normal, Klein (langsam). TAR packt nur zusammen.
    - *Passwort* (nur ZIP und 7z, braucht 7z): AES-256. Bei 7z sind auch die Dateinamen verschlüsselt,
      bei ZIP bleiben sie lesbar. Leer lassen = unverschlüsselt.
    - Format und Kompression werden für das nächste Mal gemerkt, das Passwort nicht.
  - Verschlüsselte ZIP- und 7z-Archive: das Passwort wird beim Öffnen, Entpacken oder Ändern abgefragt.
    Beim Hinzufügen wird es vorher geprüft, und die neuen Dateien werden ebenfalls verschlüsselt.
  - Beispiele: siehe [Archive: Beispiele](#archive-beispiele)
- **Netzwerk**: Zugriff auf NAS (z.B. Synology) und Server, Menü *Netzwerk* (Unterschiede unter Windows:
  siehe [Windows](#windows)):
  - *Verbindungen …* legt Verbindungen an: SMB/Windows-Freigabe, SFTP, FTP, FTPS, WebDAV (auch HTTPS)
    und NFS, jeweils mit Server, Port, Freigabe bzw. Startpfad und Benutzer. Liste und Menü zeigen die Art
    hinter dem Namen, z.B. „Homepage (SFTP)“. Die Reihenfolge (auch im Menü) lässt sich mit *Nach oben* /
    *Nach unten*, Strg+↑/↓ oder durch Ziehen mit der Maus ändern, z.B. die meistgenutzte Verbindung nach oben.
  - Art *SSH* hängt nichts ein, sondern öffnet ein externes Terminal mit einer Shell auf dem Server
    (`ssh`, optional gleich im Startverzeichnis). Passwort bzw. Passphrase fragt `ssh` dort selbst ab;
    der Befehl steht im Ausgabebereich. Das Terminalfenster trägt den Namen der Verbindung als Titel,
    z.B. „Webserver (SSH)“, statt des wechselnden „benutzer@rechner:verzeichnis“ der Shell auf dem Server.
  - Ein Klick auf eine gespeicherte Verbindung verbindet und öffnet sie in der aktiven Ansicht. Die
    Verbindung bleibt bis zum Trennen oder Abmelden bestehen. Während des Verbindungsaufbaus zeigt der
    Mauszeiger eine Sanduhr (nicht bei Passwortabfragen).
  - Passwort: wird beim Verbinden abgefragt oder auf Wunsch im Schlüsselbund des Systems gespeichert
    (GNOME-Schlüsselbund/KWallet, unter Windows die Anmeldeinformationsverwaltung), nie in der
    Konfigurationsdatei. Verbindungen zum selben Server mit demselben Benutzer teilen sich das Passwort.
    Stimmt ein gespeichertes Passwort nicht mehr, wird gefragt und danach das neue gespeichert.
  - Verbundene Netzlaufwerke stehen auch in der Laufwerksauswahl. *Netzwerk → Trennen* trennt sie, ebenso
    ein Rechtsklick in der Laufwerksauswahl. Lässt sich eine Verbindung nicht trennen („Dateisystem ist
    belegt“), zeigt das Fenster wie beim *Aushängen* (siehe Laufwerksauswahl) die Programme, die darin
    arbeiten oder Dateien darin offen haben, und von wo sie gestartet wurden (Linux), z.B.:

    ```
    <user>@raspi (SFTP) konnte nicht getrennt werden:
    gio: sftp://<user>@raspi/: Dateisystem ist belegt

    ☑ bfs   252966   hat 53 924 Dateien/Verzeichnisse darin offen   find / -name Merge.rc …   (gestartet von claude in PyCharm)
    ```

    Hier durchsuchte ein `find /` alle Verzeichnisse, auch die Netzlaufwerke unter `/run/user/1000/gvfs/`.
    *Beenden und trennen* beendet es und trennt die Verbindung. Bei einer Suche über das ganze System
    hält `find / -xdev …` sie aus den Netzlaufwerken heraus.
  - Hoch- und Herunterladen = Kopieren/Verschieben zwischen den Ansichten (F5/F6, Drag & Drop)
  - Beispiele für NAS, Webserver und SSH-Hosts: siehe [Netzwerkverbindungen: Beispiele](#netzwerkverbindungen-beispiele)

  Technisch hängt `gio` (gvfs) die Verbindung ein, die Dateien erscheinen dann unter
  `/run/user/<uid>/gvfs/`. Änderungen, die andere auf dem Server machen, zeigt Strg+R an, weil sie
  dort nicht automatisch gemeldet werden.

  Reißt die Sitzung zum Server ab, ohne dass gvfs es merkt, bleibt die Verbindung bestehen, aber ihr
  Verzeichnis ist kaputt: `ls /run/user/1000/gvfs/` zeigt es mit `??????????`, jeder Zugriff endet mit
  „Eingabe-/Ausgabefehler“. Beim Verbinden erkennt der Dateimanager das, trennt die Verbindung einmal und
  verbindet neu. Im Ausgabebereich steht dann z.B.:

  ```
  20:31:12 [Homepage] Verbindung besteht, aber ihr Verzeichnis ist nicht lesbar (Sitzung abgerissen?) – trenne und verbinde neu
  20:31:12 [Homepage] gio mount sftp://<user>@<server>:2222/
  20:31:14 [Homepage] Verbunden: /run/user/1000/gvfs/sftp:host=<server>,port=2222,user=<user>
  ```

  Bleibt das Verzeichnis auch nach dem Neuverbinden unlesbar, verweist gvfsd-fuse (der Dienst hinter
  `/run/user/<uid>/gvfs/`) noch auf die alte, abgerissene Verbindung. Die neue Verbindung selbst
  funktioniert (`gio list sftp://…` geht), nur das Verzeichnis nicht; im Systemprotokoll
  (`journalctl --user`) steht dann immer wieder
  `gvfsd-fuse: The peer-to-peer connection failed: The name :1.600 was not provided by any .service files`.
  Trennen und Neuverbinden hilft dagegen nicht, nur ein Neustart der gvfs-Dienste oder Ab- und Anmelden.
  Der Dateimanager bietet den Neustart an (Knopf *gvfs neu starten und verbinden*) und verbindet danach
  neu:

  ```
  11:09:40 [Homepage] Verzeichnis auch nach dem Neuverbinden nicht lesbar – gvfsd-fuse verweist vermutlich noch auf eine alte Verbindung
  11:09:45 [Homepage] gvfs-Dienste neu gestartet (systemctl --user restart gvfs-daemon) – verbinde neu
  11:09:47 [Homepage] Verbunden: /run/user/1000/gvfs/sftp:host=<server>,port=2222,user=<user>
  ```

  Von Hand: `systemctl --user restart gvfs-daemon` – ohne `sudo`, denn es sind die Dienste des
  angemeldeten Benutzers. Der Neustart trennt alle Netzwerkverbindungen; Übertragungen, die gerade
  darüber laufen, brechen ab.
- **Kopieren/Verschieben**, auch für mehrere Dateien:
  - Drag & Drop fragt nach: *Hierher verschieben*, *Hierher kopieren*, *Hierher kopieren (nur neue und
    geänderte)*, *Hierher verknüpfen* (symbolischer Link) oder *Abbrechen*. Mit gedrückter Shift-Taste
    ist „Verschieben“ vorausgewählt. Die Rückfrage lässt sich in den Einstellungen abschalten. Dann
    kopiert Drag & Drop direkt, mit Shift wird verschoben.
  - F5 / F6 kopiert bzw. verschiebt ins andere Fenster. Die Rückfrage bei F5 bietet *Kopieren*, *Nur neue
    und geänderte* und *Abbrechen*.
  - Strg+C / Strg+X / Strg+V über die Zwischenablage (kompatibel mit KDE/GNOME-Dateimanagern)
  - **Nur neue und geänderte kopieren**: *Hierher kopieren (nur neue und geänderte)* beim Drag & Drop,
    *Nur neue und geänderte* in der Rückfrage bei F5, *Kopieren ins andere Fenster (nur neue und
    geänderte)* im Kontextmenü und im Menü *Datei*. Gedacht z.B. für den Upload von Homepage-Dateien.
    Es geht ohne Rückfrage los. Fehlende
    Dateien kommen dazu. Eine vorhandene Datei wird nur ersetzt, wenn die neue jünger ist oder bei
    gleichem Datum (±2 s, wegen FAT/exFAT) eine andere Größe hat, unveränderte werden übersprungen.
    Verglichen wird nur bei Dateien: In Verzeichnisse wird immer hineingeschaut, auch wenn das Verzeichnis selbst alt
    oder unverändert ist, denn sein Datum sagt nichts über die Dateien darin.
    Die Änderungszeit kommt beim Kopieren mit, auch auf Netzlaufwerke (SFTP über gvfs). Nachgefragt wird
    nur, wenn eine Datei im Ziel **neuer ist und einen anderen Inhalt hat**, also vermutlich dort geändert
    wurde. Ist sie nur jünger, aber gleich (z.B. früher mit einem anderen Programm hochgeladen, das die Zeit
    nicht mitnimmt), wird sie still übersprungen. Der Inhalt wird nur bei solchen jüngeren, gleich großen
    Dateien gelesen. Das Fenster *Ziel ist neuer* (größenveränderbar) listet sie mit Pfad relativ zum Ziel (z.B. `/de/Softwareprojekte_DE.html`), Datum
    und Größe auf beiden Seiten. Je Datei entscheidet ein Haken: angehakt = durch die ältere Quelle
    ersetzen, sonst bleibt die neuere im Ziel. *Alle ersetzen* / *Keine ersetzen* setzen alle Haken.
    Bei Textdateien zeigt *Unterschiede …* ein diff (Ziel ↔ Quelle, siehe *Markierte vergleichen*).
    *Kopieren* legt los, *Abbrechen* kopiert gar nichts.

    Beispiel: Verzeichnis `Homepage` per SFTP-Verbindung auf den Server ziehen → *Hierher kopieren (nur neue
    und geänderte)*. Lokal geänderte Seiten, auch tief in `de/`, werden hochgeladen, unveränderte
    übersprungen. Wurde eine Seite auf dem Server geändert, erscheint sie in *Ziel ist neuer*;
    *Unterschiede …* zeigt, was dort anders ist.
  - **Ziel existiert schon** (gilt für Drag & Drop, F5/F6 und Einfügen): Für jedes betroffene Element
    erscheint eine Rückfrage, die vorhandene und neue Version nebeneinander zeigt. Bei Bildern sind das
    Vorschaubilder mit den Maßen (z.B. „4032 × 3024 Pixel“), sonst Symbole. Darunter stehen Größe und
    Änderungsdatum mit Vergleich, z.B. „2,4 MB (größer)“ und „geändert 12.11.26 18:03 (neuer)“.
    - Dateien: *Ersetzen*, *Beide behalten* (die neue heißt dann z.B. `foto (2).jpg`), *Überspringen*,
      *Abbrechen*
    - Verzeichnisse: *Zusammenführen, gleichnamige Dateien ersetzen*, *Zusammenführen, vorhandene Dateien
      behalten*, *Beide behalten* (`fotos (2)`), *Überspringen*, *Abbrechen*
    - Vorausgewählt ist *Überspringen*, Esc bricht ab, ohne etwas zu kopieren.
    - Mit *Für alle weiteren … übernehmen* gilt die Antwort für alle übrigen Dateien bzw. Verzeichnisse mit
      vorhandenem Ziel dieses Vorgangs.
  - **Markierte vergleichen** (Kontextmenü, *Datei*): erscheint im Kontextmenü, wenn genau zwei
    Textdateien markiert sind, in einer Liste oder je eine in beiden Listen. Das Vergleichsprogramm ist unter
    *Optionen → Einstellungen → Programme → Vergleichen (diff)* einstellbar. Standard unter Linux ist
    `diff -u`, unter Windows leer: Dann vergleicht der Dateimanager selbst (gleiche Ausgabe wie `diff -u`).
    Die beiden Dateien werden angehängt oder bei `{a}` und `{b}` eingesetzt. Textausgabe erscheint farbig
    in einem eigenen Fenster (rot = nur links, grün = nur rechts), grafische Programme zeigen ihr eigenes.
    Gleiche Dateien meldet ein Hinweis, ohne das Programm zu starten.
    Beispiele: `diff -u`, `meld`, `kdiff3`, `C:\Program Files\WinMerge\WinMergeU.exe /u {a} {b}`.

    Programmpfade mit Leerzeichen brauchen keine Anführungszeichen, das gilt für alle Programme unter
    *Optionen → Einstellungen → Programme* und für *Öffnen mit*. Der Dateimanager sucht dazu den längsten
    Anfang des Befehls, den es als Datei gibt; unter Windows darf `.exe` fehlen. Gibt es keinen, wird wie
    gewohnt an jedem Leerzeichen getrennt. Anführungszeichen schaden aber nicht, beides geht:

    ```
    C:\Program Files\WinMerge\WinMergeU.exe /e /u {a} {b}
    "C:\Program Files\WinMerge\WinMergeU.exe" /e /u {a} {b}
    ```

    Für Argumente mit Leerzeichen gilt das nicht, die brauchen weiter Anführungszeichen; Dateinamen, die
    für `{a}`, `{b}` oder `{file}` eingesetzt werden, aber nicht.
  - **Duplizieren** (Strg+Shift+D, Kontextmenü, *Datei*, *Bearbeiten*): legt von den markierten Einträgen
    (sonst vom Eintrag unter dem Cursor) eine Kopie im selben Verzeichnis an, wie Kopieren und Einfügen in einem
    Schritt. Verzeichnisse werden samt Inhalt kopiert, Beschreibungen kommen mit. Danach sind die Kopien markiert.
    Beispiel: `bericht.odt` → `bericht (Kopie).odt`; gibt es die schon, `bericht (Kopie 2).odt`.
  - Fortschrittsanzeige mit Abbrechen; bei bereits vorhandenen Zielen wird gefragt, ob
    überschrieben oder übersprungen werden soll
  - Beim Kopieren und Verschieben zeigt sie außerdem, wie viel schon übertragen ist, die Rate und die
    geschätzte Restzeit (min:sec, ab einer Stunde h:mm:ss), z.B. beim Herunterladen von einem Server:

    ```
    Kopiere: /run/user/1000/gvfs/sftp:host=<server>/daten/sicherung.tar
    31,4 GB von 96,0 GB · 42,7 MB/s · noch 25:47
    ```

    Die Rate gilt für die letzten 20 Sekunden, die Restzeit passt sich also an, wenn die Verbindung
    schneller oder langsamer wird. Sie erscheint nach 3 Sekunden Übertragung. Übersprungene Dateien
    (vorhanden, nicht neuer) zählen nicht zur Rate, sonst stiege sie scheinbar sprunghaft. Kommen
    20 Sekunden lang keine Daten, steht dort *Übertragung steht*.
- **Dateityp aus dem Inhalt** (Spalte *Typ*, Eigenschaften, *Öffnen mit*): Der Typ wird aus den Kennungen
  am Dateianfang ermittelt, nicht aus der Endung. Eine Endung, die nicht zum Inhalt passt, kann
  Schadsoftware tarnen (z.B. ein Windows-Programm namens `rechnung.pdf`).
  - Die Endung darf den Typ nur verfeinern, wenn sie zum Inhalt passt: Text + `.csv` → CSV-Dokument,
    ZIP + `.docx` → Word-Dokument. Nur wenn der Inhalt gar nichts verrät, gilt die Endung allein.
  - **Textdateien dürfen jede Endung haben** (`.conf`, `.bak`, `.cfg`, `.old`, eigene Endungen von
    Programmen oder Benutzern). Verdächtig ist Text nur, wenn die Endung ein Binärformat vorspiegelt:
    Bild, Audio, Video, Schrift, PDF, Archiv, Office, Programm (z.B. ein Skript namens `foto.jpg`).
  - Passt die Endung nicht, zeigt die Spalte den echten Typ in Orange mit ⚠, der Tooltip erklärt es.
    Beim Öffnen (Enter, Doppelklick, *Öffnen mit*) kommt vorher eine Rückfrage, vorausgewählt ist
    *Abbrechen*. Der interne Viewer (F3) und ein eigener Editor (F4) zeigen nur an und fragen nicht.
  - Unter Windows werden Skripte (`.bat`, `.ps1`, `.vbs`, `.js` …) zusätzlich als „wird ausgeführt“
    markiert und vor dem Öffnen nachgefragt, weil Windows sie wegen der Endung ausführt.

  | Datei | Inhalt | Spalte *Typ* |
  |---|---|---|
  | `bericht.pdf` | PDF | PDF-Dokument |
  | `rechnung.pdf` | Windows-Programm | ⚠ DOS/Windows-Programmdatei (Endung .pdf passt nicht) |
  | `foto.txt` | PNG | ⚠ PNG-Bild (Endung .txt passt nicht) |
  | `daten.csv` | Text | CSV-Dokument |
  | `einstellungen.bak`, `notiz.meinformat` | Text | Einfaches Textdokument |
  | `urlaub.jpg` | Text | ⚠ Einfaches Textdokument (Endung .jpg passt nicht) |
  | `notizen` (ohne Endung) | Text | Einfaches Textdokument |

  Die Bezeichnungen folgen der Sprache der Oberfläche. Deutsch kommen sie unter Linux aus der
  Systemdatenbank, unter Windows (Qt bringt dort nur englische mit) aus einer eingebauten Liste für gut
  130 gängige Typen; seltene Typen erscheinen dort englisch.

  Sortieren nach *Typ* richtet sich weiter nach Qts eigener Typbezeichnung (aus der Endung). Auf
  Netzlaufwerken liest die Anzeige für jede sichtbare Datei deren Anfang über das Netz.
- **Symbolische Links** (unter Windows auch Junctions) erkennt man am Pfeil vor dem Typ:
  `→ PDF-Dokument`, `→ Verzeichnis`. Der Tooltip der Spalte *Typ* nennt das Ziel, etwa *Symbolischer Link
  auf /home/<user>/Downloads/bericht.pdf*. Das Original selbst steht ohne Pfeil da.
- **Symbolische Links ins Leere** (das Ziel wurde gelöscht, verschoben oder ist nicht eingehängt) erscheinen
  rot, ohne Größe, mit dem Typ *→ Symbolischer Link auf gelöschte Datei* und dem Datum des Links selbst; der
  Tooltip nennt das fehlende Ziel. Beispiel: `ln -s ~/Downloads/bericht.pdf ~/Desktop/bericht.pdf`, danach
  `bericht.pdf` in Downloads löschen → der Link auf dem Desktop wird rot.
- **Kontextmenü** mit den üblichen Dateioperationen, die häufigsten zuerst: *Kopieren*, *Ausschneiden*,
  *Einfügen*, *Duplizieren*, *Umbenennen*, *In den Papierkorb*, *Endgültig löschen*; darunter *Kopiere Name*,
  *Kopiere Name mit Pfad*, *Kopiere Pfad*, dann Kopieren/Verschieben ins andere Fenster, Neues Verzeichnis …
  Beispiel: Rechtsklick auf `bericht.pdf` → *Kopiere Name mit Pfad* → `/home/user/Dokumente/bericht.pdf`
- **Eigenschaften** (Alt+Enter oder Kontextmenü): Typ, Ort, Größe (bei Verzeichnissen samt Inhalt, wird im
  Hintergrund gezählt), Zeitstempel, Eigentümer. Unter Linux/macOS lassen sich die **Zugriffsrechte** wie
  mit `chmod` ändern: per Häkchen für Eigentümer/Gruppe/Andere, Sonderrechte (Set-UID, Set-GID, Sticky)
  oder als Oktalzahl, auf Wunsch rekursiv für den Verzeichnisinhalt. Bei mehreren ausgewählten Elementen
  bleiben uneinheitliche Rechte („teilweise“ angehakt) unverändert. Unter Windows gibt es stattdessen
  das Attribut *Schreibgeschützt*.
- **Funktionstastenleiste** unten wie bei Double Commander: F2 Umbenennen, F3 Ansehen, F4 Bearbeiten,
  F5 Kopieren, F6 Verschieben, F7 Neues Verzeichnis, F8 Löschen, F9 Terminal (mit Shift: Claude Code; über *Ansicht* ausblendbar)
- **Interner Viewer** (F3) für Text, Hex und Bilder:
  - erkennt UTF-8, UTF-16 und Windows-1252
  - Suche mit Strg+F, weitersuchen mit F3
  - Zeilenumbruch mit W, Zoom mit + / - / 0
  - Blättern mit den Knöpfen *◀ Vorige* / *Nächste ▶*, vor mit → / ↓ / Leertaste / N / Alt+→, zurück
    mit ← / ↑ / Rücktaste / P / Alt+← (im Suchfeld gelten die Tasten dem Suchtext; Text rollen mit Bild↑/Bild↓,
    Mausrad oder Rollbalken), in der Reihenfolge der
    Dateiliste (deren Sortierung, ohne ausgeblendete Dateien; Verzeichnisse werden übersprungen). Daneben steht
    die Position, z.B. „4 / 27 Dateien“.
  - Sind in der Dateiliste mindestens zwei Dateien markiert, blättert der Viewer nur durch die markierten
    („2 / 5 markierte Dateien“). Beispiel: Fotos `IMG_0012.jpg`, `IMG_0040.jpg` und `IMG_0107.jpg` mit
    Strg+Klick markieren, auf der ersten F3 drücken, mit N durch genau diese drei blättern. Ist die
    angezeigte Datei selbst nicht markiert, geht es zur nächsten markierten davor bzw. danach.
  - Welche Datei F3 (und F4) öffnet: die unter dem Cursor, wenn sie markiert ist oder nichts markiert
    ist; sonst die erste markierte. Steht der Cursor nach dem Markieren z.B. auf einem Verzeichnis, öffnet F3
    trotzdem die markierte Datei.
  - Esc schließt
- **Programme starten**: Ein Doppelklick bzw. Enter auf eine ausführbare Programmdatei (z.B. eine
  gebaute Programmdatei oder ein AppImage) startet sie in ihrem Verzeichnis. Bei ausführbaren Skripten
  (erste Zeile beginnt mit `#!`, z.B. `#!/bin/bash`) wird gefragt: *Ausführen*, *Öffnen* oder *Abbrechen*.
  Andere Dateien mit gesetztem Ausführrecht – z.B. eine PDF auf einem FAT/NTFS-Laufwerk, wo alle Dateien
  ausführbar sind – werden ohne Rückfrage normal geöffnet.
  - Bei Java-Archiven (`.jar`) wird gefragt: *Ausführen* (mit `java -jar` im Verzeichnis der Datei, die
    Ausgabe erscheint im Ausgabebereich), *Als Archiv öffnen* (Archivfenster) oder *Abbrechen*. Java wird
    im `PATH` gesucht (unter Windows bevorzugt `javaw`, ohne Konsolenfenster), sonst unter `JAVA_HOME`.
    Gibt es eine *Öffnen mit*-Regel für `*.jar`, gilt diese ohne Rückfrage. Beispiel – entspricht
    *Ausführen* für `/pfad/zu/programm.jar`:

    ```bash
    cd /pfad/zu && java -jar programm.jar
    ```
- **Ausgabebereich** am unteren Rand (*Ansicht → Ausgabebereich*, Strg+Shift+O), mit Rollbalken:
  - zeigt, was gestartete Programme ausgeben (Doppelklick auf ein Programm oder Skript, *Öffnen mit*),
    Fehlerausgaben eingeschlossen, dazu „beendet mit Code …“, wenn ein Programm mit Fehler endet, und
    Startfehler
  - Installierte Desktop-Anwendungen aus *Öffnen mit* (Browser, Bildbearbeitung …) starten still: Ihre
    Ausgabe erscheint nur, wenn sie mit Fehler enden (die letzten 20 Zeilen). Beispiel: Eine HTML-Datei im
    Browser zu öffnen zeigt kein `Gtk-Message: Failed to load module "xapp-gtk3-module"` mehr. Selbst
    eingetragene Befehle zeigen weiterhin alles.
  - Der linke Knopf in der Titelleiste löst den Bereich als eigenes Fenster ab (z.B. für einen zweiten
    Monitor) und dockt ihn wieder an; ebenso beim Shellfenster.
  - zeigt den Verbindungsaufbau zu Netzlaufwerken: den `gio mount`-Befehl und seine Meldungen (unter
    Windows den API-Aufruf und das Ergebnis), *Verbunden* bzw. den Fehler, ebenso das Trennen.
    Passwörter erscheinen nie.
  - Jede Zeile hat Uhrzeit und Herkunft, z.B. `14:02:11 [NAS] gio mount smb://admin@diskstation/home`.
  - protokolliert beim Kopieren und Verschieben zu oder von einem Netzlaufwerk (SFTP, SMB, FTP, WebDAV …)
    jede Datei: hochgeladen, heruntergeladen oder übersprungen, mit dem Grund, am Ende eine Summe.
    Fehler stehen ebenfalls hier. Beispiel für einen Upload mit *Hierher kopieren (nur neue und
    geänderte)*:

    ```
    14:20:03 [<user>@<server>:2222 (SFTP)] Kopiere nach /run/user/1000/gvfs/sftp:host=<server>,…/htdocs
    14:20:04 [<user>@<server>:2222 (SFTP)] übersprungen (nicht neuer): Homepage/index.html
    14:20:04 [<user>@<server>:2222 (SFTP)] hochgeladen: Homepage/de/Seite_DE.html
    14:20:05 [<user>@<server>:2222 (SFTP)] Fertig: 1 hochgeladen, 1 übersprungen
    ```

    Ohne den Haken heißt es bei vorhandenen Dateien, die man nicht ersetzen wollte,
    *übersprungen (vorhanden)*. Lokale Kopiervorgänge werden nicht protokolliert.
  - **Als eigenes Fenster abkoppeln:** Doppelklick auf die Titelzeile *Ausgabe* oder auf das kleine
    Fenstersymbol rechts darin, oder die Titelzeile aus dem Hauptfenster ziehen. Das Fenster lässt sich
    frei verschieben, z.B. auf einen zweiten Bildschirm. Ein erneuter Doppelklick auf seine Titelzeile
    setzt es wieder ein; zieht man es an den oberen oder unteren Rand des Hauptfensters, dockt es dort an.
    Genauso lässt sich das Shellfenster (F12) abkoppeln.
  - Beim Programmstart ist er immer geschlossen und öffnet sich erst, wenn etwas ausgegeben wird. Das
    automatische Öffnen lässt sich im Kontextmenü des Bereichs abschalten (*Bei neuen Ausgaben
    automatisch einblenden*), dort gibt es auch *Leeren*. Höhe und Position (unten oder oben, auch als
    eigenes Fenster) werden gespeichert. Es bleiben die letzten 5000 Zeilen.
  - Gestartete Programme laufen weiter, wenn der Dateimanager beendet wird; ihre Ausgabe wird dann
    nicht mehr angezeigt.
- **Dateien suchen** (*Suche → Dateien suchen …*, Alt+F7): sucht ab dem Verzeichnis der aktiven Ansicht
  (änderbar). Die Treffer erscheinen laufend in einer Liste im Suchfenster, *Abbrechen* oder Esc beendet
  eine lange Suche. Alle gewählten Bedingungen müssen zutreffen.
  - **Beginnt immer leer:** Nach dem Schließen öffnet sich das Fenster ohne Angaben und Treffer der letzten Suche,
    nur *Suchen in* ist mit dem aktuellen Verzeichnis belegt. *Felder leeren* macht dasselbe im offenen
    Fenster, *Suchen in* und die Trefferliste bleiben dabei stehen. Beispiel: Nach der Suche `*.pdf`, älter als
    30 Tage, genügt ein Klick auf *Felder leeren*, um im selben Verzeichnis nach `rechnung` zu suchen.
  - **Name:** ohne Platzhalter genügt ein Teil des Namens (abschaltbar mit *Namensteil genügt*),
    mit `*` `?` `[…]` gilt ein Muster wie in der Shell, dazu reguläre Ausdrücke. Enthält die Eingabe
    typische Zeichen wie `\` `^` `$` `|` `(` `+` oder `.*`, wird *Regulärer Ausdruck* beim Tippen von selbst
    angehakt. Hast du das Häkchen von Hand gesetzt oder entfernt, bleibt es so.

    ```
    rechnung            Rechnung_2026.pdf, alte-rechnung.txt
    *.pdf               alle PDF-Dateien
    ^IMG_\d+\.jpg$      IMG_1234.jpg, nicht IMG_1234 (2).jpg
    ```

  - **Groß-/Kleinschreibung beachten** (für Name und Inhalt): unter Linux standardmäßig an, unter
    Windows aus.
  - **Unterverzeichnisse einschließen** und **Symbolischen Links folgen**: standardmäßig an. Schleifen werden
    erkannt. Einem Link auf ein Verzeichnis über dem Startverzeichnis folgt die Suche nicht, sonst würde
    sie alles darüber mit durchsuchen. Ein Beispiel ist Wines `~/.wine/dosdevices/z:`, das auf `/` zeigt.
  - **Unter Windows** gelten diese Regeln für symbolische Links *und* Junctions (Verzeichnisverknüpfungen);
    so heißen die Optionen dort auch. Die Kompatibilitäts-Junctions im Benutzerprofil (`Anwendungsdaten`,
    `Eigene Dateien`, `C:\Dokumente und Einstellungen` …) sind versteckt und als Systemdatei markiert.
    Ihr Inhalt lässt sich absichtlich nicht auflisten; die Suche übergeht sie still, statt sie als „nicht
    lesbar“ zu melden.
  - **Verzeichnisse ausnehmen**, durch `;` getrennt. Mit `/` oder `~` am Anfang ist das genau dieses
    Verzeichnis samt Inhalt, ohne `/` jedes Verzeichnis dieses Namens, auch mit `*` und `?`.
    Der Knopf *…* daneben hängt ein per Dateiauswahl gewähltes Verzeichnis an (unter dem
    Home-Verzeichnis als `~/…`); von Hand ergänzen lässt sich die Liste weiterhin.

    ```
    /timeshift; .git; node_modules; ~/tmp
    ```

  - **Eingehängte Dateisysteme durchsuchen**: standardmäßig aus, wie `find -xdev`. Die Suche bleibt dann
    im Dateisystem des Startverzeichnisses; ein in `~` eingehängtes Google Drive oder Netzlaufwerk bremst
    sie so nicht aus.
  - **Dateitypen:** Gruppen (Bilder, Dokumente, Audio, Video, Archive, Quelltext) und/oder eigene
    Endungen, z.B. `pdf, odt`.
  - **Verzeichnisse** zählen als Treffer, solange nur Name, Alter oder Datum gelten; mit einem Dateityp,
    Suchtext, einer Größe oder Doubletten findet die Suche nur Dateien. **Nur Verzeichnisse** (unten in
    der Auswahl *Dateitypen*) findet dagegen keine Dateien, wie `find -type d`. Name, Alter, Datum und
    *Verzeichnisse ausnehmen* gelten weiter; Endungen, Inhalt, Größe und Doubletten sind solange grau,
    ebenso die Spezial-Suche. Beispiel: Name `node_modules`, *Namensteil genügt* aus, *Nur Verzeichnisse*
    → alle `node_modules` unter `~/src`.
  - **In Dateien suchen:** Wörter, `"Wortgruppen in Anführungszeichen"`; eines der Wörter (oder) oder
    alle (und), auf Wunsch nur ganze Wörter. Gesucht wird im Text der Datei als UTF-8.
  - **Erweitert:** Alter nach dem Änderungsdatum (*älter als* und/oder *nicht älter als*, Sekunden bis
    Jahre; beide zusammen ergeben einen Bereich, z.B. älter als 7 und nicht älter als 30 Tage), Größe
    (größer als / kleiner als), Erzeugungs- und Änderungsdatum (nach / vor). Ist ein Bereich leer,
    etwa „älter als 30“ und „nicht älter als 7 Tage“, meldet das Fenster das, statt nichts zu finden. Das Erzeugungsdatum kennt Linux nur auf manchen
    Dateisystemen (ext4, btrfs ja; Netzlaufwerke, FAT oft nicht). Dateien ohne dieses Datum zählen dann
    nicht als Treffer; die Statuszeile nennt ihre Anzahl. *Alle Filter zurücksetzen* schaltet Alter,
    Größe, Datum und Doubletten wieder aus und stellt die Vorgabewerte ein.
  - **Doubletten finden:** Dateien mit gleichem Namen, gleicher Größe und/oder gleichem Inhalt
    (Prüfsumme, nur für Dateien gleicher Größe berechnet). Die Liste zeigt sie in nummerierten Gruppen.
    Symlinks und harte Links auf dieselbe Datei zählen nicht als Doubletten.
  - **Spezial → Nur Symlinks suchen, die ins Leere zeigen:** findet Links, deren Ziel es nicht mehr gibt.
    Die Liste zeigt das Ziel mit an (`alt.txt  →  /media/usb/alt.txt`). Name, Dateityp und Datum gelten
    weiter; Inhalt, Größe und Doubletten sind dabei abgeschaltet. Solange das gilt, heißt der Tab
    *Spezial ●*, und auf den anderen Tabs steht „abgeschaltet wegen Spezial-Suche“.
  - **Treffer verwenden:** Doppelklick oder Enter zeigt die Datei in der aktiven Ansicht. Sonst gelten
    in der Trefferliste dieselben Tasten wie in der Dateiansicht:

    | Taste | Wirkung |
    |---|---|
    | F3 | Ansehen im internen Viewer; N / P (oder Alt+→ / Alt+←) blättert dort durch die Treffer (bei mehreren ausgewählten nur durch diese) |
    | F4 | Bearbeiten |
    | F5 / F6 | in das Verzeichnis der aktiven Ansicht kopieren / verschieben (mit Rückfrage) |
    | Entf / F8 | in den Papierkorb |
    | Alt+Entf | endgültig löschen (mit Rückfrage), z.B. Links ins Leere aus der Spezial-Suche |
    | Strg+Umschalt+N / C / P | Name / Name mit Pfad / Verzeichnis kopieren |
    | Alt+Enter | Eigenschaften |

    Das Kontextmenü bietet außerdem *Öffnen*, *Öffnen mit*, *Vergleichen* (zwei ausgewählte Textdateien)
    und *Aus der Liste entfernen*. Beispiel: Nach `*.log` suchen, alle Treffer auswählen, F3 drücken und
    mit N ein Protokoll nach dem anderen ansehen.
- **Neue Version**: Beim Programmstart fragt MHSFileManager im Hintergrund bei GitHub nach, ob es eine neuere
  Version gibt, und bietet sie an. Ohne Internet passiert nichts, der Start wird nicht langsamer.
  - Ein-/ausschalten: *Optionen → Einstellungen → Allgemein → Beim Programmstart nach einer neuen Version
    suchen* (Standard: ein). Jederzeit von Hand: *Hilfe → Nach Updates suchen …*
  - Beispiel: „MHSFileManager 0.21 ist verfügbar, installiert ist 0.20.“ → *Jetzt aktualisieren* lädt und
    installiert sie und bietet einen Neustart an, *Änderungen ansehen* öffnet die Release-Seite, *Diese
    Version überspringen* meldet sich erst bei der nächsten wieder, *Später* beim nächsten Start.
  - Was *Jetzt aktualisieren* tut:

    | Installation | Ablauf |
    |---|---|
    | Linux, Programmdatei (z.B. `~/bin/MHSFileManager`) | laden, Prüfsumme (SHA-256) vergleichen, probeweise starten, dann ersetzen |
    | Windows, Installer | Installer laden, Prüfsumme vergleichen, still ausführen; das Programm startet danach neu |
    | Windows-ZIP, Quellcode, Verzeichnis ohne Schreibrecht (z.B. `/usr/local/bin`) | nur *Download-Seite öffnen* |

    Laufen noch Dateioperationen, wird nicht neu gestartet.
  - Gelesen wird dafür die Datei `update.json` am neuesten Release. Das funktioniert auch mit VPN: Die
    GitHub-API (bis Version 0.20 benutzt) erlaubt nur 60 Anfragen pro Stunde und IP-Adresse, und die teilt
    man sich im VPN mit anderen. Weist GitHub trotzdem ab („Anfragelimit erreicht“), später oder ohne VPN
    noch einmal versuchen. Nachsehen:
    `curl -L https://github.com/martinschweikert17/MHSFileManager/releases/latest/download/update.json`
  - Installierte Version ohne Fenster anzeigen (Linux): `MHSFileManager --version`
- **Startverzeichnisse**: Standardmäßig starten beide Ansichten im Home-Verzeichnis. Unter
  *Optionen → Einstellungen → Beim Start die zuletzt angezeigten Verzeichnisse öffnen* lässt sich
  einschalten, dass die Verzeichnisse vom letzten Beenden wieder geöffnet werden. Gibt es eines davon
  nicht mehr (z.B. ein abgezogener USB-Stick), startet diese Ansicht im Home-Verzeichnis.
  Beim Aufruf mit Verzeichnissen (`MHSFileManager <Verzeichnis1> <Verzeichnis2>`) gelten diese.
- **Öffnen mit …**: Enter bzw. Doppelklick benutzt standardmäßig die System-Standardanwendung. Das lässt sich
  pro Dateityp ändern:
  - Kontextmenü → *Öffnen mit* → *Als Standard für \*.ext festlegen*
  - *Anderes Programm …* mit „Immer verwenden“
  - in den Einstellungen als Regeltabelle (Muster → Befehl, `intern` = interner Viewer)

  Unter Linux listet das Menü die passenden installierten Anwendungen auf. Unter Windows gibt es zusätzlich
  den Windows-Auswahldialog.
- **Schon geöffnet? Dorthin wechseln** (Linux/BSD mit X11): Ist die Datei bereits in einem Fenster offen,
  wechselt Doppelklick/Enter, F4 bzw. *Öffnen mit* zu dessen Arbeitsfläche und holt das Fenster nach vorn
  (auch minimiert), statt die Datei noch einmal zu öffnen. Die Statuszeile nennt Fenster und Arbeitsfläche,
  z.B. „„plan.mm“ ist schon geöffnet: plan - Freeplane … (Arbeitsfläche 2)“.
  - Erkannt wird ein Fenster, wenn sein Titel den vollständigen Pfad enthält (z.B. Freeplane), sein Programm
    mit der Datei gestartet wurde (z.B. `okular plan.pdf`) oder die Datei gerade offen hält (z.B.
    LibreOffice). Der bloße Dateiname im Titel genügt nicht, sonst passte auch eine gleichnamige Datei aus
    einem anderen Verzeichnis.
  - Nicht erkannt wird eine Datei, die ein Programm später über sein eigenes Menü geöffnet hat und nicht offen
    hält – dann öffnet sie sich wie bisher.
  - Programme und Skripte starten (auch `java -jar`) prüft das nicht: sie lassen sich mehrfach starten.
    Laufende Skripte (`python3 skript.py`) gelten nicht als „Fenster mit skript.py“.
  - Unter Wayland und Windows gibt es keine Fensterliste für Programme; dort wird wie bisher geöffnet.
  - Zum Nachprüfen, was der Fenstermanager meldet (Fenster, Arbeitsfläche ab 0, Prozess, Titel):

    ```bash
    wmctrl -lp
    ```
- **Verlauf** besuchter Verzeichnisse und geöffneter Dateien:
  - Menü *Verlauf* und der Knopf ▾ neben der Pfadzeile
  - standardmäßig eingeschaltet; unter *Optionen → Einstellungen* abschaltbar (dabei wird der gespeicherte
    Verlauf gelöscht)
  - **Verzeichnisse ausnehmen:** Liegt in einem Verzeichnis oder einem übergeordneten eine Datei `.nohistory`,
    kommen weder dieses Verzeichnis noch seine Unterverzeichnisse oder die darin geöffneten Dateien in den Verlauf.
    Ein früher gemerkter Eintrag darunter verschwindet beim nächsten Besuch. Zurück/Vor (Alt+←/→) gilt
    weiter. Beispiel:

    ```bash
    touch ~/Privat/.nohistory      # ~/Privat und alles darunter: kein Verlauf
    rm ~/Privat/.nohistory         # wieder normal
    ```

    Bequemer geht es über das Menü *Verlauf*, bezogen auf das Verzeichnis der aktiven Ansicht:
    - *Dieses Verzeichnis ausnehmen* legt dort eine leere `.nohistory` an (unter Windows zusätzlich mit
      dem Attribut „versteckt“) und entfernt vorhandene Verlaufseinträge darunter sofort.
    - *Dieses Verzeichnis wieder aufnehmen* erscheint, wenn dort eine `.nohistory` liegt, und löscht sie.
      Ist sie nicht leer (z.B. eine umbenannte Datei), wird vorher gefragt.
    - Ist das Verzeichnis über ein übergeordnetes ausgenommen, steht dort *Ausgenommen über …*
      (ausgegraut). Wieder aufnehmen geht dann in jenem Verzeichnis.
  - die Anzahl der Einträge ist einstellbar

## Netzwerkverbindungen: Beispiele

Anlegen unter *Netzwerk → Verbindungen … → Neu*. Felder, die hier nicht genannt sind, bleiben leer bzw.
auf „Standard“. Die Zeile *Adresse* im Dialog zeigt, was daraus wird.

**Synology-NAS über SMB** (bei Synology ab Werk eingeschaltet)

| Feld | Eintrag |
|---|---|
| Art | SMB / Windows-Freigabe |
| Server | `diskstation` oder die IP-Adresse, z.B. `192.168.1.20` |
| Freigabe/Pfad | `home` (eigene Dateien) oder z.B. `photo`, `home/Fotos`; leer lassen oder *Freigaben abrufen …* zeigt die Auswahl |
| Benutzer | DSM-Benutzer, z.B. `martin` |
| Passwort | eintragen und *Passwort im Schlüsselbund speichern* anhaken, oder leer lassen (wird beim Verbinden abgefragt) |

→ Adresse `smb://<benutzer>@diskstation/home`

**Host aus `~/.ssh/config` über SFTP** – z.B. mit diesem Eintrag in `~/.ssh/config`:

```
Host meinserver
    HostName 203.0.113.10
    User ubuntu
    IdentityFile ~/.ssh/id_ed25519
```

| Feld | Eintrag |
|---|---|
| Art | SFTP (SSH) |
| Server | `meinserver` (der Name hinter `Host`) |
| Port, Benutzer, Passwort | **leer** lassen – `ssh` nimmt Adresse, Benutzer, Port und Schlüssel aus `~/.ssh/config` |
| Pfad | optional, z.B. `home/ubuntu` als Startverzeichnis |

→ Adresse `sftp://meinserver/`. Mit einem Schlüssel ohne Passphrase (oder im ssh-agent) verbindet das ohne
Rückfrage. Ein hier eingetragener Benutzer oder Port würde die Angaben aus `~/.ssh/config` überschreiben.

**Webserver über SFTP mit Passwort**

| Feld | Eintrag |
|---|---|
| Art | SFTP (SSH) |
| Server | `www.example.com` |
| Port | nur wenn abweichend, z.B. `2222` |
| Pfad | z.B. `var/www/html` |
| Benutzer / Passwort | Zugangsdaten des Hosters |

→ Adresse `sftp://deploy@www.example.com:2222/var/www/html`. Hochladen: lokales Verzeichnis in der einen Ansicht,
Webserver in der anderen öffnen, Dateien markieren und F5 drücken.

**Shell auf dem Webserver über SSH** – öffnet ein Terminal, kein Netzlaufwerk

| Feld | Eintrag |
|---|---|
| Art | SSH (Terminal auf dem Server) |
| Server | `www.example.com` oder ein Name aus `~/.ssh/config` |
| Port | nur wenn abweichend, z.B. `2222` |
| Pfad | optional: Startverzeichnis, z.B. `/var/www/html` oder `~/htdocs`; leer = Home-Verzeichnis |
| Benutzer | z.B. `deploy`; leer = aus `~/.ssh/config` bzw. der lokale Benutzername |

→ Adresse `ssh -p 2222 deploy@www.example.com, Startverzeichnis /var/www/html`. *Verbinden* (im Dialog:
*Terminal öffnen*) startet im Terminal `ssh -p 2222 -t deploy@www.example.com …`; auf dem Server wechselt die
Shell ins Startverzeichnis. Ist sie eine Bash, lädt sie das Profil wie gewohnt (`~/.profile`, `~/.bashrc`),
hält aber den Fenstertitel auf dem Namen der Verbindung; andere Shells starten unverändert. Ein Passwort
lässt sich hier nicht speichern – dafür einen SSH-Schlüssel nehmen (`ssh-copy-id deploy@www.example.com`).

**Nextcloud über WebDAV**

| Feld | Eintrag |
|---|---|
| Art | WebDAV über HTTPS |
| Server | `cloud.example.com` |
| Pfad | `remote.php/dav/files/BENUTZER` |
| Benutzer / Passwort | Nextcloud-Benutzer und ein App-Passwort (*Einstellungen → Sicherheit*) |

## Archive: Beispiele

**Verzeichnis als ZIP verschicken:** Verzeichnis `Fotos-Urlaub` markieren, Alt+P, Format *ZIP*, Ziel z.B. `~/Schreibtisch`
→ `~/Schreibtisch/Fotos-Urlaub.zip`. Bei mehreren markierten Elementen schlägt der Dialog den Namen des
Verzeichnisses vor, in dem sie liegen.

**Backup klein packen:** Verzeichnis markieren, Alt+P, Format *TAR mit xz*, Kompression *Klein* →
`projekt.tar.xz` (Rechte und symbolische Links bleiben erhalten, anders als bei ZIP).

**Schnell viel zusammenpacken:** z.B. bereits komprimierte Fotos oder Videos – Format *ZIP*, Kompression
*Ohne* oder *Schnell*: kaum größer als *Normal*, aber deutlich schneller.

| Kompression | ZIP / gzip | xz | bzip2 | 7z |
|---|---|---|---|---|
| Ohne | gespeichert / Stufe 0 | Preset 0 | – | -mx0 |
| Schnell | Stufe 1 | Preset 1 | Stufe 1 | -mx1 |
| Normal | Stufe 6 | Preset 6 | Stufe 9 | -mx5 |
| Klein | Stufe 9 | Preset 9 | Stufe 9 | -mx9 |

**Vertrauliches verschicken:** Verzeichnis `Steuer-2025` markieren, Alt+P, Format *7z*, Passwort zweimal eingeben
→ `Steuer-2025.7z`; ohne Passwort sieht man nicht einmal die Dateinamen. Soll der Empfänger mit dem
Windows-Explorer entpacken, besser kein verschlüsseltes ZIP wählen: AES-256 kann der Explorer nicht,
7-Zip oder WinRAR schon.

**Download entpacken:** Links `~/Downloads` mit `programm-1.2.tar.gz`, rechts das Zielverzeichnis öffnen,
Archiv markieren, Alt+E → Ziel ist schon die rechte Ansicht; *In das neue Verzeichnis „programm-1.2“ entpacken*
ist nur angehakt, wenn das Archiv nicht ohnehin genau ein Verzeichnis enthält.

**Einzelne Datei aus einem Archiv holen:** Enter auf das Archiv, Datei markieren, *Entpacken …* – oder per
Doppelklick nur ansehen (wird dazu in ein temporäres Verzeichnis entpackt; Änderungen daran landen nicht im
Archiv).

**Archiv ergänzen:** Archivfenster öffnen und Dateien aus einer Ansicht auf das Zielverzeichnis im Baum ziehen
– gleichnamige Einträge werden ersetzt. Bei ZIP und TAR wird dabei das ganze Archiv neu geschrieben (in eine
temporäre Datei, das alte wird erst am Ende ersetzt).

**Mehrere Archive auf einmal:** alle markieren, Alt+E → jedes landet in einem eigenen Verzeichnis im Ziel.

Tastenkürzel: Alt+F5 belegt Cinnamon selbst (Fenster wiederherstellen), deshalb gibt es zusätzlich Alt+P
und Alt+E.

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

### Startmenü-Eintrag und Standard-Dateimanager

*Optionen → Startmenü-Eintrag*:

- *Anlegen / aktualisieren*: Eintrag im Anwendungsmenü (Linux: unter *Zubehör*, Windows: im Startmenü).
  Er startet das, was gerade läuft: die Programmdatei bzw. – aus dem Quellcode gestartet – Python mit
  `main.py`. *Entfernen* nimmt ihn wieder heraus.
- *Als Standard-Dateimanager festlegen* (Linux): Verzeichnisse öffnen sich dann in MHSFileManager, z.B. vom
  Schreibtisch, über „Ordner öffnen“ im Browser-Download oder mit `xdg-open ~/Dokumente`. Der bisherige
  Standard (unter Cinnamon `nemo.desktop`) wird gemerkt, *Standard-Dateimanager zurücksetzen auf …*
  stellt ihn wieder her. Das entspricht *Systemeinstellungen → Bevorzugte Anwendungen → Dateimanager*.
  Unter Windows lässt sich der Explorer nicht ersetzen.

Installieren mit einem Befehl – bauen, nach `~/bin/MHSFileManager` kopieren (auch während die alte Version
läuft) und den Startmenü-Eintrag darauf zeigen lassen:

```bash
python build.py --install
~/bin/MHSFileManager --set-default      # einmalig: Standard-Dateimanager
```

Ein schon gesetzter Standard bleibt bei späteren `--install` bestehen. Weitere Schalter ohne Fenster:

```bash
~/bin/MHSFileManager --install-desktop     # nur den Startmenü-Eintrag anlegen/aktualisieren
~/bin/MHSFileManager --unset-default       # vorherigen Standard-Dateimanager wiederherstellen
~/bin/MHSFileManager --uninstall-desktop   # Eintrag entfernen (stellt ggf. den vorherigen Standard her)
xdg-mime query default inode/directory     # nachsehen, wer Standard ist
```

Unter Linux entstehen `~/.local/share/applications/MHSFileManager.desktop` und das Symbol in
`~/.local/share/icons/hicolor/<Größe>/apps/`; der Standard steht in `~/.config/mimeapps.list`. Unter
Windows installiert `--install` nach `%LOCALAPPDATA%\Programs\MHSFileManager\` und legt
`MHSFileManager.lnk` im Startmenü-Ordner des Benutzers an.

### Programmdatei bauen

```bash
pip install -r requirements-dev.txt
python build.py           # eine Datei: dist/MHSFileManager bzw. dist\MHSFileManager.exe
python build.py --dir     # Verzeichnis dist/MHSFileManager/ (startet schneller)
python build.py --install # bauen, nach ~/bin kopieren, Startmenü-Eintrag aktualisieren
python build.py --dir --package  # nur Windows: dazu ZIP und Installer (braucht Inno Setup 6)
```

*Hilfe → Über* zeigt Version, Autor, Kontaktadresse und den Link zum GitHub-Projekt. Die Version besteht
aus Versionsnummer und Git-Commit, z.B. `0.1 (6fff446)`. Ein `-dirty` dahinter heißt: Beim Start bzw. Bauen
gab es noch nicht committete Änderungen. Für eine saubere Programmdatei also erst committen, dann bauen.

In PyCharm gibt es dafür die Run-Configuration **Build Binary**. Sie benutzt den Projekt-Interpreter,
der deshalb auf `.venv` eingestellt sein muss. PyInstaller baut immer für das laufende System, eine
Windows-`.exe` also unter Windows bauen – oder von GitHub bauen lassen:

### Windows-Programmdatei von GitHub bauen lassen

Der Workflow `.github/workflows/windows-build.yml` läuft auf einem Windows-Rechner von GitHub:

1. Übersetzungsprüfung `ci/i18n_check.py`: Jeder Text hat eine englische Übersetzung mit denselben
   Platzhaltern.
2. Funktionstest `ci/smoke_test.py`: Hauptfenster ohne Bildschirm, alle Archivformate und -stufen,
   Verschlüsselung (7-Zip ist dort installiert), unzulässige Dateinamen, Schlüsselbund
   (Anmeldeinformationsverwaltung) und die Windows-Netzwerkfunktionen. Für den Netzwerktest wird eine
   Freigabe auf dem Testrechner selbst angelegt, verbunden, gelesen und wieder getrennt.
3. PyInstaller wird mit **selbst übersetztem Bootloader** neu installiert (siehe unten).
4. `python build.py --dir --package` → Programmverzeichnis `dist\MHSFileManager\`, daraus
   `MHSFileManager-<Version>-windows.zip` und mit Inno Setup `MHSFileManager-<Version>-setup.exe`
5. Starttest: Die `.exe` wird gestartet und muss sich nach 5 s von selbst sauber beenden
   (Umgebungsvariable `MHSFM_QUIT_AFTER=5000`). Ein Fehlerdialog beim Start fällt so auf. Geprüft werden
   auch die Versionsangaben der `.exe`.
   Das geschieht zweimal (erster Start, zweiter Start mit warmem Dateicache). Dabei protokolliert das
   Programm, wann es welchen Schritt erreicht (Umgebungsvariable `MHSFM_TIMING` = Datei, `MHSFM_T0` =
   Startzeitpunkt). Ergebnis eines Laufs auf GitHub (erster Start):

   ```
      0.48 s  main() erreicht (Python und Module geladen)
      0.56 s  QApplication
      0.56 s  Erscheinungsbild
      3.48 s  Hauptfenster aufgebaut
      3.59 s  Fenster angezeigt, Sanduhr aus
   ```

   Beim zweiten Start steht das Fenster nach 1,2 s.

   Bis das Fenster steht, zeigt der Mauszeiger eine Sanduhr.
6. Installer-Test: still installieren, das installierte Programm starten, wieder deinstallieren;
   Programmverzeichnis und Startmenü-Eintrag müssen danach weg sein.

Jedes Release enthält den Installer zweimal: mit Versionsnummer und als `MHSFileManager-setup.exe`. Der
zweite Name bleibt immer gleich, so führt ein fester Link stets zum neuesten Installer:
`https://github.com/<Benutzer>/MHSFileManager/releases/latest/download/MHSFileManager-setup.exe`
(die Release-Seite der neuesten Version: `…/releases/latest`).

**Installer** (`…-setup.exe`): installiert ohne Administratorrechte nach
`%LOCALAPPDATA%\Programs\MHSFileManager` (wahlweise für alle Benutzer nach *Programme*), legt den
Startmenü-Eintrag an, auf Wunsch ein Desktop-Symbol, und trägt sich unter *Einstellungen → Apps* zum
Deinstallieren ein. Seine Sprache richtet sich nach Windows (Deutsch oder Englisch). Eine neuere Version
einfach darüber installieren. **ZIP**: dasselbe Programmverzeichnis
zum Auspacken an beliebiger Stelle, ohne Installation (Startmenü-Eintrag dann über *Optionen →
Startmenü-Eintrag*).

**Weniger Fehlalarme von Virenscannern** (z.B. Trend Micro, das unbekannte Programme gern als verdächtig
einstuft):

| Maßnahme | Warum |
|---|---|
| Selbst übersetzter PyInstaller-Bootloader | Der mitgelieferte steckt auch in Schadprogrammen und ist in Erkennungsmustern |
| Programmverzeichnis statt Einzeldatei | Die Einzeldatei entpackt sich bei jedem Start in ein temporäres Verzeichnis, ein typisches Verhalten von Schadsoftware |
| Versionsangaben in der `.exe` (Hersteller, Produkt, Version) | Programme ohne Angaben wirken anonym |
| Kein UPX | Gepackte Programme gelten als besonders verdächtig |

Ganz verschwinden die Warnungen erst mit einer digitalen Signatur (z.B. kostenlos für Open-Source-Projekte
über die SignPath Foundation). Bis dahin: Programmverzeichnis im Virenscanner als Ausnahme eintragen oder die
Datei beim Hersteller als Fehlalarm melden.

Wann er läuft und wo die Dateien landen:

| Auslöser | Ergebnis |
|---|---|
| Push auf `main` (nicht bei reinen README-Änderungen), Pull Request | *Actions* → Lauf anklicken → unten unter *Artifacts* `MHSFileManager-windows-<commit>` (Installer, ZIP und `licenses/`, 30 Tage) |
| von Hand: *Actions → Windows-Build → Run workflow* | wie oben |
| Tag `v…` pushen | zusätzlich ein Release mit Installer, ZIP und den Lizenztexten unter *Releases* |

Beispiel Release:

```bash
git tag v0.21
git push origin v0.21
```

Den Funktionstest kann man auch lokal laufen lassen (`python ci/smoke_test.py`). Er benutzt eigene
Einstellungen und verändert die echten nicht. Er läuft immer auf Deutsch (`MHSFM_LANG=de`), auch auf dem
englischen Windows von GitHub.

## Windows

Das Programm läuft auch unter Windows (Programmdatei mit `python build.py` unter Windows bauen). Unterschiede:

| Bereich | Linux | Windows |
|---|---|---|
| Netzwerk: SMB (z.B. Synology) | über gvfs | über die Windows-API (wie „Netzlaufwerk verbinden“, ohne Laufwerksbuchstaben) |
| Netzwerk: WebDAV | über gvfs | über den Windows-Dienst „WebClient“ |
| Netzwerk: SFTP | über gvfs | über SSHFS-Win (kostenlos, mit WinFsp installieren) |
| Netzwerk: FTP, FTPS, NFS | über gvfs | nicht verfügbar (Windows kann sie nicht selbst einbinden) |
| Netzwerk: SSH (Terminal) | `ssh` im externen Terminal | OpenSSH-Client von Windows in Windows Terminal bzw. `cmd` |
| Passwörter | GNOME-Schlüsselbund / KWallet | Windows-Anmeldeinformationsverwaltung |
| Eigenschaften | Zugriffsrechte wie `chmod` | Attribut „Schreibgeschützt“ |
| Archive 7z/RAR/ISO | Paket `p7zip-full` | 7-Zip installieren (wird unter `C:\Program Files\7-Zip` gefunden) |
| Programme starten (Doppelklick) | ELF-Dateien und Skripte (mit Rückfrage) | übernimmt Windows (`.exe`, `.bat` …) |
| Java-Archive (Doppelklick) | Rückfrage: `java -jar` oder Archiv | ebenso, mit `javaw` |
| Externes Terminal (F9) | konsole, gnome-terminal … | Windows Terminal, sonst `cmd` |
| Versteckte Dateien | Punkt am Anfang | Attribut „versteckt“; Punkt-Dateien einstellbar |
| Markierte vergleichen | `diff -u` (einstellbar) | eingebauter Vergleich, oder z.B. WinMerge eintragen |

**Beispiel: Synology unter Windows.** *Netzwerk → Verbindungen … → Neu*, Art *SMB*, Server `diskstation`,
Freigabe `home` (oder leer lassen und *Freigaben abrufen …*), Benutzer `martin`, Passwort im Schlüsselbund
speichern → Adresse `\\diskstation\home`. Die Ansicht zeigt danach den UNC-Pfad; in den Explorer kopieren
lässt er sich mit Strg+Shift+C.

- **Ohne Benutzer** meldet sich Windows mit dem eigenen Konto an (passt, wenn auf dem NAS derselbe Benutzer
  mit demselben Passwort existiert).
- **„Es besteht schon eine Verbindung mit anderen Anmeldedaten“**: Windows erlaubt je Server nur eine
  Anmeldung. Die andere Verbindung erst trennen, z.B. im Explorer oder mit `net use \\diskstation\home /delete`.
- **Freigaben ohne Verbindung**: SMB-Pfade lassen sich auch direkt in die Pfadzeile tippen,
  z.B. `\\diskstation\photo` – dann mit der Anmeldung des Windows-Kontos.
- **WebDAV (z.B. Nextcloud)**: Art *WebDAV über HTTPS*, Server `cloud.example.com`, Pfad
  `remote.php/dav/files/BENUTZER` → Adresse `\\cloud.example.com@SSL\DavWWWRoot\remote.php\dav\files\BENUTZER`.
  Der Dienst „WebClient“ muss laufen; Windows begrenzt WebDAV-Dateien ab Werk auf 50 MB.
- **SFTP zum Webserver** geht über das kostenlose [SSHFS-Win](https://github.com/winfsp/sshfs-win), das
  SFTP-Server wie ein Netzlaufwerk einbindet. Es braucht [WinFsp](https://winfsp.dev/rel/); beides lässt
  sich auch in der Eingabeaufforderung installieren:

  ```
  winget install -e --id WinFsp.WinFsp
  winget install -e --id SSHFS-Win.SSHFS-Win
  ```

  Dann wie unter Linux: Art *SFTP*, Server `<server>`, Port `2222`, Benutzer `<user>`, Pfad z.B. `htdocs`
  → Adresse `\\sshfs.r\<user>@<server>!2222\htdocs`. Der Pfad gilt ab der Wurzel `/` des Servers
  (`sshfs.r`), wie unter Linux; ein Benutzer ist nötig. Verbunden wird wie bei SMB, ohne
  Laufwerksbuchstaben, das Passwort kommt auf Wunsch in die Windows-Anmeldeinformationsverwaltung. Ist
  SSHFS-Win nicht installiert, sagt der Dateimanager beim Verbinden, wo es es gibt.
- **Archive**: Dateinamen mit unter Windows unzulässigen Zeichen (`: ? * " < > |`) werden beim Entpacken mit
  `_` geschrieben.

## Tastenkürzel

| Taste | Funktion |
|---|---|
| Tab | zwischen den Dateiansichten wechseln |
| Enter / Doppelklick | öffnen (Verzeichnis betreten, Archiv im Archivfenster, sonst Datei mit Standardprogramm) |
| Backspace, Alt+↑ | übergeordnetes Verzeichnis |
| Alt+← / Alt+→ | zurück / vor |
| Alt+Pos1 | Home-Verzeichnis |
| Strg+L, Klick hinter den Pfad | Pfad bearbeiten |
| Klick auf einen Teil des Pfads | in dieses Verzeichnis wechseln |
| Strg+F1 / F2 / F3 / F4 | Darstellung Details / Lang / Kurz / Kacheln |
| Strg+H | versteckte Dateien ein/aus |
| F5 / F6 | ins andere Fenster kopieren / verschieben |
| Strg+C / Strg+X / Strg+V | Zwischenablage |
| F2 (auch Shift+F2) | umbenennen; sind mehrere markiert, alle gemeinsam (*Markierte umbenennen*) |
| Alt+Enter | Eigenschaften |
| Alt+P (Alt+F5) | Archiv aus der Auswahl erstellen |
| Alt+E (Alt+F9) | Archiv entpacken |
| F3 | interner Viewer |
| F4 | bearbeiten (Editor einstellbar, sonst System-Standard) |
| F7 | neues Verzeichnis |
| Entf, F8 / Alt+Entf | Papierkorb / endgültig löschen |
| Strg+Shift+N / C / P | Kopiere Name / Name mit Pfad / Pfad |
| Strg+D | Favoriten-Auswahl (dort 1…9), darunter Verzeichnispaare (dort a, b, c …) |
| Strg+1…9 | Favoriten direkt öffnen |
| F9 | externes Terminal |
| Shift+F9, Shift+Klick auf *F9 Terminal* | Terminal mit Claude Code (`claude`, einstellbar) |
| Strg+F9 | Webserver im aktuellen Verzeichnis (`python3 -m http.server`, einstellbar) |
| F12 | Shellfenster ein/aus (wenn in den Einstellungen eingeschaltet) |
| Strg+Shift+A | alle Markierungen löschen |
| Strg+Shift+D | markierte Einträge duplizieren |
| Strg+Z | Beschreibung bearbeiten |
| Strg+Shift+O | Ausgabebereich ein/aus |
| Strg+B | Baumansicht ein/aus |
| Alt+F7 | Dateien suchen |
| Strg+F | Favoritenleiste ein/aus |
| Strg+U | Ansichten tauschen |
| Strg+Shift+L | Dateilisten untereinander / nebeneinander |
| Strg+Shift+F | Verzeichnispaar-Auswahl (dort 1…9) |
| Strg+= | gleiches Verzeichnis im anderen Fenster |
| Strg+R | aktualisieren |
| Strg+, | Einstellungen |

## Hinweise

- **Shellfenster:** Jeder Befehl läuft über die System-Shell (`$SHELL -c …` bzw. `cmd /c …`).
  Normale Befehle funktionieren gut. Interaktive Vollbildprogramme (vim, top, less …) brauchen ein
  echtes Terminal, dafür gibt es F9. Solange ein Befehl läuft, gehen Eingaben an dessen
  Standardeingabe. Strg+C oder „Stopp“ bricht ihn ab.
- **Externes Terminal:** wird automatisch gesucht (Windows Terminal/cmd, unter Linux z.B. konsole,
  gnome-terminal, xfce4-terminal, xterm). Unter *Optionen → Einstellungen → Programme* lässt sich
  ein eigener Befehl eintragen, z.B. `konsole --workdir {path}`. Für Shift+F9 setzt `{cmd}` den Befehl
  ein, der im Terminal laufen soll, z.B. `konsole --workdir {path} -e {cmd}` (bei F9 steht dort die normale
  Shell). Fehlt `{cmd}`, hängt Shift+F9 den passenden Schalter selbst an (`-e`, `-x` oder `--`, je nach
  Terminal). Unter Linux läuft der Befehl in einer interaktiven Shell (`$SHELL -ic …`), damit
  PATH-Ergänzungen aus `~/.bashrc` wie `~/.local/bin` gelten.
- **Umgebung gestarteter Programme:** Die Programmdatei (PyInstaller) setzt beim Start für sich selbst
  `_PYI_*`-Variablen und unter Linux `LD_LIBRARY_PATH` auf ihr Programmverzeichnis (`/tmp/_MEI…`).
  MHSFileManager entfernt sie gleich wieder bzw. stellt `LD_LIBRARY_PATH` wie vorher her, damit Terminal,
  Shellfenster, „Öffnen mit“ usw. nichts davon erben. Sonst würden andere Programme Bibliotheken aus dem
  Paket laden, und ein in so einem Terminal gestarteter MHSFileManager bräche nach Ende der alten
  Instanz ab mit `Failed to load Python shared library '/tmp/_MEI…/libpython3.10.so.1.0'`. Ein Terminal,
  das noch von einer älteren Version geöffnet wurde, hat die Variablen weiterhin. Dort hilft:

  ```bash
  env | grep -E '^_PYI|^LD_LIBRARY_PATH'      # nachsehen
  unset ${!_PYI_*} LD_LIBRARY_PATH            # entfernen (bash)
  ```

- **Befehle für „Öffnen mit“ und den Editor:** Platzhalter für die Datei ist `{file}`. Fehlt er,
  wird der Dateipfad angehängt. Beispiel: `kate {file}` oder `"C:\Program Files\Notepad++\notepad++.exe"`.
- **Verknüpfen unter Windows:** Symbolische Links brauchen dort Administratorrechte oder den
  Entwicklermodus. Für Verzeichnisse wird ersatzweise eine Junction angelegt.
- **Viewer:** Bei Textdateien werden höchstens 32 MB geladen, in der Hex-Ansicht höchstens die ersten 2 MB.
- **Sehr große Verzeichnisse** (getestet mit 50 000 Dateien): Einlesen samt Sortieren dauert etwa 3 Sekunden
  (ein Verzeichnis mit 2000 Dateien gut 0,1 Sekunden). Die rein lexikalische Sortierung vergleicht in Python;
  Qts eigene, schnellere Sortierung bewertet Zahlen (`Bild2` vor `Bild10`) und lässt sich nicht umstellen.
  Cursor bewegen und *Alles markieren* gehen ohne Verzögerung. Kopieren bzw. Löschen aller 50 000 Dateien
  dauerte vor der Umstellung etwa 7 bzw. 4 Sekunden. Dabei kann die Ansicht kurz stehen, während die vielen
  geänderten Zeilen einsortiert werden. Auf Netzlaufwerken ist das Einlesen deutlich langsamer,
  weil jeder Eintrag über das Netz abgefragt wird.
- **Übersetzungen:** Die Texte im Quellcode sind deutsch und stehen in `_()` bzw. `ngettext()`;
  `mhsfm/lang_en.py` ordnet ihnen die englischen zu. `python ci/i18n_check.py` prüft, ob jeder Text
  übersetzt ist und die Platzhalter (`{name}`) übereinstimmen; `--missing` gibt fehlende als Vorlage aus.
  Der GitHub-Build führt die Prüfung bei jedem Lauf aus.
- **Einstellungen** (Favoriten, Fenstergröße, Verzeichnisse, Erscheinungsbild, Sprache) werden per
  `QSettings` gespeichert, unter Linux in `~/.config/MHSFileManager/`, unter Windows in der
  Registry.

## Bekanntes Problem: PySide6 6.12.0

PySide6 **6.12.0** hat einen Fehler, der zu Abstürzen führt (`free(): invalid pointer`): Wird ein
Python-Signal ausgelöst, während `QFileSystemModel` Änderungen im angezeigten Verzeichnis meldet,
wird der Speicher beschädigt. Die Versionen 6.9, 6.10 und 6.11 sind nicht betroffen.
`requirements.txt` beschränkt PySide6 deshalb auf `<6.12`. Wer schon 6.12 installiert hat:

```bash
pip uninstall -y PySide6 PySide6_Addons PySide6_Essentials shiboken6
pip install -r requirements.txt
```

## Lizenz

MHSFileManager ist freie Software unter der **MIT-Lizenz** (siehe [LICENSE](LICENSE)): Jeder darf das
Programm und den Quellcode verwenden, kopieren, verändern, weitergeben und verkaufen, auch in eigenen
(geschlossenen) Programmen. Einzige Bedingung: der Copyright- und Lizenzhinweis bleibt dabei. Gewährleistung
gibt es keine.

Verwendete Software:

| Teil | Lizenz | Hinweis |
|---|---|---|
| Qt und Qt for Python (PySide6, Shiboken6) | LGPL-3.0 | unverändert benutzt; siehe [licenses/QT-NOTICE.txt](licenses/QT-NOTICE.txt) |
| Python | PSF-Lizenz | steckt in der Programmdatei |
| keyring und Abhängigkeiten | MIT / BSD / Apache-2.0 | |
| PyInstaller (nur zum Bauen) | GPL-2.0+ mit Ausnahme | die Ausnahme erlaubt die Weitergabe gebauter Programme |
| 7-Zip, gio, xdg-mime | eigene | nur aufgerufen, nicht mitgeliefert |

Qt steht unter der LGPL-3.0. Wer eine Programmdatei weitergibt, muss deshalb den Lizenzhinweis mitgeben und
das Austauschen von Qt ermöglichen. Beides ist erfüllt:

- **Hinweis:** Die Programmdatei enthält alle Lizenztexte. Man sieht sie unter *Hilfe → Lizenzen*
  (Reiter: MHSFileManager, Qt/PySide6 mit LGPL-3.0, GPL-3.0, weitere Bibliotheken), dazu *Hilfe → Über Qt*.
  `build.py` legt sie außerdem als Dateien nach `dist/licenses/`; der GitHub-Build hängt sie an Artefakt
  und Release.
- **Qt austauschen:** Der Quellcode ist vollständig öffentlich. Man kann mit beliebigem PySide6 direkt aus
  dem Quellcode starten (`python main.py`) oder neu bauen (`python build.py`). Mit `python build.py --dir`
  liegen die Qt-Bibliotheken als einzelne Dateien im Programmverzeichnis.

Wer eine selbst gebaute Programmdatei weitergibt, legt einfach `dist/licenses/` dazu (oder verweist auf
*Hilfe → Lizenzen*).

## Projektstruktur

```
main.py              Startskript
build.py             baut die Programmdatei (PyInstaller)
ci/smoke_test.py     Funktionstest für die CI (Fenster, Archive, Schlüsselbund, Windows-Netzwerk)
ci/i18n_check.py     prüft die Übersetzungen: vollständig, gleiche Platzhalter (--missing: Vorlage für fehlende)
.github/workflows/windows-build.yml  baut und testet Windows-Installer und -ZIP auf GitHub
packaging/windows/MHSFileManager.iss  Inno-Setup-Skript für den Windows-Installer
mhsfm/app.py         Hauptfenster, Menüs, Aktionen, Favoriten
mhsfm/panel.py       Dateiansicht, Pfadzeile, Verzeichnisbaum, Drag & Drop
mhsfm/fileops.py     Kopieren/Verschieben/Löschen im Hintergrund, externes Terminal
mhsfm/conflict.py    Rückfrage bei vorhandenem Ziel (Vorschau, ersetzen/behalten/überspringen)
mhsfm/shell.py       eingebettetes Shellfenster
mhsfm/viewer.py      interner Viewer (Text/Hex/Bild)
mhsfm/openwith.py    Öffnen mit: Regeln, Desktop-Anwendungen, Befehle starten
mhsfm/openwindows.py schon geöffnete Datei finden und zu ihrem Fenster wechseln (X11)
mhsfm/licenses.py    Lizenztexte: eigene, Qt-Hinweis, mitgelieferte Bibliotheken (aus den Paketdaten)
mhsfm/license_dialog.py  Hilfe → Lizenzen
LICENSE              MIT-Lizenz
licenses/            Qt-Hinweis (QT-NOTICE.txt), LGPL-3.0, GPL-3.0
mhsfm/filetype.py    Dateityp aus dem Inhalt, Warnung bei unpassender Endung
mhsfm/descriptions.py  Beschreibungen: Dateiattribut/NTFS-Datenstrom, descript.ion
mhsfm/desktop_entry.py  Startmenü-Eintrag (Linux .desktop, Windows .lnk), Standard-Dateimanager
mhsfm/multirename.py Markierte umbenennen: Dialog, Namensbildung, Umbenennen in zwei Schritten
mhsfm/output.py      Ausgabebereich: Ausgaben gestarteter Programme und von Netzwerkverbindungen
mhsfm/history.py     Verlauf
mhsfm/properties.py  Eigenschaften-Dialog mit Zugriffsrechten
mhsfm/remote.py      Netzwerkverbindungen: Linux über gio/gvfs, wählt unter Windows remote_win
mhsfm/remote_win.py  Netzwerkverbindungen unter Windows (WNetAddConnection2, NetShareEnum)
mhsfm/connections.py Dialog für Netzwerkverbindungen
mhsfm/mounts.py      Dateisysteme aushängen (fusermount, udisksctl, umount), Systemdateisysteme sperren
mhsfm/unmount_ui.py  Fenster „belegt“: Prozesse anzeigen, beenden, erneut aushängen
mhsfm/archive.py     Archive: auflisten, entpacken, erzeugen, ändern (zipfile/tarfile, 7z)
mhsfm/archive_ui.py  Archivfenster, Dialoge Entpacken/Erstellen, Hintergrund-Lauf mit Fortschritt
mhsfm/qtutil.py      run_modal(): modale Dialoge/Menüs nach Gebrauch löschen
mhsfm/childenv.py    Umgebung gestarteter Programme bereinigen (PyInstaller-Variablen)
mhsfm/icon.py        Programmsymbol (wird zur Laufzeit gezeichnet)
mhsfm/settings_dialog.py  Einstellungsdialog
mhsfm/theme.py       Erscheinungsbild (System / FlatLaf Light / FlatLaf Dark)
mhsfm/update.py      neue Version suchen, laden, prüfen, installieren
mhsfm/update_ui.py   Aktualisierung: Hinweis, Fortschritt, Neustart
mhsfm/i18n.py        Sprache der Oberfläche: _() und ngettext(), Wahl aus Einstellung bzw. MHSFM_LANG
mhsfm/lang_en.py     englische Texte (Schlüssel: der deutsche Text im Quellcode)
```

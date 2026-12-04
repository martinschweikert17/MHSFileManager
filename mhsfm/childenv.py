"""Umgebung für gestartete Programme bereinigen (nur in der PyInstaller-Programmdatei).

Der PyInstaller-Bootloader setzt für das eigene Programm Variablen wie
_PYI_APPLICATION_HOME_DIR und unter Linux LD_LIBRARY_PATH auf den Programmordner
(bei der Einzeldatei: /tmp/_MEI…). Ohne Bereinigung erbt das jedes Programm, das der
Dateimanager startet (Terminal, Shell, „Öffnen mit“ …):

- Andere Programme laden über LD_LIBRARY_PATH Bibliotheken aus unserem Paket
  (GTK, GLib, D-Bus, ICU …) statt aus dem System.
- Ein in so einem Terminal gestarteter MHSFileManager hält sich für einen Teil der
  alten Instanz und sucht deren (längst gelöschten) /tmp/_MEI…-Ordner:
  „Failed to load Python shared library '/tmp/_MEI…/libpython3.10.so.1.0'“.

Das laufende Programm selbst ist nicht betroffen: Der dynamische Linker liest
LD_LIBRARY_PATH nur beim Programmstart.

Unabhängig davon (auch aus dem Quellcode): Wurde der Dateimanager aus einem GNOME-Terminal
gestartet, stehen dessen GNOME_TERMINAL_SCREEN und GNOME_TERMINAL_SERVICE in der Umgebung.
gnome-terminal (und x-terminal-emulator) öffnet sein Fenster dann an diesem Tab. Ist der Tab
inzwischen geschlossen, öffnet sich gar nichts, F9 bleibt stumm („Failed to get screen from
object path …“).
"""

# Variablen, die nur im Terminal gelten, aus dem der Dateimanager gestartet wurde
TERMINAL_VARS = ("GNOME_TERMINAL_SCREEN", "GNOME_TERMINAL_SERVICE")
import os
import sys


def clean_environ(environ=None, frozen=None) -> list:
    """Entfernt die PyInstaller-Variablen aus `environ` (Standard: os.environ) und stellt
    LD_LIBRARY_PATH so her, wie es vor dem Start war; dazu die Variablen des startenden
    GNOME-Terminals (TERMINAL_VARS). Gibt die geänderten Namen zurück."""
    if environ is None:
        environ = os.environ
    if frozen is None:
        frozen = getattr(sys, "frozen", False)
    changed = [k for k in TERMINAL_VARS if k in environ]
    if frozen:  # aus dem Quellcode gestartet: keine PyInstaller-Variablen
        changed += [k for k in list(environ) if k.startswith("_PYI_") or k == "_MEIPASS2"]
    for k in changed:
        del environ[k]
    if frozen and not sys.platform.startswith("win") and "LD_LIBRARY_PATH" in environ:
        # PyInstaller hebt einen vorher gesetzten Wert in LD_LIBRARY_PATH_ORIG auf
        orig = environ.pop("LD_LIBRARY_PATH_ORIG", None)
        if orig:
            environ["LD_LIBRARY_PATH"] = orig
        else:
            del environ["LD_LIBRARY_PATH"]
        changed.append("LD_LIBRARY_PATH")
    return changed

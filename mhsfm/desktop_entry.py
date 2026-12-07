"""Startmenü-Eintrag anlegen bzw. entfernen.

Linux: ~/.local/share/applications/MHSFileManager.desktop plus Symbol im Symbolthema des Benutzers
       (~/.local/share/icons/hicolor/<Größe>/apps/MHSFileManager.png). Cinnamon, GNOME, KDE, Xfce u.a.
       zeigen ihn im Anwendungsmenü unter Zubehör. Er meldet sich als mögliches Programm für Ordner an;
       Standard-Dateimanager wird er erst mit set_default() (xdg-mime), der vorherige wird gemerkt.
Windows: Verknüpfung im Startmenü (…\\Start Menu\\Programs\\MHSFileManager.lnk) samt Symbol.

Gestartet wird, was gerade läuft: die gebaute Programmdatei oder – aus dem Quellcode – Python mit main.py.
Ohne Bildschirm aufrufbar: `MHSFileManager --install-desktop [--set-default]`, `--unset-default`,
`--uninstall-desktop` (bzw. `python main.py …`).
"""
import os
import shlex
import subprocess
import sys

from . import APP_NAME
from .icon import SIZES, render, write_ico
from .i18n import _

IS_WIN = sys.platform == "win32"
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def command():
    """(Programm, Argumente) zum Starten dieser Installation."""
    if getattr(sys, "frozen", False):  # PyInstaller-Programmdatei
        return os.path.abspath(sys.executable), []
    exe = sys.executable
    if IS_WIN:  # pythonw: kein Konsolenfenster
        w = os.path.join(os.path.dirname(exe), "pythonw.exe")
        exe = w if os.path.exists(w) else exe
    return exe, [os.path.join(_ROOT, "main.py")]


def _data_home():
    return os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")


def _desktop_file():
    return os.path.join(_data_home(), "applications", APP_NAME + ".desktop")


def _lnk_file():
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs",
                        APP_NAME + ".lnk")


def location():
    return _lnk_file() if IS_WIN else _desktop_file()


def installed():
    return os.path.exists(location())


def install():
    """Eintrag anlegen oder aktualisieren. Rückgabe: Pfad des Eintrags. Wirft OSError bei Fehlern.
    Braucht eine laufende Q(Gui)Application (für das Symbol)."""
    return _install_windows() if IS_WIN else _install_linux()


def uninstall():
    """Eintrag (und unter Linux die Symbole) entfernen; war er Standard-Dateimanager, den vorherigen
    wiederherstellen."""
    if not IS_WIN and is_default():
        unset_default()
    paths = [location()]
    if not IS_WIN:
        paths += [os.path.join(_data_home(), "icons", "hicolor", f"{s}x{s}", "apps", APP_NAME + ".png")
                  for s in SIZES]
    else:
        paths.append(_ico_path())
    for p in paths:
        try:
            os.remove(p)
        except FileNotFoundError:
            pass
    _refresh_linux()


def _install_linux():
    for s in SIZES:
        d = os.path.join(_data_home(), "icons", "hicolor", f"{s}x{s}", "apps")
        os.makedirs(d, exist_ok=True)
        if not render(s).save(os.path.join(d, APP_NAME + ".png"), "PNG"):
            raise OSError(_("Symbol konnte nicht gespeichert werden: {d}").format(d=d))
    exe, args = command()
    # Exec: Pfade mit Leerzeichen quoten; %F = übergebene Ordner (z.B. Ordner auf das Symbol gezogen)
    exec_line = " ".join(_desktop_quote(a) for a in [exe, *args]) + " %F"
    text = "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        f"Name={APP_NAME}",
        "GenericName=File manager",
        "GenericName[de]=Dateimanager",
        "Comment=Two-pane file manager",
        "Comment[de]=Zweispaltiger Dateimanager",
        f"Exec={exec_line}",
        f"Icon={APP_NAME}",
        "Terminal=false",
        "Categories=Utility;FileTools;FileManager;",
        "MimeType=inode/directory;",
        "Keywords=files;folder;directory;file manager;",
        "Keywords[de]=Dateien;Verzeichnis;Ordner;Dateimanager;files;folder;directory;",
        f"StartupWMClass={APP_NAME}",
        "StartupNotify=true",
        "",
    ])
    path = _desktop_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path, 0o755)  # manche Desktops verlangen ausführbare .desktop-Dateien
    _refresh_linux()
    return path


def _desktop_quote(arg):
    """Quoting nach der Desktop-Entry-Spezifikation (nur wo nötig)."""
    if arg and not any(c in arg for c in ' \t\n"\'\\><~|&;$*?#()`%'):
        return arg
    return '"' + arg.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$") \
        .replace("%", "%%") + '"'


def _refresh_linux():
    """Menü und Symbol-Cache auffrischen (falls die Werkzeuge da sind – sonst merkt es das Menü selbst).
    Einen Symbol-Cache nur aktualisieren, wenn es schon einen gibt: ein neu angelegter würde später
    hinzukommende Symbole anderer Programme verdecken."""
    if IS_WIN:
        return
    hicolor = os.path.join(_data_home(), "icons", "hicolor")
    cmds = [["update-desktop-database", os.path.join(_data_home(), "applications")]]
    if os.path.exists(os.path.join(hicolor, "icon-theme.cache")):
        cmds.append(["gtk-update-icon-cache", "-f", "-t", hicolor])
    for cmd in cmds:
        try:
            subprocess.run(cmd, capture_output=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            pass


def _ico_path():
    return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP_NAME, APP_NAME + ".ico")


def _install_windows():
    exe, args = command()
    ico = _ico_path()
    os.makedirs(os.path.dirname(ico), exist_ok=True)
    write_ico(ico)
    lnk = _lnk_file()
    os.makedirs(os.path.dirname(lnk), exist_ok=True)

    def ps(s):  # PowerShell-String in einfachen Anführungszeichen
        return "'" + s.replace("'", "''") + "'"
    arguments = subprocess.list2cmdline(args)
    script = (f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut({ps(lnk)}); "
              f"$s.TargetPath = {ps(exe)}; $s.Arguments = {ps(arguments)}; "
              f"$s.WorkingDirectory = {ps(os.path.expanduser('~'))}; $s.IconLocation = {ps(ico)}; "
              f"$s.Description = {ps(_('Zweispaltiger Dateimanager'))}; $s.Save()")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                       capture_output=True, text=True, timeout=60,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not os.path.exists(lnk):
        raise OSError((r.stderr or r.stdout).strip() or _("Verknüpfung konnte nicht angelegt werden"))
    return lnk


def describe():
    """Kurzbeschreibung für Meldungen: was gestartet wird."""
    exe, args = command()
    return " ".join(shlex.quote(a) for a in [exe, *args])


# -- Standard-Dateimanager (Linux) -------------------------------------------------------------------
_MIME = "inode/directory"


def _desktop_id():
    return APP_NAME + ".desktop"


def _xdg_mime(*args):
    r = subprocess.run(["xdg-mime", *args], capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise OSError((r.stderr or r.stdout).strip() or _("xdg-mime {args} fehlgeschlagen").format(args=' '.join(args)))
    return r.stdout.strip()


def _prev_file():
    return os.path.join(_data_home(), APP_NAME, "previous-file-manager")


def default_file_manager():
    """Desktop-ID des aktuellen Standard-Dateimanagers (z.B. 'nemo.desktop') oder ''."""
    try:
        return _xdg_mime("query", "default", _MIME)
    except (OSError, subprocess.SubprocessError):
        return ""


def is_default():
    return not IS_WIN and default_file_manager() == _desktop_id()


def previous_file_manager():
    try:
        with open(_prev_file(), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def set_default():
    """Diesen Dateimanager zum Standard für Ordner machen (legt den Eintrag bei Bedarf an).
    Rückgabe: der bisherige Standard (wird für unset_default gemerkt)."""
    if IS_WIN:
        raise OSError(_("Unter Windows lässt sich der Explorer nicht als Standard für Verzeichnisse ersetzen."))
    if not installed():
        install()
    prev = default_file_manager()
    if prev and prev != _desktop_id():
        os.makedirs(os.path.dirname(_prev_file()), exist_ok=True)
        with open(_prev_file(), "w", encoding="utf-8") as f:
            f.write(prev + "\n")
    _xdg_mime("default", _desktop_id(), _MIME)
    if default_file_manager() != _desktop_id():
        raise OSError(_("xdg-mime hat den Standard nicht übernommen."))
    return prev


def unset_default():
    """Den vorherigen Standard-Dateimanager wiederherstellen. Rückgabe: dessen Desktop-ID."""
    prev = previous_file_manager() or "nemo.desktop"
    _xdg_mime("default", prev, _MIME)
    try:
        os.remove(_prev_file())
    except OSError:
        pass
    return prev

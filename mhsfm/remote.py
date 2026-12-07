"""Netzwerkverbindungen (NAS, Webserver): unter Linux über gvfs/gio, unter Windows über die Windows-API
(siehe remote_win.py). Die öffentlichen Funktionen hier wählen den passenden Weg.

gio hängt SMB-, SFTP-, FTP(S)-, WebDAV- und NFS-Freigaben ein; gvfsd-fuse stellt sie unter
$XDG_RUNTIME_DIR/gvfs/ als gewöhnliche Verzeichnisse bereit. Dadurch funktionieren Anzeige, Kopieren,
Verschieben usw. dort genauso wie lokal – Hoch- und Herunterladen ist einfach Kopieren zwischen den Ansichten.
"""
import os
import re
import shutil
import subprocess
import sys
from urllib.parse import quote, unquote

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from . import remote_win
from .i18n import _

IS_WIN = sys.platform.startswith("win")

# (Schema, Bezeichnung, Standardport)
_SCHEMES_GIO = (
    ("smb", _("SMB / Windows-Freigabe (z.B. Synology)"), 445),
    ("sftp", "SFTP (SSH)", 22),
    ("ftp", "FTP", 21),
    ("ftps", _("FTPS (FTP mit TLS)"), 21),
    ("davs", _("WebDAV über HTTPS"), 443),
    ("dav", _("WebDAV (unverschlüsselt)"), 80),
    ("nfs", "NFS", 2049),
)
# SSH hängt nichts ein, sondern öffnet ein Terminal mit `ssh` – geht auch unter Windows (OpenSSH-Client)
_SSH = ("ssh", _("SSH (Terminal auf dem Server)"), 22)
SCHEMES = (remote_win.SCHEMES if IS_WIN else _SCHEMES_GIO) + (_SSH,)
_DEFAULT_PORTS = {s: p for s, _t, p in _SCHEMES_GIO + (_SSH,)}
SCHEME_NAMES = {"smb": "SMB", "smb-share": "SMB", "sftp": "SFTP", "ftp": "FTP", "ftps": "FTPS", "dav": "WebDAV",
                "davs": "WebDAV/HTTPS", "nfs": "NFS", "afp-volume": "AFP", "ssh": "SSH"}


def connection_title(conn: dict) -> str:
    """Name einer gespeicherten Verbindung mit ihrer Art, z.B. 'Homepage (SFTP)'."""
    scheme = conn.get("scheme", "smb")
    return f"{conn.get('name') or _('Verbindung')} ({SCHEME_NAMES.get(scheme, scheme.upper())})"


def uses_password(conn: dict) -> bool:
    """Fragt diese Verbindung ein Passwort ab? NFS nie, SSH fragt ssh selbst im Terminal."""
    return not conn.get("anonymous") and conn.get("scheme", "smb") not in ("nfs", "ssh")


def _ssh_target(conn: dict):
    """(Ziel 'benutzer@server', Port oder 0, Startverzeichnis) einer SSH-Verbindung."""
    user, host = conn.get("user", "").strip(), conn.get("host", "").strip()
    port = int(conn.get("port") or 0)
    return (f"{user}@{host}" if user else host), (port if port and port != 22 else 0), conn.get("path", "").strip()


# Startdatei für die Bash auf dem Server: lädt das Profil wie eine Login-Shell, nimmt die Titel-Sequenz aus
# dem Prompt (sonst setzt jede Zeile den Titel wieder auf „benutzer@rechner:verzeichnis“) und setzt bei
# jedem Prompt stattdessen den Namen der Verbindung.
_SSH_RC = r"""[ -f /etc/profile ] && . /etc/profile
if [ -f ~/.bash_profile ]; then . ~/.bash_profile
elif [ -f ~/.bash_login ]; then . ~/.bash_login
elif [ -f ~/.profile ]; then . ~/.profile
elif [ -f ~/.bashrc ]; then . ~/.bashrc
fi
__mhs_title=%(title)s
__mhs_re='\\\[(\\e|\\033|\\E|\\x1b)\][012];[^[]*\\\]'
while [[ $PS1 =~ $__mhs_re ]]; do PS1=${PS1/"${BASH_REMATCH[0]}"/}; done
__mhs_set_title() { printf '\033]0;%%s\007' "$__mhs_title"; }
PROMPT_COMMAND="${PROMPT_COMMAND:+$PROMPT_COMMAND; }__mhs_set_title"
"""


def _ssh_where(path: str) -> str:
    """Startverzeichnis für cd auf der Gegenseite; ~ muss sie selbst auflösen, also ohne Anführungszeichen."""
    import shlex
    if path == "~" or path.startswith("~/"):
        rest = path[2:]
        return "~/" + shlex.quote(rest) if rest else "~"
    return shlex.quote(path)


def ssh_argv(conn: dict) -> list:
    """Befehl für eine SSH-Verbindung: ['ssh', '-p', '2222', '-t', 'deploy@server', <Befehl auf dem Server>].

    Auf dem Server: ggf. ins Startverzeichnis wechseln, dann – wenn die Login-Shell eine Bash ist – eine
    Bash mit _SSH_RC (fester Fenstertitel = Name der Verbindung), sonst die Login-Shell wie gewohnt.
    Die Startdatei geht base64-kodiert mit; der Befehl enthält keine doppelten Anführungszeichen, damit er
    auch durch cmd.exe (Windows) unverändert kommt."""
    import base64
    import shlex
    target, port, path = _ssh_target(conn)
    rc = _SSH_RC % {"title": shlex.quote(connection_title(conn))}
    b64 = base64.b64encode(rc.encode()).decode()
    remote = (f"cd {_ssh_where(path)} && " if path else "") + \
        f"case $SHELL in *bash) exec bash -c 'bash --rcfile <(echo {b64} | base64 -d) -i';; esac; exec $SHELL -l"
    return ["ssh"] + (["-p", str(port)] if port else []) + ["-t", target, remote]


def _osc_title(title: str) -> str:
    """Befehl, der den Fenstertitel des Terminals setzt, bevor ssh verbindet (Passwortabfrage)."""
    if IS_WIN:
        return "title " + re.sub(r"([&|<>^])", r"^\1", title) + "&"
    import shlex
    return f"printf '\\033]0;%s\\007' {shlex.quote(title)}; "


def ssh_command(conn: dict) -> str:
    """Vollständige Befehlszeile fürs Terminal: Titel setzen, dann ssh – für die Shell (Linux/macOS) bzw.
    cmd.exe (Windows)."""
    if IS_WIN:
        return _osc_title(connection_title(conn)) + subprocess.list2cmdline(ssh_argv(conn))
    import shlex
    return _osc_title(connection_title(conn)) + shlex.join(ssh_argv(conn))


def ssh_display(conn: dict) -> str:
    """Kurzform zur Anzeige, z.B. 'ssh -p 2222 deploy@server, Startverzeichnis /var/www'."""
    import shlex
    target, port, path = _ssh_target(conn)
    text = shlex.join(["ssh"] + (["-p", str(port)] if port else []) + [target])
    return _("{cmd}, Startverzeichnis {path}").format(cmd=text, path=path) if path else text


def available() -> bool:
    return IS_WIN or shutil.which("gio") is not None


def gvfs_dir() -> str:
    run = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{getattr(os, 'getuid', lambda: 0)()}"
    return os.path.join(run, "gvfs")


def build_url(conn: dict) -> str:
    """Verbindung → Adresse: unter Linux die gio-URL (smb://<benutzer>@diskstation/home/Fotos), unter Windows
    der UNC-Pfad (\\\\diskstation\\home\\Fotos). SSH: Kurzform des ssh-Befehls (nur zur Anzeige)."""
    if conn.get("scheme") == "ssh":
        return ssh_display(conn)
    if IS_WIN:
        return remote_win.unc_parts(conn)[1]
    scheme = conn.get("scheme", "smb")
    user = conn.get("user", "").strip()
    domain = conn.get("domain", "").strip()
    auth = ""
    if user and not conn.get("anonymous"):
        auth = quote(f"{domain};{user}" if domain and scheme == "smb" else user, safe=";") + "@"
    host = conn.get("host", "").strip()
    port = int(conn.get("port") or 0)
    default = _DEFAULT_PORTS.get(scheme)
    hostport = f"{host}:{port}" if port and port != default else host
    path = conn.get("path", "").strip().strip("/")
    return f"{scheme}://{auth}{hostport}/{quote(path)}" if path else f"{scheme}://{auth}{hostport}/"


# gio selbst antwortet damit englisch (z.B. „local path:“), Meldungen der gvfs-Dienste kommen trotzdem in
# der Systemsprache – UTF-8, damit deren Umlaute lesbar bleiben.
_ENV = {"LC_ALL": "C.UTF-8", "LANGUAGE": ""}


# -- Passwörter im Schlüsselbund (GNOME-Schlüsselbund/KWallet bzw. Windows-Anmeldeinformationen) ---------
_SERVICE = "MHSFileManager"


def secret_id(conn: dict) -> str:
    """Schlüssel für das Passwort: Art, Benutzer, Server, Port – ohne Freigabe/Pfad, damit mehrere
    Verbindungen zum selben Server (z.B. „home“ und „photo“) sich ein Passwort teilen."""
    scheme = conn.get("scheme", "smb")
    port = int(conn.get("port") or 0) or _DEFAULT_PORTS.get(scheme, 0)
    user = conn.get("user", "").strip()
    domain = conn.get("domain", "").strip()
    if domain:
        user = f"{domain};{user}"
    return f"{scheme}://{user}@{conn.get('host', '').strip().lower()}:{port}"


def keyring_available() -> bool:
    try:
        import keyring
        from keyring.backends import fail
        kr = keyring.get_keyring()
        return not isinstance(kr, fail.Keyring) and getattr(kr, "priority", 1) > 0
    except Exception:  # noqa: BLE001 – fehlendes Paket, kein Dienst, …
        return False


def load_password(sid: str):
    try:
        import keyring
        return keyring.get_password(_SERVICE, sid)
    except Exception:  # noqa: BLE001
        return None


def store_password(sid: str, password: str) -> str:
    """Rückgabe: Fehlermeldung oder ''."""
    try:
        import keyring
        keyring.set_password(_SERVICE, sid, password)
        return ""
    except Exception as e:  # noqa: BLE001
        return str(e) or type(e).__name__


def forget_password(sid: str):
    try:
        import keyring
        keyring.delete_password(_SERVICE, sid)
    except Exception:  # noqa: BLE001 – nicht vorhanden o.ä.
        pass


def saved_password(conn: dict):
    """Gespeichertes Passwort einer Verbindung oder None."""
    return load_password(secret_id(conn)) if conn.get("save_password") and uses_password(conn) else None


def _gio(*args, timeout=10):
    return subprocess.run(["gio", *args], capture_output=True, text=True, timeout=timeout,
                          env=dict(os.environ, **_ENV), stdin=subprocess.DEVNULL)


def _gvfs_path(url: str):
    """Pfad, unter dem gvfs eine verbundene Adresse zeigen sollte; None, wenn nicht verbunden."""
    try:
        r = _gio("info", "-a", "standard::name", url, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"^local path: (.+)$", r.stdout, re.M)
    return m.group(1) if r.returncode == 0 and m else None


def local_path(url: str):
    """Lokaler Pfad einer verbundenen Adresse (Linux: unter gvfs), sonst None."""
    if IS_WIN:  # der UNC-Pfad ist schon der lokale Pfad
        return url if os.path.isdir(url) else None
    p = _gvfs_path(url)
    return p if p and os.path.isdir(p) else None


GVFS_RESTART = ["systemctl", "--user", "restart", "gvfs-daemon"]


def restart_gvfs() -> str:
    """gvfs-Dienste neu starten (samt gvfsd-fuse). Hilft, wenn gvfsd-fuse ein Verzeichnis noch einer alten,
    abgerissenen Verbindung zuordnet: dann bleibt es auch nach dem Neuverbinden unlesbar (im Systemprotokoll:
    „The peer-to-peer connection failed: The name :1.600 was not provided …“). Trennt alle
    gvfs-Verbindungen. Rückgabe: Fehlermeldung oder ""."""
    if IS_WIN or not shutil.which(GVFS_RESTART[0]):
        return _("systemctl nicht gefunden")
    try:
        r = subprocess.run(GVFS_RESTART, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    return "" if r.returncode == 0 else (r.stderr.strip() or _("Rückgabewert {returncode}").format(returncode=r.returncode))


def is_stale(url: str) -> bool:
    """Verbunden, aber das Verzeichnis unter gvfs ist kaputt (z.B. Ein-/Ausgabefehler, `ls` zeigt „??????“).

    Passiert, wenn die Sitzung zum Server abreißt, ohne dass gvfs es merkt: gio kommt noch durch,
    der Zugriff über /run/user/…/gvfs/… nicht mehr. Abhilfe: trennen und neu verbinden."""
    if IS_WIN:
        return False
    p = _gvfs_path(url)
    if not p:
        return False
    try:
        os.listdir(p)
    except OSError:
        return True
    return False


def _shares_via_gio(host):
    url = f"smb://{host}/"
    try:
        _gio("mount", url, timeout=20)  # Server-Übersicht einhängen; „schon eingehängt“ ist kein Fehler
        r = _gio("list", url, timeout=20)
    except (OSError, subprocess.SubprocessError) as e:
        return [], str(e)
    if r.returncode != 0:
        return [], (r.stderr or r.stdout).strip()
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()], ""


def _shares_via_smbclient(host, user, password):
    """smbclient -L; das Passwort geht über die Umgebung (PASSWD), nicht über die Befehlszeile."""
    args = ["smbclient", "-L", host, "-g"]
    env = dict(os.environ, **_ENV)
    if password is None:
        args.append("-N")
    else:
        args += ["-U", user or "guest"]
        env["PASSWD"] = password
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=20, env=env, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        return [], str(e), False
    out = r.stdout + r.stderr
    shares = [ln.split("|")[1] for ln in r.stdout.splitlines() if ln.startswith("Disk|")]
    auth = any(k in out for k in ("LOGON_FAILURE", "ACCESS_DENIED", "WRONG_PASSWORD"))
    return shares, ("" if shares else out.strip().splitlines()[-1] if out.strip() else ""), auth


def list_shares(host: str, user: str = "", password=None):
    if IS_WIN:
        return remote_win.list_shares(host, user, password)
    return _list_shares_linux(host, user, password)


def _list_shares_linux(host: str, user: str = "", password=None):
    """Freigaben eines SMB-Servers: (Liste, Fehlermeldung, Anmeldung nötig).

    Erst über gvfs (ohne Anmeldung). Das liefert manchmal eine leere Liste – etwa wenn die
    Server-Übersicht noch von früher eingehängt ist –, dann über smbclient, falls installiert;
    verlangt der Server dort eine Anmeldung, ist der dritte Wert True und der Aufrufer kann mit
    Passwort erneut fragen."""
    shares, err = ([], "") if password is not None else _shares_via_gio(host)
    auth = False
    if not shares and shutil.which("smbclient"):
        shares, err2, auth = _shares_via_smbclient(host, user, password)
        err = err2 or err
    shares = [s for s in shares if not s.endswith("$")]  # versteckte/administrative Freigaben
    if not shares and not err:
        err = _("Der Server hat keine Freigaben gemeldet.")
    return sorted(set(shares), key=str.lower), err, auth and not shares


def _parse_entry(name: str):
    """'sftp:host=x,port=22,user=u' → ('sftp', {'host': 'x', ...})."""
    if ":" not in name:
        return None, {}
    kind, rest = name.split(":", 1)
    fields = {}
    for part in rest.split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            fields[k] = unquote(v)
    return kind, fields


def entry_title(name: str) -> str:
    """Lesbarer Name für einen gvfs-Eintrag, z.B. 'home auf diskstation (SMB)'."""
    kind, f = _parse_entry(name)
    if kind is None:
        return name
    label = SCHEME_NAMES.get(kind, kind.upper())
    if kind == "dav" and f.get("ssl") == "true":
        label = "WebDAV/HTTPS"
    host = f.get("server") or f.get("host") or "?"
    if f.get("port"):
        host += f":{f['port']}"
    if f.get("share"):
        return _("{share} auf {host} ({label})").format(share=f['share'], host=host, label=label)
    return f"{f['user'] + '@' if f.get('user') else ''}{host} ({label})"


def entry_url(name: str):
    """URL zum gvfs-Eintrag (zum Trennen)."""
    kind, f = _parse_entry(name)
    if kind is None:
        return None
    scheme = {"smb-share": "smb", "dav": "davs" if f.get("ssl") == "true" else "dav"}.get(kind, kind)
    host = f.get("server") or f.get("host") or ""
    user = f.get("user")
    if f.get("domain") and user:
        user = f"{f['domain']};{user}"
    auth = quote(user, safe=";") + "@" if user else ""
    port = f":{f['port']}" if f.get("port") else ""
    share = quote(f["share"]) if f.get("share") else ""
    return f"{scheme}://{auth}{host}{port}/{share}"


def mounted():
    """Verbundene Netzlaufwerke: Liste von (lokaler Pfad, Titel, Adresse zum Trennen)."""
    if IS_WIN:
        return remote_win.mounted()
    base = gvfs_dir()
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return []
    return [(os.path.join(base, n), entry_title(n), entry_url(n)) for n in names]


def entry_for(path: str):
    """(Wurzelpfad, Titel) des Netzlaufwerks, in dem path liegt, sonst None."""
    if IS_WIN:
        return remote_win.entry_for(path)
    base = gvfs_dir()
    if not path or not path.startswith(base + "/"):
        return None
    name = path[len(base) + 1:].split("/", 1)[0]
    return os.path.join(base, name), entry_title(name)


def unmount(url: str):
    """Trennt eine Verbindung. Rückgabe: Fehlermeldung oder ''."""
    if IS_WIN:
        return remote_win.unmount(url)
    try:
        r = _gio("mount", "-u", url, timeout=20)
    except (OSError, subprocess.SubprocessError) as e:
        return str(e)
    return "" if r.returncode == 0 else (r.stderr or r.stdout).strip()


# -- Wer belegt ein Netzlaufwerk? (Linux, aus /proc) --------------------------------------------------------
_SHELLS = {"bash", "sh", "dash", "zsh", "fish", "ksh", "tcsh", "csh", "sudo", "env", "timeout", "nohup", "script",
           "xargs", "nice", "setsid", "flock"}
_SESSION = {"systemd", "init", "lightdm", "gdm", "gdm3", "sddm", "cinnamon", "cinnamon-launch", "gnome-shell",
            "plasmashell", "kwin_x11", "kwin_wayland", "xfce4-panel", "xfce4-session", "mate-panel", "sshd",
            "tmux: server", "screen", "login", "konsole", "gnome-terminal-", "xfce4-terminal", "tilix",
            "mate-terminal", "x-terminal-emul", "kitty", "alacritty", "xterm", "wezterm-gui"}
# Terminals (comm ist auf 15 Zeichen gekürzt) mit lesbarem Namen
_TERMINALS = {"gnome-terminal-": "GNOME Terminal", "konsole": "Konsole", "xfce4-terminal": "Xfce-Terminal",
              "tilix": "Tilix", "mate-terminal": "MATE-Terminal", "x-terminal-emul": "Terminal", "kitty": "kitty",
              "alacritty": "Alacritty", "xterm": "xterm", "wezterm-gui": "WezTerm", "terminator": "Terminator",
              "ptyxis": "Ptyxis", "kgx": "GNOME Console", "foot": "foot", "qterminal": "QTerminal",
              "lxterminal": "LXTerminal", "sakura": "Sakura", "guake": "Guake", "yakuake": "Yakuake"}
# Programme, die als „java“, „python3“, „node“ … laufen: am Aufruf erkennen
_APPS = (("pycharm", "PyCharm"), ("intellij", "IntelliJ IDEA"), ("idea", "IntelliJ IDEA"), ("clion", "CLion"),
         ("webstorm", "WebStorm"), ("android-studio", "Android Studio"), ("eclipse", "Eclipse"),
         ("/code/", "VS Code"), ("vscode", "VS Code"), ("claude", "Claude Code"))


def _proc(pid, name):
    try:
        with open(f"/proc/{pid}/{name}", "rb") as f:
            return f.read()
    except OSError:
        return b""


def _ppid(pid):
    stat = _proc(pid, "stat").decode(errors="replace")
    try:  # „pid (name mit Leerzeichen) S ppid …“
        return int(stat[stat.rindex(")") + 2:].split()[1])
    except (ValueError, IndexError):
        return 0


def _label(pid):
    comm = _proc(pid, "comm").decode(errors="replace").strip()
    if comm in ("java", "python", "python3", "node", "electron", "mono", "dotnet"):
        # nur Programm und erstes Argument (z.B. /opt/pycharm-…/jbr/bin/java, node …/claude) – nicht
        # Ordnernamen weiter hinten wie „PycharmProjects“
        cmd = b" ".join(_proc(pid, "cmdline").split(b"\0")[:2]).decode(errors="replace").lower()
        for key, title in _APPS:
            if key in cmd:
                return title
    return comm


def _origin(pid):
    """Von wem ein Prozess gestartet wurde, ohne Shells, bis zur Desktop-Sitzung: z.B. ['claude', 'PyCharm']."""
    names, p = [], _ppid(pid)
    while p > 1 and len(names) < 3:
        comm = _proc(p, "comm").decode(errors="replace").strip()
        if comm in _TERMINALS:  # Shell in einem Terminalfenster: das Terminal nennen, dann Schluss
            names.append(_TERMINALS[comm])
            break
        if not comm or comm in _SESSION or comm.endswith("-session"):
            break
        if comm not in _SHELLS:
            label = _label(p)
            if not names or names[-1] != label:
                names.append(label)
        p = _ppid(p)
    return names


def _inside(link, root):
    return link == root or link.startswith(root + "/")


def busy_processes(root):
    """Prozesse, die im Verzeichnis root arbeiten, darin Dateien offen haben oder Programme/Bibliotheken
    daraus geladen haben (Linux), neueste zuerst: Liste von dict(pid, name, how, cmd, origin, me).
    Liest nur /proc, greift also nicht selbst aufs Dateisystem zu (wichtig bei hängenden Netzlaufwerken).
    Prozesse anderer Benutzer sind ohne Root-Rechte nicht sichtbar."""
    if IS_WIN or not root:
        return []
    root = root.rstrip("/") or "/"
    found = []
    try:
        pids = sorted((int(n) for n in os.listdir("/proc") if n.isdigit()), reverse=True)
    except OSError:
        return []
    for pid in pids:
        how = []
        for what, text in (("cwd", _("arbeitet darin")), ("root", _("hat es als Wurzelverzeichnis")),
                           ("exe", _("läuft von dort"))):
            try:
                if _inside(os.readlink(f"/proc/{pid}/{what}"), root):
                    how.append(text)
            except OSError:
                pass
        n = 0
        try:
            with os.scandir(f"/proc/{pid}/fd") as it:
                for e in it:
                    try:
                        n += _inside(os.readlink(e.path), root)
                    except OSError:
                        pass
        except OSError:
            pass
        if n:
            how.append(_("hat {n} Dateien/Verzeichnisse darin offen").format(n=f"{n:,}".replace(",", "\u202f")) if n > 1
                       else _("hat eine Datei darin offen"))
        if _("läuft von dort") not in how:
            maps = _proc(pid, "maps").decode(errors="replace")
            if root + "/" in maps and any(_inside(ln.split(None, 5)[-1], root)
                                          for ln in maps.splitlines() if ln.count(" ") >= 5):
                how.append(_("hat Programmdateien daraus geladen"))
        if not how:
            continue
        me = pid == os.getpid()
        name = _("MHSFileManager selbst") if me else (_proc(pid, "comm").decode(errors="replace").strip() or "?")
        cmd = _proc(pid, "cmdline").replace(b"\0", b" ").decode(errors="replace").strip()
        found.append(dict(pid=pid, name=name, how=how, cmd=cmd, origin=_origin(pid), me=me))
    return found


def busy_users(root, limit=5):
    """busy_processes() als lesbare Zeilen: „bfs (PID 252966) hat 53 924 Dateien/Verzeichnisse darin offen:
    find / -name Merge.rc … – gestartet von claude in PyCharm“."""
    lines = []
    for p in busy_processes(root):
        if len(lines) >= limit:
            lines.append("…")
            break
        cmd = p["cmd"] if len(p["cmd"]) <= 90 else p["cmd"][:89] + "…"
        line = f"{p['name']} (PID {p['pid']}) {_(' und ').join(p['how'])}"
        if cmd:
            line += f": {cmd}"
        if p["origin"]:
            line += _(" – gestartet von {origin}").format(origin=_(' in ').join(p['origin']))
        lines.append(line)
    return lines


class Mounter(QObject):
    """Hängt eine URL mit `gio mount` ein und beantwortet dessen Rückfragen.

    gio fragt auf der Standardeingabe nach Benutzer, Domäne, Passwort oder einer Auswahl (z.B. beim
    unbekannten Host-Schlüssel). Dafür ruft der Mounter die übergebenen Funktionen auf:
      ask_password(retry: bool) -> str | None, ask_choice(text, choices) -> int | None
    finished(ok, meldung) wird am Ende gesendet, output(text) mit allem, was gio ausgibt."""
    finished = Signal(bool, str)
    output = Signal(str)

    _PROMPT = re.compile(r"(User|Domain|Password|Choice)(?: \[([^\]]*)\])?: $")

    def __init__(self, url, conn, ask_password, ask_choice, parent=None):
        super().__init__(parent)
        self.url, self.conn = url, conn
        self.ask_password, self.ask_choice = ask_password, ask_choice
        self._buf = ""
        self._log = ""
        self._passwords = 0
        self._cancelled = False
        p = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        for k, v in _ENV.items():
            env.insert(k, v)
        p.setProcessEnvironment(env)
        p.setProcessChannelMode(QProcess.MergedChannels)
        p.readyReadStandardOutput.connect(self._read)
        p.finished.connect(self._done)
        p.errorOccurred.connect(lambda e: self._fail(_("gio konnte nicht gestartet werden ({e})").format(e=e))
                                if e == QProcess.FailedToStart else None)
        self.proc = p

    def start(self):
        args = ["mount"]
        if self.conn.get("anonymous"):
            args.append("-a")
        self.output.emit("gio " + " ".join(args + [self.url]))
        self.proc.start("gio", args + [self.url])

    def cancel(self):
        self._cancelled = True
        self.proc.kill()

    def _send(self, text):
        self.proc.write((text + "\n").encode())

    def _read(self):
        chunk = bytes(self.proc.readAllStandardOutput()).decode(errors="replace")
        self._buf += chunk
        self._log += chunk
        self.output.emit(chunk)  # Eingaben (Passwort) gehen nicht durch die Ausgabe von gio
        m = self._PROMPT.search(self._buf)
        if not m:
            return
        what, default = m.group(1), m.group(2)
        before = self._buf[:m.start()]
        self._buf = ""
        if what == "Password":
            self._passwords += 1
            pw = self.ask_password(self._passwords > 1)
            if pw is None:
                self.cancel()
            else:
                self._send(pw)
        elif what == "User":
            self._send(self.conn.get("user", "") or default or "")
        elif what == "Domain":
            self._send(self.conn.get("domain", "") or default or "")
        else:  # Choice: Zeilen "[1] Text" davor
            choices = re.findall(r"^\[(\d+)\] (.+)$", before, re.M)
            text = "\n".join(line for line in before.splitlines() if line and not re.match(r"^\[\d+\] ", line))
            n = self.ask_choice(text.strip(), [c[1] for c in choices])
            if n is None:
                self.cancel()
            else:
                self._send(choices[n][0])

    def _done(self, code, _status):
        if code:
            self.output.emit(_("gio beendet mit Code {code}").format(code=code))
        if self._cancelled:
            self.finished.emit(False, "")
            return
        log = self._log.strip()
        # „Bereits eingehängt“ meldet der gvfs-Dienst in der Systemsprache – deshalb nachsehen statt Text prüfen
        if code == 0 or local_path(self.url):
            self.finished.emit(True, "")
        else:
            lines = [ln for ln in log.splitlines() if ln.strip() and not self._PROMPT.search(ln + " ")]
            self.finished.emit(False, "\n".join(lines[-4:]) or _("gio mount beendet mit Code {code}").format(code=code))

    def _fail(self, msg):
        self.finished.emit(False, msg)


if IS_WIN:
    Mounter = remote_win.Mounter  # noqa: F811 – unter Windows über die Windows-API

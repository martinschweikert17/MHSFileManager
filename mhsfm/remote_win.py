"""Netzwerkverbindungen unter Windows: SMB und WebDAV über die Windows-API, SFTP über SSHFS-Win.

Verbunden wird mit WNetAddConnection2 – dasselbe wie „Netzlaufwerk verbinden“ im Explorer, nur ohne
Laufwerksbuchstaben. Danach ist die Freigabe als UNC-Pfad erreichbar (\\\\diskstation\\home), den die
Dateiansicht wie einen lokalen Ordner zeigt. Das Passwort geht direkt an die API, nicht über eine
Befehlszeile. WebDAV nutzt den Windows-Dienst „WebClient“ (\\\\server@SSL\\DavWWWRoot\\…).

SFTP geht über SSHFS-Win (freie Software, braucht WinFsp): Es meldet sich bei Windows als Netzwerkanbieter
an, der Server ist dann unter \\\\sshfs.r\\benutzer@server!port\\pfad erreichbar und wird genauso wie eine
SMB-Freigabe mit WNetAddConnection2 verbunden. Ohne SSHFS-Win erscheint ein Hinweis, wo es das gibt.
FTP und NFS kann Windows nicht einbinden; sie werden hier nicht angeboten.

Die drei API-Aufrufe (add_connection, cancel_connection, net_share_enum) sind Modulfunktionen, damit sich
die übrige Logik auch ohne Windows testen lässt.
"""
import ctypes
import os
import threading
from ctypes import wintypes

from PySide6.QtCore import QObject, Qt, Signal, Slot
from .i18n import _

# (Schema, Bezeichnung, Standardport) – was Windows selbst kann, dazu SFTP über SSHFS-Win
SCHEMES = (
    ("smb", _("SMB / Windows-Freigabe (z.B. Synology)"), 445),
    ("davs", _("WebDAV über HTTPS (Dienst „WebClient“)"), 443),
    ("dav", _("WebDAV unverschlüsselt (Dienst „WebClient“)"), 80),
    ("sftp", _("SFTP (SSH, z.B. Webserver – braucht SSHFS-Win)"), 22),
)

SSHFS_URL = "https://github.com/winfsp/sshfs-win/releases"
SSHFS_MISSING = _("SFTP braucht unter Windows das kostenlose SSHFS-Win (dazu WinFsp). Es bindet SFTP-Server wie ein "
                  "Netzlaufwerk ein.\n\nDownload: {url} und {url2}\noder in der Eingabeaufforderung:\n{cmds}").format(
    url=SSHFS_URL, url2="https://winfsp.dev/rel/",
    cmds="winget install -e --id WinFsp.WinFsp\nwinget install -e --id SSHFS-Win.SSHFS-Win")

RESOURCETYPE_DISK = 1
CONNECT_TEMPORARY = 4
MAX_PREFERRED_LENGTH = 0xFFFFFFFF
STYPE_DISKTREE = 0
STYPE_SPECIAL = 0x80000000
# Anmeldung nötig oder falsch: Zugriff verweigert, ungültiges Passwort, Anmeldung fehlgeschlagen,
# nicht authentifiziert, Konto gesperrt/abgelaufen u.ä.
AUTH_ERRORS = {5, 86, 1326, 1244, 1327, 1330, 1331}
ERROR_SESSION_CREDENTIAL_CONFLICT = 1219
ERROR_MORE_DATA = 234

# in dieser Sitzung vom Programm hergestellte Verbindungen: Wurzel (UNC) → Titel
_session = {}


class NETRESOURCEW(ctypes.Structure):
    _fields_ = [("dwScope", wintypes.DWORD), ("dwType", wintypes.DWORD), ("dwDisplayType", wintypes.DWORD),
                ("dwUsage", wintypes.DWORD), ("lpLocalName", wintypes.LPWSTR), ("lpRemoteName", wintypes.LPWSTR),
                ("lpComment", wintypes.LPWSTR), ("lpProvider", wintypes.LPWSTR)]


class SHARE_INFO_1(ctypes.Structure):  # noqa: N801 – Name aus der Windows-API
    _fields_ = [("shi1_netname", wintypes.LPWSTR), ("shi1_type", wintypes.DWORD), ("shi1_remark", wintypes.LPWSTR)]


# -- Windows-API -----------------------------------------------------------------------------------
def add_connection(remote, user=None, password=None):
    """WNetAddConnection2: Rückgabe 0 oder Windows-Fehlercode."""
    f = ctypes.WinDLL("mpr").WNetAddConnection2W
    f.argtypes = [ctypes.POINTER(NETRESOURCEW), wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
    f.restype = wintypes.DWORD
    nr = NETRESOURCEW()
    nr.dwType = RESOURCETYPE_DISK
    nr.lpRemoteName = remote
    return f(ctypes.byref(nr), password, user or None, CONNECT_TEMPORARY)


def cancel_connection(remote):
    f = ctypes.WinDLL("mpr").WNetCancelConnection2W
    f.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.BOOL]
    f.restype = wintypes.DWORD
    return f(remote, 0, True)


def net_share_enum(host):
    """Datei-Freigaben eines Servers: (Namen, 0) oder ([], Fehlercode)."""
    api = ctypes.WinDLL("netapi32")
    enum = api.NetShareEnum
    enum.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), wintypes.DWORD,
                     ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD)]
    enum.restype = wintypes.DWORD
    buf, read, total, resume = ctypes.c_void_p(), wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD(0)
    rc = enum("\\\\" + host, 1, ctypes.byref(buf), MAX_PREFERRED_LENGTH, ctypes.byref(read), ctypes.byref(total),
              ctypes.byref(resume))
    if rc not in (0, ERROR_MORE_DATA):
        return [], rc
    try:
        items = ctypes.cast(buf, ctypes.POINTER(SHARE_INFO_1 * read.value)).contents if read.value else []
        return [s.shi1_netname for s in items
                if (s.shi1_type & 0xFF) == STYPE_DISKTREE and not s.shi1_type & STYPE_SPECIAL], 0
    finally:
        api.NetApiBufferFree(buf)


def error_text(code):
    try:
        return ctypes.FormatError(code).strip()  # in der Sprache von Windows
    except (AttributeError, OSError):  # nicht unter Windows (Tests)
        return _("Windows-Fehler {code}").format(code=code)


def sshfs_installed():
    """Ist SSHFS-Win installiert? Es trägt seine Dienste „sshfs“, „sshfs.r“ … bei WinFsp in die Registry ein."""
    try:
        import winreg
    except ImportError:  # nicht unter Windows (Tests)
        return False
    for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WinFsp\Services\sshfs.r", 0,
                                winreg.KEY_READ | view):
                return True
        except OSError:
            pass
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    return os.path.isfile(os.path.join(pf, "SSHFS-Win", "bin", "sshfs-win.exe"))


# -- Pfade -----------------------------------------------------------------------------------------
def _clean(text):
    return text.strip().replace("/", "\\").strip("\\")


def unc_parts(conn):
    """(Wurzel für WNetAddConnection2, vollständiger UNC-Pfad, Titel)."""
    scheme = conn.get("scheme", "smb")
    host = conn.get("host", "").strip().strip("\\/")
    path = _clean(conn.get("path", ""))
    if scheme == "smb":
        share, _s, rest = path.partition("\\")
        root = "\\\\" + host + "\\" + share
        title = _("{share} auf {host} ({label})").format(share=share, host=host, label="SMB")
    elif scheme == "sftp":
        # SSHFS-Win: \\sshfs.r\benutzer@server!port\pfad – „.r“: Pfad ab der Wurzel / (wie unter Linux),
        # ohne „.r“ wäre er relativ zum Home-Verzeichnis
        user = conn.get("user", "").strip()
        port = int(conn.get("port") or 0)
        root = "\\\\sshfs.r\\" + (user + "@" if user else "") + host + (f"!{port}" if port and port != 22 else "")
        rest = path
        title = f"{user + '@' if user else ''}{host} (SFTP)"
    else:
        port = int(conn.get("port") or 0)
        default = 443 if scheme == "davs" else 80
        hostpart = host + ("@SSL" if scheme == "davs" else "") + (f"@{port}" if port and port != default else "")
        root = "\\\\" + hostpart + "\\DavWWWRoot"
        rest = path
        title = f"{host} (WebDAV)"
    full = root + ("\\" + rest if rest else "")
    return root, full, title


def _norm(p):
    """UNC-Pfade vergleichbar machen: Windows unterscheidet keine Groß-/Kleinschreibung."""
    return p.replace("/", "\\").rstrip("\\").lower()


def entry_for(path):
    """(Wurzel, Titel) der vom Programm hergestellten Verbindung, in der path liegt, sonst None."""
    n = _norm(path or "")
    for root, title in _session.items():
        r = _norm(root)
        if n == r or n.startswith(r + "\\"):
            return root, title
    return None


def mounted():
    """In dieser Sitzung verbundene Freigaben: [(Wurzel, Titel, Adresse zum Trennen)]."""
    return [(root, title, root) for root, title in sorted(_session.items())]


def unmount(root):
    rc = cancel_connection(root)
    _session.pop(root, None)
    return "" if rc in (0, 2250) else error_text(rc)  # 2250: war nicht (mehr) verbunden


def list_shares(host, user="", password=None):
    """(Freigaben, Fehlermeldung, Anmeldung nötig). Mit Passwort wird erst eine Verbindung zu \\\\host\\IPC$
    hergestellt (so fragt Windows die Freigaben mit diesen Anmeldedaten ab) und danach wieder getrennt."""
    ipc = "\\\\" + host + "\\IPC$"
    connected = False
    if password is not None:
        rc = add_connection(ipc, user or None, password)
        if rc in AUTH_ERRORS:
            return [], error_text(rc), True
        connected = rc == 0
    try:
        names, rc = net_share_enum(host)
    finally:
        if connected:
            cancel_connection(ipc)
    if rc in AUTH_ERRORS:
        return [], error_text(rc), True
    if rc:
        return [], error_text(rc), False
    names = sorted(set(names), key=str.lower)
    return names, "" if names else _("Der Server hat keine Freigaben gemeldet."), False


# -- Verbinden -------------------------------------------------------------------------------------
class Mounter(QObject):
    """Wie remote.Mounter (Linux), aber mit WNetAddConnection2 in einem Thread.

    ask_password(retry) wird im GUI-Thread gefragt, wenn ein Benutzer eingetragen ist oder Windows eine
    Anmeldung verlangt. finished(ok, meldung) am Ende."""
    finished = Signal(bool, str)
    output = Signal(str)
    _attempted = Signal(int)  # nur ein int über die Thread-Grenze

    def __init__(self, url, conn, ask_password, ask_choice=None, parent=None):
        super().__init__(parent)
        self.url, self.conn, self.ask_password = url, conn, ask_password
        self.root, _full, self.title = unc_parts(conn)
        anonymous = conn.get("anonymous")
        user = "" if anonymous else conn.get("user", "").strip()
        domain = conn.get("domain", "").strip()
        self.user = f"{domain}\\{user}" if user and domain else user
        self._pw_tries = 0  # Versuche mit Passwort (für „Anmeldung fehlgeschlagen“)
        self._cancelled = False
        self._attempted.connect(self._on_attempt, Qt.QueuedConnection)

    def start(self):
        if self.conn.get("scheme") == "sftp":
            if not sshfs_installed():
                self.output.emit(_("SSHFS-Win ist nicht installiert"))
                self.finished.emit(False, SSHFS_MISSING)
                return
            if not self.user:
                self.finished.emit(False, _("Für SFTP bitte einen Benutzer eintragen."))
                return
        if self.user:
            self._ask_and_try(retry=False)
        else:
            self._try(None)  # ohne Benutzer: Anmeldung des Windows-Kontos

    def cancel(self):
        self._cancelled = True

    def _ask_and_try(self, retry):
        pw = self.ask_password(retry)
        if pw is None or self._cancelled:
            self.finished.emit(False, "")
        else:
            self._try(pw)

    def _try(self, password):
        if password is not None:
            self._pw_tries += 1
        self.output.emit(f"WNetAddConnection2 {self.root}" + (_(" als {user}").format(user=self.user) if self.user else ""))
        root, user = self.root, self.user or None

        def work():
            try:
                rc = add_connection(root, user, password)
            except OSError as e:
                rc = getattr(e, "winerror", None) or 1
            try:
                self._attempted.emit(rc)
            except RuntimeError:  # Programm beendet
                pass
        threading.Thread(target=work, daemon=True).start()

    @Slot(int)
    def _on_attempt(self, rc):
        self.output.emit("OK" if rc == 0 else _("{text} (Fehler {rc})").format(text=error_text(rc), rc=rc))
        if self._cancelled:
            self.finished.emit(False, "")
        elif rc == 0:
            _session[self.root] = self.title
            self.finished.emit(True, "")
        elif rc in AUTH_ERRORS:
            self._ask_and_try(retry=self._pw_tries > 0)
        elif rc == ERROR_SESSION_CREDENTIAL_CONFLICT:
            self.finished.emit(False, _("Zu diesem Server besteht schon eine Verbindung mit anderen Anmeldedaten. "
                                      "Bitte sie erst trennen (im Explorer oder mit „net use“)."))
        else:
            hint = ""
            if self.conn.get("scheme") in ("dav", "davs") and rc in (53, 67, 1222):
                hint = _("\n\nFür WebDAV muss der Windows-Dienst „WebClient“ laufen.")
            self.finished.emit(False, _("{text} (Fehler {rc})").format(text=error_text(rc), rc=rc) + hint)

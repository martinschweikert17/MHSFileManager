"""Nach einer neuen Version suchen und sie installieren (Oberfläche dazu: update_ui.py).

Gefragt wird GitHub nach dem neuesten Release des Projekts; übertragen wird nur diese Anfrage. Wie
aktualisiert wird, hängt davon ab, wie das Programm installiert ist:

- Linux, Programmdatei: neue Datei daneben laden, Prüfsumme vergleichen, einmal mit --version starten und
  erst dann gegen die alte tauschen. Geht etwas schief, bleibt die alte unverändert.
- Windows, mit dem Installer installiert: neuen Installer laden, Prüfsumme vergleichen, still ausführen;
  er startet das Programm danach wieder.
- sonst (ZIP, Quellcode, kein Schreibrecht): nur die Release-Seite im Browser öffnen.
"""
import hashlib
import http.client
import importlib
import json
import os
import pkgutil
import platform
import re
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from . import HOMEPAGE, __version__
from .i18n import _

IS_WIN = sys.platform == "win32"
API_URL = HOMEPAGE.replace("https://github.com/", "https://api.github.com/repos/") + "/releases/latest"
# Dieselben Angaben als Datei am Release (schreibt der GitHub-Build). Sie wird zuerst gelesen: Die API erlaubt
# ohne Anmeldung nur 60 Anfragen pro Stunde und IP-Adresse, und die teilt man sich in einem VPN mit vielen.
INFO_URL = HOMEPAGE + "/releases/latest/download/update.json"
LINUX_ASSET = "MHSFileManager-linux-x86_64"
WINDOWS_ASSET = "MHSFileManager-setup.exe"
# Zertifikate: Die Programmdatei bringt ein OpenSSL mit, das sie dort sucht, wo sie auf dem Build-Rechner
# (Ubuntu) liegen. Fedora, openSUSE u.a. haben sie woanders.
CA_FILES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/ca-bundle.pem",
            "/etc/ssl/cert.pem")


RETRIES = 4  # so oft darf der Download hintereinander stocken, ohne dass etwas ankommt


class UpdateError(Exception):
    """Meldung für den Benutzer."""


class Cancelled(Exception):
    pass


class Release:
    def __init__(self, version, page, assets):
        self.version, self.page = version, page
        self.assets = assets  # Name → (URL, SHA-256 oder "")


def parse_version(text):
    """'v0.19' → (0, 19); None, wenn es keine reine Versionsnummer ist."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)", text.strip())
    if not m:
        return None
    nums = [int(n) for n in m.group(1).split(".")]
    while len(nums) > 1 and not nums[-1]:  # 1.0 = 1
        nums.pop()
    return tuple(nums)


def is_newer(version, current=__version__):
    a, b = parse_version(version), parse_version(current)
    return bool(a and b and a > b)


def _open(url, offset=0):
    if not url.startswith("https://"):
        raise UpdateError(_("Unsichere Adresse: {url}").format(url=url))
    ctx = ssl.create_default_context()
    if not IS_WIN:
        for ca in CA_FILES:
            if os.path.isfile(ca):
                ctx.load_verify_locations(ca)
                break
    req = urllib.request.Request(url, headers={"User-Agent": "update-check"})
    if offset:  # abgebrochenen Download fortsetzen
        req.add_header("Range", f"bytes={offset}-")
    return urllib.request.urlopen(req, timeout=20, context=ctx)


def _read(url):
    with _open(url) as r:
        return r.read(4 << 20)


def latest():
    """Neuestes Release. Wirft OSError (Netz) oder UpdateError."""
    try:
        try:
            raw = _read(INFO_URL)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            raw = _read(API_URL)  # Release ohne update.json (bis 0.20)
    except urllib.error.HTTPError as e:
        if e.code == 429 or e.code == 403 and "rate limit" in str(e.reason).lower():
            raise UpdateError(_(
                "GitHub nimmt von dieser Internetadresse gerade keine weiteren Anfragen an (Fehler {code}, "
                "Anfragelimit erreicht).\n\nDas passiert vor allem mit VPN, weil sich dort viele Benutzer eine Adresse "
                "teilen. Bitte später oder ohne VPN noch einmal versuchen.").format(code=e.code)) from None
        raise
    try:
        data = json.loads(raw)
        version = data["tag_name"].lstrip("v")
        assets = {}
        for a in data["assets"]:
            digest = a.get("digest") or ""
            assets[a["name"]] = (a["browser_download_url"], digest[7:] if digest.startswith("sha256:") else "")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise UpdateError(_("Unerwartete Antwort von GitHub.")) from None
    if not parse_version(version):
        raise UpdateError(_("Unerwartete Antwort von GitHub."))
    return Release(version, f"{HOMEPAGE}/releases/tag/{data['tag_name']}", assets)


def program_file():
    """Die laufende Programmdatei (Verweise aufgelöst)."""
    return os.path.realpath(sys.executable)


def asset_name(release):
    """Name der Datei, mit der sich diese Installation selbst aktualisieren kann, sonst None."""
    if not getattr(sys, "frozen", False):
        return None  # aus dem Quellcode gestartet
    folder = os.path.dirname(program_file())
    if IS_WIN:
        name = WINDOWS_ASSET if os.path.exists(os.path.join(folder, "unins000.exe")) else None
    elif sys.platform.startswith("linux") and platform.machine() == "x86_64" and os.access(folder, os.W_OK) \
            and not os.path.isdir(os.path.join(folder, "_internal")):  # Programmordner (--dir): nicht eine Datei
        name = LINUX_ASSET
    else:
        name = None
    return name if name and release.assets.get(name, ("", ""))[1] else None  # nur mit Prüfsumme


def download(release, name, progress=lambda percent: None, cancelled=lambda: False):
    """Datei laden und Prüfsumme vergleichen. Rückgabe: Pfad; bei Fehlern bleibt nichts liegen."""
    url, digest = release.assets[name]
    if IS_WIN:
        fd, path = tempfile.mkstemp(prefix="MHSFileManager-", suffix="-setup.exe")
    else:  # ins selbe Verzeichnis: nur so lässt sich die alte Datei in einem Schritt ersetzen
        fd, path = tempfile.mkstemp(prefix=".MHSFileManager-", suffix=".new", dir=os.path.dirname(program_file()))
    try:
        sha = hashlib.sha256()
        total = done = failures = 0
        with os.fdopen(fd, "wb") as out:
            while not total or done < total:
                try:
                    with _open(url, done) as r:
                        if done and r.status != 206:
                            raise UpdateError(_("Unerwartete Antwort von GitHub."))
                        total = done + int(r.headers.get("Content-Length") or 0)
                        while True:
                            if cancelled():
                                raise Cancelled
                            block = r.read(1 << 16)
                            if not block:
                                break
                            out.write(block)
                            sha.update(block)
                            done += len(block)
                            failures = 0
                            if total:
                                progress(min(100, done * 100 // total))
                    if not total:  # Länge unbekannt: Ende ist Ende, den Rest klärt die Prüfsumme
                        break
                    if done < total:
                        raise OSError(_("Die Verbindung wurde unterbrochen."))
                except (OSError, http.client.HTTPException):  # Verbindung stockt oder reißt ab: dort weiterladen
                    failures += 1
                    if cancelled():
                        raise Cancelled from None
                    if failures > RETRIES:
                        raise
                    time.sleep(1)
        if sha.hexdigest() != digest.lower():
            raise UpdateError(_("Die Prüfsumme der geladenen Datei stimmt nicht. Es wurde nichts geändert."))
    except BaseException:
        os.remove(path)
        raise
    return path


def replace_program(new, version):
    """Linux: geladene Programmdatei prüfen und gegen die laufende tauschen."""
    target = program_file()
    try:
        os.chmod(new, os.stat(target).st_mode & 0o777 | 0o100)
        try:
            r = subprocess.run([new, "--version"], capture_output=True, text=True, timeout=90,
                               stdin=subprocess.DEVNULL, env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
            ok = r.returncode == 0 and version in r.stdout.split()
        except (OSError, subprocess.SubprocessError):
            ok = False
        if not ok:
            raise UpdateError(_("Die neue Version startet auf diesem System nicht. Es wurde nichts geändert."))
        load_all_modules()
        os.replace(new, target)
    except BaseException:
        if os.path.exists(new):
            os.remove(new)
        raise


def load_all_modules():
    """Das laufende Programm lädt manche Module erst bei Bedarf aus seiner Programmdatei. Nach dem Tausch
    fände es dort die neue Datei vor – deshalb vorher alles laden (app.main() macht das auch in anderen
    offenen Fenstern, kurz nach deren Start)."""
    package = importlib.import_module(__package__)
    for m in pkgutil.iter_modules(package.__path__):
        if m.name != "__main__":  # würde das Programm starten
            try:
                importlib.import_module(f"{__package__}.{m.name}")
            except (ImportError, AttributeError, OSError):
                pass  # Module für das andere Betriebssystem


def run_installer(path):
    """Windows: Installer still starten (zeigt nur den Fortschritt); /RELAUNCH=1 wertet unser .iss aus."""
    subprocess.Popen([path, "/SILENT", "/NORESTART", "/CLOSEAPPLICATIONS", "/RELAUNCH=1"])


def start_again(paths):
    """Linux: die getauschte Programmdatei mit den angezeigten Verzeichnissen starten."""
    subprocess.Popen([program_file(), *paths], start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=os.path.expanduser("~"))

"""Eingehängte Dateisysteme aushängen (Linux): USB-Sticks und Platten unter /media, FUSE-Laufwerke wie
Google Drive (google-drive-ocamlfuse, rclone), sshfs, NFS/CIFS aus der fstab mit Option „user“.

Was das System braucht (/, /boot, /usr, das Home-Verzeichnis …), wird nicht angeboten. Schlägt das Aushängen
fehl, weil das Dateisystem belegt ist, zeigt remote.busy_processes(), welche Prozesse es festhalten.
"""
import os
import shutil
import signal
import subprocess
import sys
import time
from .i18n import _

IS_WIN = sys.platform.startswith("win")

# Einhängepunkte, die zum laufenden System gehören. Andere Geräte außerhalb von /media, /mnt und dem
# Home-Verzeichnis (z.B. /boot/efi, /var) gelten ebenfalls als Systemdateisysteme.
_SYSTEM = ("/", "/boot", "/efi", "/usr", "/var", "/etc", "/opt", "/srv", "/tmp", "/root", "/home", "/nix", "/snap",
           "/bin", "/sbin", "/lib", "/lib64", "/run", "/proc", "/sys", "/dev")
# Wechseldatenträger und von Hand eingehängte Dateisysteme
_USER_PLACES = ("/media/", "/run/media/", "/mnt/")
_NET = {"nfs", "nfs4", "cifs", "smb3", "smbfs", "9p", "davfs", "afs"}


def _under(path, root):
    root = root.rstrip("/") or "/"
    return path == root or path.startswith(root.rstrip("/") + "/")


# Verschlüsselte Container (VeraCrypt) trennt das Programm, das sie geöffnet hat; umount allein ließe
# den Container offen.
CONTAINER = _("verschlüsselter Container – bitte im Programm trennen, das ihn geöffnet hat")


def refusal(root: str, fstype: str, device: str) -> str:
    """Warum dieses Dateisystem nicht ausgehängt werden soll – '' heißt: aushängen erlaubt."""
    if IS_WIN:
        return _("unter Windows nur für Netzlaufwerke möglich")
    root = root.rstrip("/") or "/"
    home = os.path.realpath(os.path.expanduser("~"))
    if root in _SYSTEM:
        return _("wird vom System benötigt")
    if _under(home, root):
        return _("enthält das Home-Verzeichnis")
    if fstype == "fuse.veracrypt" or device.startswith("/dev/mapper/veracrypt"):
        return CONTAINER
    if fstype.startswith("fuse.") or fstype in _NET:  # vom Benutzer eingehängt, wo auch immer
        return ""
    if root.startswith(_USER_PLACES) or _under(root, home):
        return ""
    return _("fest eingebunden, gehört zum System")


def _run(cmd):
    """Befehl ausführen; Rückgabe: Fehlermeldung oder ''."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return _("{x}: keine Antwort nach 30 Sekunden").format(x=cmd[0])
    except OSError as e:
        return f"{cmd[0]}: {e.strerror or e}"
    if r.returncode == 0:
        return ""
    return (r.stderr or r.stdout).strip() or _("{x} beendet mit Code {returncode}").format(x=cmd[0], returncode=r.returncode)


def unmount(root: str, fstype: str, device: str) -> str:
    """Hängt das Dateisystem aus. Rückgabe: Fehlermeldung oder ''.

    FUSE: fusermount3/fusermount -u (geht ohne Root, wenn der Benutzer selbst eingehängt hat).
    Geräte unter /dev: udisksctl (wie der Dateimanager des Desktops; fragt per Polkit nach, wenn nötig),
    sonst umount (fstab-Einträge mit „user“). Netz-Dateisysteme aus der fstab: umount."""
    errors = []
    if fstype.startswith("fuse."):
        tool = shutil.which("fusermount3") or shutil.which("fusermount")
        if tool:
            err = _run([tool, "-u", root])
            if not err or busy_message(err):  # belegt: umount scheitert genauso
                return err
            errors.append(err)
    elif device.startswith("/dev/") and shutil.which("udisksctl"):
        err = _run(["udisksctl", "unmount", "-b", device])
        if not err:
            return ""
        errors.append(err)
        if busy_message(err):  # belegt: umount scheitert genauso
            return err
    if shutil.which("umount"):
        err = _run(["umount", root])
        if not err:
            return ""
        errors.append(err)
    elif not errors:
        errors.append(_("kein Programm zum Aushängen gefunden (fusermount, udisksctl, umount)"))
    return "\n".join(dict.fromkeys(errors))  # doppelte Meldungen nur einmal


def can_power_off(root: str, fstype: str, device: str) -> bool:
    """„Aushängen und Gerät ausschalten“ anbieten: echtes Gerät (USB-Stick, Platte, SD-Karte) unter /media
    bzw. /run/media, das sich aushängen lässt, und udisksctl ist vorhanden."""
    return (not IS_WIN and device.startswith("/dev/") and not device.startswith(("/dev/mapper/", "/dev/loop"))
            and root.startswith(("/media/", "/run/media/")) and not refusal(root, fstype, device)
            and bool(shutil.which("udisksctl")))


def power_off(device: str) -> str:
    """Schaltet das Gerät nach dem Aushängen aus (wie „Sicher entfernen“). Sind noch andere Partitionen
    desselben Geräts eingehängt, lehnt udisks ab. Rückgabe: Fehlermeldung oder ''."""
    return _run(["udisksctl", "power-off", "-b", device])


def busy_message(err: str) -> bool:
    """Meldung „belegt“ (englisch und deutsch, je nach Systemsprache)."""
    e = err.lower()
    return any(k in e for k in ("busy", "belegt", "in use", "in benutzung", "ebusy"))


def terminate(pids, hard=False, wait=3.0):
    """Sendet SIGTERM (Shells vorher SIGHUP; hard: SIGKILL) und wartet bis zu wait Sekunden auf das Ende.
    Rückgabe: Liste (pid, Fehlermeldung) für Prozesse, die nicht beendet werden konnten."""
    failed, pending = [], []
    for pid in pids:
        try:
            if hard:
                os.kill(pid, signal.SIGKILL)
            else:
                if _comm(pid) in _SHELLS:  # interaktive Shells ignorieren SIGTERM, beenden sich aber bei
                    os.kill(pid, signal.SIGHUP)  # SIGHUP – wie beim Schließen des Terminalfensters
                os.kill(pid, signal.SIGTERM)
            pending.append(pid)
        except ProcessLookupError:
            pass
        except PermissionError:
            failed.append((pid, _("keine Berechtigung (Prozess eines anderen Benutzers)")))
        except OSError as e:
            failed.append((pid, e.strerror or str(e)))
    end = time.monotonic() + wait
    while pending and time.monotonic() < end:
        time.sleep(0.1)
        pending = [p for p in pending if _alive(p)]
    failed += [(p, _("läuft noch")) for p in pending]
    return failed


_SHELLS = {"bash", "sh", "dash", "zsh", "fish", "ksh", "tcsh", "csh", "mksh", "nu", "xonsh"}


def _comm(pid):
    try:
        with open(f"/proc/{pid}/comm", "rb") as f:
            return f.read().decode(errors="replace").strip()
    except OSError:
        return ""


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    # Zombie (beendet, aber vom Elternprozess noch nicht abgeholt) hält nichts mehr fest
    try:
        with open(f"/proc/{pid}/stat", "rb") as f:
            return f.read().rsplit(b")", 1)[-1].split()[0] != b"Z"
    except OSError:
        return False

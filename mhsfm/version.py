"""Versionsangabe: Versionsnummer plus Git-Commit, z.B. '0.1 (6fff446)'.

Aus dem Quellcode wird die Git-ID per git ermittelt; ein „-dirty“ zeigt ungespeicherte Änderungen.
In der gebauten Programmdatei gibt es kein git, dort schreibt build.py die ID vorher in _build_info.py.
"""
import os
import subprocess

from . import __version__

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def git_id(root=_ROOT) -> str:
    """Kurze Commit-ID des Arbeitsverzeichnisses, mit '-dirty' bei Änderungen; '' ohne git."""
    def run(*args):
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=3,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        r = run("rev-parse", "--short=7", "HEAD")
        if r.returncode != 0:
            return ""
        gid = r.stdout.strip()
        if run("status", "--porcelain", "--untracked-files=no").stdout.strip():
            gid += "-dirty"
        return gid
    except (OSError, subprocess.SubprocessError):
        return ""


def _detect():
    try:
        from ._build_info import GIT_ID  # nur in der gebauten Programmdatei vorhanden
        return GIT_ID
    except ImportError:
        return git_id()


GIT_ID = _detect()
VERSION = f"{__version__} ({GIT_ID})" if GIT_ID else __version__

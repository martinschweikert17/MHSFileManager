"""Eingestellte Programmbefehle (Vergleichsprogramm, Editor, Öffnen mit, Terminal) in Programm und Argumente
zerlegen."""
import os
import shlex
import sys

IS_WIN = sys.platform.startswith("win")


def _is_program(path: str) -> bool:
    if os.path.isfile(path):
        return True
    return IS_WIN and not path.lower().endswith(".exe") and os.path.isfile(path + ".exe")


def split_command(cmd: str) -> list:
    """Befehl zerlegen wie eine Shell, Anführungszeichen wie gewohnt. Dazu: Ein Programmpfad mit Leerzeichen
    darf ohne Anführungszeichen stehen, wenn es die Datei gibt – unter Windows häufig:

        C:\\Program Files\\WinMerge\\WinMergeU.exe /e {a} {b}
        → ["C:\\Program Files\\WinMerge\\WinMergeU.exe", "/e", "{a}", "{b}"]

    Gesucht wird der längste Anfang (bis zu einem Leerzeichen), der eine vorhandene Datei ist; ohne Treffer
    wird an jedem Leerzeichen getrennt. Unter Windows bleiben Backslashes erhalten."""
    cmd = (cmd or "").strip()
    if not cmd:
        return []
    program, rest = None, cmd
    if cmd[0] not in "\"'":
        words = cmd.split(" ")
        for n in range(len(words), 1, -1):  # längster Anfang zuerst (auch der ganze Befehl); ein Wort trennt shlex
            head = " ".join(words[:n])
            if " " in head.strip() and _is_program(head.strip()):
                program, rest = head.strip(), " ".join(words[n:])
                break
    parts = shlex.split(rest, posix=not IS_WIN)
    if IS_WIN:
        parts = [p[1:-1] if len(p) > 1 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]
    return ([program] if program else []) + parts


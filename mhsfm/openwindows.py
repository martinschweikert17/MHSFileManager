"""Ist eine Datei schon in einem Fenster geöffnet? Dann dorthin wechseln (Linux/BSD mit X11).

Die Fensterliste kommt vom Fenstermanager (EWMH: _NET_CLIENT_LIST, _NET_WM_DESKTOP, _NET_WM_PID …), gelesen
über libX11 per ctypes – ohne zusätzliches Paket. Ein Fenster gilt als „hat die Datei offen“, wenn
  1. sein Titel den vollständigen Pfad enthält (z.B. Freeplane),
  2. sein Prozess mit der Datei gestartet wurde – relative Namen über das Arbeitsverzeichnis des Prozesses
     (z.B. „okular foto.pdf“) –, außer bei Interpretern (python3 skript.py ist ein laufendes Programm,
     kein Fenster, das skript.py anzeigt) und beim Programm selbst (argv[0], java -jar x.jar),
  3. sein Prozess die Datei gerade offen hält (z.B. LibreOffice).
Der bloße Dateiname im Titel reicht nicht: index.html aus einem anderen Ordner sähe genauso aus.

Unter Wayland und Windows gibt es keine solche Fensterliste: find_window() liefert dann None.
"""
import ctypes
import ctypes.util
import os
import re
import sys

_ANY_DESKTOP = 0xFFFFFFFF
# Prozesse, deren Argumente Programme sind, nicht angezeigte Dateien
_INTERPRETER = re.compile(r"^(python|pypy|perl|ruby|node|nodejs|bash|sh|dash|zsh|ksh|fish|php|lua|luajit|tclsh|wish|"
                          r"Rscript|julia|guile|racket|osascript)[0-9.]*$")

_x11 = None


class Window:
    def __init__(self, wid, title, pid, desktop, desktop_name):
        self.wid, self.title, self.pid, self.desktop, self.desktop_name = wid, title, pid, desktop, desktop_name


def _lib():
    global _x11
    if _x11 is None:
        _x11 = False
        name = ctypes.util.find_library("X11")
        if name:
            try:
                x = ctypes.CDLL(name)
            except OSError:
                return None
            x.XOpenDisplay.restype = ctypes.c_void_p
            x.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x.XCloseDisplay.argtypes = [ctypes.c_void_p]
            x.XDefaultRootWindow.restype = ctypes.c_ulong
            x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            x.XInternAtom.restype = ctypes.c_ulong
            x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
            x.XGetWindowProperty.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long, ctypes.c_long, ctypes.c_int,
                ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_void_p)]
            x.XFree.argtypes = [ctypes.c_void_p]
            x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
            x.XFlush.argtypes = [ctypes.c_void_p]
            _x11 = x
    return _x11 or None


def available():
    """X11-Sitzung (unter XWayland gäbe es nur die XWayland-Fenster – das wäre irreführend)."""
    return (not sys.platform.startswith("win") and sys.platform != "darwin" and bool(os.environ.get("DISPLAY"))
            and not os.environ.get("WAYLAND_DISPLAY") and _lib() is not None)


class _Display:
    def __init__(self):
        self.x = _lib()
        self.d = self.x.XOpenDisplay(None)
        if not self.d:
            raise OSError("XOpenDisplay")
        self.root = self.x.XDefaultRootWindow(self.d)

    def close(self):
        self.x.XCloseDisplay(self.d)

    def atom(self, name):
        return self.x.XInternAtom(self.d, name.encode(), 0)

    def prop(self, win, name, kind):
        """Eigenschaft als Liste von Zahlen (Format 32) bzw. bytes (Format 8); None, wenn nicht vorhanden."""
        actual, fmt, n, after = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong()
        data = ctypes.c_void_p()
        req = 0 if kind == 0 else self.atom(kind)  # 0 = AnyPropertyType
        if self.x.XGetWindowProperty(self.d, win, self.atom(name), 0, 1 << 16, 0, req, ctypes.byref(actual),
                                     ctypes.byref(fmt), ctypes.byref(n), ctypes.byref(after),
                                     ctypes.byref(data)) != 0 or not data.value:
            return None
        try:
            if fmt.value == 32:  # Xlib liefert Format-32-Daten als long-Feld
                return list((ctypes.c_ulong * n.value).from_address(data.value))
            if fmt.value == 8:
                return ctypes.string_at(data.value, n.value)
            return None
        finally:
            self.x.XFree(data)

    def message(self, win, name, values):
        """Client-Nachricht an das Wurzelfenster – so bitten Pager/Taskleisten den Fenstermanager um etwas."""
        class Ev(ctypes.Structure):
            _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                        ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
                        ("format", ctypes.c_int), ("data", ctypes.c_long * 5), ("pad", ctypes.c_long * 12)]
        ev = Ev(type=33, send_event=1, display=self.d, window=win, message_type=self.atom(name), format=32)
        for i, v in enumerate(values):
            ev.data[i] = v
        mask = (1 << 19) | (1 << 20)  # SubstructureNotify | SubstructureRedirect
        self.x.XSendEvent(self.d, self.root, 0, mask, ctypes.byref(ev))
        self.x.XFlush(self.d)


def _title(dpy, wid):
    raw = dpy.prop(wid, "_NET_WM_NAME", "UTF8_STRING") or dpy.prop(wid, "WM_NAME", 0) or b""
    return raw.decode("utf-8", "replace")


def _windows(dpy):
    names = (dpy.prop(dpy.root, "_NET_DESKTOP_NAMES", "UTF8_STRING") or b"").decode("utf-8", "replace").split("\0")
    out = []
    for wid in dpy.prop(dpy.root, "_NET_CLIENT_LIST", "WINDOW") or []:
        pid = (dpy.prop(wid, "_NET_WM_PID", "CARDINAL") or [0])[0]
        desk = (dpy.prop(wid, "_NET_WM_DESKTOP", "CARDINAL") or [_ANY_DESKTOP])[0] & 0xFFFFFFFF
        name = names[desk] if desk < len(names) and names[desk] else ""
        out.append(Window(wid, _title(dpy, wid), pid, desk, name))
    return out


def _title_has(title, path):
    """Vollständiger Pfad im Titel – nicht nur als Anfang eines längeren Namens (foo.mm in foo.mm.bak)."""
    return re.search(re.escape(path) + r"(?![\w.\-])", title) is not None


def _argv_has(pid, target):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            argv = [a.decode("utf-8", "surrogateescape") for a in f.read().split(b"\0") if a]
        cwd = os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        return False
    if not argv or _INTERPRETER.match(os.path.basename(argv[0])):
        return False
    for i, a in enumerate(argv[1:], 1):
        if a.startswith("-") or argv[i - 1] == "-jar":
            continue
        if a.startswith("file://"):
            a = a[7:]
        if os.path.realpath(os.path.join(cwd, a)) == target:
            return True
    return False


def _fd_has(pid, target):
    try:
        fds = os.listdir(f"/proc/{pid}/fd")
    except OSError:
        return False
    for fd in fds:
        try:
            if os.readlink(f"/proc/{pid}/fd/{fd}") == target:
                return True
        except OSError:
            pass
    return False


def find_window(path):
    """Fenster, das die Datei offen hat, oder None. Fenster auf der aktuellen Arbeitsfläche zuerst."""
    if not available():
        return None
    target = os.path.realpath(path)
    try:
        dpy = _Display()
    except OSError:
        return None
    try:
        wins = [w for w in _windows(dpy) if w.pid != os.getpid()]
        current = (dpy.prop(dpy.root, "_NET_CURRENT_DESKTOP", "CARDINAL") or [0])[0]
    finally:
        dpy.close()
    wins.sort(key=lambda w: w.desktop not in (current, _ANY_DESKTOP))
    for test in (lambda w: _title_has(w.title, target) or _title_has(w.title, path),
                 lambda w: w.pid and _argv_has(w.pid, target),
                 lambda w: w.pid and _fd_has(w.pid, target)):
        for w in wins:
            if test(w):
                return w
    return None


def activate(win):
    """Zur Arbeitsfläche des Fensters wechseln und es nach vorn holen (auch wenn es minimiert ist)."""
    try:
        dpy = _Display()
    except OSError:
        return False
    try:
        if win.desktop != _ANY_DESKTOP:
            dpy.message(dpy.root, "_NET_CURRENT_DESKTOP", [win.desktop, 0])
        dpy.message(win.wid, "_NET_ACTIVE_WINDOW", [2, 0, 0])  # 2 = Anfrage von einem Pager/Benutzer
    finally:
        dpy.close()
    return True

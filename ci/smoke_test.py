"""Funktionstest für die CI (vor allem unter Windows): startet das Hauptfenster ohne Bildschirm,
prüft Archive, Schlüsselbund und die Windows-Netzwerkfunktionen. Ein Fehler beendet mit Code 1.

    python ci/smoke_test.py
"""
import os
import shutil
import sys
import tempfile
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Die Prüfungen vergleichen deutsche Texte – unabhängig von der Systemsprache (der CI-Rechner ist englisch)
os.environ["MHSFM_LANG"] = "de"
sys.stdout.reconfigure(encoding="utf-8")  # Umlaute im CI-Log (Windows-Konsole: Systemcodepage)
sys.stderr.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QEventLoop, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from mhsfm import APP_NAME  # noqa: E402

IS_WIN = sys.platform == "win32"
_start = __import__("time").time()
failed = []


def check(name):
    def deco(fn):
        try:
            fn()
            print(f"OK    {name}")
        except Exception:  # noqa: BLE001 – jeder Fehler zählt
            failed.append(name)
            print(f"FEHLER {name}")
            traceback.print_exc()
        return fn
    return deco


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


app = QApplication([])
app.setApplicationName(APP_NAME + "-CI")
app.setOrganizationName(APP_NAME + "-CI")
tmp = tempfile.mkdtemp(prefix="mhsfm-ci-")

# Einstellungen in eine Datei im Testordner umleiten – das Hauptfenster speichert beim Schließen Fenster-
# geometrie und Verzeichnisse und würde sonst die echten Einstellungen überschreiben (Linux: ~/.config,
# Windows: Registry).
import mhsfm.app as _app  # noqa: E402

QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, os.path.join(tmp, "config"))
_app.QSettings = lambda org, name, *a: QSettings(QSettings.IniFormat, QSettings.UserScope, org, name)


@check("Hauptfenster, Navigation, Laufwerksauswahl, Menüs")
def _window():
    from mhsfm.app import MainWindow
    from mhsfm.theme import apply_theme
    for theme in ("system", "dark"):
        apply_theme(theme)
        w = MainWindow([tmp])
        w.show()
        wait(300)
        assert not w.output_dock.isVisible(), "Ausgabebereich beim Start offen"
        w.output.write("Test", "Ausgabe")
        assert w.output_dock.isVisible(), "Ausgabebereich öffnet sich nicht bei Ausgabe"
        for p in (os.path.expanduser("~"), os.path.abspath(os.sep), tmp):
            w.navigate(p)
            wait(200)
        for a in w.menuBar().actions():
            if a.menu():
                a.menu().popup(w.pos())
                wait(50)
                a.menu().close()
        w.close()
        w.deleteLater()
        wait(100)


@check("Ausgabebereich: Ausgabe gestarteter Programme")
def _output():
    from mhsfm.output import OutputDock, OutputLog
    log = OutputLog()
    dock = OutputDock(log)
    code = "import sys; print('hallo äöü'); print('fehler', file=sys.stderr); sys.exit(3)"
    assert log.start(sys.executable, ["-c", code], tmp)
    assert not log.start(os.path.join(tmp, "gibt-es-nicht.exe"), [], None)
    for _ in range(50):
        wait(100)
        if not log._watched:
            break
    text = dock.edit.toPlainText()
    print("      " + text.replace("\n", "\n      "))
    for want in ("hallo äöü", "fehler", "beendet mit Code 3", "Start fehlgeschlagen"):
        assert want in text, want
    assert not log._watched
    # still gestartet (Desktop-Anwendungen): Ausgabe nur, wenn das Programm mit Fehler endet
    dock.edit.clear()
    assert log.start_quiet(sys.executable, ["-c", "print('belanglos')"], tmp)
    assert log.start_quiet(sys.executable, ["-c", "print('wichtig'); raise SystemExit(4)"], tmp)
    for _ in range(50):
        wait(100)
        if not log._watched:
            break
    text = dock.edit.toPlainText()
    assert "belanglos" not in text and "wichtig" in text and "beendet mit Code 4" in text, text
    # Tooltip am Ablösen-Knopf
    from PySide6.QtWidgets import QAbstractButton
    assert dock.findChild(QAbstractButton, "qt_dockwidget_floatbutton").toolTip()


@check("Aktualisierung: Versionsvergleich, Laden mit Prüfsumme, Tausch der Programmdatei, Überspringen")
def _update():
    import hashlib
    import io
    import json
    from PySide6.QtWidgets import QMessageBox
    from mhsfm import update as U
    from mhsfm.app import MainWindow
    assert U.is_newer("v0.20", "0.19") and U.is_newer("1.0", "0.99") and U.is_newer("0.19.1", "0.19")
    assert not U.is_newer("0.19", "0.19") and not U.is_newer("0.9", "0.19") and not U.is_newer("0.19.0", "0.19")
    assert not U.is_newer("1.0-beta", "0.19")
    old_open, old_exe = U._open, sys.executable
    try:
        U._open("http://example.com/")
        raise AssertionError("unverschlüsselte Adresse angenommen")
    except U.UpdateError:
        pass
    script = b"#!/bin/sh\necho 'MHSFileManager 99.0 (abc1234)'\n"
    digest = hashlib.sha256(script).hexdigest()
    answer = {"tag_name": "v99.0", "assets": [
        {"name": n, "browser_download_url": "https://example.com/" + n, "digest": "sha256:" + digest}
        for n in (U.LINUX_ASSET, U.WINDOWS_ASSET)]}

    from urllib.error import HTTPError
    no_info, limited = False, True  # update.json am Release: das Anfragelimit der API spielt keine Rolle

    class Reply(io.BytesIO):
        headers = {}

    def fake_open(url, offset=0):
        if url == U.INFO_URL and no_info:
            raise HTTPError(url, 404, "Not Found", {}, None)
        if url == U.API_URL and limited:
            raise HTTPError(url, 403, "rate limit exceeded", {}, None)
        if url in (U.INFO_URL, U.API_URL):
            return Reply(json.dumps(answer).encode())
        r = Reply(script[offset:offset + 20])  # Verbindung reißt immer nach 20 Byte ab: dort weiterladen
        r.headers, r.status = {"Content-Length": str(len(script) - offset)}, 206 if offset else 200
        return r
    folder = os.path.join(tmp, "programm")
    os.makedirs(folder)
    exe = os.path.join(folder, "MHSFileManager")
    try:
        U._open = fake_open
        rel = U.latest()
        no_info = True  # ältere Releases ohne update.json: API, mit verständlicher Meldung beim Limit
        try:
            U.latest()
            raise AssertionError("kein Fehler")
        except U.UpdateError as e:
            assert "VPN" in str(e) and "403" in str(e), e
        limited = False
        assert U.latest().assets == rel.assets
        assert rel.version == "99.0" and U.asset_name(rel) is None  # aus dem Quellcode: nur Download-Seite
        if sys.platform.startswith("linux"):
            with open(exe, "w") as f:
                f.write("alt")
            os.chmod(exe, 0o755)
            sys.executable, sys.frozen = exe, True
            assert U.asset_name(rel) == U.LINUX_ASSET
            # falsche Prüfsumme, Abbruch, falsche Version: alte Datei bleibt, nichts bleibt liegen
            bad = U.Release("99.0", "", {U.LINUX_ASSET: ("https://example.com/x", "0" * 64)})
            for action, error in ((lambda: U.download(bad, U.LINUX_ASSET), U.UpdateError),
                                  (lambda: U.download(rel, U.LINUX_ASSET, cancelled=lambda: True), U.Cancelled),
                                  (lambda: U.replace_program(U.download(rel, U.LINUX_ASSET), "98.0"), U.UpdateError)):
                try:
                    action()
                    raise AssertionError("kein Fehler")
                except error:
                    pass
                assert os.listdir(folder) == ["MHSFileManager"] and open(exe).read() == "alt"
            U.replace_program(U.download(rel, U.LINUX_ASSET), "99.0")
            assert open(exe, "rb").read() == script and os.access(exe, os.X_OK)
            assert os.listdir(folder) == ["MHSFileManager"]
            del sys.frozen
            sys.executable = old_exe
        # Fenster: Hinweis beim Start, nach „überspringen“ nicht mehr – von Hand aber schon
        w = MainWindow([tmp])
        w.show()

        def search(manual):
            w.updater.check(manual)
            for _i in range(50):
                wait(50)
                if not w.updater.busy:
                    break
            return w.updater.dialog
        box = search(False)
        assert isinstance(box, QMessageBox) and "99.0" in box.text()
        next(b for b in box.buttons() if b.text() == "Diese Version überspringen").click()
        wait(100)
        assert w.settings.value("update_skip") == "99.0"
        assert search(False) is None
        box = search(True)
        assert box
        box.close()
        U._open = lambda url, offset=0: (_ for _ in ()).throw(OSError("kein Netz"))
        assert search(False) is None  # offline: still
        w.settings.remove("update_skip")
        w.close()
        w.deleteLater()
        wait(100)
    finally:
        U._open, sys.executable = old_open, old_exe
        if hasattr(sys, "frozen"):
            del sys.frozen


@check("Archive: erstellen, auflisten, entpacken, ändern")
def _archives():
    from mhsfm import archive as A
    src = os.path.join(tmp, "src")
    os.makedirs(os.path.join(src, "unter ordner"))
    with open(os.path.join(src, "a.txt"), "w", encoding="utf-8") as f:
        f.write("äöü " * 10000)
    with open(os.path.join(src, "unter ordner", "b.bin"), "wb") as f:
        f.write(os.urandom(50000))
    print("      7z:", A.seven_zip())
    for fmt, _t, ext in A.create_formats():
        for level in [lv[0] for lv in A.levels(fmt)] or ["normal"]:
            p = os.path.join(tmp, f"t-{level}{ext}")
            A.create(p, fmt, [src], level=level)
            out = os.path.join(tmp, "x")
            shutil.rmtree(out, ignore_errors=True)
            A.extract(p, out)
            with open(os.path.join(out, "src", "a.txt"), encoding="utf-8") as f:
                assert f.read() == "äöü " * 10000, p
            assert os.path.getsize(os.path.join(out, "src", "unter ordner", "b.bin")) == 50000, p
            if A.writable(p):
                A.add(p, [os.path.join(src, "a.txt")], "src/unter ordner")
                A.rename(p, "src/unter ordner/a.txt", "src/neu.txt")
                A.delete(p, ["src/a.txt"])
                names = {e.name for e in A.list_entries(p)[0]}
                assert "src/neu.txt" in names and "src/a.txt" not in names, (p, names)
    for fmt in ("zip", "7z"):
        if not A.can_encrypt(fmt):
            print(f"      (Verschlüsselung {fmt} übersprungen: kein 7z)")
            continue
        p = os.path.join(tmp, "enc." + fmt)
        A.create(p, fmt, [src], password="geheim")
        try:
            A.extract(p, os.path.join(tmp, "y"), password="falsch")
            raise AssertionError("mit falschem Passwort entpackt")
        except A.NeedPassword:
            pass
        A.extract(p, os.path.join(tmp, "y-" + fmt), password="geheim")
        A.add(p, [os.path.join(src, "a.txt")], "src/unter ordner", password="geheim")


@check("Archiv mit unter Windows unzulässigen Namen")
def _bad_names():
    import zipfile
    from mhsfm import archive as A
    p = os.path.join(tmp, "bad.zip")
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("frage?/datei:1.txt", "x")
    out = os.path.join(tmp, "bad")
    A.extract(p, out)
    expect = os.path.join(out, "frage_", "datei_1.txt") if IS_WIN else os.path.join(out, "frage?", "datei:1.txt")
    assert os.path.isfile(expect), os.listdir(out)


@check("Startmenü-Eintrag anlegen und entfernen")
def _menu_entry():
    from mhsfm import desktop_entry as D
    # in den Testordner umleiten, nicht ins echte Startmenü – auch XDG_CONFIG_HOME: dort steht in
    # mimeapps.list der Standard-Dateimanager, den uninstall() sonst zurücksetzen würde
    for var in ("APPDATA", "LOCALAPPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME"):
        os.environ[var] = os.path.join(tmp, "menu", var)
        os.makedirs(os.environ[var], exist_ok=True)
    real_mimeapps = os.path.expanduser("~/.config/mimeapps.list")
    before = os.path.getmtime(real_mimeapps) if os.path.exists(real_mimeapps) else None
    path = D.install()
    print("      " + path + "\n      startet: " + D.describe())
    assert os.path.isfile(path) and D.installed()
    if IS_WIN:
        import subprocess
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            f"(New-Object -ComObject WScript.Shell).CreateShortcut('{path}').TargetPath"],
                           capture_output=True, text=True)
        assert r.stdout.strip().lower().endswith(("python.exe", "pythonw.exe")), r.stdout
    else:
        with open(path, encoding="utf-8") as f:
            assert "Exec=" in f.read()
    if not IS_WIN:  # Standard-Dateimanager setzen und zurücksetzen – nur im Testordner
        D.set_default()
        assert D.is_default()
        D.uninstall()  # stellt den vorherigen Standard wieder her
        assert not D.is_default()
    D.uninstall()
    assert not D.installed()
    if before is not None:
        assert os.path.getmtime(real_mimeapps) == before, "echte mimeapps.list verändert"


@check("Markierte umbenennen: Namen, Konflikte, Tausch")
def _multirename():
    from mhsfm.multirename import conflicts, ext_change, new_names, rename_all
    d = os.path.join(tmp, "mr")
    os.makedirs(d)
    paths = []
    for n in ("b.txt", "a.txt", "Foto10.JPG", "Foto2.jpg"):
        with open(os.path.join(d, n), "w") as f:
            f.write(n)
        paths.append(os.path.join(d, n))
    names = new_names(paths, {"mode": "number", "prefix": "x_", "start": 1, "step": 1, "digits": 2})
    assert names == ["x_01.txt", "x_02.txt", "x_03.JPG", "x_04.jpg"], names
    assert conflicts(paths[:2], ["gleich", "gleich"]) == ["Name kommt mehrfach vor"] * 2
    assert ext_change(paths[2], "x.png") and ext_change(paths[2], "x") and not ext_change(paths[2], "y.jpg")
    assert conflicts(paths[2:], ["neu.jpg", "NEU.jpg"])[0] == ("Name kommt mehrfach vor" if IS_WIN else "")
    if IS_WIN:
        assert conflicts(paths[:1], ["a:b"])[0], "Doppelpunkt unter Windows erlaubt?"
    assert rename_all(paths[:2], ["a.txt", "b.txt"]) == (2, [])  # Tausch
    with open(os.path.join(d, "a.txt")) as f:
        assert f.read() == "b.txt"
    assert rename_all(paths[3:], ["FOTO2.jpg"]) == (1, [])  # nur Schreibweise
    assert "FOTO2.jpg" in os.listdir(d), os.listdir(d)


@check("Sortierung rein lexikalisch (Lucia001 … Lucia2 …), Groß-/Kleinschreibung und Ordner zuerst "
        "einstellbar, Umbenennen merkt sich keine Namen")
def _lexical_sort():
    import mhsfm.app as appmod
    import mhsfm.panel as P
    from mhsfm.multirename import MultiRenameDialog, order_paths
    d = os.path.join(tmp, "lexikalisch")
    os.makedirs(os.path.join(d, "Ordner10"))
    os.makedirs(os.path.join(d, "Ordner9"))
    files = ["Lucia001.png", "Lucia2.png", "Lucia002.png", "Lucia3.png", "Lucia003.png", "Lucia4.png",
             "Lucia004.png", "Lucia005.png", "Lucia5.png", "Lucia6.png", "Lucia006.png", "Lucia007.png",
             "Lucia008.png", "Äpfel.txt", "apfel.txt", "Zebra.txt"]
    for i, n in enumerate(files):
        with open(os.path.join(d, n), "w") as f:
            f.write("x" * (i + 1))
    lucia = ["Lucia001.png", "Lucia002.png", "Lucia003.png", "Lucia004.png", "Lucia005.png", "Lucia006.png",
             "Lucia007.png", "Lucia008.png", "Lucia2.png", "Lucia3.png", "Lucia4.png", "Lucia5.png", "Lucia6.png"]
    # Windows-Art: Groß-/Kleinschreibung egal, Ordner zuerst
    expected = ["Ordner10", "Ordner9", "apfel.txt", "Äpfel.txt"] + lucia + ["Zebra.txt"]
    w = appmod.MainWindow([d, d])
    try:
        p = w.panels[0]

        def names():
            m, root = p.model, p.view.rootIndex()
            return [m.data(m.index(r, 0, root)) for r in range(m.rowCount(root))]

        def sort(col, order=Qt.AscendingOrder):
            p.tree_view.sortByColumn(col, order)
            wait(100)
            return names()
        for _ in range(50):
            wait(100)
            if len(names()) == len(expected):
                break
        w.set_sort_options(False, True)
        assert sort(0) == expected, names()
        # absteigend: Ordner bleiben vorn
        assert sort(0, Qt.DescendingOrder) == ["Ordner9", "Ordner10"] + expected[2:][::-1], names()
        sized = sort(1)  # nach Größe, bei gleicher Größe nach Namen
        assert sized[:2] == ["Ordner10", "Ordner9"] and sized[2:5] == ["Lucia001.png", "Lucia2.png", "Lucia002.png"], sized
        assert sort(1, Qt.DescendingOrder)[:3] == ["Ordner9", "Ordner10", "Zebra.txt"], names()
        assert sort(0) == expected, names()
        # neue Datei landet an der richtigen Stelle
        with open(os.path.join(d, "Lucia0010.png"), "w"):
            pass
        for _ in range(50):
            wait(100)
            if "Lucia0010.png" in names():
                break
        assert names()[names().index("Lucia001.png") + 1] == "Lucia0010.png", names()
        os.remove(os.path.join(d, "Lucia0010.png"))
        for _ in range(50):
            wait(100)
            if "Lucia0010.png" not in names():
                break
        # Linux-Art: Groß-/Kleinschreibung beachten (wie ls), Ordner gemischt
        w.set_sort_options(True, False)
        mixed = ["Äpfel.txt"] + lucia + ["Ordner10", "Ordner9", "Zebra.txt", "apfel.txt"]
        assert names() == mixed, names()  # Einstellung wirkt sofort
        assert sort(0, Qt.DescendingOrder) == mixed[::-1], names()
        assert sort(0) == mixed, names()
        w.set_sort_options(False, False)
        assert names() == ["apfel.txt", "Äpfel.txt"] + lucia + ["Ordner10", "Ordner9", "Zebra.txt"], names()
        assert w.tree.fs.lessThan is not None  # Baum sortiert über denselben FileProxy
        w.set_sort_options(False, True)
    finally:
        w.close()
        w.deleteLater()
        wait(100)
    paths = [os.path.join(d, n) for n in files if n.startswith("Lucia")]
    assert [os.path.basename(x) for x in order_paths(paths, "name")] == lucia
    assert [os.path.basename(x) for x in order_paths([os.path.join(d, "Zebra.txt"), os.path.join(d, "apfel.txt")],
                                                     "name")] == ["apfel.txt", "Zebra.txt"]
    P.set_sort_options(True, False)
    assert [os.path.basename(x) for x in order_paths([os.path.join(d, "apfel.txt"), os.path.join(d, "Zebra.txt")],
                                                     "name")] == ["Zebra.txt", "apfel.txt"]
    P.set_sort_options(not P.IS_WIN, True)
    for k in ("sort_case", "dirs_first"):
        _app.QSettings(appmod.APP_NAME, appmod.APP_NAME).remove(k)
    s = _app.QSettings(appmod.APP_NAME, appmod.APP_NAME)
    s.setValue("multirename/prefix", "Alt_")
    dlg = MultiRenameDialog(paths, s)
    assert dlg.prefix.text() == "" and s.value("multirename/prefix") is None
    dlg.prefix.setText("Lucia_")
    dlg.digits.setValue(4)
    dlg._save_settings()
    dlg.deleteLater()
    dlg = MultiRenameDialog(paths, s)
    assert dlg.prefix.text() == "" and dlg.digits.value() == 4, (dlg.prefix.text(), dlg.digits.value())
    dlg.deleteLater()


@check("Beschreibungen: Attribut/Datenstrom, descript.ion, Kopieren, Umbenennen")
def _descriptions():
    from mhsfm import descriptions as D
    from mhsfm.fileops import FileOpWorker
    d = os.path.join(tmp, "desc")
    os.makedirs(os.path.join(d, "ziel"))
    a, b = os.path.join(d, "a.txt"), os.path.join(d, "mit leer.txt")
    for p in (a, b):
        with open(p, "w") as f:
            f.write("x")
    where = D.put(a, "Version 2.1  Entwurf")
    print(f"      am Objekt gespeichert als: {where}")
    assert D.get(a) == "Version 2.1 Entwurf"
    assert D.put(b, "über descript.ion", how="descript") == "descript" and D.get(b) == "über descript.ion"
    w = FileOpWorker("copy", [(a, os.path.join(d, "ziel", "a.txt")), (b, os.path.join(d, "ziel", "b.txt"))])
    w.run()
    assert not w.errors, w.errors
    assert D.get(os.path.join(d, "ziel", "a.txt")) == "Version 2.1 Entwurf"
    assert D.get(os.path.join(d, "ziel", "b.txt")) == "über descript.ion"
    c = os.path.join(d, "c.txt")
    os.rename(b, c)
    D.renamed([(b, c)])
    assert D.get(c) == "über descript.ion"
    assert D.put(c, "") == "" and D.put(a, "") == "" and not D.get(a)
    assert not os.path.exists(os.path.join(d, "descript.ion"))


@check("Duplizieren: Kopie im selben Ordner, danach markiert")
def _duplicate():
    from PySide6.QtCore import QItemSelectionModel
    from mhsfm.app import MainWindow
    d = os.path.join(tmp, "dup")
    os.makedirs(os.path.join(d, "ordner"))
    for n in ("a.txt", "a (Kopie).txt", os.path.join("ordner", "inhalt.txt")):
        with open(os.path.join(d, n), "w") as f:
            f.write(n)
    w = MainWindow([d])
    w.show()
    wait(500)
    p = w.panels[0]
    p.view.setFocus()
    for n in ("a.txt", "ordner"):
        p.view.selectionModel().select(p.model.index(os.path.join(d, n)),
                                       QItemSelectionModel.Select | QItemSelectionModel.Rows)
    w.a_duplicate.trigger()
    for _ in range(50):
        if not w.ops:
            break
        wait(100)
    wait(800)
    names = sorted(os.listdir(d))
    print("      ", names)
    assert names == ["a (Kopie 2).txt", "a (Kopie).txt", "a.txt", "ordner", "ordner (Kopie)"], names
    assert os.path.exists(os.path.join(d, "ordner (Kopie)", "inhalt.txt"))
    sel = sorted(os.path.basename(x) for x in p.selected_paths())
    assert sel == ["a (Kopie 2).txt", "ordner (Kopie)"], (sel, p.path, d, p.selected_paths())
    # ohne Markierung: der Eintrag unter dem Cursor
    p.view.clearSelection()
    p.view.selectionModel().setCurrentIndex(p.model.index(os.path.join(d, "a.txt")), QItemSelectionModel.NoUpdate)
    w.duplicate()
    for _ in range(50):
        if not w.ops:
            break
        wait(100)
    assert os.path.exists(os.path.join(d, "a (Kopie 3).txt"))
    w.close()
    w.deleteLater()
    wait(100)


@check("Verlauf: Standard ein, .nohistory nimmt Ordner aus")
def _nohistory():
    from PySide6.QtCore import QSettings
    from mhsfm.history import History
    s = QSettings(os.path.join(tmp, "hist.ini"), QSettings.IniFormat)
    h = History(s)
    assert h.enabled, "Verlauf ist nicht standardmäßig an"
    d = os.path.join(tmp, "hist")
    priv = os.path.join(d, "privat")
    sub = os.path.join(priv, "unter", "tief")
    os.makedirs(sub)
    h.add_dir(d)
    h.add_dir(sub)
    assert h.dirs[:2] == [sub, d], h.dirs
    open(os.path.join(priv, ".nohistory"), "w").close()
    h.add_dir(priv)
    h.add_file(os.path.join(sub, "geheim.txt"))
    h.add_dir(sub)  # früher gemerkt: verschwindet
    assert h.dirs == [d], h.dirs
    assert h.files == [], h.files
    h.add_file(os.path.join(d, "normal.txt"))
    assert h.files == [os.path.join(d, "normal.txt")]


@check("Dateityp aus dem Inhalt, Warnung bei falscher Endung")
def _filetype():
    import zipfile
    from mhsfm import filetype as F
    from mhsfm.app import MainWindow
    import mhsfm.app as appmod
    d = os.path.join(tmp, "typ")
    os.makedirs(d)
    files = {"rechnung.pdf": b"MZ\x90\x00\x03\x00\x00\x00", "bild.txt": b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR",
             "echt.pdf": b"%PDF-1.4\n", "daten.csv": b"a,b\n1,2\n", "ohne": b"%PDF-1.4\n",
             # Text darf jede Endung haben – außer einer, die ein Binärformat vorspiegelt
             "notiz.meinformat": b"hallo\nwelt\n", "einstellung.bak": b"a=1\nb=2\n", "text.jpg": b"hallo\nwelt\n"}
    for n, data in files.items():
        with open(os.path.join(d, n), "wb") as f:
            f.write(data)
    with zipfile.ZipFile(os.path.join(d, "brief.docx"), "w") as z:
        z.writestr("[Content_Types].xml", "<x/>")
        z.writestr("word/document.xml", "<x/>")
    t = {n: F.detect(os.path.join(d, n)) for n in list(files) + ["brief.docx"]}
    for n, ft in t.items():
        print(f"      {n:14} {ft.source:9} {ft.label(os.path.join(d, n))}")
    exe = t["rechnung.pdf"].mime  # Linux: application/x-ms-dos-executable, Windows-Qt: application/x-msdownload
    assert t["rechnung.pdf"].mismatch and {exe.name(), *exe.aliases()} & {
        "application/x-ms-dos-executable", "application/x-msdownload"}, exe.name()
    assert t["bild.txt"].mismatch and t["bild.txt"].mime.name() == "image/png"
    assert not t["echt.pdf"].mismatch and t["echt.pdf"].mime.name() == "application/pdf"
    assert t["ohne"].mime.name() == "application/pdf"  # ohne Endung: Inhalt
    assert not t["daten.csv"].mismatch and t["daten.csv"].source == "refined"
    assert not t["notiz.meinformat"].mismatch and not t["einstellung.bak"].mismatch
    assert t["text.jpg"].mismatch and t["text.jpg"].mime.inherits("text/plain")
    assert not t["brief.docx"].mismatch and "wordprocessing" in t["brief.docx"].mime.name()
    # deutsche Bezeichnungen auch unter Windows (dort mit der Ersatzliste)
    assert t["echt.pdf"].comment() == "PDF-Dokument", t["echt.pdf"].comment()
    assert t["bild.txt"].comment() == "PNG-Bild", t["bild.txt"].comment()
    # Öffnen fragt nach und öffnet bei „Abbrechen“ nichts
    w = MainWindow([d])
    asked, opened = [], []
    orig, orig_open = appmod.run_modal, appmod.open_default
    appmod.run_modal = lambda dlg, *a: asked.append(dlg.text()) or 0
    appmod.open_default = lambda p: opened.append(p) or True
    try:
        w.open_file(os.path.join(d, "rechnung.pdf"))
        assert asked and "Schadsoftware" in asked[0] and not opened, (asked, opened)
        w.open_file(os.path.join(d, "echt.pdf"))
        assert len(asked) == 1 and opened == [os.path.join(d, "echt.pdf")], (asked, opened)
    finally:
        appmod.run_modal, appmod.open_default = orig, orig_open
        w.close()
        w.deleteLater()


@check("Umbenennen ohne automatische Neuanzeige, auch in versteckt")
def _rename_hidden():
    from PySide6.QtWidgets import QInputDialog
    import mhsfm.app as appmod
    d = os.path.join(tmp, "renhid")
    os.makedirs(d)
    for n in ("A.dsl", "B.dsl", "C.dsl"):
        with open(os.path.join(d, n), "w") as f:
            f.write("inhalt")
    w = appmod.MainWindow([d])
    w.show()
    w.set_auto_refresh(False)
    wait(500)
    p = w.panels[0]
    p.view.setFocus()

    def names():
        r = p.view.rootIndex()
        return sorted(p.model.fileName(p.model.index(i, 0, r)) for i in range(p.model.rowCount(r)))

    def rename(src, new):
        p.view.setCurrentIndex(p.model.index(os.path.join(d, src)))
        orig = appmod.run_modal
        appmod.run_modal = lambda dlg, *a: (dlg.setTextValue(new), 1)[1] if isinstance(dlg, QInputDialog) \
            else orig(dlg, *a)
        try:
            w.rename()
        finally:
            appmod.run_modal = orig
        wait(1200)

    rename("A.dsl", "neu.dsl")
    assert names() == ["B.dsl", "C.dsl", "neu.dsl"], names()
    assert os.path.basename(p.current_path() or "") == "neu.dsl", p.current_path()
    rename("B.dsl", ".nohistory")
    if IS_WIN:  # Windows: Punkt am Anfang macht nicht versteckt (nur das Attribut), also normal sichtbar
        assert names() == [".nohistory", "C.dsl", "neu.dsl"], names()
    else:
        assert names() == ["C.dsl", "neu.dsl"], names()  # versteckt bleibt versteckt
        p.set_path(tmp)
        wait(300)
        p.set_path(d)
        wait(800)
        assert ".nohistory" not in names(), names()
    # F2 je nach Auswahl: mehrere markiert → „Markierte umbenennen“, einer markiert → dieser (auch wenn der
    # Cursor im Markierungsmodus woanders steht)
    from PySide6.QtCore import QItemSelectionModel
    from mhsfm.multirename import MultiRenameDialog
    sm = p.view.selectionModel()
    i_c, i_n = p.model.index(os.path.join(d, "C.dsl")), p.model.index(os.path.join(d, "neu.dsl"))
    seen = []
    orig = appmod.run_modal
    appmod.run_modal = lambda dlg, *a: seen.append(dlg) and 0
    try:
        sm.select(i_c, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
        sm.select(i_n, QItemSelectionModel.Select | QItemSelectionModel.Rows)
        w.a_rename.trigger()
        assert len(seen) == 1 and isinstance(seen[0], MultiRenameDialog), seen
        assert sorted(os.path.basename(x) for x in seen[0].paths) == ["C.dsl", "neu.dsl"]
        sm.select(i_n, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
        sm.setCurrentIndex(i_c, QItemSelectionModel.NoUpdate)
        w.a_rename.trigger()
        assert isinstance(seen[1], QInputDialog) and seen[1].textValue() == "neu.dsl", seen[1:]
    finally:
        appmod.run_modal = orig
    assert not [a for a in w.findChildren(type(w.a_rename)) if a.text().startswith("Markierte umbenennen")]
    w.set_auto_refresh(True)
    w.close()
    w.deleteLater()
    wait(100)


@check("Verlauf-Menü: Verzeichnis ausnehmen / wieder aufnehmen")
def _exclude_menu():
    import mhsfm.app as appmod
    d = os.path.join(tmp, "ausnehmen")
    sub = os.path.join(d, "unter")
    os.makedirs(sub)
    w = appmod.MainWindow([d])
    w.show()
    wait(400)
    w.history.add_dir(sub)

    def entries():
        w._fill_history_menu()
        return [a.text() for a in w.hist_menu.actions() if a.text()]

    assert "Dieses Verzeichnis ausnehmen" in entries(), entries()
    next(a for a in w.hist_menu.actions() if a.text() == "Dieses Verzeichnis ausnehmen").trigger()
    marker = os.path.join(d, ".nohistory")
    assert os.path.isfile(marker) and os.path.getsize(marker) == 0
    assert not any(p.startswith(d) for p in w.history.dirs), w.history.dirs  # alte Einträge weg
    assert "Dieses Verzeichnis wieder aufnehmen" in entries(), entries()
    w.panels[0].set_path(sub)
    wait(300)
    assert any(t.startswith("Ausgenommen über") for t in entries()), entries()
    w.panels[0].set_path(d)
    wait(300)
    assert "Dieses Verzeichnis wieder aufnehmen" in entries(), entries()
    next(a for a in w.hist_menu.actions() if a.text() == "Dieses Verzeichnis wieder aufnehmen").trigger()
    assert not os.path.exists(marker)
    assert "Dieses Verzeichnis ausnehmen" in entries(), entries()
    w.close()
    w.deleteLater()
    wait(100)


@check("Anordnung, Verzeichnispaare, zuletzt angezeigte Verzeichnisse")
def _layout_pairs():
    import mhsfm.app as appmod
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QInputDialog
    a, b = os.path.join(tmp, "paar-a"), os.path.join(tmp, "paar-b")
    os.makedirs(a)
    os.makedirs(b)
    w = appmod.MainWindow([a, b])
    w.show()
    wait(300)
    assert w.panel_split.orientation() == Qt.Horizontal and not w.a_vertical.isChecked()
    w.a_vertical.trigger()
    assert w.a_vertical.isChecked()
    assert w.panel_split.orientation() == Qt.Vertical
    old = QInputDialog.getText
    QInputDialog.getText = staticmethod(lambda *x, **k: ("Mein Paar", True))
    try:
        w.add_pair()
    finally:
        QInputDialog.getText = old
    assert w.pairs() == [{"name": "Mein Paar", "left": appmod.clean(a), "right": appmod.clean(b)}], w.pairs()
    w._fill_bm_menu()
    pm = next(x.menu() for x in w.bm_menu.actions() if x.text() == "Verzeichnispaare")
    entry = next(x for x in pm.actions() if x.text() == "Mein Paar")
    w.panels[0].set_path(tmp)
    w.panels[1].set_path(tmp)
    entry.trigger()
    assert appmod.same_dir(w.panels[0].path, a) and appmod.same_dir(w.panels[1].path, b)
    # Strg+D bietet die Paare unter den Favoriten an, mit a…z wählbar
    shown = []
    orig = appmod.run_modal
    appmod.run_modal = lambda m, *x: shown.extend(act.text() for act in m.actions()) or 0
    try:
        w.show_bookmark_popup()
    finally:
        appmod.run_modal = orig
    assert "&a  Mein Paar" in shown, shown
    w.panels[0].set_path(tmp)
    w.settings.setValue("restore_dirs", True)
    w.close()
    w.deleteLater()
    wait(100)
    w = appmod.MainWindow()  # ohne Startpfade: zuletzt angezeigte Verzeichnisse, Anordnung gemerkt
    w.show()
    wait(300)
    assert w.panel_split.orientation() == Qt.Vertical and w.a_vertical.isChecked()
    assert appmod.same_dir(w.panels[0].path, tmp) and appmod.same_dir(w.panels[1].path, b)
    # unter .nohistory (hier geerbt vom Ordner darüber): nicht speichern, beim Start ~ zeigen
    priv = os.path.join(tmp, "privat-start")
    sub = os.path.join(priv, "unter")
    os.makedirs(sub)
    open(os.path.join(priv, ".nohistory"), "w").close()
    w.panels[1].set_path(sub)
    w.close()
    w.deleteLater()
    wait(100)
    assert w.settings.value("panel1") == "", "Pfad unter .nohistory nicht in den Einstellungen"
    w.settings.setValue("panel0", priv)  # z.B. von einer älteren Version gespeichert, .nohistory im Ordner selbst
    w = appmod.MainWindow()
    w.show()
    wait(300)
    home = os.path.expanduser("~")
    assert appmod.same_dir(w.panels[0].path, home) and appmod.same_dir(w.panels[1].path, home), \
        [p.path for p in w.panels]
    w.set_panels_vertical(False)
    w.settings.setValue("restore_dirs", False)
    w.close()
    w.deleteLater()
    wait(100)


@check("Darstellungen, Pfad anklicken, Schrift")
def _view_modes():
    import mhsfm.app as appmod
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QFont, QMouseEvent
    base = os.path.join(tmp, "darstellung")
    deep = os.path.join(base, "unter ordner", "tief")
    os.makedirs(deep)
    for i in range(30):
        with open(os.path.join(base, f"datei{i}.txt"), "w") as f:
            f.write("x" * i)
    w = appmod.MainWindow([base, deep])
    w.show()
    wait(400)
    p = w.panels[0]
    for mode in ("brief", "tiles", "long", "full"):
        w.set_view_mode(mode)
        wait(150)
        assert p.view_mode == mode and (p.view is p.list_view) == (mode in ("brief", "tiles"))
        assert w.mode_actions[mode].isChecked()
        p.view.setFocus()
        w.a_sel_all.trigger()
        assert len(p.selected_paths()) == 31, (mode, len(p.selected_paths()))
        p.view.clearSelection()
    w.set_view_mode("brief")
    assert w.settings.value("view_mode0") == "brief"
    # Pfad anklicken: im rechten Fenster auf „darstellung“
    q = w.panels[1]
    crumbs = q.bar.label
    r = next(r for r, t, _target, _sep in crumbs._pieces if t == "darstellung")
    pos = QPointF(r.center())
    QApplication.sendEvent(crumbs, QMouseEvent(QEvent.MouseButtonPress, pos, crumbs.mapToGlobal(pos), Qt.LeftButton,
                                               Qt.LeftButton, Qt.NoModifier))
    wait(300)
    assert appmod.same_dir(q.path, base), q.path
    assert w.active is q and q.bar.currentWidget() is not q.bar.edit
    pos = QPointF(crumbs.width() - 3, crumbs.height() / 2)  # hinter den Pfad: bearbeiten
    QApplication.sendEvent(crumbs, QMouseEvent(QEvent.MouseButtonPress, pos, crumbs.mapToGlobal(pos), Qt.LeftButton,
                                               Qt.LeftButton, Qt.NoModifier))
    assert q.bar.currentWidget() is q.bar.edit
    q.bar._cancel()
    # Zurück/Vor-Knöpfe an der Ansicht, Tauschen
    q.set_path(deep)
    assert q.back_btn.isEnabled() and not q.fwd_btn.isEnabled() and w.a_back.isEnabled()
    q.back_btn.click()
    assert appmod.same_dir(q.path, base) and q.fwd_btn.isEnabled() and w.a_fwd.isEnabled()
    assert "tief" in q.fwd_btn.toolTip(), q.fwd_btn.toolTip()
    q.fwd_btn.click()
    assert appmod.same_dir(q.path, deep)
    left = p.path
    w.a_swap.trigger()
    assert appmod.same_dir(p.path, deep) and appmod.same_dir(q.path, left)
    w.settings.setValue("list_font", QFont("Serif", 15).toString())
    w.settings.setValue("icon_size", 32)
    w.apply_look()
    assert p.tree_view.font().pointSize() == 15 and p.tree_view.iconSize().width() == 32
    w.settings.setValue("list_font", "")
    w.settings.setValue("icon_size", 16)
    w.close()
    w.deleteLater()
    wait(100)
    w = appmod.MainWindow([base, deep])  # Darstellung je Ansicht gemerkt
    w.show()
    wait(200)
    assert w.panels[0].view_mode == "brief" and w.panels[1].view_mode == "full"
    w.set_view_mode("full", w.panels[0])
    w.close()
    w.deleteLater()
    wait(100)


@check("Viewer: blättern in Anzeigereihenfolge, nur durch markierte")
def _viewer_step():
    import mhsfm.app as appmod
    from PySide6.QtCore import QItemSelectionModel
    from mhsfm.viewer import Viewer
    d = os.path.join(tmp, "viewer")
    os.makedirs(os.path.join(d, "ordner"))
    for n in ("a.txt", "b.txt", "c.txt", "d.txt", "e.txt"):
        with open(os.path.join(d, n), "w") as f:
            f.write(n)
    w = appmod.MainWindow([d])
    w.show()
    wait(400)
    p = w.panels[0]
    p.tree_view.sortByColumn(0, appmod.Qt.DescendingOrder)  # e … a
    wait(200)
    files = p.displayed_files()
    assert [os.path.basename(f) for f in files] == ["e.txt", "d.txt", "c.txt", "b.txt", "a.txt"], files
    v = Viewer(files[0], w, files=files)
    keys = {k.toString() for k in v.a_next.shortcuts()} | {k.toString() for k in v.a_prev.shortcuts()}
    assert {"Right", "Down", "Space", "Left", "Up", "Backspace"} <= keys, keys
    v.step(1)
    assert v.path == files[1], v.path
    v.step(-1)
    v.step(-1)  # am Anfang bleibt er stehen
    assert v.path == files[0] and not v.a_prev.isEnabled()
    v.close()
    sm = p.view.selectionModel()
    for n in ("e.txt", "c.txt", "a.txt"):
        sm.select(p.model.index(os.path.join(d, n)), QItemSelectionModel.Select | QItemSelectionModel.Rows)
    marked = p.marked_files()
    v = Viewer(files[1], w, files=files, marked=marked)  # d.txt ist nicht markiert
    v.step(1)
    assert os.path.basename(v.path) == "c.txt", v.path
    v.step(1)
    assert os.path.basename(v.path) == "a.txt" and not v.a_next.isEnabled()
    v.step(-1)
    v.step(-1)
    assert os.path.basename(v.path) == "e.txt", v.path
    assert v.pos_label.text() == "1 / 3 markierte Dateien", v.pos_label.text()
    v.close()
    # F3 bei einer markierten Datei, Cursor auf einem Ordner bzw. einer anderen Datei: die markierte
    shown = []
    orig = appmod.Viewer
    appmod.Viewer = lambda path, *a, **k: type("V", (), {"show": lambda self: shown.append(path)})()
    try:
        for cur in ("ordner", "d.txt"):
            p.view.clearSelection()
            sm.select(p.model.index(os.path.join(d, "b.txt")), QItemSelectionModel.Select | QItemSelectionModel.Rows)
            sm.setCurrentIndex(p.model.index(os.path.join(d, cur)), QItemSelectionModel.NoUpdate)
            w.view_selected()
            assert shown and os.path.basename(shown[-1]) == "b.txt", (cur, shown)
    finally:
        appmod.Viewer = orig
    p.tree_view.sortByColumn(0, appmod.Qt.AscendingOrder)
    w.close()
    w.deleteLater()
    wait(100)


@check("Ziel existiert: Rückfrage mit Vorschau, ersetzen/umbenennen/überspringen/zusammenführen")
def _conflicts():
    import mhsfm.app as appmod
    from PySide6.QtGui import QColor, QImage
    from mhsfm import conflict
    src, dst = os.path.join(tmp, "konflikt-q"), os.path.join(tmp, "konflikt-z")
    for d in (src, dst):
        os.makedirs(os.path.join(d, "ordner"))
    for d, color, w in ((dst, "red", 80), (src, "blue", 120)):
        img = QImage(w, 60, QImage.Format_RGB32)
        img.fill(QColor(color))
        assert img.save(os.path.join(d, "foto.png"))
    for d, t in ((src, "neu"), (dst, "alt")):
        for n in ("a.txt", "b.txt", os.path.join("ordner", "x.txt")):
            with open(os.path.join(d, n), "w") as f:
                f.write(t)
    with open(os.path.join(src, "ordner", "nur_neu.txt"), "w") as f:
        f.write("n")
    pix, dims = conflict.preview(os.path.join(src, "foto.png"))
    assert not pix.isNull() and dims == "120 × 60 Pixel", dims
    dlg = conflict.ConflictDialog(os.path.join(src, "foto.png"), os.path.join(dst, "foto.png"), "copy", 2)
    assert conflict.REPLACE in dlg.buttons and dlg.buttons[conflict.SKIP].isDefault()
    dlg.deleteLater()
    w = appmod.MainWindow([src, dst])
    answers = {"foto.png": conflict.REPLACE, "a.txt": conflict.RENAME, "b.txt": conflict.SKIP,
               "ordner": conflict.MERGE_KEEP}
    asked = []
    orig, orig_entry = appmod.ask_conflict, appmod.remote.entry_for
    from mhsfm.fileops import is_inside
    appmod.ask_conflict = lambda s, t, op, left, parent: (asked.append(os.path.basename(t))
                                                          or (answers[os.path.basename(t)], False))
    try:
        w.run_op("copy", [os.path.join(src, n) for n in ("foto.png", "a.txt", "b.txt", "ordner")], dst)
        for _ in range(50):
            wait(100)
            if not w.ops:
                break
        assert sorted(asked) == sorted(answers), asked

        def read(p):
            with open(os.path.join(dst, p)) as f:
                return f.read()
        assert QImage(os.path.join(dst, "foto.png")).width() == 120
        assert read("a.txt") == "alt" and read("a (2).txt") == "neu" and read("b.txt") == "alt"
        assert read(os.path.join("ordner", "x.txt")) == "alt"
        assert os.path.isfile(os.path.join(dst, "ordner", "nur_neu.txt"))
        # Abbrechen: gar nichts kopieren
        appmod.ask_conflict = lambda *a: (conflict.CANCEL, False)
        with open(os.path.join(src, "c.txt"), "w") as f:
            f.write("c")
        w.run_op("copy", [os.path.join(src, "c.txt"), os.path.join(src, "a.txt")], dst)
        wait(300)
        assert not os.path.exists(os.path.join(dst, "c.txt"))

        # „Hierher kopieren (nur neue und geänderte)“: ohne Konfliktdialog, auch in alte, unveränderte
        # Unterordner hineinschauen
        old, mid, new = 1_000_000_000, 1_500_000_000, 1_700_000_000
        def put(root, rel, text, t):
            p = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.write(text)
            os.utime(p, (t, t))
        for root, files in ((src, {"sync/alt/tief/neu.txt": ("neu", old),          # fehlt im Ziel
                                   "sync/alt/geaendert.txt": ("neu", new),         # Quelle neuer
                                   "sync/alt/gleich.txt": ("gleich", mid),         # unverändert
                                   "sync/alt/aelter.txt": ("quelle", old),         # Quelle älter, anders
                                   "sync/hochgeladen.txt": ("seite", old),         # früher hochgeladen
                                   "sync/server.txt": ("lokal", old),              # auf dem Server geändert
                                   "sync/groesse.txt": ("andere Größe", mid)}),     # gleiche Zeit, andere Größe
                            (dst, {"sync/alt/geaendert.txt": ("alt", mid),
                                   "sync/alt/gleich.txt": ("gleich", mid),
                                   "sync/alt/aelter.txt": ("ziel", new),
                                   "sync/hochgeladen.txt": ("seite", new),  # Ziel jünger, gleich: nicht fragen
                                   "sync/server.txt": ("fremd", new),       # jünger, gleich groß, anders: fragen
                                   "sync/groesse.txt": ("klein", mid)})):
            for rel, (text, t) in files.items():
                put(root, rel, text, t)
            for d in ("sync/alt/tief", "sync/alt", "sync"):  # Ordner selbst alt: Datum sagt nichts
                if os.path.isdir(os.path.join(root, d)):
                    os.utime(os.path.join(root, d), (old, old))
        from mhsfm.fileops import older_sources
        assert sorted(older_sources(os.path.join(src, "sync"), os.path.join(dst, "sync"))) == sorted(
            (os.path.join(src, "sync", *n), os.path.join(dst, "sync", *n)) for n in (("alt", "aelter.txt"),
                                                                                    ("server.txt",)))
        appmod.ask_conflict = lambda *a: (_ for _ in ()).throw(AssertionError("kein Konfliktdialog erwartet"))
        older_asked = []
        orig_older = conflict.ask_older
        conflict.ask_older = lambda pairs, dest, settings, parent: older_asked.append(len(pairs)) or []
        # Ziel als Netzlaufwerk ausgeben: dann wird jede Datei im Ausgabebereich protokolliert
        appmod.remote.entry_for = lambda p: (dst, "test@server (SFTP)") if is_inside(p, dst) else None
        lines = []
        w.output.text.connect(lambda t: lines.extend(t.split("\n")))
        w.run_op("copy", [os.path.join(src, "sync")], dst, newer=True)
        for _ in range(50):
            wait(100)
            if not w.ops:
                break
        wait(100)
        assert older_asked == [2], older_asked
        log = [ln.split("] ", 1)[1] for ln in lines if "[test@server (SFTP)]" in ln]
        assert log[0].startswith("Kopiere nach "), log
        want = {"hochgeladen: " + os.path.join("sync", "alt", "tief", "neu.txt"),
                "hochgeladen: " + os.path.join("sync", "alt", "geaendert.txt"),
                "hochgeladen: " + os.path.join("sync", "groesse.txt"),
                "übersprungen (nicht neuer): " + os.path.join("sync", "alt", "gleich.txt"),
                "übersprungen (nicht neuer): " + os.path.join("sync", "alt", "aelter.txt"),
                "übersprungen (nicht neuer): " + os.path.join("sync", "hochgeladen.txt"),
                "übersprungen (nicht neuer): " + os.path.join("sync", "server.txt")}
        assert set(log[1:-1]) == want, log
        assert log[-1] == "Fertig: 3 hochgeladen, 4 übersprungen", log
        got = {rel: read(os.path.join("sync", *rel.split("/"))) for rel in
               ("alt/tief/neu.txt", "alt/geaendert.txt", "alt/gleich.txt", "alt/aelter.txt", "groesse.txt")}
        assert got == {"alt/tief/neu.txt": "neu", "alt/geaendert.txt": "neu", "alt/gleich.txt": "gleich",
                       "alt/aelter.txt": "ziel", "groesse.txt": "andere Größe"}, got
        # Nachfrage „Ziel ist neuer“ mit „Durch ältere ersetzen“ beantwortet: dann auch die ältere Datei
        conflict.ask_older = lambda pairs, dest, settings, parent: [d for _s, d in pairs]
        w.run_op("copy", [os.path.join(src, "sync")], dst, newer=True)
        for _ in range(50):
            wait(100)
            if not w.ops:
                break
        assert read(os.path.join("sync", "alt", "aelter.txt")) == "quelle"
        conflict.ask_older = orig_older
        # Rückfrage „Ziel ist neuer“: relativer Pfad, Unterschiede bei Textdateien, Entscheidung je Datei
        pairs = [(os.path.join(src, "a.txt"), os.path.join(dst, "a.txt")),
                 (os.path.join(src, "foto.png"), os.path.join(dst, "foto.png"))]
        dlg = conflict.OlderDialog(pairs, dst, w.settings, w)
        assert dlg.items[0].text(0) == os.sep + "a.txt", dlg.items[0].text(0)
        assert dlg.tree.itemWidget(dlg.items[0], 3) and not dlg.tree.itemWidget(dlg.items[1], 3)
        assert dlg.chosen() == []
        dlg.items[1].setCheckState(0, appmod.Qt.Checked)
        assert dlg.chosen() == [os.path.join(dst, "foto.png")]
        dlg.deleteLater()
    finally:
        appmod.ask_conflict = orig
        appmod.remote.entry_for = orig_entry
        w.close()
        w.deleteLater()
        wait(100)


@check("Programme mit Leerzeichen im Pfad: ohne Anführungszeichen (C:\\Program Files\\…)")
def _cmd_spaces():
    from mhsfm import diff
    from mhsfm.cmdline import split_command
    d = os.path.join(tmp, "Program Files", "Win Merge")
    os.makedirs(d)
    prog = os.path.join(d, "WinMergeU.exe" if IS_WIN else "winmerge")
    with open(prog, "w") as f:
        f.write("#!/bin/sh\nfor a in \"$@\"; do echo \"$a\"; done > \"$(dirname \"$0\")/args.txt\"\n")
    os.chmod(prog, 0o755)
    want = [prog, "/e", "{a}", "{b}"]
    assert split_command(f"{prog} /e {{a}} {{b}}") == want, split_command(f"{prog} /e {{a}} {{b}}")
    assert split_command(f'"{prog}" /e {{a}} {{b}}') == want, split_command(f'"{prog}" /e {{a}} {{b}}')
    assert split_command(prog) == [prog], split_command(prog)
    assert split_command(f"  {prog}  ") == [prog]
    if IS_WIN:  # .exe darf fehlen
        assert split_command(prog[:-4] + " /e") == [prog[:-4], "/e"], split_command(prog[:-4] + " /e")
    assert split_command("diff -u") == ["diff", "-u"]
    assert split_command('notepad "mit leer.txt"') == ["notepad", "mit leer.txt"]
    nope = os.path.join(tmp, "Gibt es nicht", "x.exe")
    assert split_command(f"{nope} -a") == nope.split(" ") + ["-a"]  # unbekannt: wie bisher getrennt
    if IS_WIN:
        return
    # echter Aufruf: Vergleichsprogramm mit Leerzeichen im Pfad, ohne Anführungszeichen eingestellt
    a, b = os.path.join(tmp, "eins.txt"), os.path.join(tmp, "zwei mit leer.txt")
    for n, t in ((a, "eins\n"), (b, "zwei\n")):
        with open(n, "w") as f:
            f.write(t)
    s = _app.QSettings(APP_NAME, APP_NAME)
    s.setValue("diff_cmd", f"{prog} --links {{a}} --rechts {{b}}")
    try:
        from PySide6.QtWidgets import QWidget
        parent = QWidget()  # hält den Hintergrund-Lauf am Leben
        diff.compare(a, b, s, parent)
        out = os.path.join(d, "args.txt")
        for _ in range(50):
            wait(100)
            if os.path.exists(out):
                break
        with open(out) as f:
            got = f.read().splitlines()
        assert got == ["--links", a, "--rechts", b], got
    finally:
        s.remove("diff_cmd")


@check("Windows-SFTP über SSHFS-Win: Adressen, Hinweis ohne SSHFS-Win, Anmeldung")
def _win_sftp():
    from mhsfm import remote_win as R
    unc = R.unc_parts
    assert unc({"scheme": "sftp", "host": "ftp.example.com", "user": "web", "port": 2222, "path": "/var/www/"}) == \
        ("\\\\sshfs.r\\web@ftp.example.com!2222", "\\\\sshfs.r\\web@ftp.example.com!2222\\var\\www",
         "web@ftp.example.com (SFTP)")
    assert unc({"scheme": "sftp", "host": "h", "user": "u", "port": 22, "path": ""})[:2] == \
        ("\\\\sshfs.r\\u@h", "\\\\sshfs.r\\u@h")  # Standardport steht nicht drin
    assert any(sch == "sftp" for sch, _t, _p in R.SCHEMES)
    orig = R.sshfs_installed, R.add_connection

    def run(conn, pw="geheim"):
        asked, res = [], []
        m = R.Mounter(R.unc_parts(conn)[1], conn, lambda retry: asked.append(retry) or (None if retry else pw))
        m.finished.connect(lambda ok, msg: res.append((ok, msg)))
        m.start()
        for _ in range(50):
            if res:
                break
            wait(50)
        return res, asked
    calls = []
    try:
        R.sshfs_installed = lambda: False
        res, asked = run({"scheme": "sftp", "host": "h", "user": "u"})
        assert res and not res[0][0] and "SSHFS-Win" in res[0][1] and "winget" in res[0][1], res
        assert not asked  # ohne SSHFS-Win kein Passwort abfragen
        R.sshfs_installed = lambda: True
        res, _a = run({"scheme": "sftp", "host": "h", "user": ""})
        assert res and not res[0][0] and "Benutzer" in res[0][1], res
        # erst falsches Passwort (1326), dann richtig
        R.add_connection = lambda remote, user=None, password=None: (calls.append((remote, user, password))
                                                                     or (0 if len(calls) > 1 else 1326))
        res, asked = run({"scheme": "sftp", "host": "srv", "user": "web", "port": 2222, "path": "htdocs"},
                         pw="geheim")
        assert asked == [False, True], asked  # Passwort, dann „Anmeldung fehlgeschlagen“
        assert res == [(False, "")], res  # zweites Mal abgebrochen (None)
        calls.clear()
        R.add_connection = lambda remote, user=None, password=None: calls.append((remote, user, password)) or 0
        res, asked = run({"scheme": "sftp", "host": "srv", "user": "web", "port": 2222, "path": "htdocs"})
        assert res == [(True, "")], res
        assert calls == [("\\\\sshfs.r\\web@srv!2222", "web", "geheim")], calls
        assert R.entry_for("\\\\SSHFS.R\\web@srv!2222\\htdocs\\x") == ("\\\\sshfs.r\\web@srv!2222",
                                                                       "web@srv (SFTP)")
    finally:
        R.sshfs_installed, R.add_connection = orig
        R._session.clear()
    print("      ohne SSHFS-Win:", R.SSHFS_MISSING.splitlines()[0])


@check("Markierte vergleichen: zwei Textdateien, eingebaut und externes diff")
def _compare():
    import mhsfm.app as appmod
    from PySide6.QtCore import QItemSelectionModel
    from mhsfm import diff
    d1, d2 = os.path.join(tmp, "cmp1"), os.path.join(tmp, "cmp2")
    for d in (d1, d2):
        os.makedirs(d)
    for path, text in ((os.path.join(d1, "a.html"), "<p>eins</p>\n<p>zwei</p>\n"),
                       (os.path.join(d1, "b.html"), "<p>eins</p>\n<p>drei</p>\n"),
                       (os.path.join(d2, "c.txt"), "<p>eins</p>\n<p>zwei</p>\n")):
        with open(path, "w") as f:
            f.write(text)
    with open(os.path.join(d1, "bild.bin"), "wb") as f:
        f.write(bytes(range(256)))
    assert diff.is_text(os.path.join(d1, "a.html")) and not diff.is_text(os.path.join(d1, "bild.bin"))
    out = diff.builtin_diff(os.path.join(d1, "a.html"), os.path.join(d1, "b.html"), "links", "rechts")
    assert "--- links" in out and "-<p>zwei</p>" in out and "+<p>drei</p>" in out, out
    w = appmod.MainWindow([d1, d2])
    w.show()
    wait(400)
    assert diff.diff_command(w.settings) == ("" if sys.platform.startswith("win") else "diff -u")

    def mark(panel, names):
        panel.view.clearSelection()
        for n in names:
            panel.view.selectionModel().select(panel.model.index(os.path.join(panel.path, n)),
                                               QItemSelectionModel.Select | QItemSelectionModel.Rows)
    a, b, c = (os.path.join(d1, "a.html"), os.path.join(d1, "b.html"), os.path.join(d2, "c.txt"))
    w.set_active(w.panels[0])
    mark(w.panels[0], ["a.html", "b.html"])
    mark(w.panels[1], [])
    assert [os.path.basename(x) for x in w.compare_pair()] == ["a.html", "b.html"]
    mark(w.panels[0], ["a.html", "bild.bin"])
    assert w.compare_pair() is None  # keine Textdatei
    mark(w.panels[0], ["b.html"])
    mark(w.panels[1], ["c.txt"])
    w.set_active(w.panels[1])
    # linke Liste zuerst; nur Ordner und Name vergleichen (Windows: „/“ statt „\\“, Temp-Pfad als RUNNER~1)
    def tail(x):
        return os.path.basename(os.path.dirname(x)), os.path.basename(x)
    assert [tail(x) for x in w.compare_pair()] == [("cmp1", "b.html"), ("cmp2", "c.txt")], w.compare_pair()
    # eingebauter Vergleich (diff_cmd leer) und externes Programm: Fenster mit der Ausgabe
    def windows():
        return [x for x in QApplication.topLevelWidgets() if isinstance(x, diff.DiffWindow) and x.isVisible()]
    w.settings.setValue("diff_cmd", "")
    w.compare_marked()
    wait(100)
    assert windows() and "+<p>zwei</p>" in windows()[-1].view.toPlainText()
    for x in windows():
        x.close()
    if shutil.which("diff"):
        w.settings.setValue("diff_cmd", "diff -u")
        w.compare_marked()
        for _ in range(30):
            wait(100)
            if windows():
                break
        assert windows() and "-<p>drei</p>" in windows()[-1].view.toPlainText()
        for x in windows():
            x.close()
    w.settings.remove("diff_cmd")
    w.close()
    w.deleteLater()
    wait(100)


@check("Neu einlesen (Strg+R): keine Qt-Warnung „index from wrong model“, Datei bleibt ausgewählt")
def _reload_no_warning():
    import mhsfm.app as appmod
    from PySide6.QtCore import qInstallMessageHandler
    d = os.path.join(tmp, "neu-einlesen")
    os.makedirs(os.path.join(d, "unter"))
    for n in ("a.txt", "b.txt"):
        open(os.path.join(d, n), "w").close()
    msgs = []
    qInstallMessageHandler(lambda _mode, _ctx, msg: msgs.append(msg))
    w = appmod.MainWindow([d, d])
    w.show()
    try:
        p = w.panels[0]

        def current_is_b():
            for _ in range(50):  # Windows liest langsamer ein
                wait(100)
                if (p.current_path() or "").endswith("b.txt"):
                    return True
            return False
        for _ in range(50):
            wait(100)
            p.select_name("b.txt")
            if (p.current_path() or "").endswith("b.txt"):
                break
        assert current_is_b(), f"vorher: {p.current_path()}"
        w.refresh()
        assert current_is_b(), f"nach Strg+R: {p.current_path()}"
        w.set_auto_refresh(False)
        w.set_auto_refresh(True)
        wait(200)
        bad = [m for m in msgs if "wrong model" in m]
        assert not bad, bad
    finally:
        qInstallMessageHandler(None)
        w.close()
        w.deleteLater()
        wait(100)


@check("Versteckte anzeigen/ausblenden: Liste und Baum schalten um, Beschriftung folgt")
def _hidden_toggle():
    import mhsfm.app as appmod
    d = os.path.join(tmp, "versteckt-umschalten")
    # unter Windows zählen Punkt-Dateien anfangs nicht als versteckt (dot_hidden), dort das Attribut nehmen
    geheim, punkt = ("geheim", "punkt") if IS_WIN else (".geheim", ".punkt")
    os.makedirs(os.path.join(d, geheim))
    for n in (punkt, "normal.txt"):
        open(os.path.join(d, n), "w").close()
    if IS_WIN:
        import subprocess
        for n in (punkt, geheim):
            subprocess.run(["attrib", "+h", os.path.join(d, n)], check=True)
    w = appmod.MainWindow([d, d])
    w.show()
    try:
        w.toggle_hidden(False)
        p = w.panels[0]

        def names():
            wait(400)
            root = p.view.rootIndex()
            return {p.model.fileName(p.model.index(r, 0, root)) for r in range(p.model.rowCount(root))}
        assert names() == {"normal.txt"}, names()
        assert w.a_hidden.text() == "Versteckte anzeigen" and w.a_hidden.iconText() == "Versteckte anzeigen"
        w.a_hidden.trigger()
        assert w.show_hidden and names() == {geheim, punkt, "normal.txt"}, names()
        assert w.a_hidden.text() == "Versteckte ausblenden"
        assert w.a_hidden_btn.isChecked() and w.a_hidden_btn.toolTip().startswith("Versteckte ausblenden")
        w.a_hidden_btn.trigger()  # Knopf in der Werkzeugleiste: rastet aus, blendet aus
        assert not w.show_hidden and names() == {"normal.txt"} and w.a_hidden.text() == "Versteckte anzeigen"
        w.a_hidden_btn.trigger()
        assert w.show_hidden and w.a_hidden_btn.isChecked()
        w.a_hidden.trigger()
        assert not w.show_hidden and names() == {"normal.txt"}, names()
        # Verzeichnisbaum
        fs = w.tree.fs
        idx = fs.index(d)
        fs.fetchMore(idx)  # der Baum liest Unterordner erst beim Aufklappen
        w.toggle_hidden(True)
        wait(400)
        # nicht fs.index(geheim) abfragen: das holt einen versteckten Eintrag selbst in die Liste
        idx = fs.index(d)  # nach dem Umschalten neu holen: alte Indizes des Proxys gelten nicht mehr
        assert fs.rowCount(idx) == 1 and fs.fileName(fs.index(0, 0, idx)) == geheim, fs.rowCount(idx)
        w.toggle_hidden(False)
        wait(400)
        assert fs.rowCount(fs.index(d)) == 0, "Baum: versteckter Ordner ausgeblendet"
    finally:
        w.toggle_hidden(False)
        w.close()
        w.deleteLater()
        wait(100)


@check("Versteckte Dateien: Punkt-Dateien nach Einstellung (Windows-Filter)")
def _dot_hidden():
    import mhsfm.app as appmod
    from mhsfm import panel as P
    d = os.path.join(tmp, "punkt")
    os.makedirs(os.path.join(d, ".ordner", "drin"))
    for n in (".foo", "sichtbar.txt"):
        with open(os.path.join(d, n), "w") as f:
            f.write(n)
    if sys.platform.startswith("win"):  # wie ein Samba-Server: Punkt-Datei mit Attribut „versteckt“
        import subprocess
        subprocess.run(["attrib", "+h", os.path.join(d, ".foo")], check=True)
    orig = (P.USE_HIDDEN_FILTER, P.DOT_HIDDEN)
    P.USE_HIDDEN_FILTER = True  # unter Linux wie unter Windows prüfen
    w = None
    try:
        P.set_dot_hidden(False)
        w = appmod.MainWindow([d, d])
        w.toggle_hidden(False)
        p = w.panels[0]
        assert isinstance(p.model, P.HiddenFileProxy) and p.model.filtering

        def names():
            for _ in range(30):
                wait(100)
                root = p.view.rootIndex()
                got = {p.model.fileName(p.model.index(r, 0, root)) for r in range(p.model.rowCount(root))}
                if "sichtbar.txt" in got:
                    return got
            return got
        assert names() == {".foo", ".ordner", "sichtbar.txt"}, names()
        assert p.model.filePath(p.model.index(os.path.join(d, ".foo"))).endswith("/.foo")
        w.set_dot_hidden(True)
        assert names() == {"sichtbar.txt"}, names()
        w.toggle_hidden(True)
        assert names() == {".foo", ".ordner", "sichtbar.txt"}, names()
        w.toggle_hidden(False)
        # in ein verstecktes Verzeichnis wechseln: wird angezeigt, obwohl es selbst ausgeblendet ist
        p.set_path(os.path.join(d, ".ordner"))
        for _ in range(30):
            wait(100)
            if p.model.rowCount(p.view.rootIndex()) == 1:
                break
        assert p.view.rootIndex().isValid() and p.model.rowCount(p.view.rootIndex()) == 1
        p.set_path(d)
        assert names() == {"sichtbar.txt"}, names()  # wieder ausgeblendet
        w.set_dot_hidden(False)
        assert names() == {".foo", ".ordner", "sichtbar.txt"}, names()
    finally:
        P.USE_HIDDEN_FILTER, P.DOT_HIDDEN = orig
        if w is not None:
            w.settings.remove("dot_hidden")
            w.close()
            w.deleteLater()
        wait(100)


@check("Symbolische Links: Pfeil vor dem Typ; ins Leere: rot, ohne Größe, eigener Typ")
def _broken_link():
    import mhsfm.app as appmod
    from PySide6.QtCore import Qt
    from mhsfm.panel import BROKEN_COLOR, BROKEN_TYPE, LINK_MARK
    d = os.path.join(tmp, "links")
    os.makedirs(os.path.join(d, "unter"))
    with open(os.path.join(d, "echt.txt"), "w") as f:
        f.write("Text\n")
    try:
        os.symlink(os.path.join(d, "weg.txt"), os.path.join(d, "kaputt.txt"))
        os.symlink(os.path.join(d, "echt.txt"), os.path.join(d, "zeiger.txt"))
        os.symlink(os.path.join(d, "unter"), os.path.join(d, "unter-link"), target_is_directory=True)
    except (OSError, NotImplementedError) as e:  # Windows ohne Entwicklermodus/Adminrechte
        print("      übersprungen, kein symbolischer Link möglich:", e)
        return
    w = appmod.MainWindow([d])
    w.show()
    wait(400)
    m = w.panels[0].model
    i = m.index(os.path.join(d, "kaputt.txt"))
    info = m.fileInfo(i)
    print(f"      Index gültig: {i.isValid()}, isSymLink: {info.isSymLink()}, exists: {info.exists()}, "
          f"Python islink: {os.path.islink(os.path.join(d, 'kaputt.txt'))}")
    assert m.is_broken_link(i)
    assert m.data(i.siblingAtColumn(1)) is None
    assert m.data(i.siblingAtColumn(2)) == LINK_MARK + BROKEN_TYPE
    assert m.data(i, Qt.ForegroundRole).name() == BROKEN_COLOR
    assert "weg.txt" in m.data(i, Qt.ToolTipRole)
    # funktionierende Links: Typ des Ziels mit Pfeil davor, Ziel im Tooltip; das Original ohne Pfeil
    real = m.data(m.index(os.path.join(d, "echt.txt")).siblingAtColumn(2))
    link = m.index(os.path.join(d, "zeiger.txt")).siblingAtColumn(2)
    sub = m.index(os.path.join(d, "unter-link")).siblingAtColumn(2)
    print(f"      Typen: {real!r}, {m.data(link)!r}, {m.data(sub)!r}")
    assert real and not real.startswith(LINK_MARK), real
    assert m.data(link) == LINK_MARK + real, m.data(link)
    assert m.data(sub) == LINK_MARK + "Verzeichnis", m.data(sub)
    assert "echt.txt" in m.data(link, Qt.ToolTipRole), m.data(link, Qt.ToolTipRole)
    assert m.data(m.index(os.path.join(d, "unter")).siblingAtColumn(2)) == "Verzeichnis"
    w.close()
    w.deleteLater()
    wait(100)


@check("Gestartete Programme erben nichts von PyInstaller und vom startenden Terminal")
def _child_env():
    from mhsfm.childenv import clean_environ
    env = {"_PYI_ARCHIVE_FILE": "x", "_PYI_PARENT_PROCESS_LEVEL": "0", "_PYI_APPLICATION_HOME_DIR": "/tmp/_MEI1",
           "LD_LIBRARY_PATH": "/tmp/_MEI1", "PATH": "/usr/bin"}
    clean_environ(env, frozen=True)
    want = {"PATH": "/usr/bin"}
    if sys.platform.startswith("win"):
        want["LD_LIBRARY_PATH"] = "/tmp/_MEI1"  # unter Windows gibt es kein LD_LIBRARY_PATH zu bereinigen
    assert env == want, env
    env = {"_PYI_X": "1", "LD_LIBRARY_PATH": "/tmp/_MEI1:/opt/lib", "LD_LIBRARY_PATH_ORIG": "/opt/lib"}
    clean_environ(env, frozen=True)
    if not sys.platform.startswith("win"):
        assert env == {"LD_LIBRARY_PATH": "/opt/lib"}, env
    env = {"_PYI_X": "1"}
    assert clean_environ(env, frozen=False) == [] and env == {"_PYI_X": "1"}, "aus dem Quellcode: nichts ändern"
    # aus einem (inzwischen geschlossenen) GNOME-Terminal gestartet: F9 öffnete sonst nichts
    env = {"GNOME_TERMINAL_SCREEN": "/org/gnome/Terminal/screen/x", "GNOME_TERMINAL_SERVICE": ":1.9", "PATH": "/b"}
    assert sorted(clean_environ(env, frozen=False)) == ["GNOME_TERMINAL_SCREEN", "GNOME_TERMINAL_SERVICE"], env
    assert env == {"PATH": "/b"}, env


@check("Lizenzen (MIT, Qt/LGPL, Bibliotheken)")
def _licenses():
    from mhsfm import licenses as L
    from mhsfm.license_dialog import LicensesDialog
    assert "MIT License" in L.own_license()
    assert "LGPL" in L.qt_notice() and "LESSER GENERAL PUBLIC LICENSE" in L.lgpl()
    assert "GNU GENERAL PUBLIC LICENSE" in L.gpl()
    t = L.third_party()
    for name in ("Python", "keyring", "PySide6", "shiboken6"):
        assert name in t, name
    dlg = LicensesDialog()
    assert dlg.tabs.count() == 4
    dlg.deleteLater()


@check("Netzwerk: kaputtes gvfs-Verzeichnis erkennen, trennen und neu verbinden, notfalls gvfs neu starten")
def _stale_mount():
    from PySide6.QtCore import QObject, Signal
    from mhsfm import remote
    import mhsfm.app as appmod
    if IS_WIN:  # unter Windows gibt es kein gvfs
        assert not remote.is_stale(r"\\srv\share")
        return
    share = os.path.join(tmp, "stale-share")
    os.makedirs(share, exist_ok=True)
    orig = remote._gvfs_path, remote.unmount, remote.Mounter
    orig_restart = remote.restart_gvfs
    state = {"mounted": True, "broken": True, "unmounts": 0, "mounts": 0}

    def gvfs_path(url):
        if not state["mounted"]:
            return None
        return os.path.join(tmp, "weg") if state["broken"] else share

    def unmount(url):
        state.update(mounted=False, unmounts=state["unmounts"] + 1)
        return ""

    class FakeMounter(QObject):
        finished = Signal(bool, str)
        output = Signal(str)

        def __init__(self, *a, **k):
            super().__init__()

        def start(self):
            state.update(mounted=True, broken=False, mounts=state["mounts"] + 1)
            QTimer.singleShot(0, lambda: self.finished.emit(True, ""))

        def cancel(self):
            pass
    try:
        remote._gvfs_path = gvfs_path
        assert remote.is_stale("sftp://x") and remote.local_path("sftp://x") is None
        remote.unmount, remote.Mounter = unmount, FakeMounter
        w = appmod.MainWindow([tmp])
        lines = []
        w.output.text.connect(lambda t: lines.extend(t.split("\n")))
        w.connect_remote({"name": "Homepage", "scheme": "sftp", "host": "srv", "user": "u"})
        for _ in range(30):
            wait(100)
            if os.path.normcase(w.active.path) == os.path.normcase(share):
                break
        assert state["unmounts"] == 1 and state["mounts"] == 1, state
        assert os.path.normcase(w.active.path) == os.path.normcase(share), w.active.path
        assert any("trenne und verbinde neu" in ln for ln in lines), lines
        assert not remote.is_stale("sftp://x")
        w.close()
        w.deleteLater()
        wait(100)

        # gvfsd-fuse hängt an der alten Verbindung: auch nach dem Neuverbinden unlesbar → gvfs neu starten
        state.update(mounted=True, broken=True, unmounts=0, mounts=0, sticky=True, restarts=0)

        def start(self):
            state.update(mounted=True, broken=state["sticky"], mounts=state["mounts"] + 1)
            QTimer.singleShot(0, lambda: self.finished.emit(True, ""))
        FakeMounter.start = start

        def restart_gvfs():
            state.update(mounted=False, sticky=False, restarts=state["restarts"] + 1)
            return ""
        remote.restart_gvfs = restart_gvfs
        asked = []
        w = appmod.MainWindow([tmp])
        w._ask_gvfs_restart = lambda text: asked.append(text) or True
        lines = []
        w.output.text.connect(lambda t: lines.extend(t.split("\n")))
        w.connect_remote({"name": "Homepage", "scheme": "sftp", "host": "srv", "user": "u"})
        for _ in range(80):
            wait(100)
            if os.path.normcase(w.active.path) == os.path.normcase(share):
                break
        assert len(asked) == 1 and "gvfsd-fuse" in asked[0] and "trennt alle" in asked[0], asked
        assert state["restarts"] == 1 and state["unmounts"] == 1 and state["mounts"] == 2, state  # trennen, kaputt, neu
        assert os.path.normcase(w.active.path) == os.path.normcase(share), (w.active.path, lines)
        assert any("gvfs-Dienste neu gestartet" in ln for ln in lines), lines
        w.close()
        w.deleteLater()
        wait(100)
    finally:
        remote._gvfs_path, remote.unmount, remote.Mounter = orig
        remote.restart_gvfs = orig_restart


@check("Netzwerk: Trennen nicht möglich – wer belegt das Verzeichnis?")
def _busy_users():
    import subprocess
    from mhsfm import remote
    if IS_WIN:
        assert remote.busy_users("C:/") == []
        return
    d = os.path.join(tmp, "belegt")
    os.makedirs(d, exist_ok=True)
    code = "import time; fs = [open(f'f{i}', 'w') for i in range(3)]; time.sleep(20)"
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=d)
    try:
        for _ in range(50):
            if len([n for n in os.listdir(d) if n.startswith("f")]) == 3:
                break
            wait(100)
        wait(200)
        lines = remote.busy_users(d)
        print("      " + "\n      ".join(lines))
        mine = [ln for ln in lines if f"(PID {proc.pid})" in ln]
        assert mine, lines
        assert "arbeitet darin" in mine[0] and "hat 3 Dateien/Verzeichnisse darin offen" in mine[0], mine[0]
        assert remote.busy_users(os.path.join(tmp, "frei")) == []
    finally:
        proc.kill()
        proc.wait()


@check("Aushängen: Systemdateisysteme gesperrt, Rechtsklick im Laufwerksmenü, belegt → Prozesse beenden")
def _unmount():
    import subprocess
    import mhsfm.app as appmod
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent
    from mhsfm import mounts, panel, unmount_ui
    home = os.path.expanduser("~")
    if IS_WIN:
        assert mounts.refusal("D:/", "NTFS", "x")
    else:
        assert mounts.refusal("/", "ext4", "/dev/sda1") == "wird vom System benötigt"
        assert mounts.refusal("/boot/efi", "vfat", "/dev/sda1")
        assert mounts.refusal(os.path.dirname(home), "ext4", "/dev/sda2")  # /home: System bzw. Home darin
        assert mounts.refusal("/daten", "ext4", "/dev/sda2") == "fest eingebunden, gehört zum System"
        assert mounts.refusal("/media/ich/STICK", "vfat", "/dev/sdb1") == ""
        assert mounts.refusal(home + "/GoogleDrive", "fuse.google-drive-ocamlfuse", "gdfuse") == ""
        assert mounts.refusal("/media/veracrypt1", "ext4", "/dev/mapper/veracrypt1") == mounts.CONTAINER
        if shutil.which("udisksctl"):
            assert mounts.can_power_off("/media/ich/STICK", "vfat", "/dev/sdb1")
        assert not mounts.can_power_off("/media/veracrypt1", "ext4", "/dev/mapper/veracrypt1")
        assert not mounts.can_power_off(home + "/GoogleDrive", "fuse.google-drive-ocamlfuse", "gdfuse")
        assert not mounts.can_power_off("/boot/efi", "vfat", "/dev/sda1")
    d = os.path.join(tmp, "aushaengen")
    os.makedirs(d, exist_ok=True)
    w = appmod.MainWindow([d, d])
    w.show()
    orig_unmount, orig_power_off, orig_modal = mounts.unmount, mounts.power_off, panel.run_modal
    proc = None
    try:
        # Rechtsklick auf einen Eintrag: eigenes Menü, der Eintrag selbst wird nicht ausgelöst
        drive = w.panels[0].drive
        shown, picked = [], []
        drive.driveSelected.connect(picked.append)
        panel.run_modal = lambda m, *a: shown.append([x.text() for x in m.actions()])
        drive._menu.popup(drive.mapToGlobal(drive.rect().bottomLeft()))  # füllt das Menü (aboutToShow)
        wait(100)
        entry = next(a for a in drive._menu.actions() if isinstance(a.data(), dict))
        pos = QPointF(drive._menu.actionGeometry(entry).center())
        for t in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
            QApplication.sendEvent(drive._menu, QMouseEvent(t, pos, drive._menu.mapToGlobal(pos), Qt.RightButton,
                                                            Qt.RightButton, Qt.NoModifier))
        drive._menu.close()
        assert shown and shown[0][0] == "Öffnen" and shown[0][1].startswith(("Aushängen", "Trennen")), shown
        assert not picked, picked
        # Kontextmenü der Dateiliste: ein Verzeichnis, das Einhängepunkt ist, bekommt dieselben Einträge
        sub = os.path.join(d, "stick")
        os.makedirs(sub, exist_ok=True)
        fake = dict(root=sub, title="Stick", fstype="vfat", device="/dev/sdz1", url="", refusal="",
                    power_off=False, can_power_off=True)
        orig_info, orig_app_modal = panel.mount_info, appmod.run_modal
        menus = []
        # nur den Namen vergleichen: unter Windows ist tmp ein 8.3-Kurzpfad (RUNNER~1), das Modell liefert den langen
        panel.mount_info = lambda path: fake if os.path.basename(path.rstrip("/\\")) == "stick" else None
        appmod.run_modal = lambda m, *a: menus.append([x.text() for x in m.actions()])
        try:
            p0 = w.panels[0]
            for _ in range(50):
                wait(100)
                p0.select_name("stick")
                if (p0.current_path() or "").endswith("stick"):
                    break
            rect = p0.view.visualRect(p0.view.currentIndex())
            w._file_menu(p0, rect.center())
        finally:
            panel.mount_info, appmod.run_modal = orig_info, orig_app_modal
        assert menus and "Aushängen" in menus[0] and "Aushängen und Gerät ausschalten" in menus[0], menus
        assert IS_WIN or "Wer belegt es? …" in menus[0], menus
        if IS_WIN:
            return
        # Belegt: Dialog zeigt den Prozess, „Beenden und aushängen“ beendet ihn und hängt erneut aus
        proc = subprocess.Popen(["sleep", "60"], cwd=d)
        for _ in range(50):
            if os.path.exists(f"/proc/{proc.pid}/cwd") and os.readlink(f"/proc/{proc.pid}/cwd") == d:
                break
            wait(50)
        calls = []

        def fake_unmount(root, fstype, device):
            calls.append(root)
            return "umount: target is busy." if proc.poll() is None else ""
        mounts.unmount = fake_unmount
        seen = {}

        def on_dialog():
            for tw in QApplication.topLevelWidgets():
                if isinstance(tw, unmount_ui.BusyDialog) and tw.isVisible():
                    seen["rows"] = [tw.tree.topLevelItem(i).text(1) for i in range(tw.tree.topLevelItemCount())]
                    tw.b_term.click()
                    return
            QTimer.singleShot(50, on_dialog)
        QTimer.singleShot(50, on_dialog)
        w.unmount_volume(dict(root=d, title="Test", fstype="fuse.test", device="x", url="", refusal=""))
        assert str(proc.pid) in seen.get("rows", []), seen
        assert proc.poll() is not None, "Prozess läuft noch"
        assert calls == [d, d], calls
        assert w.panels[0].path == home and w.panels[1].path == home, [p.path for p in w.panels]
        # „Wer belegt es?“ (z.B. VeraCrypt): nur nachsehen und beenden, nicht aushängen. Eine interaktive
        # Shell im Terminal ignoriert SIGTERM – „Beenden“ muss sie trotzdem beenden (SIGHUP).
        import pty
        pid, _fd = pty.fork()
        if pid == 0:
            os.chdir(d)
            os.execvp("bash", ["bash", "--norc", "-i"])
        for _ in range(50):
            if os.path.exists(f"/proc/{pid}/cwd") and os.readlink(f"/proc/{pid}/cwd") == d:
                break
            wait(50)
        mounts.unmount = lambda *a: calls.append("falsch") or ""
        calls.clear()
        seen.clear()

        def on_inspect():
            for tw in QApplication.topLevelWidgets():
                if isinstance(tw, unmount_ui.BusyDialog) and tw.isVisible():
                    seen["before"] = [tw.tree.topLevelItem(i).text(1) for i in range(tw.tree.topLevelItemCount())]
                    seen["buttons"] = [tw.b_term.text(), tw.b_retry.text()]
                    tw.b_term.click()
                    seen["after"] = tw.msg.text()
                    seen["hint"] = tw.hint.text()
                    seen["open"] = tw.isVisible()
                    tw.reject()
                    return
            QTimer.singleShot(50, on_inspect)
        QTimer.singleShot(50, on_inspect)
        w.show_busy(dict(root=d, title="Tresor", fstype="ext4", device="/dev/mapper/veracrypt1", url="",
                         refusal=mounts.refusal("/media/veracrypt1", "ext4", "/dev/mapper/veracrypt1")))
        os.waitpid(pid, 0)
        assert str(pid) in seen.get("before", []), seen
        assert seen["buttons"] == ["Beenden", "Aktualisieren"], seen
        assert seen["open"] and "Keine eigenen Prozesse" in seen["after"], seen
        assert "Container im Programm trennen" in seen["hint"], seen
        assert not calls, calls  # nichts ausgehängt
        # Aushängen und Gerät ausschalten: power-off nur nach erfolgreichem Aushängen
        offs = []
        mounts.power_off = lambda dev: offs.append(dev) or ""
        w.unmount_volume(dict(root=d, title="Stick", fstype="vfat", device="/dev/sdz1", url="", refusal="",
                              power_off=True, can_power_off=True))
        assert offs == ["/dev/sdz1"], offs
        mounts.unmount = lambda *a: "keine Berechtigung"
        QTimer.singleShot(300, lambda: [b.close() for b in QApplication.topLevelWidgets()
                                        if b.inherits("QMessageBox") and b.isVisible()])
        w.unmount_volume(dict(root=d, title="Stick", fstype="vfat", device="/dev/sdz1", url="", refusal="",
                              power_off=True, can_power_off=True))
        assert offs == ["/dev/sdz1"], offs
    finally:
        mounts.unmount, mounts.power_off, panel.run_modal = orig_unmount, orig_power_off, orig_modal
        if proc and proc.poll() is None:
            proc.kill()
        if proc:
            proc.wait()
        w.close()
        w.deleteLater()
        wait(100)


@check("Öffnen mit: Programm startet im Home-Verzeichnis (hält kein Volume fest), Programmdatei in ihrem")
def _open_with_cwd():
    from mhsfm import openwith
    d = os.path.join(tmp, "volume")
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, "notiz.txt")
    open(f, "w").close()
    seen = []
    assert openwith.run_command("editor --neu", f, lambda prog, args, cwd: seen.append((prog, args, cwd)) or True)
    assert seen == [("editor", ["--neu", f], os.path.expanduser("~"))], seen
    seen.clear()
    openwith.run_executable(f, lambda prog, args, cwd: seen.append(cwd) or True)
    assert seen == [d], seen


@check("Suche: Name, Muster, Regex, Typen, nur Verzeichnisse, Inhalt, Alter, Größe, Datum, Links, Abbruch")
def _search_core():
    import time as _t
    from mhsfm import search as S
    base = os.path.join(tmp, "suche")
    os.makedirs(os.path.join(base, "Unter", "tief"))
    files = {"Rechnung_2026.pdf": b"x" * 2000, "rechnung-alt.PDF": b"", "Notiz.txt": "Hallo Welt, Grüße".encode(),
             "Unter/bild001.jpg": b"j" * 50, "Unter/tief/IMG_1234.jpg": b"j" * 50,
             "Unter/tief/text.md": "die Weltreise\n".encode(), "Unter/Kopie.txt": "Hallo Welt, Grüße".encode()}
    for rel, data in files.items():
        with open(os.path.join(base, rel), "wb") as f:
            f.write(data)
    old = _t.time() - 10 * 86400
    os.utime(os.path.join(base, "Notiz.txt"), (old, old))

    def names(**kw):
        kw.setdefault("case", True)  # unabhängig vom Standard des Systems (unter Windows aus)
        spec = S.Spec(root=base, **kw)
        return sorted(os.path.relpath(h.path, base).replace(os.sep, "/") for h in S.Searcher(spec).run())

    assert names(name="rechnung", case=False) == ["Rechnung_2026.pdf", "rechnung-alt.PDF"]
    assert names(name="rechnung", case=True) == ["rechnung-alt.PDF"]
    assert names(name="*.jpg", part=False) == ["Unter/bild001.jpg", "Unter/tief/IMG_1234.jpg"]
    assert names(name="*.jpg", part=False, subdirs=False) == []
    assert names(name=r"^IMG_\d+\.jpg$", regex=True) == ["Unter/tief/IMG_1234.jpg"]
    assert names(name="unter", case=False, part=False) == ["Unter"], "Ordner zählen ohne Dateibedingungen"
    assert names(dirs_only=True) == ["Unter", "Unter/tief"], "nur Verzeichnisse (wie find -type d)"
    assert names(dirs_only=True, name="t", case=False) == ["Unter", "Unter/tief"]
    assert names(dirs_only=True, name="tief", part=False) == ["Unter/tief"]
    assert names(exts=S.TYPE_GROUPS["Dokumente"], case=False) == \
        ["Notiz.txt", "Rechnung_2026.pdf", "Unter/Kopie.txt", "Unter/tief/text.md", "rechnung-alt.PDF"]
    assert names(exts=S.extensions(".md, pdf")) == ["Rechnung_2026.pdf", "Unter/tief/text.md", "rechnung-alt.PDF"]
    assert names(content="welt") == [], "Groß-/Kleinschreibung auch im Inhalt"
    assert names(content="welt", case=False) == ["Notiz.txt", "Unter/Kopie.txt", "Unter/tief/text.md"]
    assert names(content="welt", case=False, whole_words=True) == ["Notiz.txt", "Unter/Kopie.txt"]
    assert names(content="Grüße Weltreise") == ["Notiz.txt", "Unter/Kopie.txt", "Unter/tief/text.md"], "oder"
    assert names(content="Grüße Weltreise", content_all=True) == [], "und"
    assert names(content='"Hallo Welt"', content_all=True) == ["Notiz.txt", "Unter/Kopie.txt"], "Wortgruppe"
    assert names(age_min=5 * 86400) == ["Notiz.txt"]
    assert "Notiz.txt" not in names(age_max=5 * 86400)
    mid = _t.time() - 3 * 86400
    os.utime(os.path.join(base, "Unter", "Kopie.txt"), (mid, mid))
    assert names(age_min=2 * 86400, age_max=5 * 86400) == ["Unter/Kopie.txt"], "Bereich"
    assert names(age_min=2 * 86400, age_max=20 * 86400) == ["Notiz.txt", "Unter/Kopie.txt"]
    # auszunehmende Ordner: Name/Muster überall, Pfad genau
    assert names(name="*.jpg", part=False, exclude=("tief",)) == ["Unter/bild001.jpg"]
    assert names(name="*.jpg", part=False, exclude=("T*",), case=False) == ["Unter/bild001.jpg"]
    assert names(name="*.jpg", part=False, exclude=(os.path.join(base, "Unter"),)) == []
    assert names(name="*.jpg", part=False, exclude=(os.path.join(base, "Unte"),)) == \
        ["Unter/bild001.jpg", "Unter/tief/IMG_1234.jpg"], "Pfad-Präfix ist kein Ordner"
    assert S.split_list(" /timeshift; .git ;a,b; ") == ("/timeshift", ".git", "a,b")
    assert names(size_min=1024) == ["Rechnung_2026.pdf"]
    assert names(size_max=1, name="*", part=False, exts=S.extensions("pdf")) == ["rechnung-alt.PDF"]
    assert names(modified_before=_t.time() - 86400) == ["Notiz.txt", "Unter/Kopie.txt"]
    assert S.looks_like_regex(r"^IMG_\d+") and S.looks_like_regex("a.*b") and not S.looks_like_regex("*.txt")
    assert not S.looks_like_regex("Bild[12].jpg"), "Klammern allein: Shell-Muster"
    # Erzeugungsdatum: Dateien ohne bekanntes Datum zählen nicht und werden gezählt
    s = S.Searcher(S.Spec(root=base, created_after=0))
    got = s.run()
    assert len(got) + s.stats["no_btime"] == 9, (len(got), s.stats)  # 7 Dateien, 2 Ordner
    # Symlink-Schleife und Links
    if not IS_WIN:
        os.symlink(base, os.path.join(base, "Unter", "schleife"))
        os.symlink(os.path.join(base, "Notiz.txt"), os.path.join(base, "Unter", "notiz-link.txt"))
        s = S.Searcher(S.Spec(root=base, name="*.jpg", part=False))
        assert len(s.run()) == 2 and s.stats["loops"] == 1, s.stats
        assert names(name="schleife", follow_links=False) == ["Unter/schleife"]
        # Symlinks ins Leere: nur mit „nur Symlinks ins Leere“, dann ausschließlich diese
        os.symlink(os.path.join(base, "gibt-es-nicht.txt"), os.path.join(base, "Unter", "tot.txt"))
        assert "Unter/tot.txt" not in names()
        s = S.Searcher(S.Spec(root=base, broken_links=True, content="egal", size_min=10 ** 9))
        got = s.run()
        assert [os.path.relpath(h.path, base) for h in got] == [os.path.join("Unter", "tot.txt")], got
        assert got[0].target.endswith("gibt-es-nicht.txt")
        assert names(broken_links=True, name="anders") == []
        # Link nach oben (wie Wines dosdevices/z: → /): nicht verfolgen, sonst wird alles darüber durchsucht
        os.symlink(os.path.dirname(base), os.path.join(base, "Unter", "z:"))
        s = S.Searcher(S.Spec(root=base, name="*.jpg", part=False))
        assert len(s.run()) == 2 and s.stats["up_links"] == 1, s.stats
        os.remove(os.path.join(base, "Unter", "z:"))
    # Doubletten: gleicher Inhalt; der Symlink auf Notiz.txt zählt nicht
    s = S.Searcher(S.Spec(root=base, dupes=frozenset({"hash"})))
    hits = s.run()
    groups = {}
    for h in hits:
        groups.setdefault(h.group, []).append(os.path.relpath(h.path, base).replace(os.sep, "/"))
    assert sorted(map(sorted, groups.values())) == [["Notiz.txt", "Unter/Kopie.txt"],
                                                    ["Unter/bild001.jpg", "Unter/tief/IMG_1234.jpg"]], groups
    assert names(dupes=frozenset({"name"}), case=False) == [], "keine gleichen Namen"
    assert len(names(dupes=frozenset({"size"}))) == 4
    # Abbruch
    s = S.Searcher(S.Spec(root=base))
    s.cancel()
    assert s.run() == [] and s.cancelled
    try:
        S.Searcher(S.Spec(root=base, name="(", regex=True))
        raise AssertionError("ungültiger Ausdruck nicht gemeldet")
    except S.re.error:
        pass


@check("Suche unter Windows: Junctions wie symbolische Links, Kompatibilitäts-Junctions still übergehen")
def _search_junctions():
    if not IS_WIN:
        print("      (nur unter Windows)")
        return
    import ctypes
    from mhsfm import search as S
    from mhsfm.fileops import make_junction
    base = os.path.join(tmp, "junctions")
    start, outside = os.path.join(base, "start"), os.path.join(base, "draussen")
    os.makedirs(start)
    os.makedirs(outside)
    open(os.path.join(outside, "ziel.txt"), "w").close()
    assert make_junction(outside, os.path.join(start, "j")), "Junction anlegen"

    def run(**kw):
        sr = S.Searcher(S.Spec(root=start, **kw))
        return sorted(os.path.relpath(h.path, start) for h in sr.run()), sr.stats
    got, st = run(name="ziel.txt", part=False)
    assert got == [os.path.join("j", "ziel.txt")], (got, st)
    got, st = run(name="ziel.txt", part=False, follow_links=False)
    assert got == [], "ohne Folgen: Junction wird nicht durchsucht"
    # Junction nach oben (auf einen Ordner über dem Startverzeichnis)
    assert make_junction(base, os.path.join(start, "hoch"))
    got, st = run(name="ziel.txt", part=False)
    assert st["up_links"] == 1 and got == [os.path.join("j", "ziel.txt")], (got, st)
    # versteckt + System wie „Anwendungsdaten“: still übergehen, nicht als „nicht lesbar“ melden
    legacy = os.path.join(start, "Anwendungsdaten")
    assert make_junction(outside, legacy)
    assert ctypes.windll.kernel32.SetFileAttributesW(legacy, 0x2 | 0x4), "Attribute setzen"
    got, st = run(name="ziel.txt", part=False)
    assert st["legacy"] == 1 and st["errors"] == 0 and got == [os.path.join("j", "ziel.txt")], (got, st)
    # Junction ins Leere
    gone = os.path.join(base, "weg")
    os.makedirs(gone)
    assert make_junction(gone, os.path.join(start, "tot"))
    os.rmdir(gone)
    sr = S.Searcher(S.Spec(root=start, broken_links=True))
    hits = sr.run()
    assert [os.path.basename(h.path) for h in hits] == ["tot"] and hits[0].target, hits


@check("Suchfenster: Alt+F7, suchen, Treffer zeigen, Doubletten, endgültig löschen")
def _search_ui():
    import mhsfm.app as appmod
    base = os.path.join(tmp, "suche")
    w = appmod.MainWindow()
    w.show()
    w.panels[0].set_path(base)
    w.panels[0].view.setFocus()
    wait(200)
    w.a_search.trigger()
    d = w.search_dlg
    assert d.isVisible() and appmod.same_dir(d.root.text(), base)
    d.name.setText("")
    d.name.textEdited.emit(r"^IMG_\d+")
    assert d.regex.isChecked(), "Regex automatisch erkannt"
    d.name.textEdited.emit("*.jpg")
    assert not d.regex.isChecked()
    d.name.setText("*.jpg")
    d.part.setChecked(False)
    d.start()
    for _ in range(100):
        if d.worker is None:
            break
        wait(50)
    found = sorted(os.path.basename(it.hit.path) for it in d._items())
    assert found == ["IMG_1234.jpg", "bild001.jpg"], found
    assert d.status.text().startswith("2 Treffer"), d.status.text()
    it = [i for i in d._items() if i.hit.path.endswith("bild001.jpg")][0]
    # Ordnerspalte: Tooltip mit vollem Pfad nur, wenn er gekürzt dargestellt wird
    from mhsfm.search_ui import COL_DIR
    idx = d.results.indexFromItem(it, COL_DIR)
    d.results.header().resizeSection(COL_DIR, 60)
    wait(50)
    assert d.dir_tooltip(idx) == it.text(COL_DIR), "gekürzt: voller Pfad"
    d.results.header().resizeSection(COL_DIR, 2000)
    wait(50)
    assert d.dir_tooltip(idx) == "", "passt: kein Tooltip"
    d.show_in_panel(it)
    wait(300)
    assert appmod.same_dir(w.active.path, os.path.join(base, "Unter"))
    assert w.active.current_path() and w.active.current_path().endswith("bild001.jpg"), w.active.current_path()
    # Tasten wie in der Dateiansicht: F3 Viewer (blättert durch die Treffer), F4, F5/F6, Strg+Umschalt+N
    from PySide6.QtTest import QTest
    from mhsfm.viewer import Viewer
    d.activateWindow()
    d.results.setFocus()
    d.results.clearSelection()
    d.results.setCurrentItem(it)
    wait(100)
    QTest.keyClick(d.results, Qt.Key_F3)
    wait(200)
    viewers = [x for x in QApplication.topLevelWidgets() if isinstance(x, Viewer) and x.isVisible()]
    assert len(viewers) == 1 and viewers[0].path == it.hit.path, viewers
    assert viewers[0].files == [i.hit.path for i in d._items()], "Viewer blättert durch die Trefferliste"
    viewers[0].close()
    calls = []
    w.edit_file = lambda p: calls.append(("edit", p))
    w.confirm_op = lambda op, paths, dest, on_done=None, parent=None: calls.append((op, paths, dest))
    d.activateWindow()  # nach dem Viewer wieder das Suchfenster: die Tasten gelten nur dort
    d.results.setFocus()
    wait(100)
    for key in (Qt.Key_F4, Qt.Key_F5, Qt.Key_F6):
        QTest.keyClick(d.results, key)
    assert calls == [("edit", it.hit.path), ("copy", [it.hit.path], w.active.path),
                     ("move", [it.hit.path], w.active.path)], calls
    QTest.keyClick(d.results, Qt.Key_N, Qt.ControlModifier | Qt.ShiftModifier)
    assert QApplication.clipboard().text() == "bild001.jpg", QApplication.clipboard().text()
    del w.edit_file, w.confirm_op
    # Doubletten-Spalte nur bei der Doublettensuche
    d.d_hash.setChecked(True)
    d.name.setText("")
    d.start()
    for _ in range(100):
        if d.worker is None:
            break
        wait(50)
    assert not d.results.isColumnHidden(4) and "Gruppen" in d.status.text(), d.status.text()
    d.d_hash.setChecked(False)
    # Erweitert: alle Filter zurücksetzen
    d.age_min_on.setChecked(True)
    d.age_min_n.setValue(99)
    d.max_on.setChecked(True)
    d.d_size.setChecked(True)
    d.reset_filters()
    sp = d.spec()
    assert sp.age_min is None and sp.size_max is None and not sp.dupes, sp
    assert d.age_min_n.value() == 7 and not d.age_min_n.isEnabled()
    # Spezial: Links ins Leere schalten Größe und Doubletten ab
    d.broken.setChecked(True)
    assert not d.dupes_box.isEnabled() and not d.min_on.isEnabled()
    assert d.tabs.tabText(d.special_index) == "Spezial ●" and not d.special_note_general.isHidden()
    d.broken.setChecked(False)
    assert d.tabs.tabText(d.special_index) == "Spezial" and d.special_note_advanced.isHidden()
    # Nur Verzeichnisse: Endungen, Inhalt, Größe, Doubletten aus; schließt die Spezial-Suche aus
    from mhsfm.search_ui import DIRS
    d.exts.setText("pdf")
    d.content.setText("Welt")
    d.max_on.setChecked(True)
    d.types.setCurrentIndex(d.types.findData(DIRS))
    sp = d.spec()
    assert sp.dirs_only and not sp.exts and not sp.content and sp.size_max is None and not sp.dupes, sp
    assert not d.exts.isEnabled() and not d.content_box.isEnabled() and not d.broken.isEnabled()
    assert not d.special_note_general.isHidden() and "Verzeichnissen" in d.special_note_general.text()
    assert d.tabs.tabText(d.special_index) == "Spezial"
    d.types.setCurrentIndex(0)
    assert d.exts.isEnabled() and d.broken.isEnabled() and d.special_note_general.isHidden()
    d.broken.setChecked(True)
    assert not d.types.model().item(d.dirs_index).isEnabled()
    assert "Spezial-Suche" in d.special_note_general.text()
    d.broken.setChecked(False)
    assert d.types.model().item(d.dirs_index).isEnabled()
    d.exts.clear()
    d.content.clear()
    d.max_on.setChecked(False)
    # Ordner ausnehmen: Auswahl wird angehängt, doppelte nicht
    import mhsfm.search_ui as SU
    picked = os.path.join(base, "Unter")
    orig_get = SU.pick_dir
    SU.pick_dir = lambda *a, **k: picked
    try:
        d.exclude.setText(".git")
        d._pick_exclude()
        d._pick_exclude()
        d._browse()  # „Suchen in“ übernimmt die Auswahl
        assert appmod.same_dir(d.root.text(), picked), d.root.text()
    finally:
        SU.pick_dir = orig_get
    shown = "~" + picked[len(os.path.expanduser("~")):] if not IS_WIN and picked.startswith(
        os.path.expanduser("~") + os.sep) else appmod.native(picked)
    assert d.exclude.text() == f".git; {shown}", d.exclude.text()
    # Felder leeren: alles außer „Suchen in“ auf die Vorgaben; ebenso nach Schließen und erneutem Öffnen
    from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit, QRadioButton, QSpinBox

    def state(dlg):
        out = [x.text() for x in (dlg.name, dlg.exclude, dlg.exts, dlg.content)]
        out += [x.isChecked() for kind in (QCheckBox, QRadioButton) for x in dlg.findChildren(kind)]
        return out + [x.currentIndex() for x in dlg.findChildren(QComboBox)] + [
            x.value() for x in dlg.findChildren(QSpinBox)]

    def fill():
        for x in d.findChildren(QCheckBox):
            x.setChecked(not x.isChecked())
        d.all_words.setChecked(True)
        d.types.setCurrentIndex(2)
        d.age_min_unit.setCurrentIndex(0)
        d.age_min_n.setValue(99)
        for x in (d.name, d.exclude, d.exts, d.content):
            x.setText("abc")
        d._regex_manual = True
    fresh_dlg = SU.SearchDialog(w)
    fresh = state(fresh_dlg)
    fresh_dlg.deleteLater()
    fill()
    assert state(d) != fresh
    root = d.root.text()
    d.b_reset.click()
    assert state(d) == fresh and d.root.text() == root and not d._regex_manual, state(d)
    fill()
    w.show_search()  # noch offen: Angaben bleiben stehen
    assert d.name.text() == "abc"
    assert d.results.topLevelItemCount()
    d.close()
    w.show_search()
    assert state(d) == fresh and not d.results.topLevelItemCount() and not d.status.text(), state(d)
    assert appmod.same_dir(d.root.text(), w.active.path)
    # Links ins Leere finden und mit Alt+Entf endgültig löschen: verschwinden von der Platte und aus der Liste
    dead = os.path.join(tmp, "suche-tot")
    os.makedirs(dead)
    try:
        os.symlink(os.path.join(dead, "fehlt.txt"), os.path.join(dead, "tot.txt"))
    except (OSError, NotImplementedError) as e:  # Windows ohne Entwicklermodus/Adminrechte
        print("      Löschen übersprungen, kein symbolischer Link möglich:", e)
    else:
        d.root.setText(dead)
        d.name.setText("")
        d.broken.setChecked(True)
        d.start()
        for _ in range(100):
            if d.worker is None:
                break
            wait(50)
        assert [os.path.basename(i.hit.path) for i in d._items()] == ["tot.txt"]
        asked = []
        orig_q = SU.QMessageBox.question
        SU.QMessageBox.question = staticmethod(lambda *a, **k: asked.append(a[2]) or SU.QMessageBox.Yes)
        try:
            d.activateWindow()
            d.results.setFocus()
            d.results.setCurrentItem(d._items()[0])
            d._items()[0].setSelected(True)
            wait(100)
            QTest.keyClick(d.results, Qt.Key_Delete, Qt.AltModifier)
            for _ in range(100):
                if not os.path.lexists(os.path.join(dead, "tot.txt")) and not d._items():
                    break
                wait(50)
        finally:
            SU.QMessageBox.question = orig_q
        assert asked and "endgültig löschen" in asked[0], asked
        assert not os.path.lexists(os.path.join(dead, "tot.txt")), "Link gelöscht"
        assert not d._items(), "aus der Trefferliste entfernt"
        d.broken.setChecked(False)
    d.close()
    w.close()
    w.deleteLater()
    wait(100)


@check("Rollbalken: langsam zeilenweise, schnell bis ans Listenende")
def _drag_scroll():
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    from mhsfm import scrollbar as S
    assert S.rows_per_pixel(0, 1, 60, 800) == 1 and S.rows_per_pixel(800, 1, 60, 800) == 60
    assert S.rows_per_pixel(0, 1, 0.5, 800) == 0.5, "kurze Liste: wie immer"
    assert S.rows_per_pixel(0, 1, 60, 0) == 60, "abgeschaltet"

    def bar(grab=True):
        b = S.DragScrollBar(Qt.Vertical)
        b.setRange(0, 50000)
        b.setPageStep(40)
        b.resize(16, 800)
        b.show()
        wait(20)
        opt = S.QStyleOptionSlider()
        b.initStyleOption(opt)
        h = b.style().subControlRect(S.QStyle.CC_ScrollBar, opt, S.QStyle.SC_ScrollBarSlider, b)
        QTest.mousePress(b, Qt.LeftButton, Qt.NoModifier, h.center())
        assert (b._drag is not None) == grab, "Griff gefasst" if grab else "abgeschaltet: normaler Qt-Rollbalken"
        return b, h.center().y()

    def drag(b, y0, dy, px_per_s, steps):
        t, y = 100.0, y0
        for _ in range(steps):
            y += dy
            t += abs(dy) / px_per_s
            b.drag_to(y, t)
        return y

    b, y = bar()
    y = drag(b, y, 1, 50, 100)  # langsam 100 Pixel nach unten
    assert 90 <= b.value() <= 110, f"langsam: etwa 1 Zeile/Pixel, nicht {b.value()}"
    slow = b.value()
    drag(b, y, -1, 50, 50)
    assert abs(b.value() - (slow - 50)) <= 5, f"langsam zurück: {b.value()}"
    _, span = b._track()
    drag(b, y - 50, 5, 3000, 2 * span // 5)  # schnell bis über das Bahnende
    assert b.value() == 50000, f"schnell: Listenende erreicht, nicht {b.value()}"
    QTest.mouseRelease(b, Qt.LeftButton, Qt.NoModifier, QPoint(8, 790))
    assert b._drag is None and not b.isSliderDown()

    b, y = bar()  # schnell von Anfang an: wie ein normaler Balken
    drag(b, y, 10, 3000, 20)  # die gemessene Geschwindigkeit braucht ein paar Ereignisse, um anzusteigen
    normal = 200 * 50000 / b._track()[1]
    assert 0.85 * normal < b.value() <= normal, f"{b.value()} statt etwa {normal:.0f}"
    S.set_fast(0)
    try:
        b, y = bar(grab=False)
        QTest.mouseRelease(b, Qt.LeftButton)
    finally:
        S.set_fast(800)


@check("Kopieren großer Dateien: übertragen, Rate und Restzeit (min:sec)")
def _eta():
    from mhsfm import fileops as F
    assert [F.fmt_duration(x) for x in (0, 5, 65, 754.4, 3599, 3600, 5652)] == \
        ["0:00", "0:05", "1:05", "12:34", "59:59", "1:00:00", "1:34:12"]
    m = F.RateMeter()
    t = 100.0
    assert m.rate(t + 10) is None  # noch nichts übertragen (übersprungene Dateien starten die Uhr nicht)
    m.start(t)  # erste Datei beginnt
    for i in range(1, 11):  # 10 s lang 10 MB/s
        m.add(10 * 2**20, t + i)
        m.sample(t + i)
    assert abs(m.rate(t + 10) - 10 * 2**20) < 1, m.rate(t + 10)
    assert abs(m.eta(600 * 2**20, t + 10) - 60) < 0.1  # 600 MB bei 10 MB/s: 1:00
    for i in range(11, 41):  # danach 30 s lang 1 MB/s: nur die letzten 20 s zählen
        m.add(2**20, t + i)
        m.sample(t + i)
    assert abs(m.rate(t + 40) - 2**20) < 0.1 * 2**20, m.rate(t + 40) / 2**20
    assert m.eta(2**20, t + 55) != float("inf")  # 15 s ohne Daten: Rate sinkt, Restzeit wächst
    assert m.rate(t + 55) < m.rate(t + 40)
    assert m.eta(2**20, t + 60) == float("inf")  # 20 s ohne Daten: steht (auch ohne neue Meldung)
    # der Worker meldet den Stand mit
    d = os.path.join(tmp, "eta")
    os.makedirs(d)
    src = os.path.join(d, "gross.bin")
    with open(src, "wb") as f:
        f.write(os.urandom(5 * F.CHUNK))
    w = F.FileOpWorker("copy", [(src, os.path.join(d, "kopie.bin"))])
    w.meter.MIN_TIME = 0
    seen = []
    w.progress.connect(lambda pct, name, status: seen.append(status))
    clock = iter(range(1000))
    real = F.time.monotonic
    F.time.monotonic = lambda: float(next(clock))  # jeder Aufruf eine Sekunde später
    try:
        w.run()
    finally:
        F.time.monotonic = real
    print("      ", seen[-1])
    assert seen[-1].startswith("5,0 MB von 5,0 MB · ") and "MB/s · noch 0:00" in seen[-1], seen
    assert any(x.startswith("2,0 MB von 5,0 MB · 1,0 MB/s · noch 0:03") for x in seen), seen
    w = F.FileOpWorker("delete", [(os.path.join(d, "kopie.bin"), None)])
    seen = []
    w.progress.connect(lambda pct, name, status: seen.append(status))
    w.run()
    assert seen == [""], seen  # Löschen: kein Bytestand
    # hängender Lesevorgang: der Dialog fragt selbst nach
    w = F.FileOpWorker("copy", [])
    w.meter.start(0.0)
    w.meter.add(2**20, 1.0)
    w._total = 10 * 2**20
    w._done = 2**20
    assert w.status(30.0) == "1,0 MB von 10,0 MB · Übertragung steht", w.status(30.0)


@check("Netzwerkverbindungen: Art hinter dem Namen, SSH-Befehl")
def _ssh_conn():
    from mhsfm import remote
    from mhsfm.connections import ConnectionsDialog
    assert remote.connection_title({"name": "Homepage", "scheme": "sftp"}) == "Homepage (SFTP)"
    assert remote.ssh_argv({"scheme": "ssh", "host": "srv"})[:3] == ["ssh", "-t", "srv"]
    conn = {"name": "Web", "scheme": "ssh", "host": "srv", "user": "deploy", "port": 2222, "path": "/var/www"}
    argv = remote.ssh_argv(conn)
    assert argv[:5] == ["ssh", "-p", "2222", "-t", "deploy@srv"] and argv[5].startswith("cd /var/www && "), argv
    assert '"' not in argv[5]  # muss unverändert durch cmd.exe
    assert remote.ssh_argv({"scheme": "ssh", "host": "srv", "path": "~/a b"})[-1].startswith("cd ~/'a b' && ")
    assert remote.build_url(conn) == "ssh -p 2222 deploy@srv, Startverzeichnis /var/www"
    assert "Web (SSH)" in remote.ssh_command(conn)
    if not IS_WIN and shutil.which("bash") and shutil.which("base64"):
        # Gegenseite nachstellen: Debian-.bashrc setzt den Titel im Prompt – danach steht dort der Verbindungsname
        import subprocess
        home = os.path.join(tmp, "ssh-home")
        os.makedirs(os.path.join(home, "www"))
        with open(os.path.join(home, ".bashrc"), "w") as f:
            f.write("PS1='\\[\\e]0;\\u@\\h: \\w\\a\\]\\u@\\h:\\w\\$ '\n")
        remote_cmd = remote.ssh_argv(dict(conn, path="~/www"))[-1]
        r = subprocess.run(["bash", "-c", remote_cmd], input='echo "PS1=$PS1"; __mhs_set_title; exit\n',
                           capture_output=True, text=True, timeout=20,
                           env={"HOME": home, "SHELL": "/bin/bash", "PATH": os.environ["PATH"], "TERM": "dumb"})
        out = r.stdout
        assert "PS1=\\u@\\h:\\w\\$ " in out and "\x1b]0;Web (SSH)\x07" in out, (out, r.stderr)
    ssh = {"name": "Shell", "scheme": "ssh", "host": "srv", "save_password": True}
    assert not remote.uses_password(ssh) and remote.saved_password(ssh) is None
    dlg = ConnectionsDialog([{"name": "Homepage", "scheme": "sftp", "host": "h"}, ssh])
    assert [dlg.list.item(i).text() for i in range(2)] == ["Homepage (SFTP)", "Shell (SSH)"]
    dlg.list.setCurrentRow(1)
    assert not dlg.password.isEnabled() and dlg.b_connect.text() == "Terminal öffnen"
    dlg.name.setText("Server")
    assert dlg.list.item(1).text() == "Server (SSH)"
    dlg.list.setCurrentRow(0)
    assert dlg.b_connect.text() == "Verbinden"
    dlg.deleteLater()


@check("Schlüsselbund")
def _keyring():
    import keyring
    print("      Backend:", keyring.get_keyring())
    keyring.set_password(APP_NAME + "-Test", "smb://ci@example:445", "pw-ä")
    try:
        assert keyring.get_password(APP_NAME + "-Test", "smb://ci@example:445") == "pw-ä"
    finally:
        keyring.delete_password(APP_NAME + "-Test", "smb://ci@example:445")


if IS_WIN:
    @check("Windows-SFTP: echte Verbindung über SSHFS-Win (OpenSSH-Server im Build)")
    def _win_sftp_real():
        from mhsfm import remote_win as R
        user, pw = os.environ.get("MHSFM_SFTP_USER"), os.environ.get("MHSFM_SFTP_PW")
        print("      SSHFS-Win installiert:", R.sshfs_installed())
        if not user:
            print("      kein Testserver eingerichtet (MHSFM_SFTP_USER fehlt) – übersprungen")
            return
        assert R.sshfs_installed()
        conn = {"scheme": "sftp", "host": "localhost", "user": user, "path": "daten"}
        root, full, _t = R.unc_parts(conn)
        res = []
        m = R.Mounter(full, conn, lambda retry: None if retry else pw)
        m.output.connect(lambda t: print("      ", t))
        m.finished.connect(lambda ok, msg: res.append((ok, msg)))
        m.start()
        for _ in range(300):
            if res:
                break
            wait(100)
        assert res and res[0][0], res
        try:
            with open(os.path.join(full, "hallo.txt")) as f:
                assert f.read().strip() == "hallo sftp"
            print("      Inhalt:", sorted(os.listdir(full)), "Rechte laut SSHFS-Win:", oct(os.stat(full).st_mode))
            # Schreiben hängt an den Unix-Rechten, die der Server meldet; der Windows-SSH-Server des Builds
            # meldet sie anders als ein Linux-Webserver – hier nur protokollieren
            try:
                with open(os.path.join(full, "neu.txt"), "w") as f:
                    f.write("über SFTP geschrieben")
                print("      Schreiben: OK", "neu.txt" in os.listdir(full))
            except OSError as e:
                print("      Schreiben nicht möglich:", e)
        finally:
            print("      trennen:", R.unmount(root) or "OK")


    @check("Windows-Netzwerk: API-Aufrufe")
    def _winnet():
        from mhsfm import remote, remote_win as R
        assert remote.available()
        print("      Fehlertext 5:", R.error_text(5))
        names, rc = R.net_share_enum("localhost")
        print("      NetShareEnum(localhost):", rc, names)
        assert isinstance(rc, int)
        # eine Freigabe anlegen und darüber verbinden
        share = os.path.join(tmp, "freigabe")
        os.makedirs(share)
        with open(os.path.join(share, "hallo.txt"), "w") as f:
            f.write("hallo")
        import subprocess
        r = subprocess.run(["net", "share", f"mhsci={share}", "/grant:everyone,full"], capture_output=True, text=True)
        print("      net share:", r.returncode, r.stdout.strip() or r.stderr.strip())
        if r.returncode == 0:
            try:
                shares, err, _auth = remote.list_shares("localhost")
                print("      list_shares:", shares, err)
                assert "mhsci" in shares, shares
                rc = R.add_connection("\\\\localhost\\mhsci")
                print("      WNetAddConnection2:", rc, R.error_text(rc) if rc else "")
                assert rc == 0
                R._session["\\\\localhost\\mhsci"] = "mhsci auf localhost (SMB)"
                assert R.entry_for("\\\\LOCALHOST\\mhsci\\Unterordner")
                assert os.path.isfile("\\\\localhost\\mhsci\\hallo.txt")
                assert R.unmount("\\\\localhost\\mhsci") == ""
            finally:
                subprocess.run(["net", "share", "mhsci", "/delete", "/y"], capture_output=True)
        rc = R.add_connection("\\\\gibt-es-nicht.invalid\\x", "u", "p")
        print("      Verbindung ins Leere:", rc, R.error_text(rc))
        assert rc != 0
        root, full, _t = R.unc_parts({"scheme": "davs", "host": "cloud.example.com", "port": 443,
                                      "path": "/remote.php/dav"})
        assert full == "\\\\cloud.example.com@SSL\\DavWWWRoot\\remote.php\\dav", full


@check("Kontextmenü bleibt offen, wenn sich die Maus beim Rechtsklick etwas bewegt")
def _menu_guard():
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QMenu
    from mhsfm.qtutil import run_modal

    def right_click(delay):
        """Menü öffnen, nach delay ms mit der rechten Taste auf den ersten Eintrag klicken."""
        hit, still_open = [], []
        m = QMenu()
        a = m.addAction("Test", lambda: hit.append(1))
        m.addAction("Zweiter Eintrag")

        def click():
            pos = m.actionGeometry(a).center()
            for i in range(10):  # Qt wertet das Loslassen erst nach einigen Bewegungen aus
                QTest.mouseMove(m, pos + QPoint(i % 2, 0))
            QTest.mouseClick(m, Qt.RightButton, Qt.NoModifier, pos)
            still_open.append(m.isVisible())
            m.close()
        QTimer.singleShot(delay, click)
        run_modal(m, QPoint(50, 50))
        return bool(hit), still_open[0]

    assert right_click(20) == (False, True), "Rechtsklick direkt nach dem Öffnen schließt das Menü"
    late = QApplication.doubleClickInterval() + 200
    assert right_click(late) == (True, False), "späterer Rechtsklick wählt den Eintrag nicht aus"


assert not os.path.exists(os.path.expanduser("~/.config/MHSFileManager/MHSFileManager.conf")) or \
    os.path.getmtime(os.path.expanduser("~/.config/MHSFileManager/MHSFileManager.conf")) < _start, \
    "echte Einstellungen verändert"
shutil.rmtree(tmp, ignore_errors=True)
print("\nFehlgeschlagen: " + ", ".join(failed) if failed else "\nAlles OK")
sys.exit(1 if failed else 0)

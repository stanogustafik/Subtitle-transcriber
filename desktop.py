"""Desktopová aplikácia: okno s rozhraním (pywebview). Spustenie: python desktop.py"""
import os
import sys
from pathlib import Path

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def selftest() -> None:
    """Kontrola zabalenej aplikácie (používa sa pri buildoch)."""
    import certifi  # noqa: F401 – kurz ECB cez https
    from google import genai  # noqa: F401

    from subtitler import costs, i18n, media, store  # noqa: F401
    from subtitler.pipeline import prompt_file

    import tkinter  # noqa: F401 – dialógy v záložnom režime

    from subtitler import server  # noqa: F401

    files = [ROOT / "ui" / "index.html", ROOT / "ui" / "i18n.js", ROOT / "ui" / "app.js"]
    files += [prompt_file(l) for l in i18n.UI_LANGS]
    for f in files:
        assert f.exists(), f"missing {f}"
    print("selftest ok:", media.ffmpeg_exe())


def unblock_files() -> None:
    """Windows: súbory z rozbaleného ZIPu stiahnutého z internetu majú značku Zone.Identifier a Windows
    môže odmietnuť načítať ich DLL (pythonnet -> "Failed to resolve Python.Runtime.Loader.Initialize").
    Značku odstránime (rovnako ako „Odblokovať“ vo Vlastnostiach), skôr než sa okno spustí."""
    if sys.platform != "win32" or os.environ.get("SUBTITLER_NO_UNBLOCK"):  # premenná len pre skúšku v CI
        return
    for base in {ROOT, Path(sys.executable).parent}:
        try:
            for f in base.rglob("*"):
                if f.is_file():
                    try:
                        Path(str(f) + ":Zone.Identifier").unlink()
                    except OSError:
                        pass
        except OSError:
            pass


def bind_drop(window, api) -> None:
    """Drag & drop do okna: plnú cestu súboru dá len pywebview (prehliadač ju z bezpečnostných dôvodov nepozná).
    Výsledok pošle do rozhrania cez window.onFileDropped."""
    import json

    from webview.dom import DOMEventHandler

    def on_drop(event):
        info = api._drop_info(event)
        if info:
            window.evaluate_js(f"window.onFileDropped && window.onFileDropped({json.dumps(info)})")

    doc = window.dom.document
    doc.events.dragover += DOMEventHandler(lambda e: None, True, True)
    doc.events.drop += DOMEventHandler(on_drop, True, True)


def _reg_value(root: str, path: str, name: str):
    try:
        import winreg

        with winreg.OpenKey(getattr(winreg, root), path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except Exception:  # noqa: BLE001
        return None


def diagnostics() -> dict:
    """Údaje o počítači, ktoré vysvetlia, prečo sa okno neotvorilo (žiadne osobné údaje okrem cesty k aplikácii)."""
    import platform

    exe = str(Path(sys.executable).parent)
    d = {"windows": platform.platform(), "app_dir": exe, "app_dir_ascii": exe.isascii(),
         "dotnet_release": None, "webview2": None, "zone_marked_left": None}
    if sys.platform == "win32":
        d["dotnet_release"] = _reg_value("HKEY_LOCAL_MACHINE", r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full", "Release")
        wv = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
        for root, sub in (("HKEY_LOCAL_MACHINE", "WOW6432Node\\"), ("HKEY_LOCAL_MACHINE", ""), ("HKEY_CURRENT_USER", "")):
            v = _reg_value(root, rf"SOFTWARE\{sub}Microsoft\EdgeUpdate\Clients\{wv}", "pv")
            if v and v != "0.0.0.0":
                d["webview2"] = v
                break
        d["zone_marked_left"] = sum(1 for f in ROOT.rglob("*.dll") if Path(str(f) + ":Zone.Identifier").exists())
    return d


def window_problem(tb: str, d: dict) -> str:
    """Krátke vysvetlenie pre používateľa: kód príčiny, ktorý rozhranie preloží."""
    rel = d.get("dotnet_release")
    if sys.platform == "win32" and (rel is None or rel < 461808):  # .NET Framework 4.7.2
        return "dotnet"
    if d.get("zone_marked_left"):
        return "blocked"
    if not d.get("app_dir_ascii"):
        return "path"
    if sys.platform == "win32" and not d.get("webview2"):
        return "webview2"
    return "unknown"


def run_window(api, on_start=None) -> bool:
    """Natívne okno. Vráti False, ak sa nedá spustiť (napr. chýba .NET/pythonnet).
    on_start(window) beží vo vlákne po štarte okna (používa ho --smoketest)."""
    try:
        import webview

        window = webview.create_window(
            "Subtitle Transcriber", url=str(ROOT / "ui" / "index.html"), js_api=api,
            width=1180, height=860, min_size=(900, 660), background_color="#f4f1ea", text_select=True)
        api._window = window
        window.events.loaded += lambda: bind_drop(window, api)
        if on_start:
            webview.start(on_start, (window,))
        else:
            webview.start()
        return True
    except Exception:  # noqa: BLE001
        import traceback

        tb = traceback.format_exc()
        try:
            d = diagnostics()
        except Exception:  # noqa: BLE001
            d = {}
        import json

        api._window_error = tb + "\n" + json.dumps(d, ensure_ascii=False, indent=1)
        api._window_problem = window_problem(tb, d)
        try:
            from subtitler.store import user_dir

            f = user_dir() / "window-error.txt"
            f.write_text(api._window_error, encoding="utf-8")
            api._window_error_file = str(f)
        except Exception:  # noqa: BLE001
            pass
        api._window = None
        return False


def run_browser(api) -> None:
    """Záložný režim: rozhranie v predvolenom prehliadači na 127.0.0.1. Dialógy na výber súboru otvára Python
    (na Windowse natívny dialóg cez comdlg32, inde tkinter), lebo prehliadač cestu k súboru neprezradí."""
    from subtitler import windialog
    from subtitler.server import serve

    if windialog.available():
        api.native_dialogs = True
    else:
        try:
            import tkinter  # noqa: F401

            api.native_dialogs = True
        except ImportError:
            pass
    serve(api, ROOT / "ui", open_browser=True, allow_dialogs=api.native_dialogs, auto_exit=True)


def _close_file_dialogs() -> int:
    """Windows: zatvorí otvorené dialógy (#32770) tohto procesu. Vráti, koľko ich bolo."""
    import ctypes
    import os
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if pid.value == os.getpid() and cls.value == "#32770" and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    for h in found:
        user32.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE = Zrušiť
    return len(found)


def smoke_file_dialog(window) -> str:
    """Tlačidlo „Vybrať“ cez most JS -> Python: dialóg sa musí naozaj otvoriť (potom ho zavrieme)."""
    import time

    window.evaluate_js("window.__pick = 'pending'; window.pywebview.api.pick_file('media')"
                       ".then(r => window.__pick = 'done:' + JSON.stringify(r), e => window.__pick = 'error:' + e)")
    opened = 0
    for _ in range(40):
        time.sleep(0.5)
        if sys.platform == "win32":
            opened = _close_file_dialogs()
            if opened:
                break
        state = window.evaluate_js("window.__pick")
        if state != "pending":
            return f"chyba: dialóg sa neotvoril, výsledok {state}"
    else:
        return "chyba: dialóg sa do 20 s neotvoril"
    for _ in range(20):
        time.sleep(0.5)
        state = window.evaluate_js("window.__pick")
        if state != "pending":
            return f"ok: dialóg sa otvoril a zavrel ({state})" if state.startswith("done") else f"chyba: {state}"
    return "chyba: dialóg sa nezavrel"


def smoketest(out: Path, browser: bool) -> int:
    """Skúška zabalenej aplikácie na Windows runneri v CI (tests/smoke_windows.ps1): naozaj spustí okno
    (alebo záložný režim v prehliadači), overí, že rozhranie načítalo dáta z Pythonu, a výsledok zapíše
    do JSON súboru (aplikácia je bez konzoly). Návratový kód 0 = v poriadku."""
    import json
    import threading
    import time
    import traceback

    marked = [str(f.relative_to(ROOT)) for f in ROOT.rglob("*.dll")
              if sys.platform == "win32" and Path(str(f) + ":Zone.Identifier").exists()]
    res: dict = {"mode": "browser" if browser else "window", "ok": False,
                 "zone_marked_dlls_before_unblock": len(marked)}
    try:
        from subtitler.api import Api, VERSION

        unblock_files()
        api = Api()
        if browser:
            import urllib.request

            from subtitler import windialog
            from subtitler.server import serve

            api.native_dialogs = windialog.available()  # ako run_browser
            ready: list = []
            threading.Thread(target=serve, args=(api, ROOT / "ui"),
                             kwargs={"on_ready": ready.append, "allow_dialogs": api.native_dialogs},
                             daemon=True).start()
            for _ in range(100):
                if ready:
                    break
                time.sleep(0.1)
            url = ready[0]
            base = url.rsplit("/", 1)[0]
            for name in ("index.html", "app.js", "i18n.js"):
                urllib.request.urlopen(f"{base}/{name}", timeout=10).read()
            req = urllib.request.Request(f"{base}/api/get_state", data=b"[]", method="POST")
            state = json.loads(urllib.request.urlopen(req, timeout=30).read())
            assert state["version"] == VERSION, state.get("version")
            assert state["desktop"], "v režime prehliadača nie je dostupný výber súboru"
            res.update(ui=f"v{state['version']}")
            # „Vybrať“ v prehliadači: Python musí otvoriť natívny dialóg (potom ho zavrieme)
            got: list = []

            def pick():
                try:
                    r = urllib.request.Request(f"{base}/api/pick_file", data=b'["media"]', method="POST")
                    got.append("done:" + urllib.request.urlopen(r, timeout=60).read().decode())
                except Exception as e:  # noqa: BLE001
                    got.append(f"error:{e}")

            threading.Thread(target=pick, daemon=True).start()
            opened = 0
            for _ in range(40):
                time.sleep(0.5)
                opened = _close_file_dialogs()
                if opened or got:
                    break
            for _ in range(40):
                if got:
                    break
                time.sleep(0.5)
            res["dialog"] = f"otvorený: {opened}, výsledok: {got[0] if got else 'žiadny'}"
            res.update(ok=bool(opened) and bool(got) and got[0] == "done:null")
        else:
            def check(window):
                seen = None
                try:
                    if not window.events.loaded.wait(90):
                        raise RuntimeError("stránka v okne sa nenačítala do 90 s")
                    js = ("JSON.stringify({api: !!(window.pywebview && window.pywebview.api),"
                          " version: document.getElementById('app-version').textContent,"
                          " tagline: (document.querySelector('[data-i18n=\"tagline\"]') || {}).textContent || ''})")
                    for _ in range(120):
                        seen = json.loads(window.evaluate_js(js))
                        if seen["api"] and seen["version"] == f"v{VERSION}" and seen["tagline"].strip():
                            res.update(ui=seen)
                            res["dialog"] = smoke_file_dialog(window)
                            res.update(ok=res["dialog"].startswith("ok"))
                            break
                        time.sleep(0.5)
                    else:
                        res["ui"] = seen
                        # priame volanie mostu, aby bolo v logu vidno, či chyba je v Pythone alebo v app.js
                        got: list = []
                        done = threading.Event()
                        window.evaluate_js(
                            "window.pywebview.api.get_state().then(s => 'ok ' + s.version, e => 'chyba ' + e)",
                            lambda r: (got.append(r), done.set()))
                        done.wait(20)
                        res["direct_get_state"] = got[0] if got else "bez odpovede do 20 s"
                        raise RuntimeError("rozhranie v okne nevykreslilo verziu a texty z Pythonu")
                except Exception:  # noqa: BLE001
                    res["error"] = traceback.format_exc()
                finally:
                    window.destroy()

            if not run_window(api, check):
                res["error"] = "okno sa nespustilo:\n" + getattr(api, "_window_error", "")
    except Exception:  # noqa: BLE001
        res["error"] = traceback.format_exc()
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if res["ok"] else 1


def main() -> None:
    if "--selftest" in sys.argv:
        selftest()
        return
    if "--smoketest" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--smoketest") + 1])
        sys.exit(smoketest(out, "--browser" in sys.argv))
    from subtitler.api import Api

    unblock_files()
    api = Api()
    if "--browser" in sys.argv or not run_window(api):
        run_browser(api)


if __name__ == "__main__":
    main()

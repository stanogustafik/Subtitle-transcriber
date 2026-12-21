"""Desktopová aplikácia: okno s rozhraním (pywebview). Spustenie: python desktop.py"""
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
    if sys.platform != "win32":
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


def run_window(api) -> bool:
    """Natívne okno. Vráti False, ak sa nedá spustiť (napr. chýba .NET/pythonnet)."""
    try:
        import webview

        window = webview.create_window(
            "Subtitle Transcriber", url=str(ROOT / "ui" / "index.html"), js_api=api,
            width=1180, height=860, min_size=(900, 660), background_color="#f4f1ea", text_select=True)
        api._window = window
        webview.start()
        return True
    except Exception:  # noqa: BLE001
        import traceback

        try:
            from subtitler.store import user_dir

            (user_dir() / "window-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        api._window = None
        return False


def run_browser(api) -> None:
    """Záložný režim: rozhranie v predvolenom prehliadači na 127.0.0.1, dialógy cez tkinter."""
    from subtitler.server import serve

    try:
        import tkinter  # noqa: F401

        api.native_dialogs = True
    except ImportError:
        pass
    serve(api, ROOT / "ui", open_browser=True, allow_dialogs=api.native_dialogs, auto_exit=True)


def main() -> None:
    if "--selftest" in sys.argv:
        selftest()
        return
    from subtitler.api import Api

    unblock_files()
    api = Api()
    if "--browser" in sys.argv or not run_window(api):
        run_browser(api)


if __name__ == "__main__":
    main()

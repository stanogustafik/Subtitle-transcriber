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

    files = [ROOT / "ui" / "index.html", ROOT / "ui" / "i18n.js", ROOT / "ui" / "app.js"]
    files += [prompt_file(l) for l in i18n.UI_LANGS]
    for f in files:
        assert f.exists(), f"missing {f}"
    print("selftest ok:", media.ffmpeg_exe())


def main() -> None:
    if "--selftest" in sys.argv:
        selftest()
        return
    import webview

    from subtitler.api import Api

    api = Api()
    window = webview.create_window(
        "Subtitle Transcriber", url=str(ROOT / "ui" / "index.html"), js_api=api,
        width=1180, height=860, min_size=(900, 660), background_color="#f4f1ea", text_select=True)
    api.window = window
    webview.start()


if __name__ == "__main__":
    main()

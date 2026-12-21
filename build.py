"""Zostavenie aplikácie pre aktuálny systém:
    Windows -> dist/SubtitleTranscriber-windows.zip (priečinok s .exe; onedir, nie onefile –
               jednosúborový samorozbaľovací .exe antivírusy a SmartScreen blokujú oveľa častejšie)
    macOS   -> dist/Subtitle Transcriber.app       (+ zip na zdieľanie)
Spustenie: python build.py   (najprv: pip install -r requirements.txt pyinstaller)"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "SubtitleTranscriber"
PRETTY = "Subtitle Transcriber"

args = [
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
    "--name", NAME,
    "--add-data", f"ui{';' if sys.platform == 'win32' else ':'}ui",
    "--add-data", f"config{';' if sys.platform == 'win32' else ':'}config",
    "--collect-all", "imageio_ffmpeg",
    "desktop.py",
]
if sys.platform == "win32":
    args[5:5] = ["--onedir", "--noupx", "--icon", "build_assets/icon.ico"]
elif sys.platform == "darwin":
    args[5:5] = ["--icon", "build_assets/icon.icns", "--osx-bundle-identifier", "app.subtitletranscriber"]

subprocess.run(args, cwd=ROOT, check=True)

dist = ROOT / "dist"
if sys.platform == "win32":
    exe = dist / NAME / f"{NAME}.exe"
    subprocess.run([str(exe), "--selftest"], check=True)
    shutil.copy2(ROOT / "docs" / "WINDOWS.txt", dist / NAME / "PRECITAJ_SI.txt")
    # .NET Framework inak odmietne načítať Python.Runtime.dll so značkou „stiahnuté z internetu“, ak sa značka
    # nedá odstrániť (napr. v C:\Program Files bez práv správcu) -> okno by nenaštartovalo.
    shutil.copy2(ROOT / "build_assets" / "app.exe.config", dist / NAME / f"{NAME}.exe.config")
    zip_path = shutil.make_archive(str(dist / f"{NAME}-windows"), "zip", dist, NAME)
    print("Hotovo:", exe, "a", zip_path)
elif sys.platform == "darwin":
    app = dist / f"{NAME}.app"
    pretty = dist / f"{PRETTY}.app"
    if pretty.exists():
        shutil.rmtree(pretty)
    app.rename(pretty)
    subprocess.run([str(pretty / "Contents" / "MacOS" / NAME), "--selftest"], check=True)
    zip_path = dist / f"{NAME}-mac.zip"
    subprocess.run(["ditto", "-c", "-k", "--keepParent", str(pretty), str(zip_path)], check=True)
    print("Hotovo:", pretty, "a", zip_path)
else:
    subprocess.run([str(dist / NAME / NAME), "--selftest"], check=True)
    print("Hotovo:", dist / NAME)

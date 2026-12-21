"""ffmpeg: dĺžka súboru, vytiahnutie zvuku po kúskoch a plán kúskov s prekrytím.

ffmpeg je priložený cez imageio-ffmpeg, inak sa použije systémový.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .i18n import AppError

# na Windowse nenechať ffmpeg otvoriť čierne okno konzoly
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def ffmpeg_exe() -> str:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001 – balík chýba alebo nemá binárku pre túto platformu
        pass
    exe = shutil.which("ffmpeg")
    if not exe:
        raise AppError("ffmpeg_missing")
    return exe


def duration(media: str | Path) -> float:
    """Dĺžka videa/audia v sekundách (z `ffmpeg -i`, ffprobe netreba)."""
    proc = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(media)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          creationflags=_NO_WINDOW)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not m:
        raise AppError("video_unreadable")
    h, mnt, s = m.groups()
    return int(h) * 3600 + int(mnt) * 60 + float(s)


@dataclass
class Chunk:
    index: int
    core_start: float   # titulky, ktoré začínajú v [core_start, core_end), patria tomuto úseku
    core_end: float
    audio_start: float  # zvuk úseku siaha o `overlap` na každú stranu
    audio_end: float

    @property
    def audio_len(self) -> float:
        return self.audio_end - self.audio_start


def plan_chunks(total: float, chunk_seconds: float = 600.0, overlap: float = 10.0) -> list[Chunk]:
    """Rozdelí [0, total] na úseky; zvuk každého presahuje do susedov o `overlap` sekúnd."""
    chunk_seconds = max(30.0, chunk_seconds)
    n = max(1, int(-(-total // chunk_seconds)))
    size = total / n  # rovnomerné úseky, aby posledný nebol zbytočne krátky
    out = []
    for i in range(n):
        a, b = i * size, (i + 1) * size
        out.append(Chunk(i, a, b if i < n - 1 else float("inf"),
                         max(0.0, a - overlap), min(total, b + overlap)))
    return out


def extract_audio(media: str | Path, dest: str | Path, start: float, length: float) -> Path:
    """Vytiahne len zvuk (mono, 16 kHz, mp3 ~48 kb/s) – stačí na reč a je malý na nahranie."""
    dest = Path(dest)
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
           "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(media),
           "-vn", "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", "48k", str(dest)]
    proc = subprocess.run(cmd, capture_output=True, creationflags=_NO_WINDOW)
    if proc.returncode != 0 or not dest.exists() or dest.stat().st_size == 0:
        raise AppError("ffmpeg_failed")
    return dest

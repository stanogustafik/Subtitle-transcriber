"""SRT: čítanie, zápis a rozloženie textu do riadkov podľa nastavených limitov."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Cue:
    start: float  # sekundy
    end: float
    text: str
    kind: str = "speech"  # speech | sound | song (len pri tvorbe, do SRT sa nezapisuje)


_TS = r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
_SRT_TIME = re.compile(_TS + r"\s*-->\s*" + _TS)
_TAG = re.compile(r"<[^>]+>|\{\\[^}]*\}")


def _secs(h, m, s, ms) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def read_text(path: str | Path) -> str:
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp1250", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse(path: str | Path) -> list[Cue]:
    """Načíta SRT; riadky titulku zostanú oddelené znakom nového riadku."""
    text = read_text(path).replace("\r\n", "\n").replace("\r", "\n")
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", text):
        lines = [l for l in block.strip().split("\n") if l.strip()]
        for i, line in enumerate(lines):
            m = _SRT_TIME.search(line)
            if m:
                g = m.groups()
                body = "\n".join(_TAG.sub("", l).strip() for l in lines[i + 1:])
                if body.strip():
                    cues.append(Cue(_secs(*g[:4]), _secs(*g[4:]), body.strip()))
                break
    return cues


def ts(t: float) -> str:
    t = max(0.0, t)
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms % 3600000 // 60000:02d}:{ms % 60000 // 1000:02d},{ms % 1000:03d}"


def fmt(t: float) -> str:
    """Čas pre log: mm:ss alebo h:mm:ss."""
    t = int(t)
    return f"{t // 3600:d}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


def to_srt(cues: list[Cue]) -> str:
    out = []
    for i, c in enumerate(cues, 1):
        out.append(f"{i}\n{ts(c.start)} --> {ts(c.end)}\n{c.text}\n")
    return "\n".join(out)


ENCODINGS = {"ansi": "cp1250", "utf-8": "utf-8", "utf-8-bom": "utf-8-sig"}  # ANSI = Windows-1250 (SK/CS)
_FALLBACK = {"\u2212": "-", "\u2010": "-", "\u2011": "-", "\u00a0": " ", "\u202f": " ", "\u2009": " ", "\u2032": "'",
             "\u2033": '"', "\u2026": "...", "\u266a": "#", "\u266b": "#"}


def encode_text(text: str, encoding: str = "ansi") -> tuple[bytes, list[str]]:
    """Text -> bajty v zvolenom kódovaní. Znaky, ktoré ANSI (Windows-1250) nemá, sa nahradia podobným znakom
    (bez diakritiky, prípadne „?“). Vráti aj zoznam nahradených znakov (na upozornenie)."""
    import unicodedata

    enc = ENCODINGS.get(encoding, encoding)
    out, bad = [], []
    for ch in text:
        try:
            out.append(ch.encode(enc))
            continue
        except UnicodeEncodeError:
            pass
        bad.append(ch)
        alt = _FALLBACK.get(ch) or unicodedata.normalize("NFKD", ch).encode(enc, "ignore").decode(enc) or "?"
        out.append(alt.encode(enc, "replace"))
    return b"".join(out), bad


def write(cues: list[Cue], path: str | Path, encoding: str = "utf-8") -> tuple[Path, list[str]]:
    """Zapíše SRT (riadky CRLF ako bežné SRT editory na Windowse). Vráti cestu a nahradené znaky."""
    path = Path(path)
    data, bad = encode_text(to_srt(cues).replace("\r\n", "\n").replace("\n", "\r\n"), encoding)
    path.write_bytes(data)
    return path, bad


# ---------------------------------------------------------------- rozloženie riadkov
def _greedy(words: list[str], width: int) -> list[str]:
    lines, cur = [], ""
    for w in words:
        while len(w) > width:  # slovo dlhšie než riadok: tvrdé rozdelenie
            room = width - len(cur) - (1 if cur else 0)
            if room < 4 and cur:
                lines.append(cur)
                cur = ""
                continue
            head, w = w[:room if cur else width], w[room if cur else width:]
            lines.append((cur + " " + head).strip())
            cur = ""
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= width:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def wrap_paragraph(text: str, max_chars: int) -> list[str]:
    """Zalomí odsek na čo najmenej riadkov (max. `max_chars` znakov) a riadky vyrovná."""
    words = text.split()
    if not words:
        return []
    base = _greedy(words, max_chars)
    n = len(base)
    if n == 1:
        return base
    lo = max(len(max(words, key=len)), math.ceil(len(" ".join(words)) / n))
    for width in range(lo, max_chars + 1):  # najmenšia šírka, pri ktorej to stále vyjde na n riadkov
        lines = _greedy(words, width)
        if len(lines) <= n:
            return lines
    return base


def layout(text: str, max_chars: int, max_lines: int) -> list[list[str]]:
    """Text -> skupiny riadkov; každá skupina má najviac `max_lines` riadkov (= jeden titulok).

    Odseky (riadky začínajúce pomlčkou pri zmene hovoriaceho) sa zalamujú osobitne.
    Ak sa text nezmestí do jedného titulku, rozdelí sa na viac titulkov.
    """
    max_chars, max_lines = max(10, int(max_chars)), max(1, int(max_lines))
    lines: list[str] = []
    for para in text.split("\n"):
        wrapped = wrap_paragraph(para.strip(), max_chars)
        lines += wrapped
    groups, i = [], 0
    while i < len(lines):
        groups.append(lines[i:i + max_lines])
        i += max_lines
    return groups

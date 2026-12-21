"""Hlavný tok: video/audio → zvuk po kúskoch → Gemini → titulky → SRT."""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from string import Template
from typing import Callable

from . import backend, costs, i18n, media, srt
from .srt import Cue

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
PROMPTS = ROOT / "config" / "prompts"

AUTO = "auto"  # „iný/neznámy jazyk“ v dvojici jazykov


def prompt_file(lang: str) -> Path:
    return PROMPTS / f"system.{i18n.norm(lang)}.md"


@dataclass
class Settings:
    media: Path
    out: Path
    lang: str = "en"                     # jazyk rozhrania = jazyk promptu, logu a chýb
    pairs: list = field(default_factory=lambda: [{"audio": "sk", "subs": "sk"}])  # jazyk reči → jazyk titulkov
    max_chars: int = 34
    max_lines: int = 2
    song_mark: bool = True
    song_prefix: str = ""                # "" = predvolené podľa jazyka rozhrania
    song_max_chars: int = 34
    song_max_lines: int = 1
    dash_space: bool = True              # „- Text“ alebo „-Text“ (ráta sa do limitu znakov)
    encoding: str = "ansi"               # SRT: ansi (Windows-1250) | utf-8 | utf-8-bom
    dash_mode: str = "inside"            # pomlčka: "off" | "inside" (dvaja v titulku) | "turn" (každá nová replika)
    min_dur: float = 1.0                 # s
    max_dur: float = 7.0                 # s
    cps: float = 17.0                    # max. znakov za sekundu (rýchlosť čítania)
    characters: str = ""                 # riadky „Meno = jazyk  # poznámka“
    context: str = ""
    preset: str = ""
    model: str = backend.DEFAULT_MODEL
    effort: str = "medium"
    chunk_seconds: float = 600.0
    overlap: float = 10.0
    work_dir: Path | None = None
    cache_dir: Path | None = None        # hotové úseky (pri zlyhaní sa pri ďalšom spustení nepošlú znova)
    api_key: str = ""
    should_cancel: Callable[[], bool] = lambda: False
    log: Callable[[str], None] = print
    progress: Callable[[float, str], None] = lambda f, msg: None
    debug_json: bool = False             # surové odpovede modelu sa ukladajú len na požiadanie, nie do logu
    usage: costs.Usage = field(default_factory=costs.Usage)

    def __post_init__(self):
        self.lang = i18n.norm(self.lang)

    def t(self, key: str, **kw) -> str:
        return i18n.t(self.lang, key, **kw)


SCHEMA = {
    "type": "object",
    "properties": {
        "cues": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "start": {"type": "number", "description": "Start in seconds from the beginning of the audio."},
                    "end": {"type": "number", "description": "End in seconds from the beginning of the audio."},
                    "kind": {"type": "string", "enum": ["speech", "sound", "song"]},
                    "speaker": {"type": "string"},
                    "language": {"type": "string", "description": "Spoken language code, e.g. sk, cs; empty for sounds."},
                    "text": {"type": "string"},
                },
                "required": ["start", "end", "kind", "speaker", "language", "text"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["cues"],
    "additionalProperties": False,
}

# ---- texty promptu, ktoré skladá program (v jazyku rozhrania) ----
PROMPT_PARTS = {
    "en": {
        "same": "- Speech in {a}: write the subtitles in {a}, exactly as spoken (do not translate).",
        "tr": "- Speech in {a}: write the subtitles in {s} (translate naturally).",
        "any": "- Speech in any other language: write the subtitles in {s}.",
        "auto_audio": "The spoken language is not set; detect it yourself.",
        "rule": "Decide by who is speaking: every subtitle follows the rule of the language that speaker uses. Put the code of the spoken language into `language`.",
        "chars": "## Characters\nUse these names for `speaker`. Language in brackets is the language of that character.",
        "ctx": "## About the programme",
        "speaks": "speaks {l}",
    },
    "sk": {
        "same": "- Reč v jazyku {a}: titulky napíš po {a}, presne ako sa hovorí (neprekladaj).",
        "tr": "- Reč v jazyku {a}: titulky napíš v jazyku {s} (prelož prirodzene).",
        "any": "- Reč v ľubovoľnom inom jazyku: titulky napíš v jazyku {s}.",
        "auto_audio": "Hovorený jazyk nie je nastavený; rozpoznaj ho sám.",
        "rule": "Rozhoduj podľa toho, kto hovorí: každý titulok sa riadi pravidlom jazyka, ktorým daný hovoriaci hovorí. Kód hovoreného jazyka daj do `language`.",
        "chars": "## Postavy\nTieto mená používaj v `speaker`. Jazyk v zátvorke je jazyk danej postavy.",
        "ctx": "## O relácii",
        "speaks": "hovorí: {l}",
    },
    "cs": {
        "same": "- Řeč v jazyce {a}: titulky napiš v jazyce {a}, přesně jak se mluví (nepřekládej).",
        "tr": "- Řeč v jazyce {a}: titulky napiš v jazyce {s} (přelož přirozeně).",
        "any": "- Řeč v jakémkoli jiném jazyce: titulky napiš v jazyce {s}.",
        "auto_audio": "Mluvený jazyk není nastaven; rozpoznej ho sám.",
        "rule": "Rozhoduj podle toho, kdo mluví: každý titulek se řídí pravidlem jazyka, kterým daný mluvčí mluví. Kód mluveného jazyka dej do `language`.",
        "chars": "## Postavy\nTato jména používej v `speaker`. Jazyk v závorce je jazyk dané postavy.",
        "ctx": "## O pořadu",
        "speaks": "mluví: {l}",
    },
}


def parse_characters(text: str) -> list[dict]:
    """Riadky „Meno = jazyk  # poznámka“ (jazyk aj poznámka sú voliteľné)."""
    out = []
    for line in text.splitlines():
        body, _, note = line.partition("#")
        body = body.strip()
        if not body:
            continue
        name, _, lang = (p.strip() for p in body.partition("="))
        if name:
            out.append({"name": name, "lang": lang.lower()[:2] if lang else "", "note": note.strip()})
    return out


def languages_block(s: Settings) -> str:
    p = PROMPT_PARTS[s.lang]
    nm = lambda c: i18n.lang_name(c, s.lang)  # noqa: E731
    lines = []
    for pair in s.pairs:
        a, sub = pair.get("audio") or AUTO, pair.get("subs") or pair.get("audio") or AUTO
        if a == AUTO:
            lines.append(p["any"].format(s=nm(sub)))
        elif a == sub or sub == AUTO:
            lines.append(p["same"].format(a=nm(a)))
        else:
            lines.append(p["tr"].format(a=nm(a), s=nm(sub)))
    if len(s.pairs) > 1:
        lines.append(p["rule"])
    return "\n".join(lines)


def build_system(s: Settings) -> str:
    p = PROMPT_PARTS[s.lang]
    chars = parse_characters(s.characters)
    chars_block = ""
    if chars:
        rows = []
        for c in chars:
            extra = [p["speaks"].format(l=i18n.lang_name(c["lang"], s.lang))] if c["lang"] else []
            if c["note"]:
                extra.append(c["note"])
            rows.append(f"- {c['name']}" + (f" ({'; '.join(extra)})" if extra else ""))
        chars_block = p["chars"] + "\n" + "\n".join(rows) + "\n\n"
    ctx_block = f"{p['ctx']}\n{s.context.strip()}\n" if s.context.strip() else ""
    return Template(prompt_file(s.lang).read_text(encoding="utf-8")).substitute(
        max_chars=s.max_chars, max_lines=s.max_lines,
        song_max_chars=s.song_max_chars, song_max_lines=s.song_max_lines,
        song_prefix=i18n.song_prefix(s.song_prefix, s.lang).strip() + " ",
        languages=languages_block(s), characters=chars_block, context=ctx_block).strip() + "\n"


# ---------------------------------------------------------------- spracovanie odpovedí
def merge_chunk(cues: list[dict], chunk: media.Chunk) -> list[dict]:
    """Posunie časy na čas celého súboru a nechá len titulky, ktoré začínajú v jadre úseku."""
    out = []
    for c in cues:
        start = float(c["start"]) + chunk.audio_start
        end = float(c["end"]) + chunk.audio_start
        if end < start:
            start, end = end, start
        if chunk.core_start <= start < chunk.core_end and (c.get("text") or "").strip():
            out.append({**c, "start": start, "end": end})
    return out


DASH = "- "
DASH_RE = re.compile(r"^\s*[-\u2013\u2014]\s*")


def split_turns(text: str) -> list[str]:
    """Text titulku → repliky. Nová replika začína riadkom s pomlčkou (model ňou označuje zmenu hovoriaceho)."""
    turns: list[str] = []
    for line in text.split("\n"):
        if DASH_RE.match(line) or not turns:
            turns.append(DASH_RE.sub("", line))
        else:
            turns[-1] += " " + line
    return [t.strip() for t in turns if t.strip()]


def speech_groups(turns: list[str], new_turn: bool, mode: str, max_chars: int, max_lines: int,
                  dash: str = DASH) -> list[list[str]]:
    """Repliky → titulky (skupiny riadkov). Pomlčka sa ráta do limitu znakov na riadok.
    new_turn: prvá replika je začiatok novej repliky (iný hovoriaci než v predošlom titulku).
    mode "turn": pomlčka na začiatku každej novej repliky; "inside": len keď sú v jednom titulku dve repliky."""
    width, max_lines = max(10, int(max_chars)), max(1, int(max_lines))
    reserve = len(dash)  # miesto na pomlčku si nechávame vždy, aby sa riadok po jej pridaní nepredĺžil
    groups: list[list[tuple[int, bool, str]]] = []  # (číslo repliky, prvý riadok repliky, text)
    cur: list[tuple[int, bool, str]] = []
    for i, turn in enumerate(turns):
        lines = srt.wrap_paragraph(turn, width - reserve) or [turn]
        for k, line in enumerate(lines):
            if len(cur) >= max_lines or (k == 0 and cur and len(cur) + len(lines) > max_lines):
                groups.append(cur)
                cur = []
            cur.append((i, k == 0, line))
    if cur:
        groups.append(cur)
    out = []
    for g in groups:
        several = len({i for i, _, _ in g}) > 1
        lines = []
        for n, (i, first, line) in enumerate(g):
            if mode == "turn":
                put = first and (i > 0 or new_turn)
            else:  # inside: každý hovoriaci v spoločnom titulku dostane pomlčku na svojom prvom riadku
                put = several and (first or n == 0)
            lines.append((dash if put else "") + line)
        out.append(lines)
    return out


def format_cues(raw: list[dict], s: Settings) -> list[Cue]:
    """Surové titulky od modelu → hotové: veľké písmená pri zvukoch, označenie piesne, pomlčky pri replikách,
    limity riadkov, časovanie."""
    prefix = i18n.song_prefix(s.song_prefix, s.lang)
    raw = sorted(raw, key=lambda c: (c["start"], c["end"]))
    out: list[Cue] = []
    in_song_until = -1e9
    last_speaker: str | None = None  # None = nevieme (začiatok, alebo titulok s viacerými hovoriacimi)
    for c in raw:
        kind = c.get("kind") if c.get("kind") in ("speech", "sound", "song") else "speech"
        text = re.sub(r"[ \t]+", " ", (c.get("text") or "").replace("\r", "")).strip()
        text = "\n".join(l.strip() for l in text.split("\n") if l.strip())
        if not text:
            continue
        if kind == "sound":
            text = text.upper()
        max_chars, max_lines = (s.song_max_chars, s.song_max_lines) if kind == "song" else (s.max_chars, s.max_lines)
        if kind == "song":
            first = c["start"] - in_song_until > 5.0  # nová pieseň, ak je od predošlej titulku pauza
            in_song_until = c["end"]
            if first and s.song_mark and prefix and not text.upper().startswith(prefix.strip().upper()):
                text = prefix + text
        if kind == "speech" and s.dash_mode in ("inside", "turn"):
            turns = split_turns(text)
            speaker = (c.get("speaker") or "").strip().casefold()
            new_turn = last_speaker is None or not speaker or speaker != last_speaker
            groups = speech_groups(turns, new_turn, s.dash_mode, max_chars, max_lines, DASH if s.dash_space else "-")
            last_speaker = speaker if len(turns) == 1 and speaker else None
        else:
            if kind == "speech":  # pomlčky vypnuté: odstrániť aj tie, ktoré napísal model
                text = "\n".join(split_turns(text))
            groups = layout_groups(text, max_chars, max_lines)
        total = sum(len(" ".join(g)) for g in groups) or 1
        t0, dur = c["start"], max(0.1, c["end"] - c["start"])
        for g in groups:
            share = len(" ".join(g)) / total * dur
            out.append(Cue(t0, t0 + share, "\n".join(g), kind))
            t0 += share
    return fix_timing(out, s)


def layout_groups(text: str, max_chars: int, max_lines: int) -> list[list[str]]:
    return srt.layout(text, max_chars, max_lines) or [[text]]


def fix_timing(cues: list[Cue], s: Settings, gap: float = 0.04) -> list[Cue]:
    """Minimálna a maximálna dĺžka titulku, rýchlosť čítania a žiadne prekrývanie."""
    for i, c in enumerate(cues):
        nxt = cues[i + 1].start if i + 1 < len(cues) else float("inf")
        need = max(s.min_dur, len(c.text.replace("\n", " ")) / s.cps if s.cps > 0 else 0)
        end = c.end
        if end - c.start < need:
            end = c.start + need
        if s.max_dur > 0 and end - c.start > s.max_dur and need <= s.max_dur:
            end = c.start + s.max_dur
        if end > nxt - gap:
            end = max(c.start + 0.3, nxt - gap) if nxt - gap > c.start + 0.3 else min(end, nxt)
        c.end = max(end, c.start + 0.1)
    return cues


# ---------------------------------------------------------------- hlavná trieda
class Transcriber:
    def __init__(self, s: Settings):
        self.s = s
        self.gem = backend.Gemini(s, s.log)
        self.system = build_system(s)

    def run(self) -> Path:
        s = self.s
        own = s.work_dir is None
        work = Path(s.work_dir or tempfile.mkdtemp(prefix="subtitler_"))
        work.mkdir(parents=True, exist_ok=True)
        try:
            return self._run(work)
        finally:
            if own:
                shutil.rmtree(work, ignore_errors=True)

    def _check_cancel(self) -> None:
        if self.s.should_cancel():
            raise InterruptedError(self.s.t("cancelled"))

    def _run(self, work: Path) -> Path:
        s = self.s
        if s.preset:
            s.log(s.t("log_preset", name=s.preset))
        s.log(s.t("log_ai", model=s.model))
        pairs = ", ".join(f"{(p.get('audio') or AUTO)} → {p.get('subs') or p.get('audio') or AUTO}" for p in s.pairs)
        s.log(s.t("log_langs", pairs=pairs))
        total = media.duration(s.media)
        s.log(s.t("log_duration", d=srt.fmt(total)))
        chunks = media.plan_chunks(total, s.chunk_seconds, s.overlap)
        s.log(s.t("log_chunks", n=len(chunks), s=int(s.chunk_seconds), o=int(s.overlap)))
        raw: list[dict] = []
        previous: list[dict] = []
        cache = self._cache_dir(total)
        try:
            for ch in chunks:
                self._check_cancel()
                n = len(chunks)
                s.progress(0.02 + 0.93 * ch.index / n, s.t("st_chunk", i=ch.index + 1, n=n))
                s.log(s.t("log_chunk", i=ch.index + 1, n=n, a=srt.fmt(ch.core_start), b=srt.fmt(min(ch.core_end, total))))
                done = cache / f"part_{ch.index:03d}.json" if cache else None
                if done and done.exists():
                    try:
                        mine = json.loads(done.read_text(encoding="utf-8"))
                        s.log(s.t("log_cached"))
                        raw += mine
                        previous = mine[-4:] or previous
                        continue
                    except ValueError:
                        pass
                audio = media.extract_audio(s.media, work / f"part_{ch.index:03d}.mp3", ch.audio_start, ch.audio_len)
                s.log(s.t("log_upload"))
                f = self.gem.upload(audio)
                try:
                    data = self.gem.generate(self.system, f, self._intro(ch, n, previous), SCHEMA)
                finally:
                    self.gem.delete(f)
                    audio.unlink(missing_ok=True)
                if s.debug_json:
                    (work / f"part_{ch.index:03d}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
                mine = merge_chunk(data.get("cues", []), ch)
                if done:
                    done.write_text(json.dumps(mine, ensure_ascii=False), encoding="utf-8")
                raw += mine
                previous = mine[-4:] or previous
        except BaseException as e:  # chyba alebo zrušenie uprostred: zachrániť, čo je hotové
            if raw:
                part = self._write_partial(raw)
                if part:
                    e.partial = part  # type: ignore[attr-defined]
            raise
        self._check_cancel()
        cues = format_cues(raw, s)
        out, bad = srt.write(cues, s.out, s.encoding)
        if bad:
            s.log(s.t("log_replaced", n=len(bad), chars=" ".join(sorted(set(bad)))[:60]))
        if cache:
            shutil.rmtree(cache, ignore_errors=True)  # hotovo – uložené úseky už netreba
        s.progress(1.0, s.t("st_done"))
        s.log(s.t("log_cues", n=len(cues), path=out))
        return out

    def _write_partial(self, raw: list[dict]) -> Path | None:
        """Čiastočné SRT z hotových úsekov vedľa cieľového súboru (napr. relacia.CIASTOCNE.srt)."""
        s = self.s
        try:
            out = Path(s.out)
            path = out.with_name(f"{out.stem}.{s.t('partial_suffix')}{out.suffix or '.srt'}")
            srt.write(format_cues(raw, s), path, s.encoding)
            s.log(s.t("log_partial", path=path))
            return path
        except Exception:  # noqa: BLE001 – záchrana nesmie zakryť pôvodnú chybu
            return None

    def _cache_dir(self, total: float) -> Path | None:
        """Priečinok s hotovými úsekmi tohto súboru. Kľúč: súbor (cesta, veľkosť, čas zmeny) a všetko, čo mení
        odpoveď AI (prompt, model, premýšľanie, delenie). Zmena nastavení = nový prepis."""
        import hashlib

        s = self.s
        if not s.cache_dir:
            return None
        try:
            st = Path(s.media).stat()
            key = json.dumps([str(Path(s.media).resolve()), st.st_size, int(st.st_mtime), round(total, 1), self.system,
                              s.model, s.effort, s.chunk_seconds, s.overlap], ensure_ascii=False)
            d = Path(s.cache_dir) / hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
            d.mkdir(parents=True, exist_ok=True)
            return d
        except OSError:
            return None

    def _intro(self, ch: media.Chunk, n: int, previous: list[dict]) -> str:
        pre = ch.core_start - ch.audio_start
        lines = [f"Part {ch.index + 1} of {n}. The audio has {pre:.0f} s of context before the actual part "
                 f"and about {ch.audio_end - min(ch.core_end, ch.audio_end):.0f} s after it. "
                 "Times are in seconds from the beginning of THIS audio."]
        if previous:
            lines.append("The previous part ended with: " + " | ".join(
                f"{c.get('speaker', '')}: {c['text']}" for c in previous))
        return "\n".join(lines)


def transcribe(settings: Settings) -> Path:
    return Transcriber(settings).run()

"""Ukladanie nastavení a presetov (projektov).

Dve úrovne:
  * **Lokálne nastavenia** (len tento počítač, `settings.json`): kľúč Gemini API, jazyk rozhrania,
    mena a kurz, naposledy otvorený preset.
  * **Priečinok presetov** (môže byť v OneDrive / iCloud / Dropbox, aby sa synchronizoval):

        <priečinok>/<preset>/
          preset.json     – názov, jazyky, limity, pesničky, časovanie, model
          characters.txt  – postavy: Meno = jazyk  # poznámka
          context.md      – popis relácie a postáv
          history.json    – hotové prepisy a ich cena

Kľúč API sa neukladá do presetu, takže export presetu ho neprezradí.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import unicodedata
import zipfile
from pathlib import Path

from . import i18n
from .backend import DEFAULT_MODEL

APP_NAME = "SubtitleTranscriber"

PRESET_DEFAULTS = {
    "pairs": [{"audio": "sk", "subs": "sk"}],   # jazyk reči → jazyk titulkov (ľubovoľná kombinácia)
    "max_chars": 34, "max_lines": 2,
    "song_mark": True, "song_prefix": "",        # "" = predvolené podľa jazyka rozhrania
    "song_max_chars": 34, "song_max_lines": 1,
    "dash_space": True,                          # „- Text“ (True) alebo „-Text“
    "srt_encoding": "ansi",                      # ansi = Windows-1250 | utf-8 | utf-8-bom
    "dash_mode": "inside",                       # pomlčka: off | inside (dvaja v titulku) | turn (každá nová replika)
    "min_dur": 1.0, "max_dur": 7.0, "cps": 17.0,
    "model": DEFAULT_MODEL, "effort": "medium", "chunk_seconds": 600,
}
PRESET_KEYS = ("name", *PRESET_DEFAULTS)
FILES = {"characters": "characters.txt", "context": "context.md", "history": "history.json"}
LOCAL_DEFAULTS = {
    "google_key": "", "presets_dir": "", "last_preset": "", "ui_lang": "",
    "currency": "USD", "rate_mode": "auto", "rate_manual": 1.08, "rate_cache": None,
}


def _base_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home()))
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))


def user_dir() -> Path:
    d = Path(os.environ.get("SUBTITLER_HOME") or _base_dir() / APP_NAME)
    d.mkdir(parents=True, exist_ok=True)
    return d


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")
    return s[:60] or "preset"


def _read(p: Path, default: str = "") -> str:
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return default


def _write(p: Path, text: str) -> None:
    """Zápis cez dočasný súbor, aby cloudová synchronizácia nikdy nevidela polovičný súbor."""
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)


def clean_preset(data: dict) -> dict:
    """Skontroluje a obmedzí hodnoty (vždy platné, aj keď ich UI pošle zle)."""
    out = dict(PRESET_DEFAULTS)
    out.update({k: data[k] for k in PRESET_DEFAULTS if k in data})

    def num(key, lo, hi, cast=float):
        try:
            out[key] = min(hi, max(lo, cast(str(out[key]).replace(",", "."))))
        except ValueError:
            out[key] = PRESET_DEFAULTS[key]

    num("max_chars", 10, 80, lambda v: int(float(v)))
    num("max_lines", 1, 4, lambda v: int(float(v)))
    num("song_max_chars", 10, 80, lambda v: int(float(v)))
    num("song_max_lines", 1, 4, lambda v: int(float(v)))
    num("min_dur", 0.2, 5.0)
    num("max_dur", 1.0, 20.0)
    num("cps", 5.0, 40.0)
    num("chunk_seconds", 60, 1800, lambda v: int(float(v)))
    pairs = []
    for p in out["pairs"] or []:
        a = p.get("audio") if p.get("audio") in (*i18n.LANGS, "auto") else None
        if a:
            sub = p.get("subs") if p.get("subs") in i18n.LANGS else (a if a != "auto" else "sk")
            pairs.append({"audio": a, "subs": sub})
    out["pairs"] = pairs or list(PRESET_DEFAULTS["pairs"])
    out["song_mark"] = bool(out["song_mark"])
    out["dash_space"] = bool(out["dash_space"])
    out["srt_encoding"] = out["srt_encoding"] if out["srt_encoding"] in ("ansi", "utf-8", "utf-8-bom") else "ansi"
    out["dash_mode"] = out["dash_mode"] if out["dash_mode"] in ("off", "inside", "turn") else "inside"
    out["song_prefix"] = str(out["song_prefix"] or "")[:40]
    out["effort"] = out["effort"] if out["effort"] in ("low", "medium", "high") else "medium"
    return out


class Store:
    def __init__(self) -> None:
        d = user_dir()
        self.local_file = d / "settings.json"
        self.local = self._load_local()

    # ---------------- lokálne nastavenia ----------------
    def _load_local(self) -> dict:
        data = {}
        if self.local_file.exists():
            try:
                data = json.loads(self.local_file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
        out = dict(LOCAL_DEFAULTS)
        out.update({k: v for k, v in data.items() if k in LOCAL_DEFAULTS})
        return out

    def save_local(self, **changes) -> dict:
        self.local.update({k: v for k, v in changes.items() if k in LOCAL_DEFAULTS})
        _write(self.local_file, json.dumps(self.local, ensure_ascii=False, indent=1))
        return self.local

    @property
    def lang(self) -> str:
        return i18n.norm(self.local.get("ui_lang"))

    # ---------------- presety ----------------
    @property
    def presets_dir(self) -> Path:
        d = Path(self.local["presets_dir"]) if self.local.get("presets_dir") else user_dir() / "presets"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def list_presets(self) -> list[dict]:
        out = []
        for p in sorted(self.presets_dir.iterdir()):
            f = p / "preset.json"
            if f.exists():
                try:
                    meta = json.loads(f.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                out.append({"id": p.name, "name": meta.get("name") or p.name})
        out.sort(key=lambda x: x["name"].lower())
        return out

    def _dir(self, pid: str) -> Path:
        d = (self.presets_dir / pid).resolve()
        if d.parent != self.presets_dir.resolve():
            raise i18n.AppError("invalid_preset")
        return d

    def load_preset(self, pid: str) -> dict:
        d = self._dir(pid)
        meta = json.loads(_read(d / "preset.json", "{}") or "{}")
        data = clean_preset(meta)
        data["id"] = pid
        data["name"] = meta.get("name") or pid
        data["characters"] = _read(d / FILES["characters"])
        data["context"] = _read(d / FILES["context"])
        data["history"] = self.history(pid)
        return data

    def save_preset(self, pid: str, data: dict) -> None:
        d = self._dir(pid)
        d.mkdir(parents=True, exist_ok=True)
        meta = clean_preset(data)
        meta["name"] = (data.get("name") or "").strip() or pid
        files = {"preset.json": json.dumps(meta, ensure_ascii=False, indent=1),
                 FILES["characters"]: data.get("characters", ""), FILES["context"]: data.get("context", "")}
        for fname, text in files.items():
            if _read(d / fname, None) != text:  # zapisovať len zmenené súbory (menej synchronizácie)
                _write(d / fname, text)

    def create_preset(self, name: str, copy_from: str | None = None) -> str:
        pid = slugify(name)
        base, n = pid, 2
        while (self.presets_dir / pid).exists():
            pid, n = f"{base}_{n}", n + 1
        d = self.presets_dir / pid
        if copy_from:
            shutil.copytree(self._dir(copy_from), d, ignore=shutil.ignore_patterns(FILES["history"], "*.tmp"))
            self.rename_preset(pid, name)
        else:
            d.mkdir(parents=True)
            self.save_preset(pid, {**PRESET_DEFAULTS, "name": name, "characters": "", "context": ""})
        return pid

    def rename_preset(self, pid: str, name: str) -> None:
        d = self._dir(pid)
        meta = json.loads(_read(d / "preset.json", "{}") or "{}")
        meta["name"] = name
        _write(d / "preset.json", json.dumps(meta, ensure_ascii=False, indent=1))

    def delete_preset(self, pid: str) -> None:
        shutil.rmtree(self._dir(pid))
        if self.local.get("last_preset") == pid:
            self.save_local(last_preset="")

    def ensure_preset(self) -> str:
        """Vráti otvorený preset; ak žiadny nie je, vytvorí prvý."""
        ids = [i["id"] for i in self.list_presets()]
        if self.local.get("last_preset") in ids:
            return self.local["last_preset"]
        pid = ids[0] if ids else self.create_preset(i18n.t(self.lang, "default_preset"))
        self.save_local(last_preset=pid)
        return pid

    # ---------------- história ----------------
    def history(self, pid: str) -> list[dict]:
        try:
            return json.loads(_read(self._dir(pid) / FILES["history"], "[]") or "[]")
        except ValueError:
            return []

    def add_history(self, pid: str, entry: dict) -> None:
        h = self.history(pid)
        h.append(entry)
        _write(self._dir(pid) / FILES["history"], json.dumps(h, ensure_ascii=False, indent=1))

    # ---------------- export / import ----------------
    def export_preset(self, pid: str, target: str) -> str:
        d = self._dir(pid)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            for f in d.iterdir():
                if f.is_file() and not f.name.endswith(".tmp"):
                    z.write(f, f.name)
        return target

    def import_preset(self, source: str) -> str:
        with zipfile.ZipFile(source) as z:
            members = [m for m in z.namelist() if "/" not in m and "\\" not in m and m and not m.startswith(".")]
            if "preset.json" not in members:
                raise i18n.AppError("not_preset")
            meta = json.loads(z.read("preset.json").decode("utf-8"))
            name = meta.get("name") or Path(source).stem
            if any(p["name"] == name for p in self.list_presets()):
                name += " (import)"
            pid = self.create_preset(name)
            d = self._dir(pid)
            for m in members:
                if m == "preset.json" or m in FILES.values():
                    (d / m).write_bytes(z.read(m))
        self.rename_preset(pid, name)
        return pid

"""Gemini: nahranie zvuku, opakovanie pri chybe a výpočet ceny.

Videá ani zvuk sa neposielajú nikam inam než do zvoleného Gemini API a po spracovaní
sa nahraté súbory zmažú. Kľúč je lokálny.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable

from . import costs
from .i18n import AppError

MODELS = [
    {"id": "gemini-4-carbon", "label": "Gemini 4 Carbon"},
    {"id": "gemini-3.8-flash", "label": "Gemini 3.8 Flash"},
    {"id": "gemini-4-neon", "label": "Gemini 4 Neon"},
]
DEFAULT_MODEL = MODELS[0]["id"]
EFFORT = {"low": "LOW", "medium": "MEDIUM", "high": "HIGH"}
RETRY_MARKS = ("429", "500", "502", "503", "504", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED")
# Čakanie pred ďalším pokusom, keď je Gemini preťažený (spolu ~15 min). Hotové úseky sa medzitým nestratia:
# pipeline ich ukladá a pri ďalšom spustení použije znova.
RETRY_WAITS = (15, 30, 60, 90, 120, 180, 240, 300)


def is_out_of_credit(msg: str) -> bool:
    """402 = vyčerpaný predplatený kredit (Gemini ho hlási aj ako RESOURCE_EXHAUSTED, ako preťaženie)."""
    low = msg.lower()
    return (msg.lstrip().startswith("402") or "'code': 402" in msg or '"code": 402' in msg
            or "credits are depleted" in low or "prepayment" in low)


class Gemini:
    def __init__(self, s, log: Callable[[str], None]):
        from google import genai

        self.s, self.log = s, log
        key = s.api_key or None
        self.client = genai.Client(api_key=key) if key else genai.Client()
        self.use_thinking = True

    def upload(self, path: Path):
        from google.genai import types

        f = self.client.files.upload(file=str(path), config=types.UploadFileConfig(mime_type="audio/mp3"))
        while str(getattr(f.state, "name", f.state)).endswith("PROCESSING"):
            if self.s.should_cancel():
                raise InterruptedError()
            time.sleep(3)
            f = self.client.files.get(name=f.name)
        if not str(getattr(f.state, "name", f.state)).endswith("ACTIVE"):
            raise AppError("gemini_failed", state=str(f.state))
        return f

    def delete(self, f) -> None:
        try:
            self.client.files.delete(name=f.name)
        except Exception:  # noqa: BLE001 – upratovanie nesmie zhodiť prepis
            pass

    def generate(self, system: str, file, text: str, schema: dict, max_tokens: int = 65536) -> dict:
        from google.genai import types

        parts = [types.Part(file_data=types.FileData(file_uri=file.uri, mime_type=file.mime_type)),
                 types.Part(text=text)]

        def config():
            kw = dict(system_instruction=system, response_mime_type="application/json",
                      response_json_schema=schema, max_output_tokens=max_tokens)
            if self.use_thinking:
                kw["thinking_config"] = types.ThinkingConfig(thinking_level=EFFORT.get(self.s.effort, "MEDIUM"))
            return types.GenerateContentConfig(**kw)

        attempt = 0
        while True:
            if self.s.should_cancel():
                raise InterruptedError()
            try:
                resp = self.client.models.generate_content(model=self.s.model, contents=parts, config=config())
                break
            except Exception as e:  # noqa: BLE001
                msg = str(e)
                if self.use_thinking and "thinking" in msg.lower():
                    self.use_thinking = False  # model nepodporuje nastavenie premýšľania
                    continue
                if is_out_of_credit(msg):  # opakovanie nepomôže, treba doplniť kredit
                    raise AppError("no_credit") from e
                if attempt < len(RETRY_WAITS) and any(x in msg for x in RETRY_MARKS):
                    wait = RETRY_WAITS[attempt]
                    attempt += 1
                    self.log(self.s.t("log_retry", s=wait, i=attempt, n=len(RETRY_WAITS)))
                    for _ in range(wait):  # po sekundách, aby Zrušiť fungovalo hneď
                        if self.s.should_cancel():
                            raise InterruptedError()
                        time.sleep(1)
                    continue
                raise
        u = resp.usage_metadata
        if u:
            cached = u.cached_content_token_count or 0
            prompt = u.prompt_token_count or 0
            out, th = u.candidates_token_count or 0, u.thoughts_token_count or 0
            cost = self.s.usage.add(self.s.model, input=prompt - cached, cache_read=cached, output=out, thinking=th)
            self.log(self.s.t("log_tokens", inp=prompt, out=out, th=th, cost=f"{cost:.3f}"))
        cand = resp.candidates[0] if resp.candidates else None
        reason = str(getattr(cand.finish_reason, "name", cand.finish_reason)) if cand else "NO_CANDIDATE"
        if reason.endswith("MAX_TOKENS"):
            raise AppError("too_long")
        if not resp.text:
            raise AppError("gemini_empty", reason=reason)
        try:
            return json.loads(resp.text)
        except ValueError as e:
            raise AppError("bad_json") from e


def estimate_usd(model_id: str, minutes: float, chunk_seconds: float = 600.0, overlap: float = 10.0,
                 day=None) -> dict | None:
    """Odhad ceny AI v USD pre súbor dlhý `minutes`: {'low', 'high'} (+ 'later_*', ak sa cenník mení).

    Vstup: zvuk = 32 tokenov za sekundu (vrátane prekrytia) + prompt v každom úseku.
    Výstup: titulky ako JSON a premýšľanie, ~6 – 25 tokenov na sekundu zvuku.
    """
    import datetime as dt

    secs = max(1.0, minutes * 60)
    n_chunks = max(1, int(-(-secs // max(30.0, chunk_seconds))))
    inp = (secs + n_chunks * 2 * overlap) * 32 + n_chunks * 2500
    out_lo, out_hi = secs * 6, secs * 25

    def cost(p):
        return inp * p["in"] / 1e6 + out_lo * p["out"] / 1e6, inp * p["in"] / 1e6 + out_hi * p["out"] / 1e6

    day = day or dt.date.today()
    p = costs.price_for(model_id, day)
    if not p:
        return None
    lo, hi = cost(p)
    res = {"low": lo, "high": hi}
    for since in sorted(costs.PRICES.get(model_id, {}).get("from", {})):
        d = dt.date.fromisoformat(since)
        if d > day:
            res["later_low"], res["later_high"] = cost(costs.price_for(model_id, d))
            res["later_from"] = since
            break
    return res

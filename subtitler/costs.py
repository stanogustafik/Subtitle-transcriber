"""Ceny modelov, skutočná cena jedného prepisu a prepočet USD → EUR."""
from __future__ import annotations

import datetime as dt
import re
import threading
from dataclasses import dataclass, field

# USD za 1 milión tokenov. Gemini: verejný cenník z 12/2026 – overiť na ai.google.dev/gemini-api/docs/pricing.
PRICES: dict[str, dict] = {
    "gemini-3.8-flash": {"in": 0.75, "out": 3.75, "cache_read": 0.075,
                         "from": {"2027-01-01": {"in": 1.50, "out": 7.50, "cache_read": 0.15}}},
    "gemini-4-carbon": {"in": 4, "out": 20, "cache_read": 0.20},
    "gemini-4-neon": {"in": 3, "out": 15},
}


def price_for(model: str, day: dt.date | None = None) -> dict | None:
    p = PRICES.get(model)
    if p is None:
        # dated model versions (e.g. claude-opus-5-5-20261001) → base model
        base = next((k for k in PRICES if model.startswith(k)), None)
        p = PRICES.get(base) if base else None
    if p is None:
        return None
    day = day or dt.date.today()
    out = {k: v for k, v in p.items() if k != "from"}
    for since, newer in sorted(p.get("from", {}).items()):
        if day >= dt.date.fromisoformat(since):
            out.update(newer)
    out.setdefault("cache_read", out["in"] * 0.1)
    out.setdefault("cache_write", out["in"] * 1.25)
    return out


@dataclass
class Usage:
    """Tokens and cost summed over all requests of one transcription."""
    requests: int = 0
    input: int = 0          # uncached input tokens
    cache_read: int = 0
    cache_write: int = 0
    output: int = 0         # answer text
    thinking: int = 0       # thinking (billed as output)
    usd: float = 0.0
    unknown_models: set = field(default_factory=set)
    models: set = field(default_factory=set)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add(self, model: str, *, input: int = 0, cache_read: int = 0, cache_write: int = 0,
            output: int = 0, thinking: int = 0) -> float:
        p = price_for(model)
        cost = 0.0
        if p is None:
            self.unknown_models.add(model)
        else:
            cost = (input * p["in"] + cache_read * p["cache_read"] + cache_write * p["cache_write"]
                    + (output + thinking) * p["out"]) / 1e6
        with self._lock:
            self.requests += 1
            self.input += input
            self.cache_read += cache_read
            self.cache_write += cache_write
            self.output += output
            self.thinking += thinking
            self.usd += cost
            self.models.add(model)
        return cost

    def as_dict(self) -> dict:
        return {"requests": self.requests, "input": self.input, "cache_read": self.cache_read,
                "cache_write": self.cache_write, "output": self.output, "thinking": self.thinking,
                "usd": round(self.usd, 4), "models": sorted(self.models),
                "unknown_models": sorted(self.unknown_models)}


# ---------------- EUR exchange rate ----------------
ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"


def _get(url: str, timeout: float) -> str:
    import ssl
    import urllib.request

    try:
        import certifi  # system certificates may be unavailable in the packaged app

        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"User-Agent": "SubtitleTranscriber"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return r.read().decode("utf-8", "replace")


def fetch_ecb_rate(timeout: float = 6.0) -> dict:
    """ECB reference rate: USD per 1 EUR. Returns {'rate', 'date', 'source'}."""
    text = _get(ECB_URL, timeout)
    rate = re.search(r"currency=['\"]USD['\"]\s+rate=['\"]([\d.]+)['\"]", text)
    day = re.search(r"time=['\"](\d{4}-\d{2}-\d{2})['\"]", text)
    if not rate:
        raise ValueError("No USD rate in the ECB data.")
    return {"rate": float(rate.group(1)), "date": day.group(1) if day else dt.date.today().isoformat(), "source": "ECB"}


def fmt_money(amount: float, currency: str, lang: str = "en") -> str:
    """4.02 USD in English, 4,02 EUR in the other languages (decimal comma, space as thousands separator)."""
    s = f"{amount:,.2f}"
    if lang != "en":
        s = s.replace(",", " ").replace(".", ",")
    return f"{s} {currency}"

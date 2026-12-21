"""Most medzi rozhraním (ui/) a prepisom.

Rovnakú triedu používa okno (pywebview, `desktop.py`) aj vývojový server (`devserver.py`).
Všetky metódy vracajú obyčajné dáta (dict/list/str), ktoré sa dajú poslať ako JSON.
"""
from __future__ import annotations

import datetime as dt
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import backend, costs, i18n, media, srt
from . import store as store_mod
from .i18n import AppError
from .pipeline import Settings, transcribe

VERSION = "0.1.7"

MEDIA_TYPES = ("Video and audio (*.mp4;*.mkv;*.mov;*.avi;*.m4v;*.webm;*.mp3;*.wav;*.m4a;*.flac;*.aac)", "All files (*.*)")  # pywebview: názov len z písmen, číslic a medzier, inak dialóg zlyhá
SRT_TYPES = ("SRT (*.srt)",)
ZIP_TYPES = ("Preset (*.zip)",)


class Api:
    def __init__(self) -> None:
        self._window_problem = ""  # záložný režim: prečo sa okno neotvorilo (kód pre rozhranie)
        self._window_error = ""
        self._window_error_file = ""
        self._window = None  # nastaví desktop.py (s podčiarkovníkom: pywebview neposiela do JS atribúty začínajúce „_“)
        self.native_dialogs = False  # záložný režim v prehliadači: dialógy cez tkinter
        self.store = store_mod.Store()
        self._lock = threading.Lock()
        self._job: dict = self._empty_job()
        self._cancel = False
        self._rate_busy = False
        threading.Thread(target=self._refresh_rate, daemon=True).start()

    @property
    def lang(self) -> str:
        return self.store.lang

    def _t(self, key: str, **kw) -> str:
        return i18n.t(self.lang, key, **kw)

    def _err(self, e: Exception) -> str:
        return e.message(self.lang) if isinstance(e, AppError) else str(e)

    @staticmethod
    def _empty_job() -> dict:
        return {"running": False, "state": "", "progress": 0.0, "stage": "", "log": [], "done": False,
                "error": "", "output": "", "started": 0.0, "cost": None}

    # ---------------- stav aplikácie ----------------
    def get_state(self) -> dict:
        st = self.store
        pid = st.ensure_preset()
        loc = st.local
        return {
            "version": VERSION,
            "ui_lang": loc.get("ui_lang", ""),   # "" = ešte nezvolený (rozhranie vezme jazyk systému)
            "ui_langs": list(i18n.UI_LANGS),
            "langs": list(i18n.LANGS),
            "song_prefixes": i18n.SONG_PREFIX,
            "key": loc.get("google_key", ""),
            "env_key": bool(os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")),
            "presets": st.list_presets(),
            "preset": st.load_preset(pid),
            "currency": self._currency(),
            "models": self.models(),
            "desktop": self._window is not None or self.native_dialogs,
            "platform": sys.platform,
            "window_problem": {"code": self._window_problem, "file": self._window_error_file} if self._window_problem else None,
        }

    def window_error(self) -> str:
        """Celý technický popis, prečo sa okno neotvorilo (tlačidlo Kopírovať v záložnom režime)."""
        return self._window_error

    def set_ui_lang(self, lang: str) -> dict:
        self.store.save_local(ui_lang=i18n.norm(lang))
        return {"ui_lang": self.lang}

    def save_local(self, changes: dict) -> dict:
        allowed = {"google_key", "currency", "rate_mode", "rate_manual"}
        ch = {k: v for k, v in changes.items() if k in allowed}
        if "google_key" in ch:
            ch["google_key"] = str(ch["google_key"]).strip()
        if "currency" in ch and ch["currency"] not in ("EUR", "USD"):
            ch.pop("currency")
        if "rate_mode" in ch and ch["rate_mode"] not in ("auto", "manual"):
            ch.pop("rate_mode")
        if "rate_manual" in ch:
            try:
                ch["rate_manual"] = max(0.1, float(str(ch["rate_manual"]).replace(",", ".")))
            except ValueError:
                ch.pop("rate_manual")
        self.store.save_local(**ch)
        if ch.get("rate_mode") == "auto" or ch.get("currency") == "EUR":
            threading.Thread(target=self._refresh_rate, daemon=True).start()
        return self._currency()

    # ---------------- presety ----------------
    def select_preset(self, pid: str) -> dict:
        self.store.save_local(last_preset=pid)
        return self.store.load_preset(pid)

    def save_preset(self, data: dict) -> dict:
        pid = data.get("id") or ""
        if not pid:
            return {"ok": False, "error": self._t("no_preset")}
        self.store.save_preset(pid, data)
        return {"ok": True, "presets": self.store.list_presets(), "preset": self.store.load_preset(pid)}

    def new_preset(self, name: str, copy_from: str = "") -> dict:
        name = (name or "").strip()
        if not name:
            return {"ok": False, "error": self._t("name_required")}
        pid = self.store.create_preset(name, copy_from or None)
        return {"ok": True, "preset": self.select_preset(pid), "presets": self.store.list_presets()}

    def rename_preset(self, pid: str, name: str) -> dict:
        name = (name or "").strip()
        if not name:
            return {"ok": False, "error": self._t("name_required")}
        self.store.rename_preset(pid, name)
        return {"ok": True, "presets": self.store.list_presets()}

    def delete_preset(self, pid: str) -> dict:
        self.store.delete_preset(pid)
        new = self.store.ensure_preset()
        return {"ok": True, "preset": self.store.load_preset(new), "presets": self.store.list_presets()}

    def export_preset(self, pid: str, target: str = "") -> dict:
        if not target:
            name = store_mod.slugify(self.store.load_preset(pid)["name"]) + "_preset.zip"
            target = self._dialog("save", ZIP_TYPES, save_filename=name)
            if not target:
                return {"ok": False}
        if not target.lower().endswith(".zip"):
            target += ".zip"
        self.store.export_preset(pid, target)
        return {"ok": True, "path": target}

    def import_preset(self, source: str = "") -> dict:
        if not source:
            source = self._dialog("open", ZIP_TYPES)
            if not source:
                return {"ok": False}
        try:
            pid = self.store.import_preset(source)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": self._t("import_failed", error=self._err(e))}
        return {"ok": True, "preset": self.select_preset(pid), "presets": self.store.list_presets()}

    def history(self, pid: str) -> list:
        return self.store.history(pid)

    # ---------------- currency and rate ----------------
    def _currency(self) -> dict:
        """rate = USD per 1 EUR; rate_source: ECB | manual | fallback (ECB not downloaded yet)."""
        loc = self.store.local
        cache = loc.get("rate_cache") or {}
        manual = float(loc.get("rate_manual") or 1.08)
        if loc.get("rate_mode") == "auto" and cache.get("rate"):
            rate, src, day = cache["rate"], "ECB", cache.get("date", "")
        else:
            rate, src, day = manual, "manual" if loc.get("rate_mode") == "manual" else "fallback", ""
        return {"currency": loc.get("currency", "USD"), "rate": rate, "rate_source": src, "rate_date": day,
                "rate_mode": loc.get("rate_mode", "auto"), "rate_manual": manual, "busy": self._rate_busy}

    def _refresh_rate(self, force: bool = False) -> None:
        loc = self.store.local
        if loc.get("rate_mode") != "auto" or loc.get("currency") != "EUR":
            return
        cache = loc.get("rate_cache") or {}
        today = dt.date.today().isoformat()
        if not force and cache.get("fetched") == today:
            return
        self._rate_busy = True
        try:
            r = costs.fetch_ecb_rate()
            r["fetched"] = today
            self.store.save_local(rate_cache=r)
        except Exception:  # noqa: BLE001 – offline: keep the last known or the manual rate
            pass
        finally:
            self._rate_busy = False

    def refresh_rate(self) -> dict:
        self._refresh_rate(force=True)
        return self._currency()

    def currency(self) -> dict:
        return self._currency()

    # ---------------- modely a odhad ceny ----------------
    def models(self) -> list:
        """Modely s odhadom ceny (USD) pre 45-minútový súbor."""
        return [{**m, "estimate45": backend.estimate_usd(m["id"], 45)} for m in backend.MODELS]

    def estimate(self, model: str, minutes: float, chunk_seconds: float = 600) -> dict:
        """Odhad pred spustením, už aj v zvolenej mene."""
        est = backend.estimate_usd(model, minutes, float(chunk_seconds or 600))
        if not est:
            return {}
        cur = self._currency()
        k = 1 / cur["rate"] if cur["currency"] == "EUR" else 1.0
        out = {"low": est["low"] * k, "high": est["high"] * k, "currency": cur["currency"]}
        if "later_low" in est:
            out.update(later_low=est["later_low"] * k, later_high=est["later_high"] * k, later_from=est["later_from"])
        return out

    # ---------------- súbory ----------------
    def _dialog(self, kind: str, file_types=(), save_filename=""):
        """kind: "open" | "save". V okne cez pywebview, v záložnom režime cez tkinter."""
        if self._window is not None:
            import webview

            k = webview.FileDialog.OPEN if kind == "open" else webview.FileDialog.SAVE
            res = self._window.create_file_dialog(k, file_types=file_types, save_filename=save_filename)
            if not res:
                return None
            return res if isinstance(res, str) else res[0]
        if not self.native_dialogs:
            return None
        from . import windialog

        if windialog.available():  # Windows: natívny dialóg bez tkinter (záložný režim v prehliadači)
            return windialog.ask(kind, file_types, save_filename)
        import tkinter
        from tkinter import filedialog

        types = []
        for ft in file_types:  # "Názov (*.a;*.b)" -> ("Názov", "*.a *.b")
            name, _, pat = ft.partition("(")
            types.append((name.strip() or "Files", pat.rstrip(")").replace(";", " ") or "*.*"))
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            if kind == "open":
                res = filedialog.askopenfilename(filetypes=types or None)
            else:
                res = filedialog.asksaveasfilename(initialfile=save_filename, filetypes=types or None)
        finally:
            root.destroy()
        return res or None

    def pick_file(self, what: str = "media"):
        path = self._dialog("open", MEDIA_TYPES)
        return self.file_info(path) if path else None

    def pick_save(self, suggested: str):
        return self._dialog("save", SRT_TYPES, save_filename=suggested)

    def _drop_info(self, event: dict):
        """Súbor pretiahnutý do okna (udalosť drop z pywebview, plná cesta v pywebviewFullPath)."""
        files = ((event or {}).get("dataTransfer") or {}).get("files") or []
        paths = [f.get("pywebviewFullPath") for f in files if isinstance(f, dict) and f.get("pywebviewFullPath")]
        return self.file_info(paths[0]) if paths else None

    def ping(self) -> bool:
        """Záložný režim v prehliadači: okno dáva vedieť, že žije (server sa po zatvorení ukončí)."""
        return True

    def file_info(self, path: str) -> dict:
        """Údaje o vybranom súbore. Len čísla – rozhranie ich opíše vo svojom jazyku."""
        p = Path(path)
        if not p.is_file():
            return {"path": path, "name": p.name, "error": "missing"}
        info = {"path": str(p), "name": p.name, "size": p.stat().st_size, "error": "",
                "out": str(p.with_suffix(".srt"))}
        try:
            info["duration"] = media.duration(p)
        except Exception as e:  # noqa: BLE001
            info["error"] = self._err(e)
        return info

    # ---------------- prepis ----------------
    def start(self, p: dict) -> dict:
        with self._lock:
            if self._job["running"]:
                return {"ok": False, "error": self._t("busy")}
            if not p.get("media"):
                return {"ok": False, "error": self._t("missing_input")}
            if not p.get("out"):
                return {"ok": False, "error": self._t("missing_out")}
            if not (self.store.local.get("google_key") or "").strip() and not (
                    os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")):
                return {"ok": False, "error": self._t("no_key")}
            self._job = self._empty_job()
            self._job.update(running=True, state="running", started=time.time(), stage=self._t("st_preparing"))
            self._cancel = False
        threading.Thread(target=self._worker, args=(p,), daemon=True).start()
        return {"ok": True}

    def _log(self, msg: str) -> None:
        with self._lock:
            self._job["log"].append(msg)

    def _progress(self, f: float, stage: str) -> None:
        with self._lock:
            self._job["progress"] = f
            self._job["stage"] = stage

    def _cost_summary(self, usage: costs.Usage, estimate: dict | None) -> dict:
        cur = self._currency()
        eur = cur["currency"] == "EUR"

        def conv(x: float) -> float:
            return x / cur["rate"] if eur else x

        d = usage.as_dict()
        d.update(currency=cur["currency"], rate=cur["rate"], rate_source=cur["rate_source"],
                 rate_date=cur["rate_date"], amount=round(conv(usage.usd), 4))
        if estimate:
            d["estimate"] = {"low": conv(estimate["low"]), "high": conv(estimate["high"])}
        return d

    def _worker(self, p: dict) -> None:
        st = self.store
        lang = self.lang
        pr = store_mod.clean_preset(p.get("preset") or {})
        pid = (p.get("preset") or {}).get("id") or ""
        s = Settings(
            media=Path(p["media"]), out=Path(p["out"]), lang=lang, pairs=pr["pairs"],
            max_chars=pr["max_chars"], max_lines=pr["max_lines"], song_mark=pr["song_mark"],
            song_prefix=pr["song_prefix"], song_max_chars=pr["song_max_chars"], song_max_lines=pr["song_max_lines"],
            dash_mode=pr["dash_mode"], dash_space=pr["dash_space"], encoding=pr["srt_encoding"],
            min_dur=pr["min_dur"], max_dur=pr["max_dur"], cps=pr["cps"],
            characters=(p.get("preset") or {}).get("characters", ""), context=(p.get("preset") or {}).get("context", ""),
            preset=(p.get("preset") or {}).get("name", ""), model=pr["model"], effort=pr["effort"],
            chunk_seconds=float(pr["chunk_seconds"]),
            api_key=(st.local.get("google_key") or "").strip(),
            log=self._log, progress=self._progress, should_cancel=lambda: self._cancel,
            cache_dir=store_mod.user_dir() / "cache",
        )
        estimate, minutes = None, 0.0
        try:
            minutes = media.duration(s.media) / 60
            estimate = backend.estimate_usd(s.model, minutes, s.chunk_seconds, s.overlap)
        except Exception:  # noqa: BLE001
            pass
        status, out = "error", ""
        try:
            out = str(transcribe(s))
            status = "done"
            with self._lock:
                self._job.update(done=True, state="done", output=out, progress=1.0, stage=s.t("st_done"))
        except InterruptedError as e:
            status = "cancelled"
            msg = s.t("cancelled")
            if getattr(e, "partial", None):
                msg += "\n" + s.t("log_partial", path=e.partial)
            with self._lock:
                self._job.update(state="cancelled", error=msg)
        except Exception as e:  # noqa: BLE001 – zobrazí sa v okne
            msg = self._err(e)
            low = msg.lower()
            if not isinstance(e, AppError) and (
                    "api_key" in low or "api key" in low or "401" in msg or "permission_denied" in low
                    or "unauthenticated" in low):
                msg = s.t("bad_key")
            elif any(x in msg for x in backend.RETRY_MARKS):
                msg += "\n" + s.t("resume_hint")
            if getattr(e, "partial", None):
                msg += "\n" + s.t("log_partial", path=e.partial)
            with self._lock:
                self._job.update(state="error", error=msg)
        finally:
            cost = self._cost_summary(s.usage, estimate)
            if s.usage.requests:
                amount = costs.fmt_money(cost["amount"], cost["currency"], lang)
                if cost["currency"] != "USD":
                    amount += f" ({costs.fmt_money(cost['usd'], 'USD', lang)})"
                self._log(s.t("log_cost", amount=amount, n=s.usage.requests))
            if pid and s.usage.requests:
                try:
                    st.add_history(pid, {
                        "date": dt.datetime.now().isoformat(timespec="minutes"),
                        "file": Path(out).name if out else Path(p["media"]).name,
                        "model": s.model, "minutes": round(minutes, 1), "status": status,
                        "usd": round(s.usage.usd, 4), "currency": cost["currency"], "rate": cost["rate"],
                        "amount": cost["amount"],
                        "tokens_in": s.usage.input + s.usage.cache_read + s.usage.cache_write,
                        "tokens_out": s.usage.output + s.usage.thinking,
                    })
                except Exception as e:  # noqa: BLE001
                    self._log(s.t("log_history_fail", error=e))
            with self._lock:
                self._job["cost"] = cost
                self._job["running"] = False

    def status(self, since: int = 0) -> dict:
        with self._lock:
            j = dict(self._job)
            j["log"] = j["log"][since:]
            j["log_total"] = len(self._job["log"])
            j["elapsed"] = time.time() - j["started"] if j["started"] else 0
            return j

    def cancel(self) -> bool:
        self._cancel = True
        return True

    # ---------------- opening the result ----------------
    def open_path(self, path: str, reveal: bool = False) -> bool:
        p = Path(path)
        target = p.parent if reveal else p
        if sys.platform == "win32":
            if reveal:
                subprocess.Popen(["explorer", "/select,", str(p)])
            else:
                os.startfile(str(target))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(p)] if reveal else ["open", str(p)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
        return True

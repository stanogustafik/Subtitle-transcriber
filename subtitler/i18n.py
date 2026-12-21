"""Texty, ktoré vznikajú na strane Pythonu (log, chyby), a zoznamy jazykov.

Rozhranie (okno) má vlastné preklady v ui/i18n.js. Jazyk rozhrania určuje
aj jazyk promptu pre model: prompt sa vždy číta zo súboru config/prompts/system.<jazyk>.md.
"""
from __future__ import annotations

UI_LANGS = ("en", "sk", "cs")
DEFAULT = "en"

# Jazyky, v ktorých môžu postavy hovoriť a v ktorých môžu byť titulky.
# Názvy sú zapísané v jazyku rozhrania (aj pre prompt).
LANGUAGE_NAMES = {
    "en": {"sk": "Slovak", "cs": "Czech", "en": "English", "de": "German", "hu": "Hungarian", "pl": "Polish",
           "uk": "Ukrainian", "ru": "Russian", "fr": "French", "es": "Spanish", "it": "Italian"},
    "sk": {"sk": "slovenčina", "cs": "čeština", "en": "angličtina", "de": "nemčina", "hu": "maďarčina",
           "pl": "poľština", "uk": "ukrajinčina", "ru": "ruština", "fr": "francúzština", "es": "španielčina",
           "it": "taliančina"},
    "cs": {"sk": "slovenština", "cs": "čeština", "en": "angličtina", "de": "němčina", "hu": "maďarština",
           "pl": "polština", "uk": "ukrajinština", "ru": "ruština", "fr": "francouzština", "es": "španělština",
           "it": "italština"},
}
LANGS = tuple(LANGUAGE_NAMES["en"])
UI_NATIVE = {"en": "English", "sk": "Slovenčina", "cs": "Čeština"}

# Predvolené označenie prvého titulku spievanej pasáže – podľa jazyka rozhrania.
SONG_PREFIX = {"en": "SONG: ", "sk": "PESNIČKA: ", "cs": "PÍSEŇ: "}


def norm(lang: str | None) -> str:
    lang = (lang or "").lower()[:2]
    return lang if lang in UI_LANGS else DEFAULT


def lang_name(code: str, ui: str) -> str:
    return LANGUAGE_NAMES[norm(ui)].get(code, code)


def song_prefix(custom: str, ui: str) -> str:
    """Vlastný text z presetu, inak predvolený podľa jazyka rozhrania."""
    return custom if custom else SONG_PREFIX[norm(ui)]


MESSAGES: dict[str, dict[str, str]] = {
    # ---- chyby ----
    "ffmpeg_missing": {
        "en": "ffmpeg is missing. Install it (https://ffmpeg.org) or the imageio-ffmpeg package.",
        "sk": "Chýba ffmpeg. Nainštalujte ho (https://ffmpeg.org) alebo balík imageio-ffmpeg.",
        "cs": "Chybí ffmpeg. Nainstalujte ho (https://ffmpeg.org) nebo balíček imageio-ffmpeg."},
    "video_unreadable": {
        "en": "The file can't be read – is it really a video or audio file?",
        "sk": "Súbor sa nedá prečítať – je to naozaj video alebo audio?",
        "cs": "Soubor nelze přečíst – je to opravdu video nebo audio?"},
    "ffmpeg_failed": {
        "en": "ffmpeg could not extract the audio.",
        "sk": "ffmpeg nedokázal vytiahnuť zvuk.",
        "cs": "ffmpeg nedokázal vytáhnout zvuk."},
    "cancelled": {"en": "Cancelled.", "sk": "Zrušené.", "cs": "Zrušeno."},
    "too_long": {
        "en": "The model's answer was too long – use a shorter chunk length in Settings.",
        "sk": "Odpoveď modelu bola príliš dlhá – v Nastaveniach zvoľte kratší úsek.",
        "cs": "Odpověď modelu byla příliš dlouhá – v Nastavení zvolte kratší úsek."},
    "gemini_failed": {
        "en": "Gemini could not process the audio ({state}).",
        "sk": "Gemini nedokázal spracovať zvuk ({state}).",
        "cs": "Gemini nedokázal zpracovat zvuk ({state})."},
    "no_credit": {
        "en": "Your Gemini credit has run out. Top it up at https://aistudio.google.com/billing and start again – finished parts are saved and won't be paid for again.",
        "sk": "Na účte Gemini došiel predplatený kredit. Doplňte ho na https://aistudio.google.com/billing a spustite znova – hotové úseky sú uložené a znova sa platiť nebudú.",
        "cs": "Na účtu Gemini došel předplacený kredit. Doplňte ho na https://aistudio.google.com/billing a spusťte znovu – hotové úseky jsou uložené a znovu se platit nebudou."},
    "gemini_empty": {
        "en": "Gemini returned no answer ({reason}).",
        "sk": "Gemini nevrátil odpoveď ({reason}).",
        "cs": "Gemini nevrátil odpověď ({reason})."},
    "bad_json": {
        "en": "The model's answer could not be read, even after a retry.",
        "sk": "Odpoveď modelu sa nepodarilo prečítať ani na druhý pokus.",
        "cs": "Odpověď modelu se nepodařilo přečíst ani na druhý pokus."},
    "no_key": {
        "en": "Enter your Gemini API key in Settings first.",
        "sk": "Najprv zadajte kľúč Gemini API v Nastaveniach.",
        "cs": "Nejprve zadejte klíč Gemini API v Nastavení."},
    "bad_key": {
        "en": "Gemini rejected the API key. Check it in Settings.",
        "sk": "Gemini odmietol API kľúč. Skontrolujte ho v Nastaveniach.",
        "cs": "Gemini odmítl API klíč. Zkontrolujte ho v Nastavení."},
    "busy": {"en": "Another job is already running.", "sk": "Už beží iná úloha.", "cs": "Už běží jiná úloha."},
    "missing_input": {"en": "Choose a video or audio file.", "sk": "Vyberte video alebo audio súbor.",
                      "cs": "Vyberte video nebo audio soubor."},
    "missing_out": {"en": "Choose where to save the SRT.", "sk": "Vyberte, kam uložiť SRT.",
                    "cs": "Vyberte, kam uložit SRT."},
    "no_preset": {"en": "No preset is open.", "sk": "Nie je otvorený žiadny preset.", "cs": "Není otevřen žádný preset."},
    "invalid_preset": {"en": "Invalid preset.", "sk": "Neplatný preset.", "cs": "Neplatný preset."},
    "name_required": {"en": "Enter a name.", "sk": "Zadajte názov.", "cs": "Zadejte název."},
    "not_preset": {"en": "This file is not an exported preset.", "sk": "Tento súbor nie je exportovaný preset.",
                   "cs": "Tento soubor není exportovaný preset."},
    "import_failed": {"en": "Import failed: {error}", "sk": "Import zlyhal: {error}", "cs": "Import selhal: {error}"},
    "default_preset": {"en": "New project", "sk": "Nový projekt", "cs": "Nový projekt"},
    # ---- log ----
    "st_preparing": {"en": "Preparing…", "sk": "Pripravujem…", "cs": "Připravuji…"},
    "st_chunk": {"en": "Part {i} of {n}", "sk": "Úsek {i} z {n}", "cs": "Úsek {i} z {n}"},
    "st_done": {"en": "Done", "sk": "Hotovo", "cs": "Hotovo"},
    "log_preset": {"en": "Project: {name}", "sk": "Projekt: {name}", "cs": "Projekt: {name}"},
    "log_ai": {"en": "AI: Gemini, model {model}", "sk": "AI: Gemini, model {model}", "cs": "AI: Gemini, model {model}"},
    "log_langs": {"en": "Languages: {pairs}", "sk": "Jazyky: {pairs}", "cs": "Jazyky: {pairs}"},
    "log_duration": {"en": "Length: {d}", "sk": "Dĺžka: {d}", "cs": "Délka: {d}"},
    "log_chunks": {"en": "Splitting into {n} part(s) of about {s} s with {o} s overlap.",
                   "sk": "Delím na {n} úsek(ov) po ~{s} s s prekrytím {o} s.",
                   "cs": "Dělím na {n} úsek(ů) po ~{s} s s překryvem {o} s."},
    "log_chunk": {"en": "Part {i}/{n}: {a} – {b}", "sk": "Úsek {i}/{n}: {a} – {b}", "cs": "Úsek {i}/{n}: {a} – {b}"},
    "log_upload": {"en": "Uploading audio…", "sk": "Nahrávam zvuk…", "cs": "Nahrávám zvuk…"},
    "log_tokens": {"en": "  tokens: in {inp}, out {out}, thinking {th} – {cost} USD",
                   "sk": "  tokeny: vstup {inp}, výstup {out}, premýšľanie {th} – {cost} USD",
                   "cs": "  tokeny: vstup {inp}, výstup {out}, přemýšlení {th} – {cost} USD"},
    "log_retry": {"en": "  Gemini is busy, retrying in {s} s (attempt {i}/{n})…",
                  "sk": "  Gemini je zaneprázdnený, skúsim znova o {s} s (pokus {i}/{n})…",
                  "cs": "  Gemini je vytížený, zkusím znovu za {s} s (pokus {i}/{n})…"},
    "partial_suffix": {"en": "PARTIAL", "sk": "CIASTOCNE", "cs": "CASTECNE"},
    "log_partial": {"en": "Subtitles finished so far saved to {path}", "sk": "Doteraz hotové titulky som uložil do {path}",
                    "cs": "Dosud hotové titulky jsem uložil do {path}"},
    "log_replaced": {"en": "Warning: {n} character(s) are not in the chosen encoding and were replaced: {chars}",
                     "sk": "Pozor: {n} znak(ov) nie je vo zvolenom kódovaní, nahradil som ich: {chars}",
                     "cs": "Pozor: {n} znak(ů) není ve zvoleném kódování, nahradil jsem je: {chars}"},
    "log_cached": {"en": "  already done in an earlier run – using the saved result (no charge)",
                   "sk": "  hotový z predošlého spustenia – použijem uložený výsledok (neplatí sa znova)",
                   "cs": "  hotový z předchozího spuštění – použiji uložený výsledek (neplatí se znovu)"},
    "resume_hint": {"en": "Finished parts are saved. Start again later and only the missing parts will be sent to Gemini.",
                    "sk": "Hotové úseky sú uložené. Spustite to neskôr znova a do Gemini pôjdu len chýbajúce úseky.",
                    "cs": "Hotové úseky jsou uložené. Spusťte to později znovu a do Gemini půjdou jen chybějící úseky."},
    "log_cues": {"en": "{n} subtitles written to {path}", "sk": "Zapísaných {n} titulkov do {path}",
                 "cs": "Zapsáno {n} titulků do {path}"},
    "log_cost": {"en": "Actual AI cost: {amount} ({n} requests)", "sk": "Skutočná cena AI: {amount} ({n} požiadaviek)",
                 "cs": "Skutečná cena AI: {amount} ({n} požadavků)"},
    "log_history_fail": {"en": "Could not save history: {error}", "sk": "História sa nepodarila uložiť: {error}",
                         "cs": "Historii se nepodařilo uložit: {error}"},
}


def t(lang: str, key: str, **kw) -> str:
    m = MESSAGES.get(key)
    if not m:
        return key
    text = m.get(norm(lang)) or m[DEFAULT]
    return (text.format(**kw) if kw else text).rstrip()


class AppError(RuntimeError):
    """Chyba s prekladateľnou správou: AppError("video_unreadable")."""

    def __init__(self, key: str, **kw):
        self.key, self.kw = key, kw
        super().__init__(t(DEFAULT, key, **kw))

    def message(self, lang: str) -> str:
        return t(lang, self.key, **self.kw)

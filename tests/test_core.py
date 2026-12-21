import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from subtitler import backend, i18n, media, pipeline, srt, store  # noqa: E402
from subtitler.pipeline import Settings, build_system, format_cues, merge_chunk  # noqa: E402


def S(**kw):
    return Settings(media=Path("x"), out=Path("y"), **kw)


def raw(start, end, text, kind="speech"):
    return {"start": start, "end": end, "text": text, "kind": kind, "speaker": "", "language": "sk"}


def test_line_limits_default_34_and_2():
    cues = format_cues([raw(0, 8, "Toto je pomerne dlhá veta, ktorú treba rozdeliť na viac riadkov, "
                                  "lebo sa nezmestí do jedného titulku.")], S())
    assert len(cues) >= 2
    for c in cues:
        lines = c.text.split("\n")
        assert len(lines) <= 2 and all(len(l) <= 34 for l in lines)


def test_limits_are_configurable():
    cues = format_cues([raw(0, 8, "Toto je pomerne dlhá veta, ktorú treba rozdeliť.")], S(max_chars=20, max_lines=3))
    for c in cues:
        lines = c.text.split("\n")
        assert len(lines) <= 3 and all(len(l) <= 20 for l in lines)


def test_dash_for_speaker_change_kept():
    c = format_cues([raw(0, 3, "- Ahoj, ako sa máš?\n- Dobre, ďakujem.")], S())
    assert c[0].text == "- Ahoj, ako sa máš?\n- Dobre, ďakujem."


def test_sounds_uppercase():
    c = format_cues([raw(0, 2, "tresknutie dverí", "sound")], S())
    assert c[0].text == "TRESKNUTIE DVERÍ"


@pytest.mark.parametrize("lang,prefix", [("en", "SONG: "), ("sk", "PESNIČKA: "), ("cs", "PÍSEŇ: ")])
def test_song_prefix_default_by_ui_language(lang, prefix):
    cues = format_cues([raw(0, 3, "Lalala lalala", "song"), raw(3, 6, "Lalala dva", "song")], S(lang=lang))
    assert cues[0].text.startswith(prefix)
    assert not cues[1].text.startswith(prefix)


def test_song_custom_prefix_and_own_limits():
    long = "Spievaný text, ktorý je dlhší ako tridsaťštyri znakov určite"
    cues = format_cues([raw(0, 9, long, "song")], S(song_prefix="♪ ", song_max_chars=20, song_max_lines=1))
    assert cues[0].text.startswith("♪ ")
    for c in cues:
        assert "\n" not in c.text and len(c.text) <= 20


def test_song_prefix_can_be_off():
    c = format_cues([raw(0, 3, "Lalala", "song")], S(song_mark=False))
    assert c[0].text == "Lalala"


def test_new_song_after_pause_is_marked_again():
    c = format_cues([raw(0, 2, "a a", "song"), raw(30, 32, "b b", "song")], S(lang="en"))
    assert c[0].text.startswith("SONG: ") and c[1].text.startswith("SONG: ")


def test_timing_no_overlap_and_min_duration():
    cues = format_cues([raw(0, 0.2, "Áno."), raw(0.5, 3, "Nie.")], S())
    assert cues[0].end <= cues[1].start
    assert all(c.end > c.start for c in cues)


def test_plan_chunks_cover_everything_with_overlap():
    ch = media.plan_chunks(1500, 600, 10)
    assert ch[0].core_start == 0 and ch[-1].core_end == float("inf")
    for a, b in zip(ch, ch[1:]):
        assert a.core_end == b.core_start and b.audio_start == b.core_start - 10 and a.audio_end == a.core_end + 10
    assert media.plan_chunks(50, 600, 10)[0].audio_end == 50


def test_merge_chunk_offsets_and_dedup():
    ch = media.plan_chunks(1000, 600, 10)
    a = merge_chunk([raw(5, 6, "x"), raw(505, 506, "y")], ch[0])      # y je v prekrytí – patrí 2. úseku
    b = merge_chunk([raw(5, 6, "y"), raw(50, 51, "z")], ch[1])        # audio 2. úseku začína o 490
    assert [c["text"] for c in a] == ["x"]
    assert [(c["text"], c["start"]) for c in b] == [("y", 495), ("z", 540)] or [c["text"] for c in b] == ["z"]


def test_srt_roundtrip(tmp_path):
    cues = [srt.Cue(1.5, 3.25, "Ahoj\nsvet"), srt.Cue(4, 5, "- Áno\n- Nie")]
    p, _ = srt.write(cues, tmp_path / "a.srt")
    back = srt.parse(p)
    assert [(c.start, c.end, c.text) for c in back] == [(1.5, 3.25, "Ahoj\nsvet"), (4, 5, "- Áno\n- Nie")]
    assert srt.ts(3661.5) == "01:01:01,500"


@pytest.mark.parametrize("lang", i18n.UI_LANGS)
def test_prompt_written_in_ui_language_with_pairs(lang):
    s = S(lang=lang, max_chars=30, max_lines=2,
          pairs=[{"audio": "sk", "subs": "sk"}, {"audio": "cs", "subs": "cs"}, {"audio": "auto", "subs": "sk"}],
          characters="Jana = sk  # hlavná\nPavel = cs", context="Sitkom.")
    p = build_system(s)
    assert "30" in p and "Jana" in p and "Pavel" in p and "Sitkom." in p
    assert i18n.lang_name("cs", lang) in p
    assert "$" not in p
    marker = {"en": "professional subtitler", "sk": "profesionálny tvorca", "cs": "profesionální tvůrce"}[lang]
    assert marker in p


def test_prompt_translation_pair_all_to_one_language():
    p = build_system(S(lang="en", pairs=[{"audio": "sk", "subs": "cs"}, {"audio": "cs", "subs": "cs"}]))
    assert "Speech in Slovak: write the subtitles in Czech" in p
    assert "Speech in Czech: write the subtitles in Czech" in p


def test_preset_clean_limits_and_defaults():
    d = store.clean_preset({"max_chars": "999", "max_lines": "0", "pairs": [{"audio": "xx"}]})
    assert d["max_chars"] == 80 and d["max_lines"] == 1 and d["pairs"] == [{"audio": "sk", "subs": "sk"}]
    d = store.clean_preset({})
    assert (d["max_chars"], d["max_lines"], d["song_max_chars"], d["song_max_lines"]) == (34, 2, 34, 1)


def test_store_presets_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("SUBTITLER_HOME", str(tmp_path))
    st = store.Store()
    pid = st.ensure_preset()
    data = st.load_preset(pid)
    data.update(max_chars=30, pairs=[{"audio": "sk", "subs": "sk"}, {"audio": "cs", "subs": "cs"}], characters="Jana = sk")
    st.save_preset(pid, data)
    back = st.load_preset(pid)
    assert back["max_chars"] == 30 and len(back["pairs"]) == 2 and back["characters"] == "Jana = sk"
    z = st.export_preset(pid, str(tmp_path / "e.zip"))
    pid2 = st.import_preset(z)
    assert st.load_preset(pid2)["max_chars"] == 30


def test_estimate_has_range():
    e = backend.estimate_usd("gemini-4-carbon", 45)
    assert 0 < e["low"] < e["high"]


def test_full_pipeline_with_fake_gemini(tmp_path, monkeypatch):
    wav = tmp_path / "in.wav"
    subprocess.run([media.ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=70",
                    str(wav)], check=True)

    calls = []

    class Fake:
        def __init__(self, s, log):
            self.s = s

        def upload(self, path):
            assert path.stat().st_size > 0
            return type("F", (), {"uri": "u", "mime_type": "audio/mp3", "name": "f"})()

        def delete(self, f):
            pass

        def generate(self, system, file, text, schema, max_tokens=0):
            calls.append(text)
            self.s.usage.add(self.s.model, input=1000, output=100)
            return {"cues": [{"start": 7, "end": 9, "kind": "speech", "speaker": "Jana", "language": "sk", "text": "Ahoj."}]}

    monkeypatch.setattr(backend, "Gemini", Fake)
    s = Settings(media=wav, out=tmp_path / "out.srt", chunk_seconds=30, overlap=5, work_dir=tmp_path / "w")
    out = pipeline.transcribe(s)
    cues = srt.parse(out)
    assert len(calls) == 3 and len(cues) == 3
    assert [round(c.start) for c in cues] == [7, 25, 49]  # časy sa posunuli na čas celého súboru
    assert s.usage.requests == 3


def test_fallback_server_serves_api_and_ui(tmp_path, monkeypatch):
    import json
    import threading
    import urllib.request
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    from subtitler import server
    from subtitler.api import Api

    monkeypatch.setenv("SUBTITLER_HOME", str(tmp_path))
    api = Api()
    state = {"ping": 0.0}
    ui = Path(__file__).resolve().parent.parent / "ui"
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(server.make_handler(api, state, False), directory=str(ui)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def post(name, *args):
        req = urllib.request.Request(f"{base}/api/{name}", data=json.dumps(args).encode(), method="POST")
        return json.loads(urllib.request.urlopen(req).read())

    try:
        assert post("ping") is True and state["ping"] > 0
        st = post("get_state")
        assert st["preset"]["max_chars"] == 34 and st["desktop"] is False
        assert b"Subtitle Transcriber" in urllib.request.urlopen(base + "/index.html").read()
        with pytest.raises(Exception):
            post("pick_file")  # dialógy sú vypnuté, keď ich server nepovolil
    finally:
        httpd.shutdown()


def test_dialog_without_window_or_tk_returns_none(tmp_path, monkeypatch):
    from subtitler.api import Api

    monkeypatch.setenv("SUBTITLER_HOME", str(tmp_path))
    assert Api()._dialog("open") is None


def _node_with_jsdom():
    import shutil as sh

    node = sh.which("node")
    if not node:
        return None
    ok = subprocess.run([node, "-e", "require('jsdom')"], capture_output=True).returncode == 0
    return node if ok else None


@pytest.mark.parametrize("mode", ["window", "early", "http"])
def test_ui_texts_fill_in_after_pywebviewready(mode):
    """Okno na Windows ostalo bez textov: init bežal skôr, než pywebview pripravil most do Pythonu.
    Režim early = most existuje skôr, než má metódy (videné na Windows runneri).
    Režim http = záložný režim v prehliadači, kde pywebviewready nepríde a rozhranie musí štartovať hneď."""
    node = _node_with_jsdom()
    if not node:
        pytest.skip("node + jsdom nie sú k dispozícii")
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run([node, str(root / "tests" / "ui_boot.js"), str(root / "ui"), mode], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_build_bundles_ui_and_translations():
    root = Path(__file__).resolve().parent.parent
    build = (root / "build.py").read_text(encoding="utf-8")
    assert '"ui' in build and '"config' in build  # --add-data ui a config (prompty)
    for f in ("index.html", "app.js", "i18n.js", "app.css"):
        assert (root / "ui" / f).exists()
    html = (root / "ui" / "index.html").read_text(encoding="utf-8")
    assert 'src="i18n.js"' in html and 'src="app.js"' in html
    js = (root / "ui" / "i18n.js").read_text(encoding="utf-8")
    for lang in ("en:", "sk:", "cs:"):
        assert f"\n  {lang} {{" in js


def test_api_does_not_expose_window_to_js(tmp_path, monkeypatch):
    """pywebview posiela do JS všetky verejné atribúty js_api; objekt okna musí byť skrytý (_window)."""
    from subtitler.api import Api

    monkeypatch.setenv("SUBTITLER_HOME", str(tmp_path))
    api = Api()
    assert not hasattr(api, "window") and hasattr(api, "_window")


def test_file_dialog_filters_are_valid_for_pywebview():
    """„Vybrať“ neotváralo dialóg: pywebview odmietol filter „Video / Audio (…)“ (lomka v názve)."""
    util = pytest.importorskip("webview.util")
    from subtitler import api as api_mod

    for ft in api_mod.MEDIA_TYPES + api_mod.SRT_TYPES + api_mod.ZIP_TYPES:
        util.parse_file_type(ft)  # vyhodí ValueError pri neplatnom filtri


def test_drop_info_reads_full_path(tmp_path, monkeypatch):
    from subtitler.api import Api

    monkeypatch.setenv("SUBTITLER_HOME", str(tmp_path / "home"))
    video = tmp_path / "relacia.mp4"
    video.write_bytes(b"x")
    api = Api()
    assert api._drop_info({}) is None
    assert api._drop_info({"dataTransfer": {"files": [{"name": "relacia.mp4"}]}}) is None
    info = api._drop_info({"dataTransfer": {"files": [{"name": "relacia.mp4", "pywebviewFullPath": str(video)}]}})
    assert info["name"] == "relacia.mp4" and info["out"].endswith("relacia.srt")


def test_ui_project_name_and_drop():
    node = _node_with_jsdom()
    if not node:
        pytest.skip("node + jsdom nie sú k dispozícii")
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run([node, str(root / "tests" / "ui_features.js"), str(root / "ui")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def _cues(mode, raw, **kw):
    from subtitler.pipeline import Settings, format_cues

    s = Settings(media=Path("x.mp4"), out=Path("x.srt"), lang="sk", dash_mode=mode, **kw)
    return [c.text for c in format_cues(raw, s)]


def _sp(t0, speaker, text, kind="speech"):
    return {"start": t0, "end": t0 + 2, "kind": kind, "speaker": speaker, "language": "sk", "text": text}


DIALOG = [_sp(0, "Jana", "Ahoj, Pavol."), _sp(2, "Jana", "Ako sa máš?"), _sp(4, "", "zvonček", "sound"),
          _sp(5, "Pavol", "Dobre."), _sp(7, "Jana", "- To rada počujem.\n- Ďakujem.")]


def test_dash_turn_marks_every_new_speaker():
    assert _cues("turn", DIALOG) == ["- Ahoj, Pavol.", "Ako sa máš?", "ZVONČEK", "- Dobre.",
                                     "- To rada počujem.\n- Ďakujem."]


def test_dash_inside_only_two_speakers_in_one_subtitle():
    assert _cues("inside", DIALOG) == ["Ahoj, Pavol.", "Ako sa máš?", "ZVONČEK", "Dobre.",
                                       "- To rada počujem.\n- Ďakujem."]


def test_dash_off_removes_model_dashes():
    assert _cues("off", DIALOG)[-1] == "To rada počujem.\nĎakujem."


def test_dash_counts_towards_line_limit():
    text = "Toto je dlhšia replika, ktorá sa musí zalomiť presne na hranici."
    for mode in ("turn", "inside"):
        out = _cues(mode, [_sp(0, "Jana", text), _sp(3, "Pavol", "- " + text + "\n- Áno.")], max_chars=30, max_lines=2)
        assert out[0].startswith("- ") if mode == "turn" else True
        for cue in out:
            assert all(len(line) <= 30 for line in cue.split("\n")), cue
            assert len(cue.split("\n")) <= 2


def test_dash_mode_in_preset_defaults_and_validation():
    from subtitler.store import clean_preset

    assert clean_preset({})["dash_mode"] == "inside"
    assert clean_preset({"dash_mode": "turn"})["dash_mode"] == "turn"
    assert clean_preset({"dash_mode": "nonsense"})["dash_mode"] == "inside"


def test_windows_dialog_filter_string():
    from subtitler import windialog
    from subtitler.api import MEDIA_TYPES

    f = windialog.filter_string(MEDIA_TYPES)
    assert f.startswith("Video and audio\0*.mp4;") and f.endswith("All files\0*.*\0\0")


def test_browser_mode_gets_native_dialogs_on_windows(tmp_path, monkeypatch):
    """V Chrome (záložný režim) musí „Vybrať“ fungovať: na Windowse dialóg otvára Python cez comdlg32."""
    from subtitler import windialog
    from subtitler.api import Api

    monkeypatch.setenv("SUBTITLER_HOME", str(tmp_path))
    monkeypatch.setattr(windialog, "available", lambda: True)
    calls = []
    monkeypatch.setattr(windialog, "ask", lambda kind, ft=(), name="": calls.append((kind, name)) or None)
    api = Api()
    api.native_dialogs = True
    assert api.get_state()["desktop"] is True
    assert api.pick_file("media") is None and api.pick_save("x.srt") is None
    assert calls == [("open", ""), ("save", "x.srt")]


def test_window_problem_codes():
    import desktop

    base = {"app_dir_ascii": True, "webview2": "120.0", "zone_marked_left": 0, "dotnet_release": 533320}
    assert desktop.window_problem("", base) in ("unknown",)
    assert desktop.window_problem("", {**base, "app_dir_ascii": False}) == "path"
    assert desktop.window_problem("", {**base, "zone_marked_left": 3}) == "blocked"


def test_exe_config_allows_blocked_dlls():
    """C:\\Program Files: značku Zone.Identifier nemožno odstrániť, .NET musí DLL načítať aj tak."""
    root = Path(__file__).resolve().parent.parent
    cfg = (root / "build_assets" / "app.exe.config").read_text(encoding="utf-8")
    assert '<loadFromRemoteSources enabled="true"/>' in cfg
    assert "app.exe.config" in (root / "build.py").read_text(encoding="utf-8")


class _FakeGem:
    def __init__(self, fail_at=None):
        self.calls, self.fail_at = [], fail_at

    def upload(self, path):
        return path

    def delete(self, f):
        pass

    def generate(self, system, f, text, schema):
        i = len(self.calls)
        self.calls.append(i)
        if i == self.fail_at:
            from subtitler.i18n import AppError

            raise AppError("no_credit")
        return {"cues": [{"start": 12, "end": 14, "kind": "speech", "speaker": "A", "language": "sk",
                          "text": f"Veta {i}."}]}


def _transcriber(tmp_path, monkeypatch, gem):
    from subtitler import media, pipeline

    src = tmp_path / "relacia.mp4"
    src.write_bytes(b"x")
    monkeypatch.setattr(media, "duration", lambda p: 1500.0)
    monkeypatch.setattr(media, "extract_audio", lambda *a: Path(a[1]))
    s = pipeline.Settings(media=src, out=tmp_path / "relacia.srt", lang="sk", chunk_seconds=600,
                          cache_dir=tmp_path / "cache", log=lambda m: None)
    t = pipeline.Transcriber.__new__(pipeline.Transcriber)
    t.s, t.gem, t.system = s, gem, pipeline.build_system(s)
    return t


def test_finished_parts_survive_failure_and_are_reused(tmp_path, monkeypatch):
    """Úsek 3 z 3 zlyhá (došiel kredit): pri ďalšom spustení sa pošle do Gemini len on."""
    from subtitler.i18n import AppError

    first = _FakeGem(fail_at=2)
    with pytest.raises(AppError) as err:
        _transcriber(tmp_path, monkeypatch, first).run()
    assert first.calls == [0, 1, 2]
    partial = tmp_path / "relacia.CIASTOCNE.srt"  # čiastočné SRT z hotových úsekov
    assert err.value.partial == partial and "Veta 1." in partial.read_text(encoding="utf-8")
    second = _FakeGem()
    out = _transcriber(tmp_path, monkeypatch, second).run()
    assert second.calls == [0]  # len chýbajúci úsek
    text = out.read_text(encoding="utf-8")
    assert "Veta 0." in text and "Veta 1." in text
    assert not any((tmp_path / "cache").iterdir())  # po úspechu sa uložené úseky zmažú


def test_out_of_credit_is_not_retried():
    from subtitler.backend import is_out_of_credit

    assert is_out_of_credit("402 RESOURCE_EXHAUSTED. {'error': {'code': 402, 'message': 'Your prepayment credits are depleted.")
    assert not is_out_of_credit("429 RESOURCE_EXHAUSTED. Quota exceeded")
    assert not is_out_of_credit("503 UNAVAILABLE. The model is overloaded.")


def test_srt_ansi_windows_1250_with_replacements(tmp_path):
    cues = [srt.Cue(0, 1, "Žltý kôň úpel ďábelské ódy – „áno“…"), srt.Cue(1, 2, "♪ Pieseň ♪ ①")]
    p, bad = srt.write(cues, tmp_path / "a.srt", "ansi")
    raw = p.read_bytes()
    text = raw.decode("cp1250")
    assert "Žltý kôň úpel ďábelské ódy – „áno“…" in text and "\r\n" in raw.decode("cp1250")
    assert "# Pieseň # 1" in text and set(bad) == {"♪", "①"}
    assert srt.parse(p)[0].text.startswith("Žltý")  # SRT editor aj aplikácia ho prečítajú
    p2, _ = srt.write(cues, tmp_path / "b.srt", "utf-8-bom")
    assert p2.read_bytes().startswith(b"\xef\xbb\xbf")


def test_dash_without_space():
    out = _cues("turn", [_sp(0, "Jana", "Ahoj."), _sp(2, "Pavol", "Čau.")], dash_space=False)
    assert out == ["-Ahoj.", "-Čau."]


def test_new_preset_fields_defaults():
    from subtitler.store import clean_preset

    c = clean_preset({})
    assert c["srt_encoding"] == "ansi" and c["dash_space"] is True
    assert clean_preset({"srt_encoding": "latin9"})["srt_encoding"] == "ansi"

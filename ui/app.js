/* Subtitle Transcriber – rozhranie. Volá Python cez pywebview (desktop) alebo /api/* (devserver). */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const DEV = new URLSearchParams(location.search).has("dev");

function api(name, ...args) {
  if (!DEV && window.pywebview && window.pywebview.api) return window.pywebview.api[name](...args);
  return fetch("/api/" + name, { method: "POST", body: JSON.stringify(args) }).then(r => r.json());
}

const state = {
  desktop: false, lang: "en", uiLangs: ["en", "sk", "cs"], langs: [], songPrefixes: {},
  presets: [], preset: null, models: [], cur: { currency: "USD", rate: 1.08 },
  file: null, out: "", job: null, saveTimer: null, poll: null, logSeen: 0,
};
const P = () => state.preset;

/* ---------- preklady ---------- */
const LOCALES = { en: "en-US", sk: "sk-SK", cs: "cs-CZ" };
const locale = () => LOCALES[state.lang] || "en-US";
function t(key, vars = {}) {
  let s = (I18N[state.lang] || I18N.en)[key];
  if (s === undefined) s = I18N.en[key];
  if (s === undefined) return key;
  return s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m));
}
const langName = code => (LANG_NAMES[state.lang] || LANG_NAMES.en)[code] || code;
const cap = s => s.charAt(0).toLocaleUpperCase(locale()) + s.slice(1);
const fmtInt = n => Math.round(n).toLocaleString(locale());
function money(x, cur = state.cur.currency) {
  const s = x.toLocaleString(locale(), { minimumFractionDigits: 2, maximumFractionDigits: x < 1 ? 3 : 2 });
  return `${s} ${cur}`;
}
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
function fmtTime(sec) {
  sec = Math.max(0, Math.round(sec));
  const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = sec % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}

function applyI18n() {
  document.documentElement.lang = state.lang;
  if (!document.querySelector("#ui-lang")) return;
  $$("[data-i18n]").forEach(el => (el.innerHTML = t(el.dataset.i18n)));
  $$("[data-i18n-ph]").forEach(el => (el.placeholder = t(el.dataset.i18nPh)));
  $$("[data-i18n-title]").forEach(el => (el.title = t(el.dataset.i18nTitle)));
  $("#key-toggle").textContent = t($("#key").type === "password" ? "show" : "hide");
  fillUiLangs();
  renderAll();
}

function toast(msg) {
  const el = $("#toast");
  el.textContent = msg; el.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (el.hidden = true), 3200);
}

function ask(title, value = "", noInput = false) {
  return new Promise(res => {
    $("#ask-title").textContent = title;
    const inp = $("#ask-input"); inp.value = value; inp.hidden = noInput;
    $("#ask").hidden = false; inp.focus(); inp.select();
    const close = v => { $("#ask").hidden = true; $("#ask-ok").onclick = $("#ask-cancel").onclick = inp.onkeydown = null; res(v); };
    $("#ask-ok").onclick = () => close(inp.value.trim());
    $("#ask-cancel").onclick = () => close(null);
    inp.onkeydown = e => { if (e.key === "Enter") close(inp.value.trim()); if (e.key === "Escape") close(null); };
  });
}

/* ---------- nastavenia presetu ---------- */
function scheduleSave() {
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(saveNow, 600);
}
async function saveNow() {
  clearTimeout(state.saveTimer);
  if (!P()) return;
  const r = await api("save_preset", P());
  if (r.ok) { state.presets = r.presets; fillPresets(); }
}
function numeric(el) {
  const v = parseFloat(String(el.value).replace(",", "."));
  return Number.isFinite(v) ? v : el.value;
}
function bindFields() {
  $$("[data-f]").forEach(el => {
    el.addEventListener("input", () => {
      P()[el.dataset.f] = el.type === "checkbox" ? el.checked
        : el.type === "number" || "num" in el.dataset ? numeric(el) : el.value;
      scheduleSave(); renderSummary(); renderEstimate();
    });
  });
}
function fillFields() {
  $$("[data-f]").forEach(el => {
    const v = P()[el.dataset.f];
    if (el.type === "checkbox") el.checked = !!v;
    else if ("num" in el.dataset && typeof v === "number") el.value = v.toLocaleString(locale(), { maximumFractionDigits: 2, useGrouping: false });
    else el.value = v ?? "";
  });
  $("#song-prefix").placeholder = (state.songPrefixes[state.lang] || "").trim();
}

function langOptions(sel, { auto = false, none = false, value }) {
  sel.innerHTML = "";
  if (none) sel.append(new Option(t("all_to_none"), ""));
  if (auto) sel.append(new Option(t("auto"), "auto"));
  state.langs.forEach(c => sel.append(new Option(cap(langName(c)), c)));
  if (value !== undefined) sel.value = value;
}
function renderPairs() {
  const box = $("#pairs"); box.innerHTML = "";
  P().pairs.forEach((pair, i) => {
    const row = document.createElement("div"); row.className = "pair-row";
    const a = document.createElement("select"), b = document.createElement("select");
    langOptions(a, { auto: true, value: pair.audio });
    langOptions(b, { value: pair.subs });
    a.onchange = () => { pair.audio = a.value; changed(); };
    b.onchange = () => { pair.subs = b.value; changed(); };
    const arrow = document.createElement("span"); arrow.className = "arrow"; arrow.textContent = "→";
    const del = document.createElement("button"); del.className = "del"; del.textContent = "×";
    del.hidden = P().pairs.length < 2;
    del.onclick = () => { P().pairs.splice(i, 1); changed(true); };
    row.append(a, arrow, b, del); box.append(row);
  });
  langOptions($("#all-to"), { none: true, value: "" });
  function changed(rerender) { if (rerender) renderPairs(); scheduleSave(); renderSummary(); }
}
function addPair() {
  const used = new Set(P().pairs.map(p => p.audio));
  const next = state.langs.find(c => !used.has(c)) || "cs";
  P().pairs.push({ audio: next, subs: next });
  renderPairs(); scheduleSave(); renderSummary();
}

function renderModels() {
  const box = $("#models"); box.innerHTML = "";
  state.models.forEach((m, i) => {
    const lab = document.createElement("label"); lab.className = "model-opt" + (P().model === m.id ? " on" : "");
    const e = m.estimate45;
    const price = e ? `${money(toCur(e.low))} – ${money(toCur(e.high))}<small>${t("per45")}</small>` : "";
    lab.innerHTML = `<input type="radio" name="model" ${P().model === m.id ? "checked" : ""}>
      <span><b>${esc(m.label)}</b>${i === 0 ? `<span class="tag">${t("recommended")}</span>` : ""}</span><span class="price">${price}</span>`;
    lab.querySelector("input").onchange = () => { P().model = m.id; renderModels(); scheduleSave(); renderSummary(); renderEstimate(); };
    box.append(lab);
  });
}
const toCur = usd => (state.cur.currency === "EUR" ? usd / state.cur.rate : usd);

function renderHistory() {
  const h = [...(P().history || [])].reverse();
  const box = $("#history");
  if (!h.length) { box.innerHTML = `<p class="hint">${t("history_empty")}</p>`; return; }
  let total = 0;
  const rows = h.map(e => {
    total += e.usd || 0;
    return `<tr><td>${esc((e.date || "").replace("T", " "))}</td><td>${esc(e.file || "")}</td><td>${esc(e.model || "")}</td>
      <td class="num">${e.minutes ? fmtInt(e.minutes) + " " + t("min") : ""}</td><td class="num">${money(toCur(e.usd || 0))}</td></tr>`;
  }).join("");
  box.innerHTML = `<table class="history"><thead><tr><th>${t("h_date")}</th><th>${t("h_file")}</th><th>${t("h_model")}</th>
    <th class="num">${t("h_length")}</th><th class="num">${t("h_cost")}</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function renderSummary() {
  if (!P()) return;
  const pairs = P().pairs.map(p => {
    const a = p.audio === "auto" ? t("auto") : cap(langName(p.audio));
    return `<li>${esc(a)} → ${esc(langName(p.subs))}</li>`;
  }).join("");
  const song = P().song_mark
    ? t("sum_song", { p: esc(P().song_prefix || (state.songPrefixes[state.lang] || "")).trim(), c: P().song_max_chars, l: P().song_max_lines })
    : t("sum_song_nomark", { c: P().song_max_chars, l: P().song_max_lines });
  const model = (state.models.find(m => m.id === P().model) || { label: P().model }).label;
  $("#summary").innerHTML = `<b>${t("sum_langs")}</b><ul>${pairs}</ul><ul>
    <li>${t("sum_limits", { c: P().max_chars, l: P().max_lines })}</li><li>${t("sum_dash_" + (P().dash_mode || "inside"))}</li><li>${song}</li><li>${esc(t("sum_model", { m: model }))}</li></ul>`;
}

/* ---------- predvoľby, vrch ---------- */
function fillPresets() {
  const sel = $("#preset-select"); sel.innerHTML = "";
  state.presets.forEach(p => sel.append(new Option(p.name, p.id)));
  if (P()) sel.value = P().id;
}
function fillUiLangs() {
  const sel = $("#ui-lang"); sel.innerHTML = "";
  state.uiLangs.forEach(l => sel.append(new Option(UI_NAMES[l], l)));
  sel.value = state.lang;
}
function renderCurrency() {
  $$("#currency-seg button").forEach(b => b.classList.toggle("on", b.dataset.cur === state.cur.currency));
  const c = state.cur;
  $("#rate-info").textContent = c.currency !== "EUR" ? "" :
    (c.rate_source === "ECB" ? t("rate_auto", { r: c.rate.toFixed(4), d: c.rate_date }) : t("rate_fallback", { r: c.rate.toFixed(2) }));
}
function renderAll() {
  if (!P()) return;
  fillPresets(); fillFields(); renderPairs(); renderModels(); renderHistory(); renderCurrency();
  renderSummary(); renderEstimate(); renderFile();
  $("#key-note").textContent = state.envKey ? t("key_note_env") : t("key_note");
}
function setView(v) {
  $("#view-work").hidden = v !== "work"; $("#view-settings").hidden = v !== "settings";
  $$("#views button").forEach(b => b.classList.toggle("on", b.dataset.view === v));
}

/* ---------- súbor a odhad ---------- */
function renderFile() {
  const f = state.file, row = $("#file-row");
  row.classList.toggle("ok", !!f && !f.error); row.classList.toggle("err", !!f && !!f.error);
  $("#file-name").innerHTML = !f ? esc(t("file_empty"))
    : esc(f.name) + (f.error ? ` – ${esc(f.error === "missing" ? t("err_file") : f.error)}`
      : `<span class="detail">${fmtTime(f.duration)}</span>`);
  $("#out-path").value = state.out;
  $("#start").disabled = !f || !!f.error || !state.out || !!(state.job && state.job.running);
  $("#dev-path").hidden = state.desktop;
}
async function setFile(info) {
  state.file = info;
  state.out = info && !info.error ? info.out : "";
  renderFile(); renderEstimate();
}
async function renderEstimate() {
  const el = $("#estimate"), f = state.file;
  if (!f || f.error || !f.duration || !P()) { el.innerHTML = esc(t("est_none")); return; }
  const mins = f.duration / 60, model = P().model;
  const e = await api("estimate", model, mins, P().chunk_seconds);
  if (!e || !e.low) { el.innerHTML = ""; return; }
  const m = (state.models.find(x => x.id === model) || { label: model }).label;
  let html = t("est", { lo: money(e.low, e.currency), hi: money(e.high, e.currency), n: fmtInt(mins), m: esc(m) });
  if (e.later_from) html += `<br>${t("est_later", { d: e.later_from, lo: money(e.later_low, e.currency), hi: money(e.later_high, e.currency) })}`;
  el.innerHTML = html;
}

/* ---------- beh ---------- */
async function start() {
  const r = await api("start", { media: state.file.path, out: state.out, preset: P() });
  if (!r.ok) { toast(r.error); return; }
  state.logSeen = 0; $("#log").textContent = ""; $("#run-box").hidden = false;
  $("#run-error").textContent = ""; $("#cost").hidden = true; $("#done-actions").hidden = true;
  $("#start").hidden = true; $("#cancel").hidden = false; $("#cancel").disabled = false;
  clearInterval(state.poll); state.poll = setInterval(pollStatus, 1000); pollStatus();
}
async function pollStatus() {
  const j = await api("status", state.logSeen);
  state.job = j; state.logSeen = j.log_total;
  if (j.log.length) { const pre = $("#log"); pre.textContent += j.log.join("\n") + "\n"; pre.scrollTop = pre.scrollHeight; }
  $("#bar").style.width = Math.round(j.progress * 100) + "%";
  $("#run-stage").textContent = j.done ? t("done") : (j.stage || "");
  $("#run-time").textContent = fmtTime(j.elapsed);
  $("#run-error").textContent = j.error || "";
  if (!j.running) {
    clearInterval(state.poll);
    $("#start").hidden = false; $("#cancel").hidden = true;
    $("#done-actions").hidden = !j.done;
    if (j.cost && j.cost.requests) renderCost(j.cost);
    const h = await api("history", P().id); P().history = h; renderHistory();
    renderFile();
  }
}
function renderCost(c) {
  const est = c.estimate ? ` · ${t("cost_est", { lo: money(c.estimate.low, c.currency), hi: money(c.estimate.high, c.currency) })}` : "";
  const box = $("#cost"); box.hidden = false;
  box.innerHTML = `<div class="cost-main"><span>${t("cost_actual")}</span><b>${money(c.amount, c.currency)}</b></div>
    <div class="small muted">${t("cost_detail", { n: c.requests, tin: fmtInt(c.input + c.cache_read + c.cache_write), tout: fmtInt(c.output + c.thinking) })}${est}</div>`;
}

/* ---------- správa projektov ---------- */
async function loadPreset(preset, presets) {
  state.presets = presets || state.presets; state.preset = preset; renderAll();
}
async function presetAction(act) {
  await saveNow();
  if (act === "new") {
    const n = await ask(t("ask_new")); if (!n) return;
    const r = await api("new_preset", n); if (!r.ok) return toast(r.error);
    loadPreset(r.preset, r.presets);
  } else if (act === "dup") {
    const n = await ask(t("ask_dup"), P().name + " 2"); if (!n) return;
    const r = await api("new_preset", n, P().id); if (!r.ok) return toast(r.error);
    loadPreset(r.preset, r.presets);
  } else if (act === "rename") {
    const n = await ask(t("ask_rename"), P().name); if (!n) return;
    const r = await api("rename_preset", P().id, n); if (!r.ok) return toast(r.error);
    P().name = n; $("#preset-name").value = n; state.presets = r.presets; fillPresets();
  } else if (act === "delete") {
    const ok = await ask(t("confirm_delete", { n: P().name }), "", true); if (ok === null) return;
    const r = await api("delete_preset", P().id); loadPreset(r.preset, r.presets);
  } else if (act === "export") {
    const r = await api("export_preset", P().id, DEV ? "/tmp/" + P().id + "_preset.zip" : "");
    if (r.ok) toast(t("exported", { p: r.path }));
  } else if (act === "import") {
    const r = await api("import_preset", DEV ? ((await ask("ZIP")) || "") : "");
    if (r.ok) loadPreset(r.preset, r.presets); else if (r.error) toast(r.error);
  }
}

/* ---------- drag & drop ---------- */
// V okne cestu súboru zistí Python (desktop.py, bind_drop) a zavolá window.onFileDropped.
// Tu sa len zvýrazní karta a zabráni sa tomu, aby okno pretiahnutý súbor otvorilo namiesto aplikácie.
window.onFileDropped = info => { $("#drop-zone").classList.remove("dragging"); if (info) setFile(info); };
function bindDrop() {
  const zone = $("#drop-zone");
  let depth = 0;
  const hasFiles = e => e.dataTransfer && [...e.dataTransfer.types].includes("Files");
  document.addEventListener("dragenter", e => { if (hasFiles(e)) { depth++; zone.classList.add("dragging"); } });
  document.addEventListener("dragleave", e => { if (hasFiles(e) && --depth <= 0) { depth = 0; zone.classList.remove("dragging"); } });
  document.addEventListener("dragover", e => { if (hasFiles(e)) e.preventDefault(); });
  document.addEventListener("drop", e => {
    if (!hasFiles(e)) return;
    e.preventDefault(); depth = 0; zone.classList.remove("dragging");
    if (!(window.pywebview && window.pywebview.api) || DEV) toast(t("drop_browser"));
  });
}

/* ---------- záložný režim: prečo sa okno neotvorilo ---------- */
function showWindowProblem(wp) {
  const box = $("#window-problem");
  box.hidden = !wp;
  if (!wp) return;
  const render = () => {
    $("#wp-text").textContent = t("wp_" + (wp.code || "unknown"));
    $("#wp-file").textContent = wp.file ? t("wp_file", { f: wp.file }) : "";
  };
  render();
  showWindowProblem.render = render;
  $("#wp-copy").onclick = async () => {
    const text = await api("window_error");
    try { await navigator.clipboard.writeText(text); toast(t("wp_copied")); } catch (e) { toast(wp.file || String(e)); }
  };
}

/* ---------- štart ---------- */
async function init() {
  applyI18n();  // statické texty hneď, aj keby Python ešte neodpovedal
  const s = await api("get_state");
  Object.assign(state, {
    lang: s.ui_lang || "en", uiLangs: s.ui_langs, langs: s.langs, songPrefixes: s.song_prefixes,
    presets: s.presets, preset: s.preset, models: s.models, cur: s.currency, desktop: s.desktop, envKey: s.env_key,
  });
  $("#app-version").textContent = "v" + s.version;
  showWindowProblem(s.window_problem);
  $("#key").value = s.key;
  bindFields(); applyI18n();

  $("#views").onclick = e => e.target.dataset.view && setView(e.target.dataset.view);
  $("#to-settings").onclick = () => setView("settings");
  $("#ui-lang").onchange = async e => { state.lang = e.target.value; await api("set_ui_lang", state.lang); applyI18n(); showWindowProblem.render && showWindowProblem.render(); };
  $("#key").oninput = e => api("save_local", { google_key: e.target.value });
  $("#key-toggle").onclick = () => { const k = $("#key"); k.type = k.type === "password" ? "text" : "password"; applyI18n(); };
  $("#currency-seg").onclick = async e => {
    if (!e.target.dataset.cur) return;
    state.cur = await api("save_local", { currency: e.target.dataset.cur });
    renderCurrency(); renderModels(); renderHistory(); renderEstimate();
    setTimeout(async () => { state.cur = await api("currency"); renderCurrency(); renderModels(); renderEstimate(); }, 2500);
  };
  $("#add-pair").onclick = addPair;
  $("#all-to").onchange = e => {
    if (!e.target.value) return;
    P().pairs.forEach(p => (p.subs = e.target.value));
    renderPairs(); scheduleSave(); renderSummary();
  };
  $("#preset-select").onchange = async e => { await saveNow(); loadPreset(await api("select_preset", e.target.value)); };
  $("#preset-menu-btn").onclick = e => { e.stopPropagation(); const m = $("#preset-menu"); m.hidden = !m.hidden; };
  document.addEventListener("click", () => ($("#preset-menu").hidden = true));
  $("#preset-menu").onclick = e => e.target.dataset.act && presetAction(e.target.dataset.act);

  $("#pick-media").onclick = async () => {
    if (!state.desktop) return;
    try { const i = await api("pick_file", "media"); if (i) setFile(i); } catch (e) { toast(String(e && e.message || e)); }
  };
  bindDrop();
  $("#media-path-ok").onclick = async () => setFile(await api("file_info", $("#media-path").value.trim()));
  $("#out-path").oninput = e => { state.out = e.target.value; renderFile(); };
  $("#pick-out").onclick = async () => {
    if (!state.desktop) return;
    const name = state.out ? state.out.split(/[\\/]/).pop() : "subtitles.srt";
    let p = null;
    try { p = await api("pick_save", name); } catch (e) { return toast(String(e && e.message || e)); }
    if (p) { state.out = p.toLowerCase().endsWith(".srt") ? p : p + ".srt"; renderFile(); }
  };
  $("#start").onclick = start;
  $("#cancel").onclick = () => { $("#cancel").disabled = true; api("cancel"); };
  $("#open-file").onclick = () => api("open_path", state.job.output);
  $("#open-folder").onclick = () => api("open_path", state.job.output, true);
  window.addEventListener("beforeunload", saveNow);
  // záložný režim v prehliadači: server sa ukončí, keď sa karta zatvorí
  if (!DEV && !(window.pywebview && window.pywebview.api)) { api("ping"); setInterval(() => api("ping"), 5000); }
}
/* V okne (pywebview) je most do Pythonu (window.pywebview.api) pripravený až po udalosti
   „pywebviewready“, nie pri DOMContentLoaded. Bez čakania zlyhalo get_state a okno ostalo bez textov. */
let started = false, tries = 0;
// pywebview vytvorí window.pywebview.api ešte pred tým, než doň doplní metódy; preto sa pozeráme
// priamo na get_state a pri neúspechu to skúsime znova (inak by okno ostalo bez dát z Pythonu).
const bridgeReady = () => !!(window.pywebview && window.pywebview.api && typeof window.pywebview.api.get_state === "function");
function boot() {
  if (started) return;
  if (!DEV && !VIA_HTTP && !bridgeReady()) { if (tries++ < 100) setTimeout(boot, 200); return; }
  started = true;
  init().catch(e => { console.error(e); started = false; if (tries++ < 100) setTimeout(boot, 200); });
}
const VIA_HTTP = location.protocol.startsWith("http");  // devserver alebo záložný režim v prehliadači
window.addEventListener("pywebviewready", boot);
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();

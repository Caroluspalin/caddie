// Lyöntinäkymä: syötteet, vastaus, "Miksi?", sanelu ja lyönnin merkkaus.

import { api } from "./api.js";
import { CLOCK_TEXT, drawMap } from "./map.js";
import { $, $$, choices, closeSheet, debounce, fillStepper, h, openSheet, stepper, toast } from "./ui.js";

const LIES = [["tee", "Tii"], ["fairway", "Väylä"], ["rough", "Karheikko"], ["bunker", "Bunkkeri"]];
const LIE_TEXT = Object.fromEntries(LIES);
const RISK_TEXT = { medium: "Riski kohtalainen", high: "Riski korkea" };

const shot = { distance_m: 150, wind_speed_ms: 0, wind_clock: 12, elevation_m: 0, lie: "fairway", hazard: null, layup_pref_m: null };
const state = { result: null, requestId: 0, check: {}, dirty: false };
const llmReady = api("/api/health").then((x) => !!x.llm).catch(() => false);
let onSuggestion = () => {};

const body = () => {
  const { layup_pref_m, ...b } = structuredClone(shot);
  if (b.hazard && layup_pref_m) b.layup_pref_m = layup_pref_m;
  return b;
};

/* --- Laskenta --- */

function markStale(on) {
  const card = $("#result-card");
  card.classList.toggle("is-stale", on);
  card.setAttribute("aria-busy", String(on));
  $("#open-feedback").disabled = on || !state.result; // ei merkata lyöntiä vanhalle mailalle
}

export async function calculate() {
  const id = ++state.requestId;
  state.dirty = false;
  markStale(true);
  performance.mark(`advice-start-${id}`);
  try {
    const data = await api("/api/advice", { method: "POST", body: body() });
    if (id !== state.requestId) return; // uudempi pyyntö on jo matkalla
    state.result = data;
    renderAnswer(data.advice, id);
    performance.measure("advice", `advice-start-${id}`);
  } catch (err) {
    if (id !== state.requestId) return;
    state.result = null;
    $("#result-card").hidden = true;
    $("#result-error").textContent = err.message;
    $("#result-error").hidden = false;
  }
  markStale(false);
}
const calculateSoon = debounce(calculate, 250);

function changed(...keys) {
  for (const k of keys) delete state.check[k]; // golfari tarkisti kohdan itse
  renderTiles();
  markStale(true);
  state.requestId++; // matkalla oleva vastaus koskee vanhoja lukuja
  calculateSoon();
}

/** Bägi muuttui toisessa näkymässä: lasketaan uudelleen, kun lyöntinäkymä avataan. */
export const markDirty = () => { state.dirty = true; };
export const showShot = () => { if (state.dirty) calculate(); };

/* --- Näyttö --- */

const aimText = (aim) => (aim.direction === "center" ? null : `tähtää ${aim.meters} m ${aim.direction === "right" ? "oikealle" : "vasemmalle"}`);

function warning(a) {
  if (a.short_of_target) return "Ei yllä kohteeseen";
  if (a.strategy === "layup") return [`Layup ${a.target_m} m`, RISK_TEXT[a.risk]?.toLowerCase()].filter(Boolean).join(" · ");
  return RISK_TEXT[a.risk] || "";
}

function renderAnswer(a, id) {
  $("#result-error").hidden = true;
  const card = $("#result-card");
  card.hidden = false;
  card.dataset.req = String(id);
  $("#r-club").textContent = a.club.label;
  $("#r-club").classList.toggle("is-long", a.club.label.length > 10);
  $("#r-line").textContent = [`Pelaa ${a.plays_like_m} m`, aimText(a.aim)].filter(Boolean).join(" · ");
  $("#r-warn").textContent = warning(a);
  $("#r-warn").hidden = !warning(a);
}

function renderTiles() {
  const c = state.check;
  const set = (key, text, check) => {
    $(`#t-${key}`).textContent = check ? "Tarkista" : text;
    $(`#t-${key}`).parentElement.classList.toggle("is-check", !!check);
  };
  const e = shot.elevation_m;
  const head = Math.cos((shot.wind_clock * Math.PI) / 6);
  const side = Math.abs(head) < 0.1 ? "sivu" : head > 0 ? "vasta" : "myötä";
  set("wind", shot.wind_speed_ms ? `${shot.wind_speed_ms} m/s ${side}` : "Tyyni", c.wind_speed_ms || c.wind_clock);
  set("elev", e ? `${Math.abs(e)} m ${e > 0 ? "ylös" : "alas"}` : "Tasainen", c.elevation_m);
  set("lie", LIE_TEXT[shot.lie], c.lie);
  set("hazard", shot.hazard ? `${shot.hazard.front_m}–${shot.hazard.back_m} m` : "Ei", c.hazard || c.layup_pref_m);
}

/* --- Syötteiden ikkunat --- */

const field = (label, control) => h("div", { class: "field" }, h("span", { class: "label", "aria-hidden": "true" }, label), control);

function windSheet() {
  const NS = "http://www.w3.org/2000/svg";
  const arrow = document.createElementNS(NS, "svg");
  arrow.setAttribute("viewBox", "0 0 100 100");
  arrow.setAttribute("class", "clock__arrow");
  arrow.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(NS, "path");
  path.setAttribute("d", "M44 16h12v42h16L50 88 28 58h16z"); // osoittaa alas = vastatuuli klo 12
  arrow.append(path);
  const text = h("p", { class: "center", "aria-live": "polite" });
  const sync = () => {
    arrow.style.transform = `rotate(${(shot.wind_clock % 12) * 30}deg)`;
    text.textContent = shot.wind_speed_ms ? CLOCK_TEXT[shot.wind_clock] : "tyyni";
  };
  const clock = h("div", { class: "clock", role: "radiogroup", "aria-label": "Mistä tuuli tulee. Kello 12 on lipun suunta." },
    h("span", { class: "clock__flag", "aria-hidden": "true" }, "Lippu"));
  for (let n = 1; n <= 12; n++) {
    const a = (n * Math.PI) / 6;
    clock.append(h("label", { class: "clock__opt", style: `left:${132 + 106 * Math.sin(a)}px;top:${132 - 106 * Math.cos(a)}px` },
      h("input", { type: "radio", name: "wind_clock", value: n, checked: n === shot.wind_clock, "aria-label": CLOCK_TEXT[n],
        onchange: () => { shot.wind_clock = n; sync(); changed("wind_clock"); } }),
      h("span")));
  }
  clock.append(arrow);
  sync();
  openSheet("Tuuli", [
    stepper({ id: "f-wind", label: "Tuulen nopeus", unit: "m/s", min: 0, max: 25, value: shot.wind_speed_ms,
      onchange: (v) => { shot.wind_speed_ms = v; sync(); changed("wind_speed_ms"); } }),
    clock, text,
  ]);
}

function elevSheet() {
  const abs = Math.abs(shot.elevation_m);
  let up = shot.elevation_m ? shot.elevation_m > 0 : state.check.elevation_m !== "alamäki";
  let meters = abs;
  const apply = () => { shot.elevation_m = up ? meters : -meters || 0; changed("elevation_m"); };
  openSheet("Korkeusero", [
    choices({ legend: "Kohde on", name: "elev_dir", row: true, options: [["up", "Ylempänä"], ["down", "Alempana"]], value: up ? "up" : "down",
      onchange: (v) => { up = v === "up"; apply(); } }),
    stepper({ id: "f-elev", label: "Korkeusero", unit: "m", min: 0, max: 60, value: abs, onchange: (v) => { meters = v; apply(); } }),
  ]);
}

function lieSheet() {
  openSheet("Paikka", choices({ legend: "Lyöntipaikka", name: "lie", options: LIES, value: shot.lie,
    onchange: (v) => { shot.lie = v; changed("lie"); } }));
}

function hazardSheet() {
  const box = h("div", { class: "field", style: "gap:18px" });
  const draw = () => {
    if (!shot.hazard) return box.replaceChildren(h("p", { class: "hint" }, "Vesi, oja tai bunkkeri, joka pitää ylittää."), h("button", { type: "button", class: "btn", id: "hazard-add", onclick: add }, "Lisää este"));
    const num = (id, label, get, set, min, max, optional) => field(label, stepper({ id, label, unit: "m", min, max, optional, value: get(), onchange: (v) => { set(v); changed("hazard", "layup_pref_m"); } }));
    box.replaceChildren(
      num("f-front", "Este alkaa", () => shot.hazard.front_m, (v) => { shot.hazard.front_m = v; }, 20, 340),
      num("f-back", "Este loppuu", () => shot.hazard.back_m, (v) => { shot.hazard.back_m = v; }, 20, 340),
      num("f-layup", "Mieluisin jättömatka (ei pakollinen)", () => shot.layup_pref_m ?? "", (v) => { shot.layup_pref_m = v; }, 30, 200, true),
      h("button", { type: "button", class: "btn btn--danger", onclick: () => { shot.hazard = null; shot.layup_pref_m = null; changed("hazard", "layup_pref_m"); closeSheet(); } }, "Poista este"));
  };
  const add = () => {
    const back = Math.max(21, Math.round(shot.distance_m - 15));
    shot.hazard = { front_m: Math.max(20, back - 15), back_m: back };
    changed("hazard", "layup_pref_m");
    draw();
    $("#f-front").focus();
  };
  draw();
  openSheet("Este", box);
}

const SHEETS = { wind: windSheet, elev: elevSheet, lie: lieSheet, hazard: hazardSheet };

/* --- Miksi? --- */

const signed = (m) => `${m > 0 ? "+" : "−"}${Math.abs(m)} m`;

function whySheet() {
  if (!state.result || $("#result-card").classList.contains("is-stale")) return;
  const { input, advice: a, explanation } = state.result;
  const explain = h("p", { id: "r-explain" }, explanation.text);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 300 340");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-labelledby", "map-desc");
  const caption = h("figcaption", { id: "map-desc", class: "visually-hidden" });
  drawMap(svg, caption, input, a);
  const row = (label, value, cls = "") => [h("dt", { class: cls }, label), h("dd", { class: cls }, value)];
  const notes = [...a.notes];
  if (a.hazard_pct !== null) notes.push(`Hajontasi on ±${a.club.spread_m} m: noin ${a.hazard_pct} % lyönneistä jää esteeseen.`);

  openSheet(a.club.label, [
    h("dl", { class: "ledger", "aria-label": "Pelimatkan laskelma" },
      row(a.strategy === "layup" ? "Layup" : "Matka", `${a.target_m} m`),
      a.adjustments.map((x) => row(x.label, signed(x.meters))),
      row("Pelimatka", `${a.plays_like_m} m`, "is-total"),
      row("Maila kantaa", `${a.club.carry_m} m`)),
    explain,
    notes.length > 0 && h("ul", { class: "notes" }, notes.map((n) => h("li", {}, n))),
    h("figure", { class: "map" }, svg, caption),
    a.alternatives.length > 0 && h("div", { class: "field" },
      h("span", { class: "label" }, "Vaihtoehdot"),
      h("ul", { class: "alts" }, a.alternatives.map((o) => h("li", {},
        h("strong", {}, o.club.label),
        h("span", {}, o.kind === "layup" ? `layup ${o.target_m} m` : `suoraan, kantaa ${o.club.carry_m} m`))))),
  ]);
  loadExplanation(explain);
}

/** Tekoälyn selitys haetaan vasta, kun ikkuna avataan. Sääntöteksti näkyy siihen asti. */
async function loadExplanation(node) {
  const result = state.result;
  if (result.explained || !(await llmReady)) return;
  try {
    result.explanation = await api("/api/explain", { method: "POST", body: result.input });
    result.explained = true;
    if (node.isConnected) node.textContent = result.explanation.text;
  } catch { /* sääntöteksti jää näkyviin */ }
}

/* --- Kerro lyönti (teksti tai puhe) --- */

const MIC = "M12 15a3 3 0 0 0 3-3V6a3 3 0 1 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.9V21h2v-2.1a7 7 0 0 0 6-6.9h-2Z";

function askSheet() {
  const text = h("textarea", { id: "ask-text", maxlength: 300, enterkeyhint: "go", placeholder: "150 m, kova vastatuuli, 5 m alamäkeen" });
  const status = h("p", { class: "hint", id: "ask-status", role: "status" });
  const go = h("button", { class: "btn", type: "submit" }, "Laske");
  let rec = null;

  const send = async () => {
    if (text.value.trim().length < 2) { status.textContent = "Kerro ainakin matka."; return; }
    go.disabled = true;
    status.textContent = "Hetki…";
    try {
      const res = await api("/api/parse", { method: "POST", body: { text: text.value } });
      if (!text.isConnected) return; // ikkuna suljettiin kesken
      const { name, ...rest } = res.input.hazard || {};
      Object.assign(shot, res.input, { hazard: res.input.hazard ? rest : null, layup_pref_m: res.input.layup_pref_m ?? null });
      state.check = { ...res.check };
      drawDistance();
      renderTiles();
      closeSheet();
      if (Object.keys(state.check).length) toast("Tarkista merkityt kohdat");
      await calculate();
    } catch (err) {
      status.textContent = err.message;
      go.disabled = false;
    }
  };
  text.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });

  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  let mic = null;
  if (SR) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
    p.setAttribute("d", MIC);
    svg.append(p);
    mic = h("button", { type: "button", class: "btn btn--quiet btn--mic", "aria-label": "Sanele", "aria-pressed": "false", onclick: () => {
      if (rec) { rec.stop(); return; }
      rec = new SR();
      rec.lang = "fi-FI";
      mic.setAttribute("aria-pressed", "true");
      status.textContent = "Kuuntelen…";
      rec.onresult = (ev) => { text.value = ev.results[0][0].transcript; if (text.isConnected) send(); };
      rec.onerror = (ev) => { status.textContent = ev.error === "not-allowed" ? "Mikrofoni on estetty. Kirjoita lyönti." : "En kuullut. Yritä uudelleen."; };
      rec.onend = () => { rec = null; mic.setAttribute("aria-pressed", "false"); };
      rec.start();
    } }, svg);
  }
  openSheet("Kerro lyönti", h("form", { id: "ask-form", class: "field", onsubmit: (e) => { e.preventDefault(); send(); } },
    h("label", { class: "visually-hidden", for: "ask-text" }, "Lyönti omin sanoin"), text, status,
    h("div", { class: "row" }, mic, go)), { closeLabel: "Peru", onclose: () => rec?.abort() });
}

/* --- Merkkaa lyönti --- */

function feedbackSheet() {
  const a = state.result?.advice;
  if (!a) return;
  const send = async (ev, result) => {
    const buttons = $$("button", ev.currentTarget.parentElement);
    buttons.forEach((b) => { b.disabled = true; });
    try {
      const res = await api("/api/shots", { method: "POST", body: { club_id: a.club.id, result, plays_like_m: a.plays_like_m } });
      closeSheet();
      toast(res.suggestion ? "Tallennettu. Uusi ehdotus bägissä." : "Tallennettu");
      if (res.suggestion) onSuggestion();
    } catch (err) {
      buttons.forEach((b) => { b.disabled = false; });
      toast(err.message);
    }
  };
  openSheet(`${a.club.label}: miten meni?`, h("div", { class: "choices" },
    [["short", "Lyhyt"], ["good", "Hyvä"], ["long", "Pitkä"]].map(([v, t]) =>
      h("button", { type: "button", class: "btn btn--quiet", "data-result": v, onclick: (e) => send(e, v) }, t))), { closeLabel: "Peru" });
}

function drawDistance() {
  fillStepper($("#distance-stepper"), { id: "f-distance", label: "Matka", unit: "m", min: 10, max: 350, value: shot.distance_m,
    onchange: (v) => { shot.distance_m = v; changed(); } });
}

export function setupShot({ suggestion }) {
  onSuggestion = suggestion;
  drawDistance();
  for (const t of $$("[data-sheet]")) t.addEventListener("click", SHEETS[t.dataset.sheet]);
  $("#result-card").addEventListener("click", whySheet);
  $("#open-ask").addEventListener("click", askSheet);
  $("#open-feedback").addEventListener("click", feedbackSheet);
  renderTiles();
  calculate();
}

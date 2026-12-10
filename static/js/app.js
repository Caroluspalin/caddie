import { api, ApiError } from "./api.js";
import { drawMap, CLOCK_TEXT } from "./map.js";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

/** Pieni DOM-apuri. Teksti menee aina textContentiin, ei koskaan innerHTML:ään. */
function h(tag, attrs = {}, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) n.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c == null || c === false) continue;
    n.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return n;
}

const debounce = (fn, ms) => {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
};

const LIE_TEXT = { tee: "tiiltä", fairway: "väylältä", rough: "karheikosta", bunker: "bunkkerista" };
const RISK_TEXT = { low: "Matala", medium: "Keskitaso", high: "Korkea" };
const RESULT_TEXT = { short: "lyhyt", good: "hyvä", long: "pitkä" };

const state = { advice: null, input: null, requestId: 0 };
const llmReady = api("/api/health").then((h) => !!h.llm).catch(() => false);

/* ------------------------------------------------------------------------------------ */
/* Reititys                                                                             */
/* ------------------------------------------------------------------------------------ */

const ROUTES = { "": "home", "#/": "home", "#/neuvo": "advice", "#/bagi": "bag" };
const TITLES = { home: "Caddie – oikea maila tuulessa ja mäessä", advice: "Lyönti – Caddie", bag: "Bägi – Caddie" };

function route(initial = false) {
  const view = ROUTES[location.hash] || "home";
  $("#view-home").hidden = view !== "home";
  $("#app").hidden = view === "home";
  $("#view-advice").hidden = view !== "advice";
  $("#view-bag").hidden = view !== "bag";
  for (const a of $$("[data-nav]")) {
    if (a.dataset.nav === view) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  document.title = TITLES[view];
  if (view === "advice" && !state.advice) calculate();
  if (view === "bag") loadBag();
  if (!initial && view !== "home") { $("#main").focus({ preventScroll: true }); window.scrollTo(0, 0); }
}

/* ------------------------------------------------------------------------------------ */
/* Lomake                                                                               */
/* ------------------------------------------------------------------------------------ */

const form = $("#shot-form");

function buildClock() {
  const clock = $("#clock");
  const size = 244, r = 94;
  for (let n = 1; n <= 12; n++) {
    const a = (n * 30 * Math.PI) / 180;
    const input = h("input", { type: "radio", name: "wind_clock", value: String(n), "aria-label": `Kello ${n}: ${CLOCK_TEXT[n]}`, checked: n === 12 });
    const opt = h("label", { class: "clock__opt", style: `left:${size / 2 + r * Math.sin(a)}px;top:${size / 2 - r * Math.cos(a)}px` }, input, h("span", { "aria-hidden": "true" }, n));
    clock.append(opt);
  }
  clock.append(h("span", { class: "clock__center", "aria-hidden": "true" }, "Lyönti", h("br"), "ylös ↑"));
}

function num(name) {
  const v = form.elements[name].value.trim().replace(",", ".");
  return v === "" ? null : Number(v);
}

function readForm() {
  const body = {
    distance_m: num("distance_m"),
    wind_speed_ms: num("wind_speed_ms") ?? 0,
    wind_clock: Number(form.elements.wind_clock.value || 12),
    elevation_m: num("elevation_m") ?? 0,
    lie: form.elements.lie.value || "fairway",
  };
  if ($("#f-hazard-on").checked) {
    body.hazard = { front_m: num("front_m"), back_m: num("back_m") };
    const pref = num("layup_pref_m");
    if (pref !== null) body.layup_pref_m = pref;
  }
  return body;
}

function fillForm(input) {
  form.elements.distance_m.value = input.distance_m;
  form.elements.wind_speed_ms.value = input.wind_speed_ms;
  form.elements.wind_clock.value = String(input.wind_clock);
  form.elements.elevation_m.value = input.elevation_m;
  form.elements.lie.value = input.lie;
  const hz = !!input.hazard;
  $("#f-hazard-on").checked = hz;
  if (hz) {
    form.elements.front_m.value = input.hazard.front_m;
    form.elements.back_m.value = input.hazard.back_m;
  }
  form.elements.layup_pref_m.value = input.layup_pref_m ?? "";
  syncDescriptions();
}

function syncDescriptions() {
  const b = readForm();
  $("#hazard-fields").hidden = !$("#f-hazard-on").checked;
  $("#wind-desc").textContent = b.wind_speed_ms > 0 ? capitalize(CLOCK_TEXT[b.wind_clock]) : "Tyyni";
  const e = b.elevation_m;
  $("#elev-desc").textContent = !e ? "Tasainen" : e > 0 ? `Ylämäki: kohde ${e} m ylempänä` : `Alamäki: kohde ${-e} m alempana`;
  const parts = [`${b.distance_m ?? "?"} m ${LIE_TEXT[b.lie]}`];
  parts.push(b.wind_speed_ms > 0 ? `tuuli ${b.wind_speed_ms} m/s ${CLOCK_TEXT[b.wind_clock]}` : "tyyni");
  if (e) parts.push(e > 0 ? `ylämäki ${e} m` : `alamäki ${-e} m`);
  if (b.hazard) parts.push(`este ${b.hazard.front_m}–${b.hazard.back_m} m`);
  $("#digest").textContent = parts.join(", ");
}

const capitalize = (s) => s.charAt(0).toUpperCase() + s.slice(1);

function wireSteppers(root) {
  root.addEventListener("click", (ev) => {
    const btn = ev.target.closest(".stepper__btn");
    if (!btn) return;
    const input = btn.parentElement.querySelector("input");
    const delta = Number(btn.dataset.delta);
    const cur = input.value === "" ? Number(input.placeholder) || (delta > 0 ? Number(input.min) - delta : Number(input.min)) : Number(input.value.replace(",", "."));
    let next = Math.round((cur + delta) * 10) / 10;
    if (input.min !== "") next = Math.max(Number(input.min), next);
    if (input.max !== "") next = Math.min(Number(input.max), next);
    input.value = next;
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

function clearErrors() {
  for (const p of $$(".field__error")) p.textContent = "";
  for (const i of $$("input[aria-invalid]")) { i.removeAttribute("aria-invalid"); i.removeAttribute("aria-describedby"); }
  $("#result-error").hidden = true;
}

const FIELD_INPUT = { distance_m: "f-distance", wind_speed_ms: "f-wind", elevation_m: "f-elev", "hazard.front_m": "f-front", "hazard.back_m": "f-back", layup_pref_m: "f-layup" };
const FIELD_ERROR = { distance_m: "err-distance_m", wind_speed_ms: "err-wind_speed_ms", elevation_m: "err-elevation_m" };

function showErrors(err) {
  for (const f of err.fields || []) {
    const inputId = FIELD_INPUT[f.field];
    const errId = FIELD_ERROR[f.field] || (f.field.startsWith("hazard") || f.field === "layup_pref_m" || f.field === "input" ? "err-hazard" : null);
    if (errId) $("#" + errId).textContent = f.message;
    if (inputId) {
      $("#" + inputId).setAttribute("aria-invalid", "true");
      if (errId) $("#" + inputId).setAttribute("aria-describedby", errId);
    }
  }
  const box = $("#result-error");
  box.textContent = err.message;
  box.hidden = false;
  if (err.fields?.length && !matchMedia("(min-width: 900px)").matches) $("#fields").open = true;
}

/* ------------------------------------------------------------------------------------ */
/* Laskenta ja tulos                                                                    */
/* ------------------------------------------------------------------------------------ */

/** Vanha tulos himmennetään heti, kun uusi laskenta tai tulkinta alkaa: väärällä mailalla ei lyödä. */
function markStale() {
  $("#result").setAttribute("aria-busy", "true");
  $("#result-card").classList.add("is-stale");
}

async function calculate() {
  syncDescriptions();
  const body = readForm();
  const id = ++state.requestId;
  markStale();
  performance.mark(`advice-start-${id}`);
  try {
    const data = await api("/api/advice", { method: "POST", body });
    if (id !== state.requestId) return; // uudempi pyyntö on jo matkalla
    clearErrors();
    render(data, id);
    performance.measure("advice", `advice-start-${id}`);
    loadExplanation(body, id, data.explanation);
  } catch (err) {
    if (id !== state.requestId) return;
    clearErrors();
    showErrors(err instanceof ApiError ? err : new ApiError(String(err)));
    $("#result-card").hidden = true;
    state.advice = null;
  } finally {
    if (id === state.requestId) {
      $("#result").setAttribute("aria-busy", "false");
      $("#result-card").classList.remove("is-stale");
    }
  }
}

/** Selitys tulee erikseen (LLM voi kestää sekunteja). Maila näkyy jo ennen sitä. */
async function loadExplanation(body, id, rules) {
  const showRules = () => {
    $("#r-explain").textContent = rules.text;
    $("#r-explain-src").textContent = "Caddien selitys";
  };
  if (!(await llmReady)) return showRules();
  $("#r-explain").textContent = "Caddie kirjoittaa selitystä…";
  $("#r-explain-src").textContent = "";
  try {
    const e = await api("/api/explain", { method: "POST", body });
    if (id !== state.requestId) return;
    $("#r-explain").textContent = e.text;
    $("#r-explain-src").textContent = e.source === "llm" ? "Caddien selitys (tekoäly, tarkistettu)" : "Caddien selitys";
  } catch {
    if (id === state.requestId) showRules();
  }
}
const calculateSoon = debounce(calculate, 280);

function signed(m) {
  return m > 0 ? `+${m} m` : `−${Math.abs(m)} m`;
}

function render({ input, advice: a }, id) {
  const isNewClub = state.advice?.club.id !== a.club.id || state.advice?.strategy !== a.strategy;
  state.advice = a;
  state.input = input;
  const card = $("#result-card");
  card.hidden = false;
  card.dataset.req = String(id);
  card.classList.toggle("is-new", isNewClub);

  $("#r-strategy").textContent = a.strategy === "layup" ? `Layup ${a.target_m} metriin` : a.short_of_target ? "Ei yllä kohteeseen" : "Suoraan kohteeseen";
  $("#r-club").textContent = a.club.label;
  const plays = $("#r-plays");
  plays.replaceChildren("Pelimatka ", h("strong", {}, `${a.plays_like_m} m`), `, maila kantaa ${a.club.carry_m} m`);

  const ledger = $("#r-ledger");
  ledger.replaceChildren(
    h("dt", {}, a.strategy === "layup" ? "Layup-kohde" : "Matka"), h("dd", {}, `${a.target_m} m`),
    ...a.adjustments.flatMap((x) => [h("dt", {}, x.label), h("dd", {}, signed(x.meters))]),
    h("dt", { class: "is-total" }, "Pelimatka"), h("dd", { class: "is-total" }, `${a.plays_like_m} m`),
  );

  $("#r-aim").textContent = a.aim.direction === "center" ? "Suoraan" : `${a.aim.meters} m ${a.aim.direction === "right" ? "oikealle" : "vasemmalle"}`;
  const risk = $("#r-risk");
  risk.textContent = RISK_TEXT[a.risk];
  risk.dataset.risk = a.risk;

  drawMap($("#map"), $("#map-desc"), input, a);

  $("#r-notes").replaceChildren(...a.notes.map((n) => h("li", {}, n)));

  $("#r-alts").replaceChildren(...(a.alternatives.length ? a.alternatives.map((o) =>
    h("li", {},
      h("p", { class: "alt__club" }, o.club.label, h("span", { class: "alt__kind" }, o.kind === "layup" ? `Layup ${o.target_m} m` : "Suoraan")),
      h("p", { class: "alt__note" }, o.note)))
    : [h("li", {}, h("p", { class: "alt__note" }, "Ei turvallisia vaihtoehtoja tähän tilanteeseen."))]));

  $("#fb-club").textContent = `mailalla ${a.club.label}`;
  for (const b of $$(".feedback__btns .btn")) { b.disabled = false; b.removeAttribute("aria-pressed"); }
  $("#fb-status").textContent = "";
}

async function sendFeedback(result, btn) {
  const a = state.advice;
  if (!a) return;
  const btns = $$(".feedback__btns .btn");
  btns.forEach((b) => (b.disabled = true));
  try {
    const res = await api("/api/shots", { method: "POST", body: { club_id: a.club.id, result, plays_like_m: a.plays_like_m } });
    btn.setAttribute("aria-pressed", "true");
    const status = $("#fb-status");
    status.replaceChildren(`Tallennettu: ${a.club.label}, ${RESULT_TEXT[result]}.`);
    if (res.suggestion) {
      status.append(" ", h("a", { href: "#/bagi" }, `Katso ehdotus: ${res.suggestion.label} ${res.suggestion.suggested_m} m`));
    }
    refreshBadge();
  } catch (err) {
    btns.forEach((b) => (b.disabled = false));
    $("#fb-status").textContent = err.message;
  }
}

/* ------------------------------------------------------------------------------------ */
/* Vapaa teksti ja puhe                                                                 */
/* ------------------------------------------------------------------------------------ */

const FIELD_OF = { distance_m: "f-distance", wind_speed_ms: "f-wind", wind_clock: "f-wind", elevation_m: "f-elev", lie: "lie", hazard: "f-hazard-on", layup_pref_m: "f-hazard-on" };

async function parseText(text) {
  const status = $("#ask-status");
  status.classList.remove("is-error");
  if (text.trim().length < 2) {
    status.textContent = "Kirjoita tai sanele lyönti, esimerkiksi \"145 m, myötätuuli\".";
    status.classList.add("is-error");
    return;
  }
  status.textContent = "Tulkitsen…";
  markStale();
  try {
    const res = await api("/api/parse", { method: "POST", body: { text } });
    fillForm(res.input);
    for (const f of $$(".field")) f.classList.remove("is-recognized");
    for (const key of res.recognized) {
      const target = key === "lie" ? form.elements.lie[0] : $("#" + FIELD_OF[key]);
      target?.closest(".field")?.classList.add("is-recognized");
    }
    const check = Object.values(res.check || {});
    status.textContent = `Tulkinta valmis${res.source === "llm" ? " (tekoäly)" : ""}. ` +
      (check.length ? `Tarkista: ${check.join(", ")} – luku puuttui, käytetään 0.` : "Tarkista tiedot alta ja korjaa tarvittaessa.");
    await calculate();
  } catch (err) {
    $("#result").setAttribute("aria-busy", "false");
    $("#result-card").classList.remove("is-stale");
    status.textContent = err.message;
    status.classList.add("is-error");
  }
}

function setupSpeech() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const mic = $("#mic");
  if (!SR) return; // nappi pysyy piilossa, tekstikenttä toimii
  mic.hidden = false;
  let rec = null;
  mic.addEventListener("click", () => {
    if (rec) { rec.stop(); return; }
    rec = new SR();
    rec.lang = "fi-FI";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    mic.setAttribute("aria-pressed", "true");
    mic.setAttribute("aria-label", "Lopeta sanelu");
    $("#ask-status").textContent = "Kuuntelen… kerro matka ja olosuhteet.";
    rec.onresult = (ev) => {
      const text = ev.results[0][0].transcript;
      $("#ask-text").value = text;
      parseText(text);
    };
    rec.onerror = (ev) => {
      $("#ask-status").textContent = ev.error === "not-allowed" ? "Mikrofonin käyttö estettiin. Kirjoita lyönti tekstikenttään." : "En saanut puheesta selvää. Yritä uudelleen tai kirjoita.";
    };
    rec.onend = () => {
      rec = null;
      mic.setAttribute("aria-pressed", "false");
      mic.setAttribute("aria-label", "Sanele lyönti");
    };
    rec.start();
  });
}

/* ------------------------------------------------------------------------------------ */
/* Bägi                                                                                 */
/* ------------------------------------------------------------------------------------ */

function plural(n, one, many) { return `${n} ${n === 1 ? one : many}`; }

function statsText(c) {
  if (!c.shots) return "Ei merkittyjä lyöntejä.";
  const parts = [[c.short, "lyhyt", "lyhyttä"], [c.good, "hyvä", "hyvää"], [c.long, "pitkä", "pitkää"]]
    .filter(([n]) => n > 0).map(([n, one, many]) => plural(n, one, many));
  const left = Math.max(0, 5 - c.shots);
  return `${plural(c.shots, "lyönti", "lyöntiä")}: ${parts.join(", ")}.` + (left ? ` Ehdotus aikaisintaan ${left} lyönnin päästä.` : "");
}

const saveCarry = new Map();

async function loadBag() {
  try {
    const [stats, suggestions] = await Promise.all([api("/api/bag/stats"), api("/api/suggestions")]);
    renderSuggestions(suggestions);
    const list = $("#clubs");
    list.replaceChildren(...stats.map((c) => {
      const inputId = `carry-${c.id}`;
      return h("li", { class: "club" },
        h("label", { class: "club__name", for: inputId }, c.label),
        h("div", { class: "stepper stepper--compact" },
          h("button", { type: "button", class: "stepper__btn", "data-delta": "-1", "aria-label": `${c.label} −1 m` }, "−"),
          h("input", { id: inputId, type: "number", inputmode: "numeric", min: "20", max: "330", value: String(c.carry_m), "data-club": c.id, "data-label": c.label }),
          h("span", { class: "stepper__unit", "aria-hidden": "true" }, "m"),
          h("button", { type: "button", class: "stepper__btn", "data-delta": "1", "aria-label": `${c.label} +1 m` }, "+")),
        h("p", { class: "club__stats" }, statsText(c)));
    }));
    updateBadge(suggestions.length);
  } catch (err) {
    $("#bag-status").textContent = err.message;
  }
}

function renderSuggestions(list) {
  $("#suggestions").hidden = list.length === 0;
  $("#sugg-list").replaceChildren(...list.map((s) =>
    h("li", {},
      h("p", { class: "sugg__line" }, `${s.label}: `, h("strong", {}, `${s.current_m} → ${s.suggested_m} m`)),
      h("p", { class: "sugg__reason" }, s.reason),
      h("div", { class: "sugg__btns" },
        h("button", { type: "button", class: "btn btn--dark", onclick: () => suggestionAction(s, "accept") }, `Päivitä ${s.suggested_m} metriin`),
        h("button", { type: "button", class: "btn btn--outline", onclick: () => suggestionAction(s, "dismiss") }, `Pidä ${s.current_m} m`)))));
}

async function suggestionAction(s, action) {
  try {
    await api(`/api/suggestions/${encodeURIComponent(s.club_id)}/${action}`, { method: "POST" });
    $("#bag-status").textContent = action === "accept" ? `Päivitetty: ${s.label} ${s.suggested_m} m.` : `Pidetään ${s.label} ${s.current_m} m. Laskuri alkaa alusta.`;
    state.advice = null; // seuraava neuvo lasketaan uusilla matkoilla
    await loadBag();
  } catch (err) {
    $("#bag-status").textContent = err.message;
  }
}

function onCarryInput(ev) {
  const input = ev.target.closest("input[data-club]");
  if (!input) return;
  const id = input.dataset.club;
  clearTimeout(saveCarry.get(id));
  saveCarry.set(id, setTimeout(async () => {
    const v = Number(input.value);
    try {
      await api(`/api/bag/${encodeURIComponent(id)}`, { method: "PUT", body: { carry_m: v } });
      input.removeAttribute("aria-invalid");
      $("#bag-status").textContent = `Tallennettu: ${input.dataset.label} ${v} m.`;
      state.advice = null;
    } catch (err) {
      input.setAttribute("aria-invalid", "true");
      $("#bag-status").textContent = `${input.dataset.label}: ${err.message}`;
    }
  }, 500));
}

function updateBadge(n) {
  const b = $("#nav-badge");
  b.hidden = !n;
  b.textContent = n ? String(n) : "";
  b.setAttribute("aria-label", n ? `${n} ehdotusta` : "");
}

async function refreshBadge() {
  try { updateBadge((await api("/api/suggestions")).length); } catch { /* ei kriittinen */ }
}

/* ------------------------------------------------------------------------------------ */
/* Käynnistys                                                                           */
/* ------------------------------------------------------------------------------------ */

/** Hotlinkatut Unsplash-kuvat: jos verkkoa ei ole, vaihdetaan paikalliseen varakuvaan. */
function setupPhotoFallbacks() {
  for (const img of $$("img[data-fallback]")) {
    const useFallback = () => {
      if (img.src.endsWith(img.dataset.fallback)) return;
      img.closest("picture")?.querySelectorAll("source").forEach((s) => s.remove());
      img.src = img.dataset.fallback;
    };
    img.addEventListener("error", useFallback, { once: true });
    if (img.complete && img.naturalWidth === 0 && img.getAttribute("loading") !== "lazy") useFallback();
  }
}

function init() {
  setupPhotoFallbacks();
  buildClock();
  wireSteppers(form);
  wireSteppers($("#clubs"));
  form.addEventListener("input", calculateSoon);
  form.addEventListener("change", calculateSoon);
  form.addEventListener("submit", (e) => e.preventDefault());
  $("#ask-form").addEventListener("submit", (e) => { e.preventDefault(); parseText($("#ask-text").value); });
  for (const b of $$(".feedback__btns .btn")) b.addEventListener("click", () => sendFeedback(b.dataset.result, b));
  $("#clubs").addEventListener("input", onCarryInput);
  $("#fields").open = matchMedia("(min-width: 900px)").matches;
  setupSpeech();
  syncDescriptions();
  window.addEventListener("hashchange", () => route());
  route(true);
  refreshBadge();
}

init();

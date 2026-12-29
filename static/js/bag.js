// Bägi: mailalista, ehdotukset ja mailan muokkaus.

import { api } from "./api.js";
import { $, choices, closeSheet, h, openSheet, stepper, toast } from "./ui.js";

const KINDS = [["driver", "Driver"], ["wood", "Puu"], ["hybrid", "Hybridi"], ["iron", "Rauta"], ["wedge", "Wedge"]];
let onBagChange = () => {};

const url = (id, rest = "") => `/api/bag/${encodeURIComponent(id)}${rest}`;

export async function loadBag() {
  try {
    const [clubs, suggestions] = await Promise.all([api("/api/bag/stats"), api("/api/suggestions")]);
    $("#bag-error").hidden = true;
    $("#clubs").replaceChildren(...clubs.map((c) => h("li", {},
      h("button", { type: "button", class: "club", "data-club": c.id, onclick: () => clubSheet(c) },
        h("strong", {}, c.label),
        c.spread_m && h("small", { "aria-label": `hajonta ${c.spread_m} metriä` }, `±${c.spread_m}`),
        h("b", {}, `${c.carry_m} m`)))));
    $("#suggestions").replaceChildren(...suggestions.map(suggestionItem));
    showDot(suggestions.length > 0);
  } catch (err) {
    $("#bag-error").textContent = err.message;
    $("#bag-error").hidden = false;
  }
}

export const showDot = (on) => { $("#nav-dot").hidden = !on; };

async function changedBag(text) {
  onBagChange();
  toast(text);
  await loadBag();
}

function suggestionItem(s) {
  const act = async (action, text) => {
    try {
      await api(`/api/suggestions/${encodeURIComponent(s.club_id)}/${action}`, { method: "POST" });
      await changedBag(text);
    } catch (err) { toast(err.message); }
  };
  return h("li", {},
    h("strong", {}, `${s.label}: ${s.current_m} → ${s.suggested_m} m`),
    h("span", { class: "hint" }, s.reason),
    h("div", { class: "row" },
      h("button", { type: "button", class: "btn", onclick: () => act("accept", "Päivitetty") }, "Päivitä"),
      h("button", { type: "button", class: "btn btn--quiet", onclick: () => act("dismiss", "Ei muutettu") }, "Ei nyt")));
}

/** "152 148,155" → [152, 148, 155]. Desimaalipilkku tulkitaan vain, kun sen perässä on yksi numero. */
export function parseCarries(text) {
  const tokens = text.replace(/(\d),(\d)(?!\d)/g, "$1.$2").split(/[\s,;]+/).filter(Boolean);
  const values = tokens.map((t) => Math.round(Number(t)));
  return values.length && values.every((v) => v >= 20 && v <= 330) ? values : null;
}

function clubSheet(club) {
  const isNew = !club;
  const draft = { label: club?.label ?? "", kind: club?.kind ?? "iron", carry_m: club?.carry_m ?? 100 };
  const error = h("p", { class: "error", role: "alert", hidden: true });
  const fail = (text) => { error.textContent = text; error.hidden = false; error.scrollIntoView({ block: "nearest" }); };
  const label = h("input", { id: "c-label", type: "text", maxlength: 20, autocomplete: "off", value: draft.label, placeholder: "7-rauta" });
  const carries = h("input", { id: "c-carries", type: "text", inputmode: "decimal", autocomplete: "off", placeholder: "152, 148, 155" });

  const save = async (e) => {
    e.preventDefault();
    if (!label.value.trim()) return fail("Anna mailalle nimi.");
    const measured = !isNew && carries.value.trim() ? parseCarries(carries.value) : [];
    if (!measured) return fail("Mitatut kannot: anna luvut 20–330 pilkulla tai välilyönnillä eroteltuna.");
    button.disabled = true;
    try {
      const body = { label: label.value, kind: draft.kind, carry_m: draft.carry_m };
      // Mitta tallennetaan ensin: sen muutos nollaa laskurin, eikä uusien kantojen kuulu nollautua.
      if (isNew) await api("/api/bag", { method: "POST", body });
      else await api(url(club.id), { method: "PUT", body });
      if (measured.length) await api(url(club.id, "/carries"), { method: "POST", body: { carries: measured } });
      closeSheet();
      await changedBag("Tallennettu");
    } catch (err) { fail(err.message); button.disabled = false; }
  };

  let armed = false;
  const remove = async (e) => {
    if (!armed) { armed = true; e.currentTarget.textContent = "Poista varmasti"; return; }
    try {
      await api(url(club.id), { method: "DELETE" });
      closeSheet();
      await changedBag("Maila poistettu");
    } catch (err) { fail(err.message); }
  };

  const button = h("button", { type: "submit", class: "btn" }, "Tallenna");
  openSheet(isNew ? "Uusi maila" : club.label, h("form", { id: "club-form", class: "field", style: "gap:18px", novalidate: true, onsubmit: save },
    h("div", { class: "field" }, h("span", { class: "label", "aria-hidden": "true" }, "Kanto"),
      stepper({ id: "c-carry", label: "Kanto", unit: "m", min: 20, max: 330, value: draft.carry_m, onchange: (v) => { draft.carry_m = v; } })),
    h("div", { class: "field" }, h("label", { for: "c-label" }, "Nimi"), label),
    choices({ legend: "Tyyppi", name: "kind", row: true, options: KINDS, value: draft.kind, onchange: (v) => { draft.kind = v; } }),
    !isNew && h("div", { class: "field" },
      h("label", { for: "c-carries" }, "Mitatut kannot"), carries,
      h("p", { class: "hint" }, club.spread_m
        ? `${club.measured} mitattu, mediaani ${club.measured_m} m, hajonta ±${club.spread_m} m`
        : `Esim. TrackManista. Hajonta näkyy, kun lyöntejä on 5 (nyt ${club.measured}).`)),
    error, button,
    !isNew && h("button", { type: "button", class: "btn btn--danger", onclick: remove }, "Poista maila")), { closeLabel: "Peru" });
}

export function setupBag({ change }) {
  onBagChange = change;
  $("#add-club").addEventListener("click", () => clubSheet(null));
  api("/api/suggestions").then((s) => showDot(s.length > 0)).catch(() => {});
}

// Yhteiset käyttöliittymän palat: DOM-apuri, alhaalta avautuva ikkuna, askellin ja valinnat.

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

/** Pieni DOM-apuri. Teksti menee aina textContentiin, ei koskaan innerHTML:ään. */
export function h(tag, attrs = {}, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) n.setAttribute(k, v === true ? "" : v);
  }
  n.append(...children.flat(Infinity).filter((c) => c != null && c !== false));
  return n;
}

export const debounce = (fn, ms) => {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
};

let toastTimer;
export function toast(text) {
  $("#toast").textContent = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("#toast").textContent = ""; }, 3000);
}

/* --- Ikkuna --- */

let onClose = null;

export function openSheet(title, content, { closeLabel = "Valmis", onclose = null } = {}) {
  const sheet = $("#sheet");
  $("#sheet-title").textContent = title;
  $("#sheet-close").textContent = closeLabel;
  $("#sheet-body").replaceChildren(...[content].flat().filter(Boolean));
  onClose = onclose;
  if (!sheet.open) sheet.showModal();
  sheet.scrollTop = 0;
  $("#sheet-title").focus(); // ei suoraan kenttään, ettei puhelimen näppäimistö pomppaa auki
}

export const closeSheet = () => $("#sheet").close();

export function setupSheet() {
  const sheet = $("#sheet");
  $("#sheet-close").addEventListener("click", closeSheet);
  sheet.addEventListener("click", (e) => { if (e.target === sheet) closeSheet(); }); // tausta
  sheet.addEventListener("close", () => {
    const fn = onClose;
    onClose = null;
    $("#sheet-body").replaceChildren();
    fn?.();
  });
}

/* --- Askellin: napautus ±1, pohjassa pitäminen juoksuttaa --- */

export function fillStepper(root, { id, label, unit, min, max, value, onchange, optional = false }) {
  const input = h("input", { id, type: "number", inputmode: min < 0 ? "text" : "numeric", min, max, step: "any", value, "aria-label": label });
  const read = () => {
    const n = Number(input.value.replace(",", "."));
    return input.value.trim() === "" || !Number.isFinite(n) ? null : n;
  };
  const fit = () => { input.style.width = `${Math.max(2, input.value.length) + 0.3}ch`; }; // numero pysyy keskellä
  const step = (delta) => {
    const next = Math.min(max, Math.max(min, Math.round(((read() ?? 0) + delta) * 10) / 10));
    if (next === read()) return;
    input.value = next;
    fit();
    onchange(next);
  };
  input.addEventListener("input", () => { fit(); const v = read(); if (v !== null || optional) onchange(v); });
  input.addEventListener("focus", () => input.select());

  const button = (delta, sign) => {
    let timer, held = false;
    const stop = () => { clearTimeout(timer); clearInterval(timer); };
    return h("button", {
      type: "button", class: "stepper__btn", "aria-label": `${label} ${sign}1`,
      onpointerdown: () => {
        held = false;
        stop();
        timer = setTimeout(() => { held = true; timer = setInterval(() => step(delta), 60); }, 400);
      },
      onpointerup: stop, onpointerleave: stop, onpointercancel: stop,
      oncontextmenu: (e) => e.preventDefault(),
      onclick: () => { stop(); if (!held) step(delta); held = false; },
    }, sign);
  };
  fit();
  root.replaceChildren(button(-1, "−"), h("div", { class: "stepper__value" }, input, h("span", { "aria-hidden": "true" }, unit)), button(1, "+"));
  return input;
}

export function stepper(opts) {
  const root = h("div", { class: "stepper" });
  fillStepper(root, opts);
  return root;
}

/** Yksivalintainen lista. options: [[arvo, teksti], …] */
export function choices({ legend, name, options, value, row = false, onchange }) {
  return h("fieldset", { class: `choices${row ? " choices--row" : ""}` },
    h("legend", { class: row ? "" : "visually-hidden" }, legend),
    options.map(([v, text]) => h("label", { class: "choice" },
      h("input", { type: "radio", name, value: v, checked: v === value, onchange: () => onchange(v) }),
      h("span", {}, text))));
}

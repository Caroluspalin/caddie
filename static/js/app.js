// Käynnistys ja näkymän vaihto.

import { loadBag, setupBag, showDot } from "./bag.js";
import { markDirty, setupShot, showShot } from "./shot.js";
import { $, $$, setupSheet } from "./ui.js";

function route(initial = false) {
  const view = location.hash === "#/bagi" ? "bag" : "shot";
  if ($("#sheet").open) $("#sheet").close();
  $("#view-shot").hidden = view !== "shot";
  $("#view-bag").hidden = view !== "bag";
  for (const a of $$("[data-nav]")) {
    if (a.dataset.nav === view) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  document.title = view === "bag" ? "Bägi – Caddie" : "Caddie";
  if (view === "bag") loadBag();
  else if (!initial) showShot();
  if (!initial) { $("#main").focus({ preventScroll: true }); window.scrollTo(0, 0); }
}

setupSheet();
setupShot({ suggestion: () => showDot(true) });
setupBag({ change: markDirty });
window.addEventListener("hashchange", () => route());
route(true);

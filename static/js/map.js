// Väyläkartta ylhäältä päin, kuin yardage bookin luonnos. Lyöntisuunta on ylös.
// Kaikki teksti asetetaan textContentilla, ei innerHTML:llä.

const NS = "http://www.w3.org/2000/svg";
const W = 240;
const TEE_Y = 300;
const TOP_Y = 26;
const CX = 120;
const LATERAL = 1.8; // sivusuunta liioiteltu, jotta muutaman metrin tähtäys näkyy

const C = {
  green: "#0D3B2E",
  ink: "#082A20",
  soft: "#4B6359",
  fairway: "#E3E9D8",
  putting: "#C9DDBD",
  flag: "#F2C230",
  paper: "#F6F5EF",
};

function el(tag, attrs = {}, text) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
  if (text !== undefined) n.textContent = text;
  return n;
}

export const CLOCK_TEXT = {
  12: "vastatuuli", 1: "vasta, vähän oikealta", 2: "vasta, oikealta", 3: "sivutuuli oikealta",
  4: "myötä, oikealta", 5: "myötä, vähän oikealta", 6: "myötätuuli", 7: "myötä, vähän vasemmalta",
  8: "myötä, vasemmalta", 9: "sivutuuli vasemmalta", 10: "vasta, vasemmalta", 11: "vasta, vähän vasemmalta",
};

export function drawMap(svg, caption, input, advice) {
  svg.replaceChildren();
  const dist = input.distance_m;
  const maxM = Math.max(dist, input.hazard?.back_m || 0) * 1.06;
  const k = (TEE_Y - TOP_Y) / maxM;
  const y = (m) => TEE_Y - m * k;

  const defs = el("defs");
  const hatch = el("pattern", { id: "hatch", width: 6, height: 6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
  hatch.append(el("rect", { width: 6, height: 6, fill: C.paper }), el("line", { x1: 0, y1: 0, x2: 0, y2: 6, stroke: C.green, "stroke-width": 1.6 }));
  defs.append(hatch);
  const marker = el("marker", { id: "arrow", viewBox: "0 0 10 10", refX: 8, refY: 5, markerWidth: 6, markerHeight: 6, orient: "auto-start-reverse" });
  marker.append(el("path", { d: "M0 0 L10 5 L0 10 z", fill: C.green }));
  defs.append(marker);
  svg.append(defs);

  // Väylä
  const gy = y(dist);
  svg.append(el("path", {
    d: `M100 ${TEE_Y + 8} C 70 ${TEE_Y - 90}, 74 ${gy + 70}, 88 ${gy - 18} L 152 ${gy - 18} C 166 ${gy + 70}, 170 ${TEE_Y - 90}, 140 ${TEE_Y + 8} Z`,
    fill: C.fairway, stroke: C.green, "stroke-width": 1, "stroke-opacity": 0.35,
  }));

  // Matkamerkit 50 m välein
  for (let m = 50; m < maxM; m += 50) {
    svg.append(el("line", { x1: 14, x2: 24, y1: y(m), y2: y(m), stroke: C.soft, "stroke-width": 1.2 }));
    svg.append(el("text", { x: 28, y: y(m) + 4, "font-size": 10, fill: C.soft, "font-family": "Instrument Sans, sans-serif" }, `${m}`));
  }

  // Este
  if (input.hazard) {
    const top = y(input.hazard.back_m);
    const bottom = y(input.hazard.front_m);
    svg.append(el("rect", { x: 46, y: top, width: 160, height: Math.max(bottom - top, 3), fill: "url(#hatch)", stroke: C.green, "stroke-width": 1.4, rx: 3 }));
    const label = el("text", { x: 210, y: (top + bottom) / 2 + 4, "text-anchor": "end", "font-size": 10.5, "font-weight": 600, fill: C.ink, "font-family": "Instrument Sans, sans-serif", "paint-order": "stroke", stroke: C.paper, "stroke-width": 4 },
      `Este ${Math.round(input.hazard.front_m)}–${Math.round(input.hazard.back_m)} m`);
    svg.append(label);
  }

  // Viheriö ja lippu
  svg.append(el("ellipse", { cx: CX, cy: gy, rx: 24, ry: 14, fill: C.putting, stroke: C.green, "stroke-width": 1.4 }));
  svg.append(el("line", { x1: CX, y1: gy, x2: CX, y2: gy - 22, stroke: C.ink, "stroke-width": 1.6 }));
  svg.append(el("path", { d: `M${CX} ${gy - 22} L${CX + 14} ${gy - 17} L${CX} ${gy - 12} Z`, fill: C.flag, stroke: C.ink, "stroke-width": 0.8 }));
  svg.append(el("text", { x: CX - 30, y: gy + 4, "text-anchor": "end", "font-size": 11, "font-weight": 600, fill: C.ink, "font-family": "Instrument Sans, sans-serif" }, `${Math.round(dist)} m`));

  // Tähtäys ja lentorata
  const landY = y(advice.target_m);
  const side = advice.aim.direction === "right" ? 1 : advice.aim.direction === "left" ? -1 : 0;
  const aimX = CX + side * advice.aim.meters * LATERAL;
  svg.append(el("line", { x1: CX, y1: TEE_Y, x2: aimX, y2: landY, stroke: C.soft, "stroke-width": 1.2, "stroke-dasharray": "3 4" }));
  const flight = el("path", {
    d: `M${CX} ${TEE_Y} Q ${CX + 2 * (aimX - CX)} ${(TEE_Y + landY) / 2} ${CX} ${landY}`,
    fill: "none", stroke: C.green, "stroke-width": 3, "stroke-linecap": "round", class: "flight",
  });
  svg.append(flight);
  svg.append(el("circle", { cx: aimX, cy: landY, r: 7, fill: "none", stroke: C.ink, "stroke-width": 1.5 }));
  svg.append(el("circle", { cx: aimX, cy: landY, r: 3, fill: C.flag, stroke: C.ink, "stroke-width": 1 }));
  svg.append(el("circle", { cx: CX, cy: landY, r: 4, fill: C.paper, stroke: C.green, "stroke-width": 2 }));
  if (advice.strategy === "layup") {
    svg.append(el("text", { x: CX + 12, y: landY + 16, "font-size": 11, "font-weight": 600, fill: C.ink, "font-family": "Instrument Sans, sans-serif", "paint-order": "stroke", stroke: C.fairway, "stroke-width": 4 }, `Layup ${advice.target_m} m`));
  }

  // Tii
  svg.append(el("rect", { x: CX - 6, y: TEE_Y - 2, width: 12, height: 6, fill: C.green, rx: 1 }));

  // Tuuli: nuoli näyttää, MIHIN tuuli puhaltaa.
  const wx = 206, wy = 248;
  svg.append(el("circle", { cx: wx, cy: wy, r: 22, fill: C.paper, stroke: C.green, "stroke-width": 1.2 }));
  if (input.wind_speed_ms > 0) {
    const toDeg = (input.wind_clock % 12) * 30 + 180;
    const g = el("g", { transform: `rotate(${toDeg} ${wx} ${wy})` });
    g.append(el("line", { x1: wx, y1: wy + 14, x2: wx, y2: wy - 12, stroke: C.green, "stroke-width": 2.4, "marker-end": "url(#arrow)" }));
    svg.append(g);
  }
  svg.append(el("text", { x: wx, y: wy + 38, "text-anchor": "middle", "font-size": 10.5, "font-weight": 600, fill: C.ink, "font-family": "Instrument Sans, sans-serif" },
    input.wind_speed_ms > 0 ? `${input.wind_speed_ms} m/s` : "Tyyni"));

  // Lentoradan piirtoanimaatio (CSS hoitaa reduced-motionin)
  try {
    flight.style.setProperty("--len", String(Math.ceil(flight.getTotalLength())));
  } catch { /* vanha selain */ }

  // Ruudunlukijalle sama sanallisesti
  const parts = [`Kartta: viheriö ${Math.round(dist)} metrissä.`];
  if (input.hazard) parts.push(`Este ${Math.round(input.hazard.front_m)}–${Math.round(input.hazard.back_m)} metrissä.`);
  parts.push(advice.strategy === "layup" ? `Lyönti laskeutuu layup-pisteeseen ${advice.target_m} metriin.` : `Lyönti laskeutuu viheriölle.`);
  if (side) parts.push(`Tähtäys ${advice.aim.meters} m ${side > 0 ? "oikealle" : "vasemmalle"}.`);
  parts.push(input.wind_speed_ms > 0 ? `Tuuli ${input.wind_speed_ms} m/s, ${CLOCK_TEXT[input.wind_clock]}.` : "Tyyntä.");
  caption.textContent = parts.join(" ");
}

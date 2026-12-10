// Väyläpiirros yardage bookin tapaan: ohut musteviiva, lyöntisuunta ylös.
// Sarakkeet: vasemmalla matka-asteikko, keskellä väylä ja lentorata, oikealla nimiöt.
// Nimiöt eivät koskaan osu asteikon tai lentoradan päälle, koska niillä on oma sarakkeensa.
// Kaikki teksti asetetaan textContentilla, ei innerHTML:llä.

const NS = "http://www.w3.org/2000/svg";
const INK = "#0D3B2E";
const FLAG = "#F2C230";
const PAPER = "#F6F5EF";
const FONT = "Instrument Sans, sans-serif";

const TEE_Y = 322;
const TOP_Y = 34;
const CX = 128;          // väylän keskilinja
const SCALE_X = 40;      // asteikon pystyviiva
const LABEL_X = 204;     // nimiösarakkeen vasen reuna
const LABEL_MAX_Y = 270; // tuulimerkki on tämän alapuolella
const LATERAL = 1.8;     // sivusuunta liioiteltu, jotta muutaman metrin tähtäys näkyy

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

/** Asettelee nimiöt pystysuunnassa päällekkäin menemättä. items: {y, lines[]} → lisää top. */
export function layoutLabels(items, { gap = 6, lineH = 14, minY = 8, maxY = LABEL_MAX_Y } = {}) {
  const sorted = [...items].sort((a, b) => a.y - b.y);
  let bottom = minY - gap;
  for (const it of sorted) {
    it.h = it.lines.length * lineH;
    it.top = Math.max(it.y - it.h / 2, bottom + gap);
    bottom = it.top + it.h;
  }
  // Jos alin karkaa alarajan yli, työnnetään ylöspäin.
  let limit = maxY;
  for (const it of sorted.reverse()) {
    if (it.top + it.h > limit) it.top = limit - it.h;
    limit = it.top - gap;
  }
  return items;
}

export function drawMap(svg, caption, input, advice) {
  svg.replaceChildren();
  const dist = input.distance_m;
  const maxM = Math.max(dist, input.hazard?.back_m || 0) * 1.05;
  const k = (TEE_Y - TOP_Y) / maxM;
  const y = (m) => TEE_Y - m * k;
  const text = (attrs, t) => el("text", { "font-family": FONT, "font-size": 11, fill: INK, ...attrs }, t);

  const defs = el("defs");
  const hatch = el("pattern", { id: "hatch", width: 5, height: 5, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
  hatch.append(el("line", { x1: 0, y1: 0, x2: 0, y2: 5, stroke: INK, "stroke-width": 1 }));
  defs.append(hatch);
  const marker = el("marker", { id: "arrow", viewBox: "0 0 10 10", refX: 7, refY: 5, markerWidth: 5, markerHeight: 5, orient: "auto-start-reverse" });
  marker.append(el("path", { d: "M0 0 L10 5 L0 10 z", fill: INK }));
  defs.append(marker);
  svg.append(defs);

  // Matka-asteikko omassa sarakkeessaan
  const step = maxM > 120 ? 50 : 25;
  svg.append(el("line", { x1: SCALE_X, x2: SCALE_X, y1: TEE_Y, y2: TOP_Y - 6, stroke: INK, "stroke-width": 1 }));
  for (let m = step; m < maxM; m += step) {
    svg.append(el("line", { x1: SCALE_X - 6, x2: SCALE_X, y1: y(m), y2: y(m), stroke: INK, "stroke-width": 1 }));
    svg.append(text({ x: SCALE_X - 9, y: y(m) + 4, "text-anchor": "end", "font-size": 10.5 }, `${m}`));
  }

  // Väylän ääriviiva
  const gy = y(dist);
  svg.append(el("path", {
    d: `M112 ${TEE_Y + 6} C 88 ${TEE_Y - 90}, 80 ${gy + 80}, 94 ${gy - 22} M144 ${TEE_Y + 6} C 168 ${TEE_Y - 90}, 176 ${gy + 80}, 162 ${gy - 22}`,
    fill: "none", stroke: INK, "stroke-width": 1, "stroke-opacity": 0.55,
  }));

  const labels = [];
  const label = (objX, objY, lines, bold = false) => labels.push({ objX, y: objY, lines, bold });

  // Este vinoviivoitettuna
  if (input.hazard) {
    const top = y(input.hazard.back_m);
    const bottom = y(input.hazard.front_m);
    svg.append(el("rect", { x: 70, y: top, width: 118, height: Math.max(bottom - top, 3), fill: "url(#hatch)", stroke: INK, "stroke-width": 1 }));
    label(188, (top + bottom) / 2, ["Este", `${Math.round(input.hazard.front_m)}–${Math.round(input.hazard.back_m)} m`]);
  }

  // Viheriö ja lippu (ainoa keltainen)
  svg.append(el("ellipse", { cx: CX, cy: gy, rx: 22, ry: 13, fill: PAPER, stroke: INK, "stroke-width": 1.2 }));
  svg.append(el("line", { x1: CX, y1: gy, x2: CX, y2: gy - 22, stroke: INK, "stroke-width": 1.4 }));
  svg.append(el("path", { d: `M${CX} ${gy - 22} L${CX + 13} ${gy - 17.5} L${CX} ${gy - 13} Z`, fill: FLAG, stroke: INK, "stroke-width": 0.8 }));
  label(CX + 22, gy, [`${Math.round(dist)} m`], true);

  // Tähtäys ja lentorata
  const landY = y(advice.target_m);
  const side = advice.aim.direction === "right" ? 1 : advice.aim.direction === "left" ? -1 : 0;
  const aimX = CX + side * advice.aim.meters * LATERAL;
  if (side) svg.append(el("line", { x1: CX, y1: TEE_Y, x2: aimX, y2: landY, stroke: INK, "stroke-width": 0.8, "stroke-dasharray": "2 3" }));
  const flight = el("path", {
    d: `M${CX} ${TEE_Y} Q ${CX + 2 * (aimX - CX)} ${(TEE_Y + landY) / 2} ${CX} ${landY}`,
    fill: "none", stroke: INK, "stroke-width": 2, "stroke-linecap": "round", class: "flight",
  });
  svg.append(flight);
  svg.append(el("circle", { cx: CX, cy: landY, r: 5, fill: PAPER, stroke: INK, "stroke-width": 1.4 }));
  if (side) svg.append(el("circle", { cx: aimX, cy: landY, r: 2.5, fill: INK }));
  if (advice.strategy === "layup") label(CX + 6, landY, [`Layup ${advice.target_m} m`], true);

  // Tii
  svg.append(el("rect", { x: CX - 6, y: TEE_Y - 2, width: 12, height: 6, fill: "none", stroke: INK, "stroke-width": 1.2 }));

  // Nimiöt oikeaan sarakkeeseen; katkoviiva kohteesta nimiöön.
  layoutLabels(labels);
  for (const l of labels) {
    const mid = l.top + l.h / 2;
    svg.append(el("path", { d: `M${l.objX + 3} ${l.y} L${LABEL_X - 14} ${l.y} L${LABEL_X - 4} ${mid}`, fill: "none", stroke: INK, "stroke-width": 0.7, "stroke-dasharray": "1.5 2" }));
    l.lines.forEach((line, i) => svg.append(text({ x: LABEL_X, y: l.top + 11 + i * 14, "font-weight": l.bold || i === 0 ? 600 : 400 }, line)));
  }

  // Tuuli pienenä nuolena oikeassa alakulmassa. Nuoli näyttää, MIHIN tuuli puhaltaa.
  const wx = LABEL_X + 14, wy = 306;
  if (input.wind_speed_ms > 0) {
    const toDeg = (input.wind_clock % 12) * 30 + 180;
    const g = el("g", { transform: `rotate(${toDeg} ${wx} ${wy})` });
    g.append(el("line", { x1: wx, y1: wy + 11, x2: wx, y2: wy - 9, stroke: INK, "stroke-width": 1.6, "marker-end": "url(#arrow)" }));
    svg.append(g);
  } else {
    svg.append(el("circle", { cx: wx, cy: wy, r: 3, fill: "none", stroke: INK, "stroke-width": 1.2 }));
  }
  svg.append(text({ x: wx + 18, y: wy + 4, "font-weight": 600 }, input.wind_speed_ms > 0 ? `${input.wind_speed_ms} m/s` : "tyyni"));

  try {
    flight.style.setProperty("--len", String(Math.ceil(flight.getTotalLength())));
  } catch { /* vanha selain */ }

  // Ruudunlukijalle sama sanallisesti
  const parts = [`Väyläpiirros: viheriö ${Math.round(dist)} metrissä.`];
  if (input.hazard) parts.push(`Este ${Math.round(input.hazard.front_m)}–${Math.round(input.hazard.back_m)} metrissä.`);
  parts.push(advice.strategy === "layup" ? `Lyönti laskeutuu layup-pisteeseen ${advice.target_m} metriin.` : "Lyönti laskeutuu viheriölle.");
  if (side) parts.push(`Tähtäys ${advice.aim.meters} m ${side > 0 ? "oikealle" : "vasemmalle"}.`);
  parts.push(input.wind_speed_ms > 0 ? `Tuuli ${input.wind_speed_ms} m/s, ${CLOCK_TEXT[input.wind_clock]}.` : "Tyyntä.");
  caption.textContent = parts.join(" ");
}

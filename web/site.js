"use strict";
// Resilience Atlas web sitesi. Every number on the pages is read from public/data at runtime.

const DATA = "public/data";
const NS = "http://www.w3.org/2000/svg";
const REDUCED = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const NUM = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 0 });
const NUM1 = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 1 });
const num = v => NUM.format(Math.round(Number(v) || 0));
const WORDS = ["sıfır", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz", "on"];
const word = k => WORDS[k] || num(k);
const cap = s => s.charAt(0).toLocaleUpperCase("tr-TR") + s.slice(1);
const $ = (sel, root = document) => root.querySelector(sel);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const cache = new Map();

function getJSON(path) {
  if (!cache.has(path)) {
    cache.set(path, fetch(`${DATA}/${path}`).then(res => {
      if (!res.ok) throw new Error(`${path}: ${res.status}`);
      return res.json();
    }));
  }
  return cache.get(path);
}

// ---------- number tween ----------
function tween(node, to, { prefix = "" } = {}) {
  if (!node) return;
  const from = Number(node.dataset.value || 0);
  node.dataset.value = to;
  if (REDUCED || from === to) { node.textContent = prefix + num(to); return; }
  const start = performance.now(), dur = 700;
  const step = t => {
    const k = Math.min(1, (t - start) / dur), e = 1 - Math.pow(1 - k, 3);
    node.textContent = prefix + num(from + (to - from) * e);
    if (k < 1 && Number(node.dataset.value) === to) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// ---------- geometry helpers ----------
function eachCoord(geom, fn) {
  const walk = c => (typeof c[0] === "number" ? fn(c) : c.forEach(walk));
  if (geom) walk(geom.coordinates);
}
function bboxOf(items) {
  let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
  for (const g of items) eachCoord(g, ([x, y]) => { a = Math.min(a, x); b = Math.min(b, y); c = Math.max(c, x); d = Math.max(d, y); });
  return [a, b, c, d];
}
const lines = geom => geom.type === "LineString" ? [geom.coordinates] : geom.type === "MultiLineString" ? geom.coordinates : [];
const rings = geom => geom.type === "Polygon" ? [geom.coordinates[0]] : geom.type === "MultiPolygon" ? geom.coordinates.map(p => p[0]) : [];
function inRing([x, y], ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

// ---------- SVG map with zoom, pan and level of detail ----------
const DISTRICT_FILL = {
  "Yeni Yaka": "#e3eadc", "Eski Merkez": "#efe2cf", "Kuzey Sırtı": "#e8e3d8",
  "Nehir Ovası": "#dde7ee", "Sulama Havzası": "#e4ebdd",
};
const MAJOR = new Set(["motorway", "trunk", "primary", "arterial"]);

function el(name, attrs = {}, parent) {
  const node = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) node.setAttribute(k, v);
  if (parent) parent.appendChild(node);
  return node;
}

function makeMap(svg, bounds, { interactive = true } = {}) {
  svg.replaceChildren();
  const [minx0, miny0, maxx0, maxy0] = bounds;
  const lat0 = (miny0 + maxy0) / 2, kx = Math.cos(lat0 * Math.PI / 180);
  const padX = (maxx0 - minx0) * 0.05, padY = (maxy0 - miny0) * 0.05;
  const minx = minx0 - padX, maxx = maxx0 + padX, miny = miny0 - padY, maxy = maxy0 + padY;
  const W = 1000, k = W / ((maxx - minx) * kx), H = (maxy - miny) * k;
  const P = ([x, y]) => [+((x - minx) * kx * k).toFixed(1), +((maxy - y) * k).toFixed(1)];
  const path = coords => "M" + coords.map(c => P(c).join(",")).join("L");
  const g = name => el("g", { class: `m-layer m-${name}-layer` }, svg);
  const layers = {};
  for (const n of ["districts", "cells", "water", "roads", "flood", "hazard", "focus", "fixes", "sites", "labels"]) layers[n] = g(n);

  const view = { x: 0, y: 0, w: W, h: H };
  const home = { ...view };
  let anim = null;
  function apply() {
    svg.setAttribute("viewBox", `${view.x.toFixed(1)} ${view.y.toFixed(1)} ${view.w.toFixed(1)} ${view.h.toFixed(1)}`);
    const zoom = W / view.w;
    const pw = svg.clientWidth || 600, ph = svg.clientHeight || pw * H / W;
    const unit = Math.max(view.w / pw, view.h / ph);
    svg.style.setProperty("--u", unit.toFixed(4));
    svg.style.setProperty("--zw", Math.min(2.4, Math.sqrt(zoom)).toFixed(3));
    svg.classList.toggle("z2", zoom >= 2);
    svg.classList.toggle("z3", zoom >= 4.5);
  }
  function clamp(v) {
    v.w = Math.min(W, Math.max(W / 40, v.w)); v.h = v.w * H / W;
    v.x = Math.min(W - v.w * 0.2, Math.max(-v.w * 0.8, v.x));
    v.y = Math.min(H - v.h * 0.2, Math.max(-v.h * 0.8, v.y));
    return v;
  }
  function animateTo(target, dur = 650) {
    cancelAnimationFrame(anim);
    target = clamp({ ...target });
    if (REDUCED) { Object.assign(view, target); apply(); return; }
    const from = { ...view }, t0 = performance.now();
    const step = t => {
      const p = Math.min(1, (t - t0) / dur), e = p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
      for (const key of ["x", "y", "w", "h"]) view[key] = from[key] + (target[key] - from[key]) * e;
      apply();
      if (p < 1) anim = requestAnimationFrame(step);
    };
    anim = requestAnimationFrame(step);
  }
  function zoomAt(factor, cx, cy, smooth = true) {
    const w = view.w / factor;
    const target = { x: cx - (cx - view.x) * (w / view.w), y: cy - (cy - view.y) * (w / view.w), w, h: w * H / W };
    if (smooth) animateTo(target, 380); else { Object.assign(view, clamp(target)); apply(); }
  }
  const toUser = (cx, cy) => {
    const r = svg.getBoundingClientRect();
    const s = Math.max(view.w / r.width, view.h / r.height);
    const ox = (r.width - view.w / s) / 2, oy = (r.height - view.h / s) / 2;
    return [view.x + (cx - r.left - ox) * s, view.y + (cy - r.top - oy) * s];
  };

  const api = {
    svg, layers, P, path, W, H,
    clear(...names) { for (const n of names) layers[n].replaceChildren(); },
    show(name, on) { layers[name].classList.toggle("off", !on); },
    zoom(f) { zoomAt(f, view.x + view.w / 2, view.y + view.h / 2); },
    home() { animateTo(home); },
    fit(geoms, minWidthFrac = 0.12) {
      const [a, b, c, d] = bboxOf(geoms);
      if (!isFinite(a)) return;
      const [x0, y1] = P([a, b]), [x1, y0] = P([c, d]);
      let w = Math.max((x1 - x0) * 1.9, W * minWidthFrac);
      w = Math.max(w, (y1 - y0) * 1.9 * W / H);
      animateTo({ x: (x0 + x1) / 2 - w / 2, y: (y0 + y1) / 2 - w * H / W / 2, w, h: w * H / W }, 900);
    },
    line(geom, cls, parent) {
      return lines(geom).map(c => el("path", { d: path(c), class: cls, pathLength: 1 }, layers[parent]));
    },
    polygon(geom, cls, parent) {
      const d = rings(geom).map(r => path(r) + "Z").join("");
      return d ? el("path", { d, class: cls }, layers[parent]) : null;
    },
    site(coords, kind, { label = null, state = "" } = {}) {
      const [x, y] = P(coords);
      const outer = el("g", { transform: `translate(${x},${y})` }, layers.sites);
      const grp = el("g", { class: `m-site ${state}` }, outer);
      if (kind === "hospital") {
        const off = /\bdisabled\b/.test(state);
        el("rect", { x: -7, y: -7, width: 14, height: 14, rx: 3.2, fill: off ? "#9a9a9f" : "#d93a4a", stroke: "#fff", "stroke-width": 1.6 }, grp);
        el("path", { d: "M-3.6,0H3.6M0,-3.6V3.6", stroke: "#fff", "stroke-width": 2.2, "stroke-linecap": "round" }, grp);
        if (off) el("path", { d: "M-9,-9L9,9", stroke: "#1d1d1f", "stroke-width": 2 }, grp);
      } else {
        const color = kind === "water" ? "#2f7fc1" : "#16857a";
        const chosen = state.includes("chosen"), existing = state.includes("existing");
        if (chosen) el("circle", { r: 11, fill: color, opacity: 0.18 }, grp);
        el("circle", { r: 5.2, fill: chosen || existing ? color : "#fff", stroke: chosen || existing ? "#fff" : color, "stroke-width": chosen || existing ? 1.8 : 1.6 }, grp);
      }
      if (label) { const t = el("text", { x: 11, y: 4, class: "m-label" }, grp); t.textContent = label; }
      return grp;
    },
    text(coords, str, cls = "m-label", parent = "labels") {
      const [x, y] = P(coords);
      const t = el("text", { x, y, class: cls, "text-anchor": "middle" }, layers[parent]);
      t.textContent = str;
      return t;
    },
  };

  if (interactive) {
    const frame = svg.closest(".map-frame");
    if (frame && !frame.querySelector(".zoom")) {
      frame.insertAdjacentHTML("beforeend", `<div class="zoom" role="group" aria-label="Harita yakınlaştırma">
        <button type="button" data-z="in" aria-label="Yakınlaştır">+</button>
        <button type="button" data-z="out" aria-label="Uzaklaştır">−</button>
        <button type="button" data-z="home" aria-label="Tüm şehri göster">⤢</button></div>
        <p class="zoom-hint" aria-hidden="true">Yakınlaştırmak için Ctrl tuşuyla kaydırın ya da iki parmakla açın</p>`);
      frame.querySelector(".zoom").addEventListener("click", e => {
        const b = e.target.closest("button"), m = frame._map;
        if (!b || !m) return;
        if (b.dataset.z === "home") m.home(); else m.zoom(b.dataset.z === "in" ? 1.8 : 1 / 1.8);
      });
    }
    let hintTimer = null;
    svg.addEventListener("wheel", e => {
      if (!(e.ctrlKey || e.metaKey)) {
        const hint = frame?.querySelector(".zoom-hint");
        if (hint) { hint.classList.add("on"); clearTimeout(hintTimer); hintTimer = setTimeout(() => hint.classList.remove("on"), 1300); }
        return;
      }
      e.preventDefault();
      const [ux, uy] = toUser(e.clientX, e.clientY);
      zoomAt(Math.exp(-e.deltaY * 0.0022), ux, uy, false);
    }, { passive: false });
    const pts = new Map();
    let last = null;
    svg.addEventListener("pointerdown", e => {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      if (e.pointerType === "mouse") svg.setPointerCapture(e.pointerId);
      last = null;
    });
    svg.addEventListener("pointermove", e => {
      if (!pts.has(e.pointerId)) return;
      const prev = pts.get(e.pointerId);
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      if (pts.size === 1 && (e.pointerType === "mouse" || W / view.w > 1.05)) {
        const r = svg.getBoundingClientRect(), s = Math.max(view.w / r.width, view.h / r.height);
        view.x -= (e.clientX - prev[0]) * s; view.y -= (e.clientY - prev[1]) * s;
        clamp(view); apply(); svg.classList.add("dragging");
      } else if (pts.size === 2) {
        const [a, b] = [...pts.values()];
        const dist = Math.hypot(a[0] - b[0], a[1] - b[1]);
        if (last) { const [ux, uy] = toUser((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); zoomAt(dist / last, ux, uy, false); }
        last = dist;
      }
    });
    const end = e => { pts.delete(e.pointerId); last = null; svg.classList.remove("dragging"); };
    svg.addEventListener("pointerup", end); svg.addEventListener("pointercancel", end);
    svg.addEventListener("dblclick", e => { const [ux, uy] = toUser(e.clientX, e.clientY); zoomAt(2, ux, uy); });
    svg.style.touchAction = "pan-y";
    svg.addEventListener("touchstart", e => { if (e.touches.length > 1 || W / view.w > 1.05) svg.style.touchAction = "none"; }, { passive: true });
    svg.addEventListener("touchend", () => { if (W / view.w <= 1.05) svg.style.touchAction = "pan-y"; }, { passive: true });
    if (frame) frame._map = api;
  }
  new ResizeObserver(apply).observe(svg);
  apply();
  return api;
}

// Base layers: Atlasova's full synthetic street grid, or a real city's OSM major roads + population.
function drawAtlasovaBase(map, base, { labels = true, draw = false } = {}) {
  for (const d of base.districts) el("path", { d: map.path(d.ring) + "Z", class: "m-district", fill: DISTRICT_FILL[d.name] || "#ebe7df" }, map.layers.districts);
  for (const w of base.water) el("path", { d: map.path(w.coords), class: `m-water ${w.kind}` }, map.layers.water);
  for (const pass of ["case", "fill"]) {
    for (const r of base.roads) {
      el("path", { d: map.path(r.coords), class: `m-road m-road-${pass} r-${r.class}${r.bridge ? " bridge" : ""}${draw ? " draw" : ""}`,
        pathLength: draw ? 1 : null }, map.layers.roads);
    }
  }
  if (labels) {
    for (const d of base.districts) {
      const cx = d.ring.reduce((s, c) => s + c[0], 0) / d.ring.length, cy = d.ring.reduce((s, c) => s + c[1], 0) / d.ring.length;
      map.text([cx, cy], d.name.toLocaleUpperCase("tr-TR"), "m-district-label");
    }
  }
  if (draw) requestAnimationFrame(() => requestAnimationFrame(() => map.layers.roads.querySelectorAll(".draw").forEach(p => p.classList.add("on"))));
}
function drawRealBase(map, roads, pop, core) {
  const maxPop = Math.max(1, ...pop.features.map(f => f.properties.pop_est || 0));
  for (const f of pop.features) {
    const t = Math.sqrt((f.properties.pop_est || 0) / maxPop);
    const p = map.polygon(f.geometry, "m-cell", "cells");
    if (p) p.setAttribute("fill", `rgba(150,120,90,${(0.03 + 0.22 * t).toFixed(3)})`);
  }
  for (const f of core.features) map.polygon(f.geometry, "m-core", "districts");
  for (const pass of ["case", "fill"]) {
    for (const f of roads.features) {
      const hw = String(f.properties.highway || "");
      const cls = MAJOR.has(hw) ? "r-major" : "r-minor";
      for (const c of lines(f.geometry)) el("path", { d: map.path(c), class: `m-road m-road-${pass} ${cls}` }, map.layers.roads);
    }
  }
}

function legend(target, items) {
  target.innerHTML = items.map(([color, text, dot]) => {
    const style = color.startsWith("hollow:") ? `background:#fff;box-shadow:inset 0 0 0 2px ${color.slice(7)}` : `background:${color}`;
    return `<span><i class="${dot ? "dot" : ""}" style="${style}"></i>${esc(text)}</span>`;
  }).join("");
}

// ---------- data helpers ----------
const pickPlan = (doc, budget, threshold) => {
  const ths = [...new Set(doc.plans.map(p => p.threshold_min))];
  const th = ths.includes(threshold) ? threshold : ths[0];
  return doc.plans.find(p => p.budget_units === budget && p.threshold_min === th)
    || doc.plans.filter(p => p.threshold_min === th).sort((a, b) => Math.abs(a.budget_units - budget) - Math.abs(b.budget_units - budget))[0];
};
const stepFeatures = (fc, step) => fc.features.filter(f => f.properties.intervention_id === step.intervention_id || f.id === step.intervention_id);
const featureById = (fc, id) => fc.features.find(f => (f.id ?? f.properties.facility_id ?? f.properties.intervention_id) === id);
const variantName = label => {
  const m = /·\s*([^()·]+?)\s*\(/.exec(label || "");
  return m ? m[1].trim() : label;
};
const stepName = s => s.label.replace(/ onarımı$/, "").replace(/^Yol segmenti .*/, "Adı olmayan yol kesimi");
const tidyLabel = s => String(s || "").replace(/^Greedy /, "Önerilen plan, ").replace(/\(MODEL_ESTIMATE\)/, "(model tahmini)").replace(/\(OBSERVED\)/, "(gözlem)");
const panelUrl = params => "panel.html?" + new URLSearchParams(params).toString();

// ---------- main ----------
async function init() {
  setupMenu();
  const has = id => Boolean(document.getElementById(id));
  const base = await getJSON("site/atlasova_map.json");
  const atlasBounds = bboxOf(base.roads.map(r => ({ coordinates: r.coords })));
  if (has("hero-svg")) {
    const hero = makeMap($("#hero-svg"), atlasBounds, { interactive: false });
    drawAtlasovaBase(hero, base, { labels: false, draw: !REDUCED });
  }
  if (has("home-highlight")) homeHighlight().catch(err => showError($("#home-highlight"), err));
  if (has("real-frame")) realCities(base, document.body.dataset.page === "atlasova" ? "atlasova" : "real").catch(err => showError($("#real-text"), err));
  if (has("evidence-cards")) evidence().catch(err => showError($("#evidence-cards"), err));

  if (has("story-svg") || has("lab-svg") || has("hazard-svg") || has("limit-notes")) {
    const [city, facilities] = await Promise.all([getJSON("atlasova/city.json"), getJSON("atlasova/layers/facilities.geojson")]);
    const grid = city.plan_grid;
    const defaultCase = city.default_cases.flood;
    if (has("limit-notes")) $("#limit-notes").innerHTML = (city.limitations || []).map(t => `<li>${esc(t)}</li>`).join("");
    if (has("story-svg") || has("lab-svg")) {
      const floodCases = city.scenarios.flood;
      const order = ["cok_iyi", "orta", "cok_kotu"];
      floodCases.sort((a, b) => order.indexOf(a.variant) - order.indexOf(b.variant));
      const floodDocs = {}, hazards = {};
      await Promise.all(floodCases.map(async c => {
        const id = c.scenario_id;
        const [plans, hazard] = await Promise.all([getJSON(`atlasova/scenarios/flood/${id}/plans.json`),
          getJSON(`atlasova/scenarios/flood/${id}/hazard.geojson`)]);
        floodDocs[id] = plans; hazards[id] = hazard;
      }));
      if (has("story-svg")) story(base, atlasBounds, city, facilities, floodDocs[defaultCase], hazards[defaultCase], grid);
      if (has("lab-svg")) lab(base, atlasBounds, city, facilities, floodCases, floodDocs, hazards, grid);
    }
    if (has("hazard-svg")) hazardsSection(base, atlasBounds, city, facilities, grid).catch(err => showError($("#hazard-text"), err));
    if (has("story-svg")) {
      $("#panel-link").href = panelUrl({ city: "atlasova", case: defaultCase, budget: grid.default_budget, threshold: grid.default_threshold_min }) + "#sel";
    }
  }
  reveal();
}

function setupMenu() {
  const btn = $(".bar-menu"), nav = $("#site-nav");
  if (!btn || !nav) return;
  btn.addEventListener("click", () => {
    const open = btn.getAttribute("aria-expanded") !== "true";
    btn.setAttribute("aria-expanded", String(open));
    nav.classList.toggle("open", open);
  });
}

// Home page: one real run, in its own words and numbers.
async function homeHighlight() {
  const idx = await getJSON("evidence/index.json");
  const pick = idx.cities.find(c => c.evidence_level === "run_available" && c.module_status === "READY") || idx.cities[0];
  const d = await getJSON(pick.file);
  const metrics = (d.result_or_gap?.metrics || []).slice(0, 4);
  $("#home-highlight").innerHTML = `
    <p class="eyebrow">Gerçek örnek · ${esc(d.name)}</p>
    <h3>${esc(d.question)}</h3>
    <div class="hl-metrics">${metrics.map(m => `<div><b>${esc(m.value)}</b><span>${esc(tidyLabel(m.label))}</span></div>`).join("")}</div>
    <p class="muted small">${esc(d.result_or_gap?.claim_limit || "")}</p>
    <p><a href="sehirler.html">Haritada görün →</a></p>`;
}

function showError(target, err) {
  target.innerHTML = `<p class="muted">Bu bölümün verisi okunamadı (${esc(err.message)}). Ayrıntılı panel aynı veriyi gösterir.</p>`;
}

// ---------- 2 · story ----------
function story(base, bounds, city, facilities, doc, hazard, grid) {
  const map = makeMap($("#story-svg"), bounds);
  drawAtlasovaBase(map, base, { draw: !REDUCED });
  const plan = pickPlan(doc, grid.default_budget, grid.default_threshold_min);
  const hospitals = facilities.features.filter(f => f.properties.type === "hospital");
  const bind = (key, v) => document.querySelectorAll(`[data-bind="${key}"]`).forEach(n => { n.textContent = v; });

  bind("threshold", num(plan.threshold_min));
  bind("before", num(plan.before.accessible_pop_est));
  bind("total", num(plan.before.total_pop));
  bind("loss", num(plan.before.accessible_pop_est - plan.disrupted.accessible_pop_est));
  bind("budget", num(plan.budget_units));
  bind("gain", num(plan.after.accessible_pop_est - plan.disrupted.accessible_pop_est));

  const rivers = base.water.filter(w => w.kind === "river").length;
  $('[data-step="districts"] h2').textContent = `${cap(word(base.districts.length))} mahalle, ${word(rivers)} nehir.`;
  $('[data-step="hospitals"] h2').textContent = `${cap(word(hospitals.length))} hastane, herkes yakında.`;
  $('[data-step="plan"] h2').textContent = plan.steps.length ? `Önce bu ${plan.steps.length === 2 ? "ikisi" : word(plan.steps.length) + " adım"}.` : "Bu bütçeyle adım yok.";
  $("#district-list").innerHTML = base.districts.map(d =>
    `<li><i style="background:${DISTRICT_FILL[d.name] || "#ebe7df"};box-shadow:inset 0 0 0 1px rgba(0,0,0,.08)"></i><div><strong>${esc(d.name)}</strong><span>${esc(d.usage)}</span></div></li>`).join("");

  const group = plan.steps.length ? plan.steps[0].step_group : null;
  const pair = group ? plan.steps.filter(s => s.step_group === group) : plan.steps.slice(0, 1);
  $("#bottleneck-steps").innerHTML = pair.map(s => `<li>${esc(stepName(s))} <span class="muted">· ${num(s.cost_units)} birim</span></li>`).join("");

  for (const f of hazard.features) if (f.properties.layer === "flood_extent") map.polygon(f.geometry, "m-flood", "flood");
  const closed = hazard.features.filter(f => f.properties.status === "closed");
  for (const f of closed) map.line(f.geometry, "m-closed", "hazard");
  const pairIds = new Set(pair.flatMap(s => s.segment_ids || [s.intervention_id]));
  const pairFeatures = closed.filter(f => pairIds.has(f.id));
  for (const f of pairFeatures) map.line(f.geometry, "m-focus", "focus");
  const fixes = plan.steps.flatMap(s => stepFeatures(hazard, s)).flatMap(f => map.line(f.geometry, "m-fix", "fixes"));
  const hospitalNodes = hospitals.map(f => map.site(f.geometry.coordinates, "hospital", { label: f.properties.name, state: "hidden" }));

  const caption = $("#story-caption"), leg = $("#story-legend");
  const states = {
    city: () => { set({ flood: 0, hazard: 0, fixes: 0, labels: 1 }); hospitalNodes.forEach(n => n.classList.add("hidden")); caption.textContent = "Atlasova · sentetik test şehri"; legend(leg, []); map.home(); },
    districts: () => { states.city(); legend(leg, [["#9cc3e4", "Nehir ve kanal"]]); },
    hospitals: () => { set({ flood: 0, hazard: 0, fixes: 0, labels: 1 }); hospitalNodes.forEach(n => n.classList.remove("hidden"));
      caption.textContent = `Afet öncesi · ${num(plan.threshold_min)} dk araçla hastane`; legend(leg, [["#d93a4a", "Hastane", true]]); map.home(); },
    flood: () => { set({ flood: 1, hazard: 1, labels: 0 }); hospitalNodes.forEach(n => n.classList.remove("hidden"));
      caption.textContent = `${doc.label} · senaryo`; legend(leg, [["rgba(74,143,201,.45)", "Taşkın alanı"], ["#c9302c", "Kapalı yol"], ["#d93a4a", "Hastane", true]]); map.home(); },
    bottleneck: () => { states.flood(); focus(true); if (pairFeatures.length) map.fit(pairFeatures.map(f => f.geometry), 0.38); },
    plan: () => { states.flood(); fixes.forEach(f => f.classList.add("on")); set({ fixes: 1 });
      caption.textContent = `Plan · bütçe ${num(plan.budget_units)} birim`; legend(leg, [["#c9302c", "Kapalı yol"], ["#1f7a3a", "Onarılan yol"], ["#d93a4a", "Hastane", true]]); },
  };
  function focus(on) { map.layers.focus.querySelectorAll(".m-focus").forEach(p => p.classList.toggle("on", on)); }
  function set(vis) {
    focus(false);
    if (!vis.fixes) fixes.forEach(f => f.classList.remove("on"));
    for (const [key, v] of Object.entries(vis)) map.show(key, !!v);
  }
  states.city();

  const steps = [...document.querySelectorAll(".step")];
  let current = "city";
  const io = new IntersectionObserver(entries => {
    for (const e of entries) if (e.isIntersecting && e.target.dataset.step !== current) {
      current = e.target.dataset.step;
      steps.forEach(s => s.classList.toggle("active", s === e.target));
      (states[current] || states.city)();
    }
  }, { rootMargin: "-45% 0px -45% 0px" });
  steps.forEach(s => io.observe(s));
  steps[0].classList.add("active");
}

// ---------- 3 · lab ----------
function lab(base, bounds, city, facilities, cases, docs, hazards, grid) {
  const map = makeMap($("#lab-svg"), bounds);
  drawAtlasovaBase(map, base, { labels: false });
  const state = { caseId: city.default_cases.flood, budget: grid.default_budget };
  const threshold = grid.default_threshold_min;
  const hospitals = facilities.features.filter(f => f.properties.type === "hospital");

  const seg = (target, items, current, onPick) => {
    target.innerHTML = items.map(([value, text]) =>
      `<button type="button" role="radio" aria-checked="${value === current}" data-v="${esc(value)}">${esc(text)}</button>`).join("");
    target.onclick = e => { const b = e.target.closest("button"); if (b) onPick(b.dataset.v); };
  };
  const renderControls = () => {
    seg($("#variant-control"), cases.map(c => [c.scenario_id, variantName(docs[c.scenario_id].label)]), state.caseId,
      v => { state.caseId = v; update(); });
    seg($("#budget-control"), docs[state.caseId].budgets.map(b => [String(b), num(b)]), String(state.budget),
      v => { state.budget = Number(v); update(); });
  };

  function update() {
    renderControls();
    const doc = docs[state.caseId], hazard = hazards[state.caseId];
    const plan = pickPlan(doc, state.budget, threshold);
    const gain = plan.after.accessible_pop_est - plan.disrupted.accessible_pop_est;
    const big = $("#lab-gain");
    tween(big, gain);
    big.parentElement.classList.toggle("zero", gain <= 0);

    const max = plan.before.mapped_pop || plan.before.total_pop;
    const rows = [["before", "Afet öncesi", plan.before.accessible_pop_est], ["disrupted", "Sel sonrası", plan.disrupted.accessible_pop_est],
      ["after", "Plan sonrası", plan.after.accessible_pop_est]];
    const bars = $("#lab-bars");
    if (!bars.children.length) bars.innerHTML = rows.map(([key, t]) => `<div class="bar-row ${key}"><span>${t}</span><b data-k="${key}">0</b><div class="track"><div class="fill"></div></div></div>`).join("");
    for (const [key, , v] of rows) {
      tween(bars.querySelector(`b[data-k="${key}"]`), v);
      bars.querySelector(`.${key} .fill`).style.width = `${(100 * v / max).toFixed(1)}%`;
    }

    const list = $("#lab-steps");
    list.innerHTML = plan.steps.length ? plan.steps.map(s =>
      `<li tabindex="0" data-id="${esc(s.intervention_id)}"><span>${esc(s.label)}${s.step_group ? ' <em class="muted">· birlikte</em>' : ""}</span><small>${num(s.cost_units)} birim · +${num(s.gain_pop_est)}</small></li>`).join("")
      : `<li class="empty">${plan.budget_units > 0 ? "Bu bütçe, birlikte açılması gereken parçalara yetmiyor. Hiçbir onarım erişimi geri getirmiyor." : "Bütçe yok, onarım yapılmıyor."}</li>`;
    if (!plan.steps.length && gain === 0 && plan.disrupted.accessible_pop_est === plan.before.accessible_pop_est) {
      list.innerHTML = `<li class="empty">Bu senaryoda yol kapanması erişimi düşürmüyor. Onarıma gerek kalmıyor.</li>`;
    }

    const names = { greedy: "Önerilen plan", cheapest: "En ucuz önce", random: "Rastgele", exhaustive: "Tam arama" };
    const comps = (plan.comparisons || []).filter(c => names[c.method]);
    const best = Math.max(1, ...comps.map(c => c.gain_accessible_pop_est || 0));
    $("#lab-methods").innerHTML = comps.map(c => {
      const v = c.gain_accessible_pop_est || 0;
      const extra = c.method === "random" && c.completed_runs ? ` <small class="muted">(${num(c.completed_runs)} deneme)</small>` : "";
      return `<div class="method ${c.method === "greedy" ? "best" : ""}"><span>${names[c.method]}${extra}</span><div class="track"><div class="fill" style="width:${(100 * v / best).toFixed(1)}%"></div></div><b>+${num(v)}</b></div>`;
    }).join("");

    map.clear("flood", "hazard", "fixes", "sites", "focus");
    for (const f of hazard.features) if (f.properties.layer === "flood_extent") map.polygon(f.geometry, "m-flood", "flood");
    const closed = hazard.features.filter(f => f.properties.status === "closed");
    const chosen = new Set(plan.steps.map(s => s.intervention_id));
    for (const f of closed) if (!chosen.has(f.id)) map.line(f.geometry, "m-closed", "hazard");
    const fixes = closed.filter(f => chosen.has(f.id)).flatMap(f => map.line(f.geometry, "m-fix", "fixes"));
    requestAnimationFrame(() => requestAnimationFrame(() => fixes.forEach(p => p.classList.add("on"))));
    const disabled = new Set(plan.disabled_facility_ids || []);
    for (const h of hospitals) map.site(h.geometry.coordinates, "hospital", { state: disabled.has(h.properties.facility_id) ? "disabled" : "" });

    list.querySelectorAll("li[data-id]").forEach(li => {
      const f = featureById(hazard, li.dataset.id);
      const go = () => { map.clear("focus"); if (f) map.line(f.geometry, "m-focus on", "focus"); };
      li.addEventListener("mouseenter", go); li.addEventListener("focus", go);
      li.addEventListener("click", () => { go(); if (f) map.fit([f.geometry], 0.3); });
    });

    $("#lab-caption").textContent = `${doc.label} · ${num(threshold)} dk · bütçe ${num(plan.budget_units)}`;
    legend($("#lab-legend"), [["#c9302c", "Kapalı yol"], ["#1f7a3a", "Onarılan"], ["#d93a4a", "Hastane", true]]
      .concat(disabled.size ? [["#9a9a9f", "Devre dışı (varsayım)", true]] : []));
    const disabledNames = hospitals.filter(h => disabled.has(h.properties.facility_id)).map(h => h.properties.name);
    $("#lab-note").textContent = [
      `${num(threshold)} dakikalık araç yolculuğuyla hastaneye erişim. Hastane kapasitesi hesaba katılmaz.`,
      disabledNames.length ? `Bu senaryoda ${disabledNames.join(", ")} varsayım gereği hizmet dışı.` : "",
      "Maliyetler sentetik birimdir; para değildir.",
    ].filter(Boolean).join(" ");
    $("#panel-link").href = panelUrl({ city: "atlasova", case: state.caseId, budget: plan.budget_units, threshold }) + "#sel";
  }
  update();
}

// ---------- 4 · other hazards in Atlasova ----------
async function hazardsSection(base, bounds, city, facilities, grid) {
  const eqId = city.default_cases.earthquake;
  const [eqDoc, eqHaz, heatDoc, heatGrid, drDoc, drFc] = await Promise.all([
    getJSON(`atlasova/scenarios/earthquake/${eqId}/plans.json`), getJSON(`atlasova/scenarios/earthquake/${eqId}/hazard.geojson`),
    getJSON("atlasova/scenarios/heat/heat/plans.json"), getJSON("atlasova/layers/heat_priority_grid.geojson"),
    getJSON("atlasova/scenarios/drought/drought_water/plans.json"), getJSON("atlasova/scenarios/drought/drought_water/forecast.json"),
  ]);
  const resGeoms = base.reservoirs.map(r => ({ coordinates: r.coords }));
  const map = makeMap($("#hazard-svg"), bboxOf([{ coordinates: [bounds.slice(0, 2), bounds.slice(2)] }, ...resGeoms]));
  drawAtlasovaBase(map, base, { labels: false });
  const text = $("#hazard-text"), caption = $("#hazard-caption"), leg = $("#hazard-legend");
  const byType = t => facilities.features.filter(f => f.properties.type === t);

  const kpis = (plan, [a, b, c]) => {
    const gain = plan.after.accessible_pop_est - plan.disrupted.accessible_pop_est;
    const same = plan.before.accessible_pop_est === plan.disrupted.accessible_pop_est;
    return `<div class="kpis">
      <div class="kpi"><span>${a}</span><b>${num(plan.before.accessible_pop_est)}</b></div>
      ${same ? "" : `<div class="kpi loss"><span>${b}</span><b>${num(plan.disrupted.accessible_pop_est)}</b></div>`}
      <div class="kpi gain"><span>${c}</span><b>+${num(gain)}</b></div></div>`;
  };
  const stepList = plan => plan.steps.length
    ? `<ol>${plan.steps.map(s => `<li>${esc(s.label.replace(/ \(aday\) noktasını aç$/, ""))} <span class="muted">· +${num(s.gain_pop_est)}</span></li>`).join("")}</ol>` : "";

  const views = {
    earthquake() {
      const plan = pickPlan(eqDoc, grid.default_budget, grid.default_threshold_min);
      const sc = eqDoc.scenario || {};
      map.show("cells", false);
      for (const f of eqHaz.features) {
        if (f.properties.layer === "segment") {
          const p = Number(f.properties.closure_probability) || 0;
          if (p < 0.05) continue;
          for (const path of map.line(f.geometry, "m-risk", "hazard")) path.style.opacity = (0.2 + 0.8 * p).toFixed(2);
        } else if (f.properties.layer === "epicenter") {
          epicenter(map, f.geometry.coordinates);
        }
      }
      const fixes = plan.steps.flatMap(s => stepFeatures(eqHaz, s)).flatMap(f => map.line(f.geometry, "m-fix", "fixes"));
      requestAnimationFrame(() => requestAnimationFrame(() => fixes.forEach(p => p.classList.add("on"))));
      byType("hospital").forEach(h => map.site(h.geometry.coordinates, "hospital"));
      text.innerHTML = `<p class="eyebrow">Deprem · “olursa” senaryosu</p>
        <h3>${esc(variantName(eqDoc.label))} senaryoda ${sc.magnitude ? `M${esc(NUM1.format(sc.magnitude))} ` : ""}sarsıntı.</h3>
        <p class="muted">Her yolun kapanma olasılığı ayrı hesaplanır. Sonuç ${num(eqDoc.realizations || 0)} farklı sonucun ortalamasıdır.
          Kırmızının koyuluğu kapanma olasılığını gösterir.</p>
        ${kpis(plan, ["Deprem öncesi erişen", "Deprem sonrası (ortalama)", `Bütçe ${num(plan.budget_units)} ile ek erişim`])}
        <h3 class="small">Onarım sırası</h3>${stepList(plan)}
        <p class="muted small">${esc(eqDoc.basis_card?.synthetic_notice || "")}</p>`;
      caption.textContent = `${eqDoc.label} · ${num(plan.threshold_min)} dk`;
      legend(leg, [["#c9302c", "Kapanma olasılığı"], ["#1f7a3a", "Onarılan"], ["#d93a4a", "Hastane", true]]);
    },
    heat() {
      const plan = pickPlan(heatDoc, grid.default_budget, grid.default_threshold_min);
      const chosen = new Set(plan.chosen_ids || plan.steps.map(s => s.intervention_id));
      const maxS = Math.max(...heatGrid.features.map(f => f.properties.heat_priority || 0)) || 1;
      map.clear("cells");
      for (const f of heatGrid.features) {
        const t = (f.properties.heat_priority || 0) / maxS;
        const p = map.polygon(f.geometry, "m-cell", "cells");
        p.setAttribute("fill", `rgba(${Math.round(244 - 30 * t)},${Math.round(170 - 110 * t)},${Math.round(90 - 60 * t)},${(0.08 + 0.5 * t).toFixed(2)})`);
      }
      map.show("cells", true);
      byType("cooling_existing").forEach(f => map.site(f.geometry.coordinates, "cooling", { state: "existing" }));
      byType("cooling_candidate").forEach(f => map.site(f.geometry.coordinates, "cooling", { state: chosen.has(f.properties.facility_id) ? "chosen" : "" }));
      text.innerHTML = `<p class="eyebrow">Sıcak hava</p>
        <h3>Serinleme merkezine yürüyerek kim ulaşıyor?</h3>
        <p class="muted">${num(plan.threshold_min)} dakikalık yürüme mesafesi. Turuncu tonlar ısı önceliğidir (sıcaklık değil): sıcak,
          yeşili az ve kalabalık hücreler daha koyu.</p>
        ${kpis(plan, ["Bugün erişen", "", `Bütçe ${num(plan.budget_units)} ile ek erişim`])}
        <h3 class="small">Açılacak merkezler</h3>${stepList(plan)}
        <p class="muted small">${esc(heatDoc.weighted_note || "")}</p>`;
      caption.textContent = `Sıcak hava · ${num(plan.threshold_min)} dk yürüme`;
      legend(leg, [["#16857a", "Mevcut veya önerilen", true], ["hollow:#16857a", "Diğer aday", true], ["rgba(214,80,40,.5)", "Isı önceliği"]]);
    },
    drought() {
      const plan = pickPlan(drDoc, grid.default_budget, grid.default_threshold_min);
      const chosen = new Set(plan.chosen_ids || plan.steps.map(s => s.intervention_id));
      map.show("cells", false);
      byType("water_point_existing").forEach(f => map.site(f.geometry.coordinates, "water", { state: "existing" }));
      byType("water_point_candidate").forEach(f => map.site(f.geometry.coordinates, "water", { state: chosen.has(f.properties.facility_id) ? "chosen" : "" }));
      for (const r of base.reservoirs) {
        const [x, y] = map.P(r.coords);
        el("ellipse", { cx: x, cy: y, rx: 26, ry: 16, fill: "#9cc3e4" }, map.layers.hazard);
        const right = x > map.W * 0.85;
        const t = el("text", { x: right ? x + 26 : x, y: y + 34, "text-anchor": right ? "end" : "middle", class: "m-label" }, map.layers.hazard);
        t.textContent = r.name;
      }
      const alarm = drFc.alarm_status || {};
      text.innerHTML = `<p class="eyebrow">Kuraklık ve su</p>
        <h3>${esc(alarm.label || "Baraj doluluğu")}</h3>
        <p class="muted">${esc(alarm.text || "")}</p>
        ${spark(drFc)}
        <p class="muted small">${esc(drFc.alarm_levels_note || "")} Tahmin su kesintisi tarihi değildir.</p>
        ${kpis(plan, ["Su noktasına yürüyerek erişen", "", `Bütçe ${num(plan.budget_units)} ile ek erişim`])}
        <h3 class="small">Açılacak su noktaları</h3>${stepList(plan)}`;
      caption.textContent = `Kuraklık · ${num(plan.threshold_min)} dk yürüme`;
      legend(leg, [["#2f7fc1", "Mevcut veya önerilen", true], ["hollow:#2f7fc1", "Diğer aday", true], ["#9cc3e4", "Baraj", true]]);
    },
  };

  const tabs = [...document.querySelectorAll("#hazard-tabs button")];
  const pick = name => {
    tabs.forEach(t => t.setAttribute("aria-selected", String(t.dataset.hazard === name)));
    map.clear("hazard", "fixes", "sites", "focus");
    text.style.animation = "none"; void text.offsetWidth; text.style.animation = "";
    views[name]();
  };
  tabs.forEach(t => t.addEventListener("click", () => pick(t.dataset.hazard)));
  pick("earthquake");
}

function epicenter(map, coords) {
  const [x, y] = map.P(coords);
  const g = el("g", { transform: `translate(${x},${y})` }, map.layers.hazard);
  const inner = el("g", { class: "m-epi" }, g);
  for (const r of [1, 2, 3]) el("circle", { r: 14 * r, class: `ring ring${r}` }, inner);
  el("circle", { r: 4.5, fill: "#c9302c" }, inner);
}

function spark(fc) {
  const f = fc.fill_forecast;
  if (!f || !f.point || !f.point.length) return "";
  const lo = f.quantiles?.["0.1"] || f.point, hi = f.quantiles?.["0.9"] || f.point;
  const thr = fc.alarm_status?.threshold_pct;
  const vals = [...lo, ...hi, fc.current_fill_pct, thr].filter(v => typeof v === "number");
  const minV = Math.floor(Math.min(...vals) - 3), maxV = Math.ceil(Math.max(...vals) + 3);
  const W = 520, H = 150, L = 34, R = 8, T = 10, B = 22;
  const n = f.point.length;
  const X = i => L + (W - L - R) * (i + 1) / n, Y = v => T + (H - T - B) * (1 - (v - minV) / (maxV - minV));
  const band = lo.map((v, i) => `${X(i)},${Y(hi[i])}`).join(" ") + " " + lo.map((v, i) => `${X(n - 1 - i)},${Y(lo[n - 1 - i])}`).join(" ");
  const pt = [`${L},${Y(fc.current_fill_pct)}`, ...f.point.map((v, i) => `${X(i)},${Y(v)}`)].join(" ");
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" role="img" aria-label="Baraj doluluk tahmini">
    <polygon points="${band}" fill="rgba(74,143,201,.18)"/>
    ${typeof thr === "number" ? `<line x1="${L}" x2="${W - R}" y1="${Y(thr)}" y2="${Y(thr)}" stroke="#c9302c" stroke-dasharray="4 4"/>
      <text x="${W - R}" y="${Y(thr) - 5}" text-anchor="end">alarm eşiği %${num(thr)}</text>` : ""}
    <polyline points="${pt}" fill="none" stroke="#2f7fc1" stroke-width="2.5" stroke-linejoin="round"/>
    <circle cx="${L}" cy="${Y(fc.current_fill_pct)}" r="4" fill="#2f7fc1"/>
    <text x="${L}" y="${H - 6}">${esc(fc.current_month || "")}</text>
    <text x="${W - R}" y="${H - 6}" text-anchor="end">${esc(f.dates[n - 1])}</text>
    <text x="2" y="${Y(maxV - 3) + 4}">%${num(maxV - 3)}</text>
    <text x="2" y="${Y(minV + 3) + 4}">%${num(minV + 3)}</text>
  </svg>`;
}

// ---------- 5 · the same story on real maps (map + 3D before/after) ----------
function epicenterNote(hazard, coreBounds) {
  const epi = hazard.features.find(f => f.properties.layer === "epicenter");
  if (!epi) return "";
  const [c0, c1, c2, c3] = coreBounds, [lon, lat] = epi.geometry.coordinates;
  if (lon >= c0 && lon <= c2 && lat >= c1 && lat <= c3) return "";
  const clon = (c0 + c2) / 2, clat = (c1 + c3) / 2, kx = Math.cos(clat * Math.PI / 180);
  const km = Math.hypot((lon - clon) * 111.32 * kx, (lat - clat) * 110.57);
  const ang = Math.atan2(lat - clat, (lon - clon) * kx) * 180 / Math.PI;
  const dir = ["doğusunda", "kuzeydoğusunda", "kuzeyinde", "kuzeybatısında", "batısında", "güneybatısında", "güneyinde", "güneydoğusunda"][((Math.round(ang / 45) % 8) + 8) % 8];
  return `Deprem merkezi haritanın yaklaşık ${num(km)} km ${dir}.`;
}

async function realCities(base, mode = "real") {
  const idx = await getJSON("evidence/index.json");
  const ev = (await Promise.all(idx.cities.map(c => getJSON(c.file).catch(() => null)))).filter(Boolean);
  const HAZ = { sel: "flood", deprem: "earthquake" };
  const atlas = await getJSON("atlasova/city.json");
  const atlasEntry = { city_id: "atlasova", hazard: "flood", case_id: atlas.default_cases.flood, name: "Atlasova", tag: "Sel · sentetik", evidence: null };
  const entries = mode === "atlasova" ? [atlasEntry] : ev.filter(e => e.app_link && HAZ[e.app_link.tab] && e.module_status === "READY").map(e => ({
      city_id: e.app_link.city_id, hazard: HAZ[e.app_link.tab], case_id: e.app_link.case_id,
      name: e.name.split("·")[0].trim(), tag: e.hazard === "flood" ? "Sel" : "Deprem", evidence: e,
    }));
  $("#real-cities").hidden = entries.length < 2;
  const state = { i: 0, stage: "before", view: "map", data: null };
  const frame = $("#real-frame"), canvas = $("#real-3d");
  const stageNames = { before: "Olaydan önce", event: "Olaydan sonra", plan: "Plan sonrası" };
  let map = null, scene = null, token = 0, onScreen = false;

  $("#real-cities").innerHTML = entries.map((e, i) =>
    `<button type="button" role="radio" aria-checked="${i === 0}" data-i="${i}">${esc(e.name)} <small>${esc(e.tag)}</small></button>`).join("");
  $("#real-cities").onclick = e => { const b = e.target.closest("button"); if (b) select(Number(b.dataset.i)); };
  $("#real-stage").onclick = e => { const b = e.target.closest("button"); if (b) setStage(b.dataset.v); };
  $("#real-view").onclick = e => { const b = e.target.closest("button"); if (b) setView(b.dataset.v); };

  async function load(entry) {
    const c = entry.city_id, root = `${c}/scenarios/${entry.hazard}/${entry.case_id}`;
    const [city, pop, core, fac, plans, hazard] = await Promise.all([
      getJSON(`${c}/city.json`), getJSON(`${c}/layers/population_grid.geojson`), getJSON(`${c}/layers/core.geojson`),
      getJSON(`${c}/layers/facilities.geojson`), getJSON(`${root}/plans.json`), getJSON(`${root}/hazard.geojson`)]);
    const roads = c === "atlasova"
      ? { features: base.roads.map(r => ({ properties: { highway: r.class === "arterial" ? "primary" : "secondary" }, geometry: { type: "LineString", coordinates: r.coords } })) }
      : await getJSON(`${c}/layers/roads_major.geojson`);
    const plan = pickPlan(plans, city.plan_grid.default_budget, city.plan_grid.default_threshold_min);
    return { entry, city, pop, core, fac, plans, hazard, roads, plan };
  }

  async function select(i) {
    state.i = i;
    const my = ++token;
    [...$("#real-cities").children].forEach((b, k) => b.setAttribute("aria-checked", String(k === i)));
    frame.classList.add("loading");
    const d = await load(entries[i]);
    if (my !== token) return;
    state.data = d;
    frame.classList.remove("loading");
    const bounds = bboxOf(d.core.features.map(f => f.geometry));
    map = makeMap($("#real-svg"), bounds);
    if (d.entry.city_id === "atlasova") drawAtlasovaBase(map, base, { labels: false }); else drawRealBase(map, d.roads, d.pop, d.core);
    drawHazard(d);
    scene = make3D(canvas, d, bounds);
    scene.visible(onScreen);
    renderText(d, bounds);
    setStage("before");
    setView(state.view);
  }

  function drawHazard(d) {
    const { hazard, plan, fac } = d;
    for (const f of hazard.features) {
      if (f.properties.layer === "flood_extent") map.polygon(f.geometry, "m-flood", "flood");
      else if (f.properties.status === "closed") map.line(f.geometry, "m-closed", "hazard");
      else if (f.properties.status === "slow") map.line(f.geometry, "m-slow", "hazard");
      else if (f.properties.layer === "segment") {
        const p = Number(f.properties.closure_probability) || 0;
        if (p >= 0.05) for (const path of map.line(f.geometry, "m-risk", "hazard")) path.style.opacity = (0.15 + 0.85 * p).toFixed(2);
      } else if (f.properties.layer === "epicenter") {
        const [x, y] = map.P(f.geometry.coordinates);
        if (x >= 0 && x <= map.W && y >= 0 && y <= map.H) epicenter(map, f.geometry.coordinates);
      }
    }
    for (const s of plan.steps) for (const f of stepFeatures(hazard, s)) map.line(f.geometry, "m-fix", "fixes");
    const disabled = new Set(plan.disabled_facility_ids || []);
    for (const h of fac.features.filter(f => f.properties.type === "hospital")) {
      map.site(h.geometry.coordinates, "hospital", { label: h.properties.name || null, state: disabled.has(h.properties.facility_id) ? "will-off" : "" });
    }
  }

  function renderText(d, bounds) {
    const { entry, plan, plans, hazard } = d;
    const e = entry.evidence;
    const mag = plans.scenario?.magnitude;
    const label = plans.label || plans.scenario?.label || (mag ? `M${NUM1.format(mag)} senaryosu` : "");
    const gain = plan.after.accessible_pop_est - plan.disrupted.accessible_pop_est;
    const svc = plans.service_type === "hospital" ? "hastaneye" : "hizmete";
    const claim = e ? e.result_or_gap?.claim_limit : (d.city.limitations || [])[1];
    const disabledN = (plan.disabled_facility_ids || []).length;
    $("#real-text").innerHTML = `
      <p class="eyebrow">${esc(entry.tag)}${label ? ` · ${esc(label)}` : ""}</p>
      <h3>${esc(e ? e.question : "Sel sonrası hangi yollar önce onarılır?")}</h3>
      <div class="kpis kpis-real">
        <div class="kpi" data-stage="before"><span>Olaydan önce ${num(plan.threshold_min)} dk içinde ${svc} ulaşan</span><b>${num(plan.before.accessible_pop_est)}</b></div>
        <div class="kpi loss" data-stage="event"><span>Olaydan sonra ulaşamayan</span><b>${num(plan.before.accessible_pop_est - plan.disrupted.accessible_pop_est)}</b></div>
        <div class="kpi gain" data-stage="plan"><span>Bütçe ${num(plan.budget_units)} ile yeniden ulaşan</span><b>+${num(gain)}</b></div>
      </div>
      ${disabledN ? `<p class="muted small">Senaryoda ${num(disabledN)} hastane, taşkın alanında kaldığı için varsayım gereği hizmet dışı.</p>` : ""}
      <h3 class="small">İlk onarımlar <span class="muted">· tıklayınca harita yakınlaşır</span></h3>
      <ol class="real-steps">${plan.steps.slice(0, 5).map(s => `<li tabindex="0" data-id="${esc(s.intervention_id)}">${esc(stepName(s))} <span class="muted">· +${num(s.gain_pop_est)}</span></li>`).join("") || "<li>Bu bütçeyle onarım yok.</li>"}</ol>
      <p class="muted small">${esc(epicenterNote(hazard, bounds))} ${esc(claim || "")}</p>
      ${e && e.app_link ? `<a class="more" href="${esc(panelUrl({ city: e.app_link.city_id, case: e.app_link.case_id }) + "#" + e.app_link.tab)}">Panelde ayrıntıyı aç</a>` : ""}`;
    $("#real-text").querySelectorAll(".real-steps li[data-id]").forEach(li => {
      const go = () => {
        const step = plan.steps.find(s => s.intervention_id === li.dataset.id);
        const feats = step ? stepFeatures(hazard, step) : [];
        if (!feats.length) return;
        if (state.view !== "map") setView("map");
        if (state.stage !== "plan") setStage("plan");
        map.clear("focus");
        for (const f of feats) map.line(f.geometry, "m-focus on", "focus");
        map.fit(feats.map(f => f.geometry), 0.06);
      };
      li.addEventListener("click", go);
      li.addEventListener("keydown", ev2 => { if (ev2.key === "Enter" || ev2.key === " ") { ev2.preventDefault(); go(); } });
    });
  }

  function setStage(stage) {
    state.stage = stage;
    [...$("#real-stage").children].forEach(b => b.setAttribute("aria-checked", String(b.dataset.v === stage)));
    if (map) {
      map.show("flood", stage !== "before"); map.show("hazard", stage !== "before"); map.show("fixes", stage === "plan");
      map.layers.fixes.querySelectorAll(".m-fix").forEach(p => p.classList.toggle("on", stage === "plan"));
      map.svg.classList.toggle("after", stage !== "before");
      if (stage !== "plan") map.clear("focus");
    }
    const shown = { before: ["before"], event: ["before", "event"], plan: ["before", "event", "plan"] }[stage];
    document.querySelectorAll("#real-text .kpi").forEach(k => k.classList.toggle("dim", !shown.includes(k.dataset.stage)));
    $("#real-caption").textContent = `${state.data?.city.name || ""} · ${stageNames[stage]}`;
    const isFlood = state.data?.entry.hazard === "flood";
    legend($("#real-legend"), (stage === "before" ? [] :
      (isFlood ? [["rgba(74,143,201,.45)", "Taşkın alanı"], ["#c9302c", "Kapalı yol"]] : [["#c9302c", "Kapanma olasılığı"]]))
      .concat(stage === "plan" ? [["#1f7a3a", "Onarılan yol"]] : []).concat([["#d93a4a", "Hastane", true]]));
    if (scene) scene.setStage(stage);
  }
  function setView(v) {
    state.view = v;
    [...$("#real-view").children].forEach(b => b.setAttribute("aria-checked", String(b.dataset.v === v)));
    frame.classList.toggle("show-3d", v === "3d");
    $("#real-3d-note").hidden = v !== "3d";
    if (scene) scene.active(v === "3d");
  }

  new IntersectionObserver(es => es.forEach(e => { onScreen = e.isIntersecting; if (scene) scene.visible(onScreen); })).observe(frame);
  await select(0);
}

// ---------- schematic 3D scene (canvas, no library) ----------
// Column height = population estimate of the grid cell. Water level and shaking are illustrative,
// not modelled flood depth or building damage.
function make3D(canvas, d, bounds) {
  const ctx = canvas.getContext("2d");
  const [minx, miny, maxx, maxy] = bounds;
  const lat0 = (miny + maxy) / 2, kx = Math.cos(lat0 * Math.PI / 180) * 111320, ky = 110540;
  const cx = (minx + maxx) / 2, cy = (miny + maxy) / 2;
  const span = Math.max((maxx - minx) * kx, (maxy - miny) * ky);
  const toM = ([x, y]) => [(x - cx) * kx / span, (y - cy) * ky / span];
  const isFlood = d.entry.hazard === "flood";
  const floodRings = d.hazard.features.filter(f => f.properties.layer === "flood_extent").flatMap(f => rings(f.geometry));
  const maxPop = Math.max(1, ...d.pop.features.map(f => f.properties.pop_est || 0));
  const cells = d.pop.features.map(f => {
    const r = rings(f.geometry)[0];
    if (!r) return null;
    const pts = r.slice(0, -1).map(toM);
    const ccx = r.slice(0, -1).reduce((s, c) => s + c[0], 0) / (r.length - 1), ccy = r.slice(0, -1).reduce((s, c) => s + c[1], 0) / (r.length - 1);
    const h = 0.008 + 0.16 * Math.sqrt((f.properties.pop_est || 0) / maxPop);
    const wet = isFlood && floodRings.some(fr => inRing([ccx, ccy], fr));
    return { pts, h, wet, c: toM([ccx, ccy]), seed: (ccx * 9301 + ccy * 49297) % 6.28 };
  }).filter(c => c && c.pts.every(([x, y]) => Math.abs(x) < 0.62 && Math.abs(y) < 0.62));
  const roadLines = d.roads.features.flatMap(f => lines(f.geometry).map(l => l.map(toM)));
  const bad = d.hazard.features.filter(f => f.properties.status === "closed" || (Number(f.properties.closure_probability) || 0) >= 0.3)
    .flatMap(f => lines(f.geometry).map(l => ({ l: l.map(toM), p: f.properties.status === "closed" ? 1 : Number(f.properties.closure_probability) })));
  const fixIds = new Set(d.plan.steps.map(s => s.intervention_id));
  const fixes = d.hazard.features.filter(f => fixIds.has(f.properties.intervention_id) || fixIds.has(f.id)).flatMap(f => lines(f.geometry).map(l => l.map(toM)));
  const disabled = new Set(d.plan.disabled_facility_ids || []);
  const hosp = d.fac.features.filter(f => f.properties.type === "hospital").map(f => ({ p: toM(f.geometry.coordinates), off: disabled.has(f.properties.facility_id) }))
    .filter(h => Math.abs(h.p[0]) < 0.6 && Math.abs(h.p[1]) < 0.6);
  const epi = d.hazard.features.find(f => f.properties.layer === "epicenter");
  const epiM = epi ? toM(epi.geometry.coordinates) : null;
  const epiInside = epiM && Math.abs(epiM[0]) < 0.6 && Math.abs(epiM[1]) < 0.6;

  const st = { yaw: -0.55, pitch: 0.62, water: 0, eventT: 0, plan: 0, stage: "before", on: false, seen: false, raf: 0, drag: null, auto: !REDUCED, shakeAt: 0, t0: performance.now() };
  const targets = { water: 0, eventT: 0, plan: 0 };
  let W = 0, H = 0, S = 1;
  function size() {
    const r = canvas.getBoundingClientRect(), dpr = Math.min(2, window.devicePixelRatio || 1);
    if (!r.width) return;
    W = r.width; H = r.height;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    S = Math.min(W, H * 1.2) * 0.64;
  }
  const ro = new ResizeObserver(() => { size(); draw(); });
  ro.observe(canvas);

  function proj(x, y, z, shake = 0) {
    const c = Math.cos(st.yaw), s = Math.sin(st.yaw);
    const xr = x * c - y * s, yr = x * s + y * c;
    return [W / 2 + xr * S + shake, H * 0.6 - yr * S * Math.sin(st.pitch) - z * S * Math.cos(st.pitch), yr];
  }
  function poly(points, fill, stroke) {
    ctx.beginPath();
    points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.closePath();
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 0.5; ctx.stroke(); }
  }
  // Ground layers are painted once, top-down, into textures; each frame maps them onto the tilted ground plane.
  const TEX = 1400, EXT = 0.6, kt = 2 * EXT / TEX;
  function texture(paint) {
    const cv = document.createElement("canvas");
    cv.width = cv.height = TEX;
    const c = cv.getContext("2d");
    c.lineCap = "round"; c.lineJoin = "round";
    const T = ([x, y]) => [(x + EXT) / kt, (EXT - y) / kt];
    const path = (pts, close) => { c.beginPath(); pts.forEach((p, i) => { const [u, v] = T(p); i ? c.lineTo(u, v) : c.moveTo(u, v); }); if (close) c.closePath(); };
    paint(c, path);
    return cv;
  }
  const tex = {
    base: texture((c, path) => {
      c.fillStyle = "#ece7dc"; path([[-0.58, -0.58], [0.58, -0.58], [0.58, 0.58], [-0.58, 0.58]], true); c.fill();
      c.strokeStyle = "#ffffff"; c.lineWidth = 2.2;
      for (const l of roadLines) { path(l); c.stroke(); }
    }),
    event: texture((c, path) => {
      if (isFlood) { c.fillStyle = "rgba(95,159,214,0.55)"; for (const r of floodRings) { path(r.map(toM), true); c.fill(); } }
      for (const b of bad) { c.strokeStyle = `rgba(201,48,44,${(0.2 + 0.8 * b.p).toFixed(2)})`; c.lineWidth = 3.2; path(b.l); c.stroke(); }
    }),
    fix: texture((c, path) => { c.strokeStyle = "#1f7a3a"; c.lineWidth = 7; for (const l of fixes) { path(l); c.stroke(); } }),
  };
  function ground(img, alpha) {
    if (alpha <= 0.01) return;
    const dpr = canvas.width / W, co = Math.cos(st.yaw), si = Math.sin(st.yaw), sp = Math.sin(st.pitch) * S;
    const a = S * co * kt, b = -sp * si * kt, c2 = S * si * kt, d = sp * co * kt;
    const e = W / 2 + S * (co * -EXT - si * EXT), f = H * 0.6 - sp * (si * -EXT + co * EXT);
    ctx.save();
    ctx.setTransform(dpr * a, dpr * b, dpr * c2, dpr * d, dpr * e, dpr * f);
    ctx.globalAlpha = alpha;
    ctx.drawImage(img, 0, 0);
    ctx.restore();
  }

  function draw() {
    if (!W || !st.on) return;
    const now = performance.now();
    ctx.clearRect(0, 0, W, H);
    ground(tex.base, 1);
    const ev = st.eventT;
    if (ev > 0) {
      ground(tex.event, ev * (1 - 0.6 * st.plan));
      if (epiInside && !isFlood) {
        const [ex, ey] = proj(epiM[0], epiM[1], 0), phase = ((now - st.t0) / 1800) % 1;
        for (let k = 0; k < 3; k++) {
          const rr = (phase + k / 3) % 1;
          ctx.beginPath(); ctx.ellipse(ex, ey, rr * S * 0.5, rr * S * 0.5 * Math.sin(st.pitch), 0, 0, 2 * Math.PI);
          ctx.strokeStyle = `rgba(201,48,44,${(0.5 * (1 - rr) * ev).toFixed(3)})`; ctx.lineWidth = 1.5; ctx.stroke();
        }
      }
    }
    if (st.plan > 0) ground(tex.fix, st.plan);
    const shakeAmp = !isFlood && st.stage !== "before" ? Math.max(0, 1 - (now - st.shakeAt) / 1600) * 3 : 0;
    const order = cells.map(c => ({ c, depth: proj(c.c[0], c.c[1], 0)[2] })).sort((a, b) => b.depth - a.depth);
    for (const { c } of order) {
      const sh = shakeAmp ? Math.sin(now / 38 + c.seed) * shakeAmp : 0;
      const wl = c.wet ? Math.min(c.h, 0.05) * st.water : 0;
      const top = c.pts.map(([x, y]) => proj(x, y, c.h, sh));
      const bottom = c.pts.map(([x, y]) => proj(x, y, 0, sh));
      for (let i = 0; i < c.pts.length; i++) {
        const j = (i + 1) % c.pts.length;
        const [ax, ay] = c.pts[i], [bx, by] = c.pts[j];
        const mx = (ax + bx) / 2 - c.c[0], my = (ay + by) / 2 - c.c[1];
        if (proj(c.c[0] + mx, c.c[1] + my, 0)[2] > proj(c.c[0], c.c[1], 0)[2]) continue; // back face
        const shade = 0.78 + 0.14 * Math.max(-1, Math.min(1, (mx * Math.cos(st.yaw) - my * Math.sin(st.yaw)) * 400));
        poly([bottom[i], bottom[j], top[j], top[i]], `rgb(${Math.round(222 * shade)},${Math.round(213 * shade)},${Math.round(198 * shade)})`);
        if (wl > 0) poly([bottom[i], bottom[j], proj(bx, by, wl, sh), proj(ax, ay, wl, sh)], "rgba(74,143,201,0.8)");
      }
      const wt = c.wet ? st.water : 0;
      poly(top, `rgb(${Math.round(246 - 82 * wt)},${Math.round(242 - 46 * wt)},${Math.round(234 - 4 * wt)})`, "rgba(0,0,0,0.07)");
    }
    for (const h of hosp) {
      const pin = hosp.length > 20 ? 0.1 : 0.2;
      const [x0, y0] = proj(h.p[0], h.p[1], 0), [x1, y1] = proj(h.p[0], h.p[1], pin);
      const color = h.off && st.stage !== "before" ? "#8e8e93" : "#d93a4a";
      ctx.strokeStyle = color; ctx.lineWidth = 1.4;
      ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
      ctx.fillStyle = color; ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(x1 - 6, y1 - 6, 12, 12, 3); else ctx.rect(x1 - 6, y1 - 6, 12, 12);
      ctx.fill();
      ctx.strokeStyle = "#fff"; ctx.lineWidth = 1.8; ctx.beginPath();
      ctx.moveTo(x1 - 3, y1); ctx.lineTo(x1 + 3, y1); ctx.moveTo(x1, y1 - 3); ctx.lineTo(x1, y1 + 3); ctx.stroke();
    }
  }

  function loop() {
    st.raf = 0;
    if (!st.on || !st.seen) return;
    let moving = false;
    for (const key of Object.keys(targets)) {
      const diff = targets[key] - st[key];
      if (Math.abs(diff) > 0.002) { st[key] += diff * (key === "water" ? 0.03 : 0.07); moving = true; } else st[key] = targets[key];
    }
    if (st.auto && !st.drag) { st.yaw += 0.0015; moving = true; }
    if (!isFlood && st.stage !== "before" && (epiInside || performance.now() - st.shakeAt < 1700)) moving = true;
    draw();
    if (moving) st.raf = requestAnimationFrame(loop);
  }
  const kick = () => { if (!st.raf && st.on && st.seen) st.raf = requestAnimationFrame(loop); };

  canvas.onpointerdown = e => { st.drag = [e.clientX, e.clientY]; canvas.setPointerCapture(e.pointerId); };
  canvas.onpointermove = e => {
    if (!st.drag) return;
    st.yaw += (e.clientX - st.drag[0]) * 0.008;
    st.pitch = Math.min(1.25, Math.max(0.32, st.pitch - (e.clientY - st.drag[1]) * 0.004));
    st.drag = [e.clientX, e.clientY]; st.auto = false; draw(); kick();
  };
  canvas.onpointerup = canvas.onpointercancel = () => { st.drag = null; };

  return {
    setStage(stage) {
      st.stage = stage;
      targets.eventT = stage === "before" ? 0 : 1;
      targets.water = isFlood && stage !== "before" ? 1 : 0;
      targets.plan = stage === "plan" ? 1 : 0;
      if (stage === "event") st.shakeAt = performance.now();
      if (REDUCED) Object.assign(st, targets);
      draw(); kick();
    },
    active(on) { st.on = on; if (on) { size(); draw(); kick(); } },
    visible(on) { st.seen = on; kick(); },
  };
}

// ---------- 6 · evidence ----------
async function evidence() {
  const idx = await getJSON("evidence/index.json");
  const docs = await Promise.all(idx.cities.map(c => getJSON(c.file).catch(() => null)));
  const badge = {
    READY: ["ready", "Analiz hazır"], DEGRADED: ["degraded", "Sınırlı veriyle analiz"],
    SOURCE_ONLY: ["source", "Kaynak kartı"], MISSING: ["source", "Veri eksik"],
  };
  $("#evidence-cards").innerHTML = idx.cities.map((c, i) => {
    const d = docs[i] || {};
    const [cls, txt] = badge[c.module_status] || ["source", c.module_status];
    const link = d.app_link ? `<a href="${esc(panelUrl({ city: d.app_link.city_id, case: d.app_link.case_id }) + "#" + d.app_link.tab)}">Haritayı aç</a>`
      : `<span class="muted">${esc(d.local_data?.freshness_label ? `Veri ${d.local_data.freshness_label}` : "")}</span>`;
    return `<article class="card reveal">
      <span class="hz">${esc(c.hazard_label)}</span>
      <h3>${esc(c.name)}</h3>
      <p class="q">${esc(d.question || "")}</p>
      ${(d.result_or_gap?.metrics || []).slice(0, 2).map(m => `<div class="metric"><b>${esc(m.value)}</b><span>${esc(tidyLabel(m.label))}</span></div>`).join("")
        || `<p class="sum">${esc(d.result_or_gap?.summary || "")}</p>`}
      <div class="meta"><span class="badge ${cls}">${txt}</span>${link}</div>
    </article>`;
  }).join("");
  reveal();
}

// ---------- reveal on scroll ----------
let revealer = null;
function reveal() {
  document.querySelectorAll(".section-head, .limit-grid > div, .closing > *").forEach(n => n.classList.add("reveal"));
  const nodes = document.querySelectorAll(".reveal:not(.in)");
  if (REDUCED || !("IntersectionObserver" in window)) { nodes.forEach(n => n.classList.add("in")); return; }
  revealer = revealer || new IntersectionObserver(es => es.forEach(e => {
    if (e.isIntersecting) { e.target.classList.add("in"); revealer.unobserve(e.target); }
  }), { rootMargin: "0px 0px -8% 0px" });
  nodes.forEach(n => revealer.observe(n));
}

init().catch(err => {
  document.body.insertAdjacentHTML("afterbegin", `<p style="padding:16px;background:#fdf1dc">Sunum verisi yüklenemedi: ${esc(err.message)}.
    Sayfayı <code>python -m http.server -d web</code> ile açın.</p>`);
});

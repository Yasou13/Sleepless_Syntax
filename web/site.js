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
  const defs = el("defs", {}, svg);
  defs.innerHTML = `<pattern id="m-hatch" patternUnits="userSpaceOnUse" width="7" height="7" patternTransform="rotate(45)">
      <rect width="7" height="7" fill="rgba(74,143,201,0.26)"/><line x1="0" y1="0" x2="0" y2="7" stroke="rgba(52,120,186,0.38)" stroke-width="2.4"/></pattern>`;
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
    site(coords, kind, { label = null, state = "", title = null } = {}) {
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
      tip(outer, title || (kind === "hospital" ? `Hastane${label ? ": " + label : ""}` : null));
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
  for (const pass of ["edge", "body", "shine"]) for (const w of base.water) el("path", { d: map.path(w.coords), class: `m-water ${w.kind} ${pass}` }, map.layers.water);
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
  for (const f of core.features) tip(map.polygon(f.geometry, "m-core", "districts"), "Hesap alanı sınırı");
  for (const pass of ["case", "fill"]) {
    for (const f of roads.features) {
      const hw = String(f.properties.highway || "");
      const cls = MAJOR.has(hw) ? "r-major" : "r-minor";
      for (const c of lines(f.geometry)) el("path", { d: map.path(c), class: `m-road m-road-${pass} ${cls}` }, map.layers.roads);
    }
  }
}

// Hover text so a symbol explains itself; works on single nodes or arrays of nodes.
function tip(nodes, text) {
  if (!text) return nodes;
  for (const n of [].concat(nodes)) if (n) { const t = document.createElementNS(NS, "title"); t.textContent = text; n.appendChild(t); }
  return nodes;
}

function legend(target, items) {
  target.innerHTML = items.map(([color, text, dot]) => {
    const [kind, c] = color.includes(":") ? color.split(":") : ["", color];
    const style = kind === "hollow" ? `background:#fff;box-shadow:inset 0 0 0 2px ${c}`
      : kind === "ring" ? `background:transparent;box-shadow:inset 0 0 0 2px ${c}`
        : kind === "dash" ? `background:repeating-linear-gradient(90deg,${c} 0 3px,transparent 3px 6px);height:2px` : `background:${color}`;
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
  if (document.querySelector("[data-fact]")) facts().catch(() => {});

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
// Fills [data-fact] spans on the home and method pages from the crew-shift and satellite-heat outputs.
async function facts() {
  const idx = await getJSON("evidence/index.json");
  const ev = (await Promise.all(idx.cities.map(c => getJSON(c.file).catch(() => null)))).filter(e => e?.app_link);
  const out = {};
  const flood = ev.find(e => e.app_link.tab === "sel" && e.app_link.city_id !== "atlasova");
  if (flood) {
    const p = await getJSON(`${flood.app_link.city_id}/scenarios/flood/${flood.app_link.case_id}/plans.json`);
    const c = p.flood_exposure_analysis?.crew_recovery;
    if (c) Object.assign(out, {
      crew: `${num(c.crew_count)} ekip × ${num(c.shift_hours)} saat`,
      crew_jobs: `${num(c.work_package_count)} iş`,
      crew_saving: `${num(c.reduced_travel_time_person_minutes_est)} kişi-dakika`,
      crew_city: flood.name.split("·")[0].trim(),
    });
  }
  const heat = ev.find(e => e.app_link.tab === "sicak");
  if (heat) {
    const city = await getJSON(`${heat.app_link.city_id}/city.json`);
    const m = city.urban_heat_grid_meta || {}, sm = m.summary || {};
    Object.assign(out, {
      heat_city: heat.name.split("·")[0].trim(),
      heat_sensor: (m.sensor || "uydu").split(" (")[0].replace(" OLI/TIRS", ""),
      heat_range: `${NUM1.format(sm.lst_min_c)}–${NUM1.format(sm.lst_max_c)} °C`,
    });
  }
  document.querySelectorAll("[data-fact]").forEach(n => { if (out[n.dataset.fact]) n.textContent = out[n.dataset.fact]; });
}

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
    districts: () => { states.city(); legend(leg, [["#9cc3e4", "Nehir ve kanal"], ["#e3d9c6", "Semt (renk semti ayırır)"]]); },
    hospitals: () => { set({ flood: 0, hazard: 0, fixes: 0, labels: 1 }); hospitalNodes.forEach(n => n.classList.remove("hidden"));
      caption.textContent = `Afet öncesi · ${num(plan.threshold_min)} dk araçla hastane`; legend(leg, [["#d93a4a", "Hastane", true]]); map.home(); },
    flood: () => { set({ flood: 1, hazard: 1, labels: 0 }); hospitalNodes.forEach(n => n.classList.remove("hidden"));
      caption.textContent = `${doc.label} · senaryo`; legend(leg, [["rgba(74,143,201,.45)", "Su basmış alan"], ["#c9302c", "Kapalı yol"], ["#d93a4a", "Hastane", true]]); map.home(); },
    bottleneck: () => { states.flood(); focus(true); if (pairFeatures.length) map.fit(pairFeatures.map(f => f.geometry), 0.38); },
    plan: () => { states.flood(); fixes.forEach(f => f.classList.add("on")); set({ fixes: 1 });
      caption.textContent = `Plan · bütçe ${num(plan.budget_units)} birim`; legend(leg, [["#c9302c", "Kapalı yol"], ["#1f7a3a", "Plan bu yolu açıyor"], ["#d93a4a", "Hastane", true]]); },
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
    for (const f of closed) if (!chosen.has(f.id)) tip(map.line(f.geometry, "m-closed", "hazard"), "Kapalı yol: bu bütçeyle açılmıyor");
    const fixes = closed.filter(f => chosen.has(f.id)).flatMap(f => tip(map.line(f.geometry, "m-fix", "fixes"), "Onarılan yol: plan bu yolu açıyor"));
    requestAnimationFrame(() => requestAnimationFrame(() => fixes.forEach(p => p.classList.add("on"))));
    const disabled = new Set(plan.disabled_facility_ids || []);
    for (const h of hospitals) { const off = disabled.has(h.properties.facility_id); map.site(h.geometry.coordinates, "hospital", { state: off ? "disabled" : "", title: `Hastane: ${h.properties.name}${off ? " · bu senaryoda hizmet dışı varsayılır" : ""}` }); }

    list.querySelectorAll("li[data-id]").forEach(li => {
      const f = featureById(hazard, li.dataset.id);
      const go = () => { map.clear("focus"); if (f) map.line(f.geometry, "m-focus on", "focus"); };
      li.addEventListener("mouseenter", go); li.addEventListener("focus", go);
      li.addEventListener("click", () => { go(); if (f) map.fit([f.geometry], 0.3); });
    });

    $("#lab-caption").textContent = `${doc.label} · ${num(threshold)} dk · bütçe ${num(plan.budget_units)}`;
    legend($("#lab-legend"), [["#c9302c", "Kapalı yol"], ["#1f7a3a", "Plan bu yolu açıyor"], ["#d93a4a", "Hastane", true]]
      .concat(disabled.size ? [["#9a9a9f", "Hizmet dışı hastane (varsayım)", true]] : []));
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
      byType("hospital").forEach(h => map.site(h.geometry.coordinates, "hospital", { title: `Hastane: ${h.properties.name}` }));
      text.innerHTML = `<p class="eyebrow">Deprem · “olursa” senaryosu</p>
        <h3>${esc(variantName(eqDoc.label))} senaryoda ${sc.magnitude ? `M${esc(NUM1.format(sc.magnitude))} ` : ""}sarsıntı.</h3>
        <p class="muted">Her yolun kapanma olasılığı ayrı hesaplanır. Sonuç ${num(eqDoc.realizations || 0)} farklı sonucun ortalamasıdır.
          Kırmızının koyuluğu kapanma olasılığını gösterir.</p>
        ${kpis(plan, ["Deprem öncesi erişen", "Deprem sonrası (ortalama)", `Bütçe ${num(plan.budget_units)} ile ek erişim`])}
        <h3 class="small">Onarım sırası</h3>${stepList(plan)}
        <p class="muted small">${esc(eqDoc.basis_card?.synthetic_notice || "")}</p>`;
      caption.textContent = `${eqDoc.label} · ${num(plan.threshold_min)} dk`;
      legend(leg, [["#c9302c", "Kapanma olasılığı (koyu = yüksek)"], ["ring:#c9302c", "Senaryo merkez üssü", true], ["#1f7a3a", "Plan bu yolu açıyor"], ["#d93a4a", "Hastane", true]]);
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
      byType("cooling_existing").forEach(f => map.site(f.geometry.coordinates, "cooling", { state: "existing", title: "Mevcut serinleme merkezi" }));
      byType("cooling_candidate").forEach(f => { const c = chosen.has(f.properties.facility_id); map.site(f.geometry.coordinates, "cooling", { state: c ? "chosen" : "", title: c ? "Plan bu noktayı açıyor" : "Aday nokta: bu bütçeyle açılmıyor" }); });
      text.innerHTML = `<p class="eyebrow">Sıcak hava</p>
        <h3>Serinleme merkezine yürüyerek kim ulaşıyor?</h3>
        <p class="muted">${num(plan.threshold_min)} dakikalık yürüme mesafesi. Turuncu tonlar ısı önceliğidir (sıcaklık değil): sıcak,
          yeşili az ve kalabalık hücreler daha koyu.</p>
        ${kpis(plan, ["Bugün erişen", "", `Bütçe ${num(plan.budget_units)} ile ek erişim`])}
        <h3 class="small">Açılacak merkezler</h3>${stepList(plan)}
        <p class="muted small">${esc(heatDoc.weighted_note || "")}</p>`;
      caption.textContent = `Sıcak hava · ${num(plan.threshold_min)} dk yürüme`;
      legend(leg, [["#16857a", "Mevcut ya da planla açılan merkez", true], ["hollow:#16857a", "Aday, açılmıyor", true], ["rgba(214,80,40,.5)", "Isı önceliği (koyu = önce)"]]);
    },
    drought() {
      const plan = pickPlan(drDoc, grid.default_budget, grid.default_threshold_min);
      const chosen = new Set(plan.chosen_ids || plan.steps.map(s => s.intervention_id));
      map.show("cells", false);
      byType("water_point_existing").forEach(f => map.site(f.geometry.coordinates, "water", { state: "existing", title: "Mevcut su noktası" }));
      byType("water_point_candidate").forEach(f => { const c = chosen.has(f.properties.facility_id); map.site(f.geometry.coordinates, "water", { state: c ? "chosen" : "", title: c ? "Plan bu su noktasını açıyor" : "Aday su noktası: bu bütçeyle açılmıyor" }); });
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
      legend(leg, [["#2f7fc1", "Mevcut ya da planla açılan su noktası", true], ["hollow:#2f7fc1", "Aday, açılmıyor", true], ["#9cc3e4", "Baraj", true]]);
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
  tip(g, "Senaryo deprem merkez üssü (varsayım, tahmin değil)");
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

const HAZ_TABS = { sel: "flood", deprem: "earthquake", sicak: "heat" };
const HAZ_TAG = { flood: "Sel", earthquake: "Deprem", heat: "Sıcak hava" };
// Plain-language headline per hazard; the evidence card's own question stays underneath.
const HAZ_HEADLINE = {
  flood: "Sel yolları kestiğinde hastaneye ulaşımı hangi onarım en çabuk geri getirir?",
  earthquake: "Deprem yolları kapatırsa hastaneye ulaşım için önce hangi yol açılmalı?",
  heat: "Sıcak günde gölgeli bir yere yürüyerek kim ulaşabiliyor, kim ulaşamıyor?",
};
const STAGES = {
  flood: { before: "Önce", event: "Sel sonrası", plan: "Onarım sonrası" },
  earthquake: { before: "Önce", event: "Deprem sonrası", plan: "Onarım sonrası" },
  heat: { before: "Yüzey sıcaklığı", event: "Öncelik", plan: "Yeni noktalar" },
};
const caseName = (id, plans) => plans?.label
  || (plans?.scenario?.magnitude ? `M${NUM1.format(plans.scenario.magnitude)}${plans.scenario.source ? "" : ""}` : "")
  || id;
function shortCase(id, label) {
  if (label) { const [head, rest] = label.split("·").map(t => t.trim()); return head.length < 4 && rest ? cap(rest) : head; }
  const m = /_m(\d)(\d)_?(.*)$/.exec(id);
  if (!m) return id;
  const TR = { dogu: "doğu", bati: "batı", guney: "güney", fayi: "fayı", senaryosu: "senaryosu" };
  const rest = m[3].replace(/_/g, " ").replace(/[a-z]+/g, w => TR[w] || w).trim();
  return `M${m[1]},${m[2]} ${rest ? cap(rest) : ""}`.trim();
}
const DAMAGE_TR = { "Possibly damaged": "muhtemel hasarlı", Damaged: "hasarlı", Destroyed: "yıkılmış" };

function heatNote(city, registry = false) {
  const m = city.urban_heat_grid_meta || {};
  const day = m.scene_date ? new Date(m.scene_date).toLocaleDateString("tr-TR", { day: "numeric", month: "long", year: "numeric" }) : "";
  return `Isı: ${m.sensor ? m.sensor.split(" (")[0].replace(" OLI/TIRS", "") : "uydu"}, ${day} geçişi (gözlem). Bu yüzey sıcaklığıdır, hava sıcaklığı değildir. `
    + "Öncelik skoru sıcaklık, yeşil alan ve nüfusu varsayımsal ağırlıklarla birleştirir (senaryo). "
    + (registry ? "Belediye kaynaklı resmî tesisler kullanılabilir varsayılır; kapasite ve fiilî açıklık bilinmiyor." : "Serinleme noktaları OpenStreetMap'teki park ve meydan proxy'leridir.");
}

async function realCities(base, mode = "real") {
  const idx = await getJSON("evidence/index.json");
  const ev = (await Promise.all(idx.cities.map(c => getJSON(c.file).catch(() => null)))).filter(Boolean);
  const atlas = await getJSON("atlasova/city.json");
  const atlasEntry = { city_id: "atlasova", hazard: "flood", case_id: atlas.default_cases.flood, name: "Atlasova", tag: "Sel · sentetik", evidence: null };
  const entries = mode === "atlasova" ? [atlasEntry] : ev
    .filter(e => e.app_link && HAZ_TABS[e.app_link.tab] && e.module_status !== "MISSING" && e.module_status !== "SOURCE_ONLY")
    .map(e => ({ city_id: e.app_link.city_id, hazard: HAZ_TABS[e.app_link.tab], case_id: e.app_link.case_id,
      name: e.name.split("·")[0].trim(), tag: HAZ_TAG[HAZ_TABS[e.app_link.tab]], evidence: e }));
  $("#real-cities").hidden = entries.length < 2;
  const state = { i: 0, caseId: null, budget: null, threshold: null, stage: "before", view: "map", data: null, simT: null };
  const frame = $("#real-frame"), canvas = $("#real-3d");
  let map = null, scene = null, token = 0, onScreen = false, simTimer = 0;

  $("#real-cities").innerHTML = entries.map((e, i) =>
    `<button type="button" role="radio" aria-checked="${i === 0}" data-i="${i}">${esc(e.name)} <small>${esc(e.tag)}</small></button>`).join("");
  $("#real-cities").onclick = e => { const b = e.target.closest("button"); if (b) select(Number(b.dataset.i)); };
  $("#real-stage").onclick = e => { const b = e.target.closest("button"); if (b) setStage(b.dataset.v); };
  $("#real-view").onclick = e => { const b = e.target.closest("button"); if (b) setView(b.dataset.v); };

  async function loadCase(entry, caseId) {
    const c = entry.city_id, root = `${c}/scenarios/${entry.hazard}/${caseId}`;
    const [plans, hazard] = await Promise.all([getJSON(`${root}/plans.json`),
      entry.hazard === "heat" ? Promise.resolve({ features: [] }) : getJSON(`${root}/hazard.geojson`)]);
    const registry = entry.hazard === "heat" && caseId === "registry";
    const heatFacilities = entry.hazard === "heat" ? await getJSON(`${c}/${registry ? "scenarios/heat/registry/facilities.geojson" : "layers/facilities.geojson"}`) : null;
    if(registry) heatFacilities.features=heatFacilities.features.filter(f=>f.properties.facility_role!=="osm_proxy");
    return { plans, hazard, registry, ...(heatFacilities ? {fac:heatFacilities}: {}) };
  }
  async function load(entry) {
    const c = entry.city_id;
    const [city, pop, core, fac] = await Promise.all([
      getJSON(`${c}/city.json`), getJSON(`${c}/layers/population_grid.geojson`), getJSON(`${c}/layers/core.geojson`),
      getJSON(`${c}/layers/facilities.geojson`)]);
    const roads = c === "atlasova"
      ? { features: base.roads.map(r => ({ properties: { highway: r.class === "arterial" ? "primary" : "secondary" }, geometry: { type: "LineString", coordinates: r.coords } })) }
      : await getJSON(`${c}/layers/roads_major.geojson`);
    const heatGrid = entry.hazard === "heat" && city.urban_heat_grid_layer ? await getJSON(`${c}/${city.urban_heat_grid_layer}`) : null;
    const cases = (city.scenarios[entry.hazard] || []).map(s => s.scenario_id);
    return { entry, city, pop, core, fac, roads, heatGrid, cases };
  }

  async function select(i) {
    state.i = i;
    state.stage = "before";
    const my = ++token;
    stopSim();
    [...$("#real-cities").children].forEach((b, k) => b.setAttribute("aria-checked", String(k === i)));
    frame.classList.add("loading");
    const d = await load(entries[i]);
    if (my !== token) return;
    state.data = d;
    state.caseId = d.cases.includes(entries[i].case_id) ? entries[i].case_id : d.cases[0];
    state.budget = d.city.plan_grid.default_budget;
    state.threshold = d.city.plan_grid.default_threshold_min;
    state.bounds = bboxOf(d.core.features.map(f => f.geometry));
    const crewBox = $("#real-crew"); if (crewBox) { crewBox.hidden = true; crewBox.dataset.city = ""; }
    await showCase(my);
  }

  async function showCase(my = token) {
    const d = state.data;
    frame.classList.add("loading");
    const loaded = await loadCase(d.entry, state.caseId);
    const { plans, hazard } = loaded;
    if (my !== token) return;
    frame.classList.remove("loading");
    Object.assign(d, loaded);
    const ths = [...new Set(plans.plans.map(p => p.threshold_min))];
    if (!ths.includes(state.threshold)) state.threshold = ths.includes(d.city.plan_grid.default_threshold_min) ? d.city.plan_grid.default_threshold_min : ths[0];
    if (!plans.budgets.includes(state.budget)) state.budget = plans.budgets.includes(d.city.plan_grid.default_budget) ? d.city.plan_grid.default_budget : plans.budgets[0];
    d.plan = pickPlan(plans, state.budget, state.threshold);
    map = makeMap($("#real-svg"), state.bounds);
    if (d.entry.city_id === "atlasova") drawAtlasovaBase(map, base, { labels: false }); else drawRealBase(map, d.roads, d.pop, d.core);
    drawHazard(d);
    scene = make3D(canvas, d, state.bounds);
    scene.visible(onScreen);
    renderControls(d);
    renderText(d);
    renderCrew(d);
    setStage(state.stage);
    setView(state.view);
  }

  function seg(target, items, current, onPick) {
    if (!target) return;
    target.hidden = items.length < 2;
    target.innerHTML = items.map(([v, t]) => `<button type="button" role="radio" aria-checked="${String(v) === String(current)}" data-v="${esc(v)}">${esc(t)}</button>`).join("");
    target.onclick = e => { const b = e.target.closest("button"); if (b) onPick(b.dataset.v); };
  }
  function renderControls(d) {
    const labels = d.cases.map(id => [id, shortCase(id, id === state.caseId ? d.plans.label : (d.city.scenarios[d.entry.hazard].find(s => s.scenario_id === id) || {}).label)]);
    seg($("#real-case"), labels, state.caseId, v => { state.caseId = v; stopSim(); showCase(); });
    const ths = [...new Set(d.plans.plans.map(p => p.threshold_min))];
    seg($("#real-threshold"), ths.map(t => [t, `${num(t)} dk`]), state.threshold, v => { state.threshold = Number(v); refreshPlan(); });
    seg($("#real-budget"), d.plans.budgets.map(b => [b, num(b)]), state.budget, v => { state.budget = Number(v); refreshPlan(); });
    if (d.entry.city_id !== "atlasova") $("#real-stage").querySelectorAll("button").forEach(b => { b.textContent = STAGES[d.entry.hazard][b.dataset.v]; });
  }
  function refreshPlan() {
    const d = state.data;
    d.plan = pickPlan(d.plans, state.budget, state.threshold);
    map.clear("fixes", "focus");
    if (d.entry.hazard !== "heat") for (const s of d.plan.steps) for (const f of stepFeatures(d.hazard, s)) map.line(f.geometry, "m-fix", "fixes");
    else drawHeatSites(d);
    scene = make3D(canvas, d, state.bounds); scene.visible(onScreen);
    renderControls(d); renderText(d); setStage(state.stage); setView(state.view);
  }

  function drawHeatSites(d, withPlan = false) {
    map.clear("sites");
    const chosen = new Set(d.plan.chosen_ids || []);
    for (const f of d.fac.features) {
      const t = f.properties.type;
      if (t === "cooling_existing") map.site(f.geometry.coordinates, "cooling", { state: "", title: d.registry ? `Resmî kayıtlı merkez: ${f.properties.name||""}` : "Mevcut OSM proxy serinleme noktası" });
      else if (withPlan && t === "cooling_candidate" && chosen.has(f.properties.facility_id)) map.site(f.geometry.coordinates, "cooling", { state: "chosen", title: `Önerilen yeni serinleme noktası${f.properties.name && !f.properties.name.startsWith("osm_") ? ": " + f.properties.name : ""}` });
    }
  }

  function drawHazard(d) {
    const { hazard, plan, fac } = d;
    if (d.entry.hazard === "heat") {
      const cells = d.heatGrid?.features || [];
      const lst = cells.map(f => f.properties.lst_c).filter(v => typeof v === "number");
      const lo = Math.min(...lst), hi = Math.max(...lst);
      const pr = cells.map(f => f.properties.priority_score).filter(v => typeof v === "number");
      const plo = Math.min(...pr), phi = Math.max(...pr);
      for (const f of cells) {
        const p = f.properties;
        if (typeof p.lst_c === "number") {
          const t = (p.lst_c - lo) / Math.max(0.01, hi - lo);
          const path = tip(map.polygon(f.geometry, "m-cell", "flood"), `Uydu yüzey sıcaklığı ${NUM1.format(p.lst_c)} °C`);
          path.setAttribute("fill", `rgba(${Math.round(250 - 20 * t)},${Math.round(200 - 140 * t)},${Math.round(120 - 100 * t)},${(0.12 + 0.55 * t).toFixed(2)})`);
        }
        if (typeof p.priority_score === "number") {
          const t = (p.priority_score - plo) / Math.max(0.01, phi - plo);
          const path = tip(map.polygon(f.geometry, "m-cell", "hazard"), `Isı önceliği sırası ${num(p.rank)} (yüksek sıcaklık, az yeşil, kalabalık)`);
          path.setAttribute("fill", `rgba(${Math.round(120 + 80 * t)},${Math.round(60 - 20 * t)},${Math.round(150 - 90 * t)},${(0.05 + 0.6 * t * t).toFixed(2)})`);
        }
      }
      drawHeatSites(d);
      return;
    }
    for (const f of hazard.features) {
      const dmg = DAMAGE_TR[f.properties.damage_class];
      if (f.properties.layer === "flood_extent") tip(map.polygon(f.geometry, "m-flood", "flood"), "Taşkın alanı: su basmış bölge (gözlem)");
      else if (f.properties.status === "closed") tip(map.line(f.geometry, "m-closed", "hazard"), `Kapalı yol${f.properties.name ? ": " + f.properties.name : ""}${dmg ? " · uydu: " + dmg : ""}`);
      else if (f.properties.status === "slow") tip(map.line(f.geometry, "m-slow", "hazard"), `Yavaşlayan yol${f.properties.name ? ": " + f.properties.name : ""}${dmg ? " · uydu: " + dmg : ""}`);
      else if (f.properties.layer === "segment") {
        const p = Number(f.properties.closure_probability) || 0;
        if (p >= 0.05) for (const path of tip(map.line(f.geometry, "m-risk", "hazard"), `Bu senaryoda kapanma olasılığı %${Math.round(p * 100)}`)) path.style.opacity = (0.15 + 0.85 * p).toFixed(2);
      } else if (f.properties.layer === "epicenter") {
        const [x, y] = map.P(f.geometry.coordinates);
        if (x >= 0 && x <= map.W && y >= 0 && y <= map.H) epicenter(map, f.geometry.coordinates);
      }
    }
    for (const s of plan.steps) for (const f of stepFeatures(hazard, s)) tip(map.line(f.geometry, "m-fix", "fixes"), `Önerilen onarım: ${stepName(s)} (+${num(s.gain_pop_est)} kişi erişim)`);
    const disabled = new Set(plan.disabled_facility_ids || []);
    for (const h of fac.features.filter(f => f.properties.type === "hospital")) {
      const off = disabled.has(h.properties.facility_id);
      map.site(h.geometry.coordinates, "hospital", { label: h.properties.name || null, state: off ? "will-off" : "", title: `Hastane${h.properties.name ? ": " + h.properties.name : ""}${off ? " · bu senaryoda hizmet dışı varsayılır" : ""}` });
    }
  }

  function renderText(d) {
    const { entry, plan, plans, hazard, city } = d;
    const e = entry.evidence, hz = entry.hazard;
    const gain = plan.after.accessible_pop_est - plan.disrupted.accessible_pop_est;
    const loss = plan.before.accessible_pop_est - plan.disrupted.accessible_pop_est;
    const claim = e ? e.result_or_gap?.claim_limit : (city.limitations || [])[1];
    const focus = plans.population_focus;
    const period = e?.local_data?.period;
    let kpis;
    if (hz === "heat") {
      const s = city.urban_heat_grid_meta?.summary || {};
      kpis = `
        <div class="kpi" data-stage="before"><span>Uydu yüzey sıcaklığı aralığı</span><b>${NUM1.format(s.lst_min_c)}–${NUM1.format(s.lst_max_c)}°</b></div>
        <div class="kpi" data-stage="event"><span>${num(plan.threshold_min)} dk içinde ${d.registry ? "resmî merkeze" : "proxy noktasına"} erişen tahmini kişi</span><b>${num(plan.before.accessible_pop_est)}</b></div>
        <div class="kpi gain" data-stage="plan"><span>${num(plan.spent_units)} birim harcama · ${num(plan.chosen_ids.length)} yeni nokta · ek erişim tahmini</span><b>+${num(gain)}</b></div>`;
    } else {
      kpis = `
        <div class="kpi" data-stage="before"><span>Olaydan önce ${num(plan.threshold_min)} dk içinde hastaneye ulaşan</span><b>${num(plan.before.accessible_pop_est)}</b></div>
        <div class="kpi loss" data-stage="event"><span>Senaryonun kestiği erişim${hz === "earthquake" ? " (ortalama)" : ""}</span><b>${num(loss)}</b></div>
        <div class="kpi gain" data-stage="plan"><span>${num(plan.budget_units)} birim bütçeyle geri kazanılan</span><b>+${num(gain)}</b></div>`;
    }
    const stepsTitle = hz === "heat" ? "Önerilen yeni serinleme noktaları" : "İlk onarımlar";
    $("#real-text").innerHTML = `
      <p class="eyebrow">${esc(entry.tag)}${plans.label ? ` · ${esc(plans.label)}` : ""}</p>
      <h3>${esc(HAZ_HEADLINE[hz])}</h3>
      ${e ? `<p class="muted small">${esc(e.question)}</p>` : ""}
      <div class="kpis kpis-real">${kpis}</div>
      ${focus ? `<p class="muted small">Hesap alanı: ${esc(focus.label)}, tahmini ${num(focus.total_population_est)} kişi.</p>` : ""}
      <h3 class="small">${stepsTitle} <span class="muted">· tıklayınca harita yakınlaşır</span></h3>
      <ol class="real-steps">${plan.steps.slice(0, 5).map(s => `<li tabindex="0" data-id="${esc(s.intervention_id)}">${esc(stepName(s).replace(/ noktasını aç$/, ""))} <span class="muted">· +${num(s.gain_pop_est)}</span></li>`).join("") || `<li class="muted">${loss > 0 ? "Bu bütçe yetmiyor." : "Bu senaryoda erişim kaybı yok, onarım gerekmiyor."}</li>`}</ol>
      <p class="muted small">${hz === "heat" ? esc(heatNote(city,d.registry)) + " " : ""}${hz === "earthquake" ? esc(epicenterNote(hazard, state.bounds)) + " " : ""}${esc(claim || "")}</p>
      ${period ? `<p class="muted small">Veri: ${esc(period)}</p>` : ""}
      <p class="small muted">${hz === "heat" ? "Bütçe: aday başına varsayımsal senaryo birimi; gerçek maliyet ve saha uygunluğu bilinmiyor." : "Bütçe birimi para değildir; yol uzunluğundan türetilen planlama birimidir."}</p>
      ${e && e.app_link ? `<a class="more" href="${esc(panelUrl({ city: e.app_link.city_id, case: state.caseId, budget: plan.budget_units, threshold: plan.threshold_min }) + "#" + e.app_link.tab)}">Panelde ayrıntıyı aç</a>` : ""}`;
    $("#real-text").querySelectorAll(".real-steps li[data-id]").forEach(li => {
      const go = () => {
        const step = plan.steps.find(s => s.intervention_id === li.dataset.id);
        let geoms = step ? stepFeatures(hazard, step).map(f => f.geometry) : [];
        if (!geoms.length && step) geoms = d.fac.features.filter(f => f.properties.facility_id === step.intervention_id).map(f => f.geometry);
        if (!geoms.length) return;
        if (state.view !== "map") setView("map");
        if (state.stage !== "plan") setStage("plan");
        map.clear("focus");
        for (const g of geoms) if (g.type !== "Point") map.line(g, "m-focus on", "focus");
        map.fit(geoms, 0.06);
      };
      li.addEventListener("click", go);
      li.addEventListener("keydown", ev2 => { if (ev2.key === "Enter" || ev2.key === " ") { ev2.preventDefault(); go(); } });
    });
  }

  // ----- crew shift (València stress test): Gantt + step-by-step simulation -----
  async function renderCrew(d) {
    const box = $("#real-crew");
    if (!box) return;
    if (box.dataset.city === d.entry.city_id && !box.hidden) return;
    box.dataset.city = d.entry.city_id;
    let src = d.plans.flood_exposure_analysis?.crew_recovery ? d : null;
    if (!src && d.entry.hazard === "flood") {
      for (const id of d.cases) {
        const p = await getJSON(`${d.entry.city_id}/scenarios/flood/${id}/plans.json`);
        if (p.flood_exposure_analysis?.crew_recovery) { src = { plans: p, caseId: id }; break; }
      }
    }
    const crew = src?.plans.flood_exposure_analysis?.crew_recovery;
    if (!crew) { box.hidden = true; box.innerHTML = ""; return; }
    const crewCase = src.caseId || state.caseId;
    box.hidden = false;
    const roles = [...new Set(crew.assignments.map(a => a.crew))].sort((a, b) => a - b);
    const roleOf = c => crew.assignments.find(a => a.crew === c)?.crew_role || "";
    const H = crew.shift_hours, W = 1000, rowH = 34, top = 26, left = 150;
    const x = h => left + (W - left) * h / H;
    const bars = crew.assignments.map((a, i) => {
      const r = roles.indexOf(a.crew);
      const repair = a.crew_role === "onarım";
      return `<rect class="gantt-bar ${repair ? "repair" : "check"}" data-i="${i}" x="${x(a.start_h).toFixed(1)}" y="${top + r * rowH + 6}" width="${Math.max(2, x(a.finish_h) - x(a.start_h) - 2).toFixed(1)}" height="${rowH - 12}" rx="4"><title>${esc(stepName(a))} · ${NUM1.format(a.start_h)}–${NUM1.format(a.finish_h)} saat</title></rect>`;
    }).join("");
    const ticks = Array.from({ length: H + 1 }, (_, h) => `<line x1="${x(h)}" x2="${x(h)}" y1="${top - 4}" y2="${top + roles.length * rowH}" class="gantt-grid"/><text x="${x(h)}" y="${top - 10}" text-anchor="${h === H ? "end" : "middle"}">${h === 0 ? "başlangıç" : h + ". saat"}</text>`).join("");
    const total = crew.before_accessible_pop_est;
    box.innerHTML = `
      <div class="crew-head">
        <div><p class="eyebrow">Ekip vardiyası · ${esc(shortCase(crewCase, (d.city.scenarios.flood.find(s => s.scenario_id === crewCase) || {}).label))} senaryosu</p>
          <h3>${num(crew.crew_count)} ekip, ${num(crew.shift_hours)} saatlik vardiya, ${num(crew.work_package_count)} iş.</h3>
          <p class="muted">Bütçe birimi yerine ekip-saat: hangi ekip hangi yola ne zaman gitsin? Hesap, gözlenen sel izinde yaşayan tahmini ${num(src.plans.flood_exposure_analysis.population_est)} kişi için yapılır. İş süreleri senaryo varsayımıdır, gerçek saha kaydı değildir.</p></div>
      </div>
      <div class="crew-kpis">
        <div><b>${NUM1.format(crew.spent_crew_hours)}</b><span>kullanılan ekip-saat (${num(crew.budget_crew_hours)} saatten)</span></div>
        <div><b>${NUM1.format(crew.makespan_h)} sa</b><span>tüm işlerin bitişi</span></div>
        <div><b>+${num(crew.reconnected_population_est)}</b><span>${num(crew.threshold_min)} dk içinde yeniden hastaneye ulaşan</span></div>
        <div><b>${num(crew.reduced_travel_time_person_minutes_est)}</b><span>kişi-dakika daha kısa yol</span></div>
      </div>
      <svg class="gantt" viewBox="0 -8 ${W + 10} ${top + roles.length * rowH + 4}" role="img" aria-label="Ekip vardiya çizelgesi">${ticks}
        ${roles.map((c, r) => `<text class="gantt-row" x="0" y="${top + r * rowH + rowH / 2 + 4}">Ekip ${c} · ${roleOf(c) === "onarım" ? "onarım" : "geçiş kontrolü"}</text>`).join("")}
        ${bars}<line class="gantt-now" x1="${x(0)}" x2="${x(0)}" y1="${top - 4}" y2="${top + roles.length * rowH}"/></svg>
      <div class="sim">
        <button type="button" class="sim-play" aria-label="Simülasyonu oynat">Oynat</button>
        <input type="range" class="sim-range" min="0" max="${crew.makespan_h}" step="0.01" value="0" aria-label="Vardiya saati">
        <span class="sim-out" aria-live="polite"></span>
      </div>
      <p class="muted small">${num(crew.destroyed_held_closed_count)} yıkılmış kesim bu vardiyada kapalı tutulur. Muhtemel hasarlı kesimlerde iş, geçiş kontrolüdür.
        Ekiplerin depodan iş yerine yolculuğu hesaba katılmaz. Simülasyon haritada tamamlanan işleri yeşil, sürenleri mor gösterir.</p>`;
    let byTask = null;
    const range = $(".sim-range", box), out = $(".sim-out", box), play = $(".sim-play", box), now = $(".gantt-now", box);
    const showAt = async t => {
      if (state.caseId !== crewCase) { state.caseId = crewCase; await showCase(); return showAt(t); }
      state.simT = t;
      now.setAttribute("x1", x(t)); now.setAttribute("x2", x(t));
      let snap = { accessible_pop_est: crew.disrupted_accessible_pop_est, unserved_pop_est: total - crew.disrupted_accessible_pop_est };
      for (const s of crew.timeline) if (s.time_h <= t + 1e-6) snap = s;
      out.textContent = `${NUM1.format(t)}. saat · ${num(crew.threshold_min)} dk içinde ulaşan ${num(snap.accessible_pop_est)} · ulaşamayan ${num(snap.unserved_pop_est)}`;
      box.querySelectorAll(".gantt-bar").forEach(r => {
        const a = crew.assignments[r.dataset.i];
        r.classList.toggle("done", a.finish_h <= t); r.classList.toggle("running", a.start_h <= t && t < a.finish_h);
      });
      map.clear("fixes", "focus");
      if (!byTask || byTask.src !== state.data.hazard) {
        byTask = new Map(); byTask.src = state.data.hazard;
        for (const f of state.data.hazard.features) for (const k of [f.id, f.properties.intervention_id]) if (k != null) (byTask.get(k) || byTask.set(k, []).get(k)).push(f);
      }
      for (const a of crew.assignments) {
        if (a.start_h > t) continue;
        const done = a.finish_h <= t;
        for (const f of byTask.get(a.task_id) || []) {
          for (const p of map.line(f.geometry, done ? "m-fix on sim" : "m-work", "fixes")) p.classList.add("on");
        }
      }
      setStage("event", true);
    };
    range.oninput = () => { stopSim(); showAt(Number(range.value)); };
    play.onclick = async () => {
      if (simTimer) { stopSim(); return; }
      if (state.caseId !== crewCase) { state.caseId = crewCase; await showCase(); }
      let t = Number(range.value) >= crew.makespan_h ? 0 : Number(range.value);
      play.textContent = "Durdur";
      const stepH = crew.makespan_h / (REDUCED ? 8 : 120);
      simTimer = setInterval(() => {
        t = Math.min(crew.makespan_h, t + stepH); range.value = t; showAt(t);
        if (t >= crew.makespan_h) stopSim();
      }, REDUCED ? 600 : 70);
    };
    out.textContent = `Vardiya başlamadı · ${num(crew.threshold_min)} dk içinde ulaşan ${num(crew.disrupted_accessible_pop_est)}`;
  }
  function stopSim() {
    if (simTimer) clearInterval(simTimer);
    simTimer = 0;
    const p = $("#real-crew .sim-play"); if (p) p.textContent = "Oynat";
  }

  function setStage(stage, keepSim = false) {
    if (!keepSim) { stopSim(); state.simT = null; }
    state.stage = stage;
    const hz = state.data?.entry.hazard;
    [...$("#real-stage").children].forEach(b => b.setAttribute("aria-checked", String(b.dataset.v === stage)));
    if (map) {
      if (hz === "heat") {
        map.show("flood", stage === "before"); map.show("hazard", stage === "event");
        drawHeatSites(state.data, stage === "plan");
      } else {
        map.show("flood", stage !== "before"); map.show("hazard", stage !== "before"); map.show("fixes", stage === "plan" || keepSim);
        if (!keepSim) map.layers.fixes.querySelectorAll(".m-fix").forEach(p => p.classList.toggle("on", stage === "plan"));
        if (!keepSim && stage === "plan" && map.layers.fixes.querySelector(".sim")) refreshPlan();
      }
      $("#real-svg").classList.toggle("after", stage !== "before");
      if (stage !== "plan") map.clear("focus");
    }
    const shown = { before: ["before"], event: ["before", "event"], plan: ["before", "event", "plan"] }[stage];
    document.querySelectorAll("#real-text .kpi").forEach(k => k.classList.toggle("dim", !shown.includes(k.dataset.stage)));
    $("#real-caption").textContent = `${state.data?.city.name || ""} · ${STAGES[hz || "flood"][stage]}`;
    const is3d = state.view === "3d";
    const anyOff = (state.data?.plan?.disabled_facility_ids || []).length > 0;
    let items;
    if (hz === "heat") {
      items = stage === "before" ? [[is3d ? "#c9783e" : "rgba(220,70,30,.6)", is3d ? "Sütun yüksekliği: yüzey sıcaklığı" : "Uydu yüzey sıcaklığı (koyu = sıcak)"]]
        : stage === "event" ? [["rgba(150,40,90,.7)", "Isı önceliği (sıcak, az yeşil, kalabalık)"]]
          : [["#16857a", "Önerilen yeni nokta", true]];
      items.push(["hollow:#16857a", state.data.registry ? "Resmî kayıtlı merkez" : "Mevcut OSM proxy", true]);
    } else {
      items = [[is3d ? "#8c96ad" : "rgba(150,120,90,.45)", is3d ? "Sütun yüksekliği: nüfus" : "Nüfus (koyu = kalabalık)"]];
      if (stage !== "before") items.push(...(hz === "flood"
        ? [["rgba(74,143,201,.6)", "Su basmış alan"], ["#c9302c", "Kapalı yol"], ["#d98a1c", "Yavaşlayan yol"]]
        : [["#c9302c", "Kapanma olasılığı (koyu = yüksek)"], ["ring:#c9302c", "Senaryo merkez üssü", true]]));
      if (stage === "plan") items.push(["#1f7a3a", "Önerilen onarım"]);
      if (state.simT != null) items.push(["#1f7a3a", "Biten iş"], ["#7a3fb0", "Süren iş"]);
      items.push(["#d93a4a", "Hastane", true]);
      if (anyOff && stage !== "before") items.push(["#9a9a9f", "Hizmet dışı hastane", true]);
    }
    if (!is3d) items.push(["dash:#6e6e73", "Hesap alanı sınırı"]);
    legend($("#real-legend"), items);
    if (scene) scene.setStage(stage);
  }
  function setView(v) {
    state.view = v;
    [...$("#real-view").children].forEach(b => b.setAttribute("aria-checked", String(b.dataset.v === v)));
    frame.classList.toggle("show-3d", v === "3d");
    const note = $("#real-3d-note");
    note.hidden = v !== "3d";
    note.textContent = state.data?.entry.hazard === "heat"
      ? "Şematik 3B: sütun yüksekliği uydu yüzey sıcaklığıdır, renk ısı önceliğidir. Bina modeli değildir. Sürükleyerek döndürün."
      : "Şematik 3B: sütun yüksekliği o hücredeki nüfus tahminidir, bina modeli değildir. Su yüksekliği ve sarsıntı yalnızca temsilîdir. Sürükleyerek döndürün.";
    if (scene) scene.active(v === "3d");
    if (state.data) setStage(state.stage, state.simT != null);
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
  const isHeat = d.entry.hazard === "heat";
  const heatCells = isHeat ? (d.heatGrid?.features || []).filter(f => typeof f.properties.lst_c === "number") : [];
  const lstVals = heatCells.map(f => f.properties.lst_c), prVals = heatCells.map(f => f.properties.priority_score || 0);
  const lstLo = Math.min(...lstVals), lstHi = Math.max(...lstVals), prLo = Math.min(...prVals), prHi = Math.max(...prVals);
  const maxPop = Math.max(1, ...d.pop.features.map(f => f.properties.pop_est || 0));
  const cells = (isHeat ? heatCells : d.pop.features).map(f => {
    const r = rings(f.geometry)[0];
    if (!r) return null;
    const full = r.slice(0, -1).map(toM);
    const ccx = r.slice(0, -1).reduce((s, c) => s + c[0], 0) / (r.length - 1), ccy = r.slice(0, -1).reduce((s, c) => s + c[1], 0) / (r.length - 1);
    const h = isHeat ? 0.006 + 0.17 * (f.properties.lst_c - lstLo) / Math.max(0.01, lstHi - lstLo)
      : 0.008 + 0.16 * Math.sqrt((f.properties.pop_est || 0) / maxPop);
    const wet = isFlood && floodRings.some(fr => inRing([ccx, ccy], fr));
    const pr = isHeat ? ((f.properties.priority_score || 0) - prLo) / Math.max(1e-6, prHi - prLo) : 0;
    const cm = toM([ccx, ccy]);
    const pts = full.map(([x, y]) => [cm[0] + (x - cm[0]) * 0.84, cm[1] + (y - cm[1]) * 0.84]);
    return { pts, full, h, wet, pr, t: isHeat ? 0 : Math.sqrt((f.properties.pop_est || 0) / maxPop), c: cm, seed: (ccx * 9301 + ccy * 49297) % 6.28 };
  }).filter(c => c && c.pts.every(([x, y]) => Math.abs(x) < 0.62 && Math.abs(y) < 0.62));
  const roadLines = d.roads.features.flatMap(f => lines(f.geometry).map(l => l.map(toM)));
  const bad = d.hazard.features.filter(f => f.properties.status === "closed" || (Number(f.properties.closure_probability) || 0) >= 0.3)
    .flatMap(f => lines(f.geometry).map(l => ({ l: l.map(toM), p: f.properties.status === "closed" ? 1 : Number(f.properties.closure_probability) })));
  const badTop = bad.slice().sort((a, b) => b.p - a.p).slice(0, 700);
  const fixIds = new Set(d.plan.steps.map(s => s.intervention_id));
  const fixes = d.hazard.features.filter(f => fixIds.has(f.properties.intervention_id) || fixIds.has(f.id)).flatMap(f => lines(f.geometry).map(l => l.map(toM)));
  const disabled = new Set(d.plan.disabled_facility_ids || []);
  const chosen = new Set(d.plan.chosen_ids || []);
  const cool = isHeat ? d.fac.features.filter(f => f.properties.type === "cooling_existing" || chosen.has(f.properties.facility_id))
    .map(f => ({ p: toM(f.geometry.coordinates), isNew: f.properties.type !== "cooling_existing" })).filter(h => Math.abs(h.p[0]) < 0.6 && Math.abs(h.p[1]) < 0.6) : [];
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
      c.fillStyle = "#e9e4d9"; path([[-0.58, -0.58], [0.58, -0.58], [0.58, 0.58], [-0.58, 0.58]], true); c.fill();
      c.strokeStyle = "#fbfaf6"; c.lineWidth = 2.4;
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

  const BG = [240, 237, 230];
  const mix = (c, k) => c.map((v, i) => v + (BG[i] - v) * k);
  const rgb = c => `rgb(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])})`;
  // Calm two-stop ramp: pale stone for few people, slate blue for dense cells.
  const popColor = t => [236 - 108 * t, 231 - 92 * t, 222 - 62 * t];
  function lineZ(l, z, sh = 0) {
    ctx.beginPath();
    l.forEach(([x, y], i) => { const [u, v] = proj(x, y, z, sh); i ? ctx.lineTo(u, v) : ctx.moveTo(u, v); });
    ctx.stroke();
  }

  function draw() {
    if (!W || !st.on) return;
    const now = performance.now();
    ctx.clearRect(0, 0, W, H);
    // soft contact shadow under the city
    const [gx, gy] = proj(0, 0, 0);
    const sg = ctx.createRadialGradient(gx, gy, 0, gx, gy, S * 0.75);
    sg.addColorStop(0, "rgba(60,50,30,0.16)"); sg.addColorStop(1, "rgba(60,50,30,0)");
    ctx.fillStyle = sg; ctx.beginPath(); ctx.ellipse(gx, gy + 6, S * 0.75, S * 0.75 * Math.sin(st.pitch), 0, 0, 2 * Math.PI); ctx.fill();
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
    const co = Math.cos(st.yaw), si = Math.sin(st.yaw);
    const order = cells.map(c => ({ c, depth: proj(c.c[0], c.c[1], 0)[2] })).sort((a, b) => b.depth - a.depth);
    const wl = 0.035 * st.water;
    for (const { c, depth } of order) {
      const sh = shakeAmp ? Math.sin(now / 38 + c.seed) * shakeAmp : 0;
      const fog = Math.max(0, Math.min(1, (depth + 0.6) / 1.2)) * 0.32;
      let baseCol = isHeat ? heatColor(c, ev) : popColor(c.t);
      if (c.wet && st.water > 0) baseCol = baseCol.map((v, i) => v + ([92, 150, 205][i] - v) * 0.55 * st.water);
      const top = c.pts.map(([x, y]) => proj(x, y, c.h, sh));
      const bottom = c.pts.map(([x, y]) => proj(x, y, 0, sh));
      for (let i = 0; i < c.pts.length; i++) {
        const j = (i + 1) % c.pts.length;
        const [ax, ay] = c.pts[i], [bx, by] = c.pts[j];
        const mx = (ax + bx) / 2 - c.c[0], my = (ay + by) / 2 - c.c[1];
        const sx = mx * co - my * si, sy = mx * si + my * co, len = Math.hypot(sx, sy) || 1;
        if (sy / len > 0.02) continue; // faces turned away from the viewer
        const light = 0.66 + 0.3 * Math.max(0, -sx / len * 0.8 - sy / len * 0.45);
        poly([bottom[i], bottom[j], top[j], top[i]], rgb(mix(baseCol.map(v => v * light), fog)));
        // darker foot of each wall: reads as ambient occlusion on the ground
        const k = Math.min(1, 0.012 / Math.max(c.h, 0.012));
        poly([bottom[i], bottom[j], proj(bx, by, c.h * k * 2.2, sh), proj(ax, ay, c.h * k * 2.2, sh)], "rgba(40,35,25,0.10)");
      }
      ctx.lineJoin = "round";
      poly(top, rgb(mix(baseCol.map(v => Math.min(255, v + 14)), fog)), "rgba(255,255,255,0.55)");
      if (c.wet && wl > 0.001) {
        const wtop = c.full.map(([x, y]) => proj(x, y, wl, sh));
        poly(wtop, `rgba(58,128,196,${(0.5 * st.water).toFixed(3)})`);
        ctx.strokeStyle = `rgba(255,255,255,${(0.35 * st.water).toFixed(3)})`; ctx.lineWidth = 0.6; ctx.stroke();
      }
    }
    // event and plan overlays drawn above the blocks so they stay readable from every angle
    if (ev > 0.02 && badTop.length) {
      ctx.lineCap = "round"; ctx.lineWidth = 2.2;
      ctx.strokeStyle = `rgba(201,48,44,${(0.85 * ev * (1 - 0.55 * st.plan)).toFixed(3)})`;
      for (const b of badTop) lineZ(b.l, 0.006, shakeAmp ? Math.sin(now / 38) * shakeAmp : 0);
    }
    if (st.plan > 0.02 && fixes.length) {
      ctx.save(); ctx.lineCap = "round";
      ctx.shadowColor = "rgba(31,122,58,0.7)"; ctx.shadowBlur = 10;
      ctx.strokeStyle = `rgba(31,140,70,${st.plan.toFixed(3)})`; ctx.lineWidth = 4;
      for (const l of fixes) lineZ(l, 0.01);
      ctx.restore();
    }
    for (const h of cool) {
      if (h.isNew && st.plan < 0.5) continue;
      const [x0, y0] = proj(h.p[0], h.p[1], 0), [x1, y1] = proj(h.p[0], h.p[1], h.isNew ? 0.24 : 0.13);
      ctx.strokeStyle = "rgba(22,133,122,0.9)"; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
      ctx.beginPath(); ctx.arc(x1, y1, h.isNew ? 6.5 : 3.8, 0, 2 * Math.PI);
      ctx.fillStyle = h.isNew ? "#16857a" : "#fff"; ctx.fill(); ctx.strokeStyle = h.isNew ? "#fff" : "#16857a"; ctx.lineWidth = 1.6; ctx.stroke();
    }
    for (const h of hosp) {
      const pin = hosp.length > 20 ? 0.12 : 0.22;
      const [x0, y0] = proj(h.p[0], h.p[1], 0), [x1, y1] = proj(h.p[0], h.p[1], pin);
      const off = h.off && st.stage !== "before";
      const color = off ? "#8e8e93" : "#d93a4a";
      ctx.fillStyle = "rgba(0,0,0,0.18)"; ctx.beginPath(); ctx.ellipse(x0, y0, 5, 2.2, 0, 0, 2 * Math.PI); ctx.fill();
      ctx.strokeStyle = color; ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1 + 7); ctx.stroke();
      ctx.save(); ctx.shadowColor = "rgba(0,0,0,0.25)"; ctx.shadowBlur = 6; ctx.shadowOffsetY = 2;
      ctx.fillStyle = "#fff"; ctx.beginPath(); ctx.arc(x1, y1, 8.5, 0, 2 * Math.PI); ctx.fill(); ctx.restore();
      ctx.fillStyle = color; ctx.beginPath(); ctx.arc(x1, y1, 7, 0, 2 * Math.PI); ctx.fill();
      ctx.strokeStyle = "#fff"; ctx.lineWidth = 2; ctx.lineCap = "round"; ctx.beginPath();
      ctx.moveTo(x1 - 3.4, y1); ctx.lineTo(x1 + 3.4, y1); ctx.moveTo(x1, y1 - 3.4); ctx.lineTo(x1, y1 + 3.4); ctx.stroke();
      if (off) { ctx.strokeStyle = "#1d1d1f"; ctx.lineWidth = 1.6; ctx.beginPath(); ctx.moveTo(x1 - 7, y1 - 7); ctx.lineTo(x1 + 7, y1 + 7); ctx.stroke(); }
    }
  }

  // Heat: warm sand by surface temperature, shifting to plum as the priority score rises once the event stage is on.
  function heatColor(c, ev) {
    const t = c.h / 0.176, base = [240 - 10 * t, 214 - 90 * t, 170 - 120 * t], hot = [150, 40, 90];
    const k = ev * c.pr;
    return base.map((v, i) => v + (hot[i] - v) * k);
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

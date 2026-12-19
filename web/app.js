/* Resilience Atlas static site. Every number comes from public/data/ (scripts/export_web.py). */
"use strict";

const DATA = "public/data";
const nf = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 1 });
const pct = new Intl.NumberFormat("tr-TR", { style: "percent", maximumFractionDigits: 1 });
const STATUS_TEXT = { READY: "✓ hazır", DEGRADED: "⚠ kısıtlı", MISSING: "✕ veri yok" };
const MODULE_TEXT = { city: "Şehir verisi", flood: "Sel", earthquake: "Deprem", heat: "Sıcak hava", drought: "Kuraklık ve su",
  greening: "Ağaçlandırma ve gölgelendirme" };
const METHOD_TEXT = { greedy: "Greedy (bizim yöntem)", random: "Rastgele (10 seed ort.)", cheapest: "En ucuz önce", exhaustive: "Tam arama" };
const state = { index: null, city: null, cityId: null, cache: new Map(), maps: [] };

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => (root.querySelectorAll ? [...root.querySelectorAll(sel)] : []);
function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
const num = v => (v === null || v === undefined || Number.isNaN(v)) ? "unknown" : nf.format(v);
const num1 = v => (v === null || v === undefined) ? "unknown" : nf1.format(v);
const frac = v => (v === null || v === undefined) ? "unknown" : pct.format(v);
const badge = s => `<span class="badge ${esc(s)}">${esc(STATUS_TEXT[s] || s)}</span>`;

async function getJSON(path) {
  if (!state.cache.has(path)) {
    state.cache.set(path, fetch(`${DATA}/${path}`).then(r => {
      if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
      return r.json();
    }));
  }
  return state.cache.get(path);
}
const cityJSON = rel => getJSON(`${state.cityId}/${rel}`);

function card(label, value, note) {
  return `<div class="card"><div class="label">${esc(label)}</div><div class="value">${esc(value)}</div>${note ? `<div class="note">${esc(note)}</div>` : ""}</div>`;
}
function table(headers, rows, numCols = []) {
  const th = headers.map((h, i) => `<th class="${numCols.includes(i) ? "num" : ""}">${esc(h)}</th>`).join("");
  const tr = rows.map(r => `<tr>${r.map((c, i) => `<td class="${numCols.includes(i) ? "num" : ""}">${c}</td>`).join("")}</tr>`).join("");
  return `<table><thead><tr>${th}</tr></thead><tbody>${tr || `<tr><td colspan="${headers.length}" class="muted">kayıt yok</td></tr>`}</tbody></table>`;
}
function missingBox(module, readiness) {
  const m = readiness.modules[module] || { status: "MISSING", reason: "unknown", needs: [] };
  return `<div class="missing">${badge(m.status)} <strong>${esc(MODULE_TEXT[module])}</strong> bu şehirde çalışmıyor.
    <p>${esc(m.reason || "Neden bilinmiyor.")}</p>${m.needs?.length ? `<p>Gerekli veri:</p><ul class="tight">${m.needs.map(n => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
    <p class="small muted">Eksik veri sahte sonuçla doldurulmaz. Veri girişi: docs/VERI_GIRISI.md</p></div>`;
}
function kindsLine(kinds) {
  return `<span class="small muted">Veri türleri: ${(kinds || []).map(k => `<span class="badge ${k === "SYNTHETIC" ? "SYNTHETIC" : ""}">${esc(k)}</span>`).join(" ")}</span>`;
}

/* ------------------------------------------------------------------ maps */
const STYLE = {
  flood_extent: { color: "#2b6cb0", weight: 1, fillColor: "#4a90d9", fillOpacity: 0.25 },
  analysis_aoi03: { color: "#00a896", weight: 2.5, fill: false, dashArray: "6 4" },
  damage_destroyed: { color: "#751b1b", weight: 2, dashArray: "3 3" },
  damage_damaged: { color: "#d17416", weight: 2, dashArray: "3 3" },
  damage_possible: { color: "#c3a63d", weight: 1.5, dashArray: "3 3" },
  closed: { color: "#c62828", weight: 4 }, slow: { color: "#ef8a17", weight: 3 },
  chosen: { color: "#1b9e3e", weight: 6 }, road: { color: "#7d8796", weight: 1 },
  core: { color: "#13294b", weight: 2, fill: false, dashArray: "6 4" },
};
const FAC_COLOR = { hospital: "#ffffff", cooling_existing: "#2a9d8f", cooling_candidate: "#e9c46a",
  water_point_existing: "#1d4ed8", water_point_candidate: "#93c5fd" };
function popColor(v, max) {
  const t = max ? Math.min(1, v / max) : 0;
  return `rgba(${Math.round(255 - 120 * t)},${Math.round(230 - 170 * t)},${Math.round(200 - 160 * t)},0.55)`;
}
function featureStyle(f, opts) {
  const p = f.properties || {};
  if (p.layer === "analysis_aoi03") return STYLE.analysis_aoi03;
  if (p.layer === "flood_extent") return STYLE.flood_extent;
  if (p.layer === "road_damage_evidence") {
    return p.damage_class === "Destroyed" ? STYLE.damage_destroyed
      : p.damage_class === "Damaged" ? STYLE.damage_damaged : STYLE.damage_possible;
  }
  if (opts.chosen && p.intervention_id && opts.chosen.has(p.intervention_id)) return STYLE.chosen;
  if (p.closure_probability !== undefined) {
    const t = p.closure_probability;
    return { color: t >= 0.3 ? "#b71c1c" : t >= 0.1 ? "#ef6c00" : "#fbc02d", weight: p.class === "bridge" ? 5 : 3 };
  }
  if (p.status === "closed") return STYLE.closed;
  if (p.status === "slow") return STYLE.slow;
  if (p.heat_priority !== undefined) {
    const t = p.heat_priority;
    return { stroke: false, fillColor: `rgba(${Math.round(255)},${Math.round(220 - 190 * t)},${Math.round(120 - 110 * t)},0.6)`, fillOpacity: 1 };
  }
  if (p.pop_est !== undefined) return { stroke: false, fillColor: popColor(p.pop_est, opts.popMax), fillOpacity: 1 };
  if (p.highway !== undefined) return STYLE.road;
  return STYLE.core;
}
function describe(p) {
  const parts = [];
  for (const [k, v] of Object.entries(p || {})) {
    if (v !== null && v !== "" && typeof v !== "object") parts.push(`${esc(k)}: ${esc(v)}`);
  }
  return parts.slice(0, 8).join("<br>");
}
const featureKey = p => (p && (p.intervention_id || p.facility_id)) || null;
const HIGHLIGHT = { color: "#7c3aed", weight: 9, opacity: 1 };
function makeMap(el, layers, bbox) {
  // Returns { focus(key, label) }: zoom to and highlight the features of one plan step.
  state.maps.push(el);
  if (window.L) {
    const map = L.map(el, { preferCanvas: true });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18, attribution: "© OpenStreetMap contributors (ODbL)" }).addTo(map);
    const byKey = new Map();
    for (const layer of layers) {
      if (!layer.data) continue;
      L.geoJSON(layer.data, {
        style: f => featureStyle(f, layer),
        pointToLayer: (f, latlng) => L.circleMarker(latlng, {
          radius: f.properties.layer === "epicenter" ? 9 : 5, weight: 1, color: "#222",
          fillColor: f.properties.layer === "epicenter" ? "#000" : (FAC_COLOR[f.properties.type] || "#999"),
          fillOpacity: 0.95 }),
        onEachFeature: (f, l) => {
          l.bindPopup(describe(f.properties));
          const k = featureKey(f.properties);
          if (k) { if (!byKey.has(k)) byKey.set(k, []); byKey.get(k).push({ l, f, layer }); }
        },
      }).addTo(map);
    }
    map.fitBounds([[bbox[1], bbox[0]], [bbox[3], bbox[2]]], { padding: [10, 10] });
    let lit = [];
    return {
      focus(key, label) {
        for (const { l, f, layer } of lit) l.setStyle(l.setRadius ? { radius: 5, weight: 1, color: "#222" } : featureStyle(f, layer));
        lit = byKey.get(key) || [];
        if (!lit.length) return false;
        for (const { l } of lit) {
          l.setStyle(l.setRadius ? { radius: 10, weight: 3, color: HIGHLIGHT.color } : HIGHLIGHT);
          if (l.bringToFront) l.bringToFront();
        }
        const group = L.featureGroup(lit.map(x => x.l));
        map.fitBounds(group.getBounds(), { padding: [40, 40], maxZoom: 16 });
        lit[0].l.bindPopup(`<strong>${esc(label || key)}</strong><br>${describe(lit[0].f.properties)}`).openPopup();
        return true;
      },
    };
  }
  return svgMap(el, layers, bbox);
}
function svgMap(el, layers, bbox) {
  // Offline fallback (no tiles): equirectangular projection of the same layers.
  const pad = 0.05, [w, s, e, n] = bbox, dx = (e - w) * (1 + 2 * pad), dy = (n - s) * (1 + 2 * pad);
  const W = 1000, H = Math.max(200, Math.round(W * dy / dx));
  const X = x => ((x - w + (e - w) * pad) / dx * W).toFixed(1), Y = y => (H - (y - s + (n - s) * pad) / dy * H).toFixed(1);
  const ring = r => r.map(c => `${X(c[0])},${Y(c[1])}`).join(" ");
  let out = "";
  const extent = new Map();  // key -> [minX, minY, maxX, maxY] in SVG units
  const grow = (k, cs) => {
    if (!k) return;
    const e = extent.get(k) || [Infinity, Infinity, -Infinity, -Infinity];
    for (const c of cs) {
      const x = +X(c[0]), y = +Y(c[1]);
      e[0] = Math.min(e[0], x); e[1] = Math.min(e[1], y); e[2] = Math.max(e[2], x); e[3] = Math.max(e[3], y);
    }
    extent.set(k, e);
  };
  for (const layer of layers) {
    for (const f of layer.data?.features || []) {
      const st = featureStyle(f, layer), g = f.geometry, color = st.color || "#666";
      const k = featureKey(f.properties), dk = k ? ` data-key="${esc(k)}"` : "";
      if (g.type === "Point") {
        grow(k, [g.coordinates]);
        out += `<circle${dk} cx="${X(g.coordinates[0])}" cy="${Y(g.coordinates[1])}" r="5" fill="${FAC_COLOR[f.properties.type] || "#000"}" stroke="#222"/>`;
      } else if (g.type === "LineString" || g.type === "MultiLineString") {
        const lines = g.type === "LineString" ? [g.coordinates] : g.coordinates;
        for (const l of lines) { grow(k, l); out += `<polyline${dk} points="${ring(l)}" fill="none" stroke="${color}" stroke-width="${st.weight || 1}"/>`; }
      } else {
        const polys = g.type === "Polygon" ? [g.coordinates] : g.coordinates;
        for (const p of polys) { grow(k, p[0]); out += `<polygon${dk} points="${ring(p[0])}" fill="${st.fillColor || "none"}" fill-opacity="${st.fillOpacity ?? 0.3}" stroke="${st.stroke === false ? "none" : color}" stroke-width="1"/>`; }
      }
    }
  }
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Harita (altlık haritasız çizim)">${out}</svg>
    <p class="small muted">Harita kütüphanesi yüklenemedi; altlıksız basit çizim gösteriliyor.</p>`;
  return {
    focus(key) {
      const svg = el.querySelector ? el.querySelector("svg") : null, e = extent.get(key);
      if (!svg || !e) return false;
      for (const n of $$("[data-key]", svg)) n.classList.toggle("lit", n.getAttribute("data-key") === key);
      const m = Math.max(40, (e[2] - e[0]) * 0.5, (e[3] - e[1]) * 0.5);
      svg.setAttribute("viewBox", `${e[0] - m} ${e[1] - m} ${e[2] - e[0] + 2 * m} ${e[3] - e[1] + 2 * m}`);
      return true;
    },
  };
}
function legend(items) {
  return `<div class="legend">${items.map(([c, t, pt]) => `<span class="${pt ? "pt" : ""}" style="--c:${c}">${esc(t)}</span>`).join("")}</div>`;
}

/* ------------------------------------------------------------------ plan view */
function planControls(doc, id) {
  const b = doc.budgets.map(v => `<option value="${v}">${num1(v)} birim</option>`).join("");
  const t = doc.thresholds_min.map(v => `<option value="${v}">${num1(v)} dk</option>`).join("");
  return `<div class="controls"><label>Bütçe <select id="${id}-b">${b}</select></label>
    <label>Erişim eşiği <select id="${id}-t">${t}</select></label>
    <span class="small muted">Önceden hesaplanmış seçenekler (scripts/run_scenarios.py)</span></div>`;
}
function pickPlan(doc, budget, threshold) {
  return doc.plans.find(p => p.budget_units === budget && p.threshold_min === threshold) || doc.plans[0];
}
function planView(doc, plan, opts = {}) {
  const coverage = doc.hazard === "heat" || doc.hazard === "drought" || doc.hazard === "greening";
  const unit = coverage ? "kişi (yürüme eşiği içinde)" : "kişi";
  const gain = plan.after.accessible_pop_est - plan.disrupted.accessible_pop_est;
  const sim = opts.simulationState;
  const simGain = sim?.step ? plan.steps[sim.step - 1].cumulative_pop_est : 0;
  const simAccess = plan.disrupted.accessible_pop_est + simGain;
  const simSpent = sim?.step ? plan.steps[sim.step - 1].cumulative_cost : 0;
  const cards = coverage ? [
    card("Mevcut tesislerle erişen", `${num(plan.before.accessible_pop_est)} ${unit}`, "senaryo altında tahmin"),
    card("Plan sonrası erişen", `${num(plan.after.accessible_pop_est)} ${unit}`, "senaryo altında tahmin"),
    card("Senaryoda ek erişim kazanan tahmini nüfus", num(gain), "kurtarılan kişi değildir"),
    card("Ağırlıklı kapsama (plan sonrası)", frac(plan.after.weighted_coverage),
      plan.weighting === "uniform" ? "üniform ağırlık (DEGRADED): nüfus kapsamasıyla aynı" : "hücre bazlı öncelik; kişi değildir"),
    card("Kullanılan bütçe", `${num1(plan.spent_units)} / ${num1(plan.budget_units)}`, "senaryo birimi"),
  ] : sim ? [
    card("Önce: eşik içinde erişen", `${num(plan.before.accessible_pop_est)} kişi`, `toplam core nüfus ${num(plan.before.total_pop)}`),
    card(opts.disruptedLabel || "Afet senaryosu sonrası", `${num(plan.disrupted.accessible_pop_est)} kişi`,
      `kayıp ${num(plan.before.accessible_pop_est - plan.disrupted.accessible_pop_est)} kişi`),
    card("Bu adımda erişim tahmini", `${num(simAccess)} kişi`, "onarım sırasına göre senaryo tahmini"),
    card("Onarımla ek erişim (tahmin)", num(simGain), "gerçekleşmiş / kurtarılmış kişi değildir"),
    card("Bu adıma kadar harcanan", `${num1(simSpent)} / ${num1(plan.budget_units)}`, "senaryo bütçe birimi"),
  ] : [
    card("Önce: eşik içinde erişen", `${num(plan.before.accessible_pop_est)} kişi`, `toplam core nüfus ${num(plan.before.total_pop)}`),
    card(opts.disruptedLabel || "Afet senaryosu sonrası", `${num(plan.disrupted.accessible_pop_est)} kişi`,
      `kayıp ${num(plan.before.accessible_pop_est - plan.disrupted.accessible_pop_est)} kişi`),
    card("Plan sonrası", `${num(plan.after.accessible_pop_est)} kişi`, "senaryo altında tahmin"),
    card("Senaryoda ek erişim kazanan tahmini nüfus", num(gain), "kurtarılan kişi değildir"),
    card("Kullanılan bütçe", `${num1(plan.spent_units)} / ${num1(plan.budget_units)}`, "senaryo birimi"),
  ];
  const comp = plan.comparisons.map(c => [
    esc(METHOD_TEXT[c.method] || c.method), esc(c.status === "skipped" ? "atlandı (aday sayısı > 12)" : c.status),
    c.status === "skipped" ? "—" : c.gain_accessible_pop_est === null || c.gain_accessible_pop_est === undefined
      ? "unknown" : num(c.gain_accessible_pop_est),
    c.min_gain_accessible_pop_est !== null && c.min_gain_accessible_pop_est !== undefined
      ? `${num(c.min_gain_accessible_pop_est)} – ${num(c.max_gain_accessible_pop_est)}` : "",
    c.spent_units === null || c.spent_units === undefined ? "" : num1(c.spent_units)]);
  const steps = plan.steps.map(s => [String(s.order), esc(s.label), esc(s.type), num1(s.cost_units), num(s.gain_pop_est),
    num(s.cumulative_pop_est), num1(s.cumulative_cost), esc(s.deadline_month || "")]);
  const stepHeaders = ["Sıra", "Müdahale", "Tür", "Maliyet", "Ek erişim (kişi)", "Kümülatif (kişi)", "Kümülatif maliyet"];
  if (doc.hazard === "drought") stepHeaders.push("En geç kurulum ayı");
  const disabled = plan.disabled_facility_ids?.length
    ? `<p class="warn">Sel alanında kalan ${num(plan.disabled_facility_ids.length)} hastane senaryo boyunca devre dışı sayıldı: ${plan.disabled_facility_ids.map(esc).join(", ")}</p>` : "";
  const cap = plan.capacity_utilization;
  const capHtml = cap?.facilities?.length ? `<details><summary class="small">Tesis yükü (planın ardından en yakın tesise atanan kişi)${cap.overloaded_ids.length ? ` · <span class="warn">${num(cap.overloaded_ids.length)} tesis kapasite üstünde</span>` : ""}</summary>
    ${table(["Tesis", "Atanan (kişi)", "Kapasite", "Doluluk"], cap.facilities.map(f => [esc(f.facility_id), num(f.assigned_pop_est),
      f.capacity === null || f.capacity === undefined ? "bilinmiyor" : num(f.capacity),
      f.utilization_ratio === null || f.utilization_ratio === undefined ? "—" : `${num1(f.utilization_ratio * 100)}%`]), [1, 2, 3])}
    <p class="small muted">Plan kapasiteyi kısıt olarak kullanmaz; bu tablo yalnız yük dağılımını gösterir.</p></details>` : "";
  return `${disabled}<div class="grid">${cards.join("")}</div>
    <h3>Yol haritası (adım adım)</h3><div class="steps">${table(stepHeaders, steps.map(r => doc.hazard === "drought" ? r : r.slice(0, 7)), [3, 4, 5, 6])}</div>
    ${plan.steps.length ? `<p class="small muted">Bir adıma tıklayınca harita o müdahaleye yaklaşır ve vurgular.</p>` : ""}
    ${capHtml}
    <h3>Aynı bütçe ve aday havuzuyla yöntem kıyası</h3>
    ${table(["Yöntem", "Durum", "Ek erişim (kişi)", "Rastgele aralığı", "Harcanan"], comp, [2, 3, 4])}
    <p class="small muted">Aday listesi politikası: ${esc(plan.shortlist_policy || "unknown")} · aday ${num(plan.candidate_count)} / ${num(plan.total_candidate_count)}.
      Greedy optimum garantisi vermez.</p>
    ${plan.warnings?.length ? `<details><summary class="small">Uyarılar (${plan.warnings.length})</summary><ul class="tight small">${plan.warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul></details>` : ""}`;
}
async function planSection(root, doc, mapLayersFor, opts = {}) {
  const id = `p${Math.random().toString(36).slice(2, 8)}`;
  const simulationControls = opts.simulation ? `<div class="controls sim-controls">
    <label for="${id}-sim">Onarım adımı</label><input id="${id}-sim" type="range" min="0" max="0" value="0" step="1">
    <span id="${id}-sim-label" class="small" aria-live="polite">Sel etkisi · onarım öncesi</span>
    <button id="${id}-play" type="button" aria-pressed="false">Simülasyonu oynat</button>
  </div>` : "";
  root.innerHTML = `${opts.noticeHTML || ""}${planControls(doc, id)}${simulationControls}<div class="two"><div><div class="map" id="${id}-map"></div>${opts.legend || ""}</div><div id="${id}-body"></div></div>`;
  const bSel = $(`#${id}-b`, root), tSel = $(`#${id}-t`, root);
  const simSlider = opts.simulation ? $(`#${id}-sim`, root) : null;
  const playButton = opts.simulation ? $(`#${id}-play`, root) : null;
  let timer = null;
  const stop = () => { if (timer) clearInterval(timer); timer = null; if (playButton) { playButton.textContent = "Simülasyonu oynat"; playButton.setAttribute("aria-pressed", "false"); } };
  const grid = state.city.plan_grid || {};
  if (doc.budgets.includes(grid.default_budget)) bSel.value = grid.default_budget;
  if (doc.thresholds_min.includes(grid.default_threshold_min)) tSel.value = grid.default_threshold_min;
  const render = async () => {
    const plan = pickPlan(doc, Number(bSel.value), Number(tSel.value));
    let simStep = 0;
    if (simSlider) {
      simSlider.max = String(plan.steps.length);
      simSlider.value = String(Math.min(Number(simSlider.value), plan.steps.length));
      simStep = Number(simSlider.value);
      opts.simulationState = { step: simStep };
      $(`#${id}-sim-label`, root).textContent = simStep === 0
        ? "Sel etkisi · onarım öncesi"
        : `Onarım adımı ${simStep}/${plan.steps.length} · ${plan.steps[simStep - 1].label}`;
      playButton.disabled = plan.steps.length === 0;
    }
    $(`#${id}-body`, root).innerHTML = planView(doc, plan, opts);
    const mapEl = $(`#${id}-map`, root);
    if (mapEl._leaflet_id && window.L) { mapEl.replaceWith(mapEl.cloneNode(false)); }
    const fresh = $(`#${id}-map`, root);
    const handle = makeMap(fresh, await mapLayersFor(plan, simStep), state.city.bbox);
    $$(`#${id}-body .steps tbody tr`, root).forEach((tr, i) => {
      const step = plan.steps[i];
      if (!step || !handle) return;
      tr.tabIndex = 0;
      tr.classList.add("clickable");
      const go = () => {
        for (const r of $$(`#${id}-body .steps tbody tr`, root)) r.classList.toggle("active", r === tr);
        if (handle.focus(step.intervention_id, step.label) && fresh.scrollIntoView) fresh.scrollIntoView({ block: "nearest", behavior: "smooth" });
      };
      tr.addEventListener("click", go);
      tr.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); go(); } });
    });
  };
  bSel.addEventListener("change", () => { stop(); render(); });
  tSel.addEventListener("change", () => { stop(); render(); });
  if (simSlider) simSlider.addEventListener("input", () => { stop(); render(); });
  if (playButton) playButton.addEventListener("click", () => {
    if (timer) { stop(); return; }
    if (Number(simSlider.value) >= Number(simSlider.max)) simSlider.value = "0";
    playButton.textContent = "Durdur";
    playButton.setAttribute("aria-pressed", "true");
    timer = setInterval(() => {
      if (Number(simSlider.value) >= Number(simSlider.max)) { stop(); return; }
      simSlider.value = String(Number(simSlider.value) + 1);
      render();
    }, 1100);
    render();
  });
  await render();
}

/* ------------------------------------------------------------------ charts */
function lineChart(el, series, opts = {}) {
  // series: [{dates:[], values:[], color, dash, band:{lo:[], hi:[]}}]; x = index over union of dates.
  const dates = [...new Set(series.flatMap(s => s.dates))].sort();
  const all = series.flatMap(s => [...s.values, ...(s.band ? [...s.band.lo, ...s.band.hi] : [])]).filter(v => v !== null);
  (opts.hlines || []).forEach(h => all.push(h.y));
  const lo = Math.min(...all, opts.min ?? Infinity), hi = Math.max(...all, opts.max ?? -Infinity);
  const W = 900, H = 260, P = 34, X = d => P + dates.indexOf(d) / Math.max(1, dates.length - 1) * (W - 2 * P);
  const Y = v => H - P - (v - lo) / Math.max(1e-9, hi - lo) * (H - 2 * P);
  let svg = "";
  for (const h of opts.hlines || []) svg += `<line x1="${P}" x2="${W - P}" y1="${Y(h.y)}" y2="${Y(h.y)}" stroke="${h.color}" stroke-dasharray="4 3"/><text x="${W - P}" y="${Y(h.y) - 3}" font-size="11" text-anchor="end" fill="${h.color}">${esc(h.label)}</text>`;
  for (const s of series) {
    if (s.band) {
      const up = s.dates.map((d, i) => `${X(d)},${Y(s.band.hi[i])}`), dn = s.dates.map((d, i) => `${X(d)},${Y(s.band.lo[i])}`).reverse();
      svg += `<polygon points="${[...up, ...dn].join(" ")}" fill="${s.color}" fill-opacity="0.18" stroke="none"/>`;
    }
    svg += `<polyline points="${s.dates.map((d, i) => `${X(d)},${Y(s.values[i])}`).join(" ")}" fill="none" stroke="${s.color}" stroke-width="2" ${s.dash ? 'stroke-dasharray="5 4"' : ""}/>`;
  }
  const ticks = dates.filter((_, i) => i % Math.ceil(dates.length / 8) === 0);
  svg += ticks.map(d => `<text x="${X(d)}" y="${H - 10}" font-size="11" text-anchor="middle" fill="#5b6676">${esc(d)}</text>`).join("");
  svg += [lo, hi].map(v => `<text x="4" y="${Y(v) + 4}" font-size="11" fill="#5b6676">${nf1.format(v)}</text>`).join("");
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" class="chart" role="img" aria-label="${esc(opts.label || "grafik")}">${svg}</svg>`;
}

/* ------------------------------------------------------------------ pages */
async function pageOverview(main) {
  const [readiness, pop, fac, roads, core] = await Promise.all([cityJSON("readiness.json"),
    cityJSON("layers/population_grid.geojson"), cityJSON("layers/facilities.geojson"),
    cityJSON("layers/roads_major.geojson"), cityJSON("layers/core.geojson")]);
  const s = state.city.summary, fc = s.facility_counts || {};
  const popMax = Math.max(...pop.features.map(f => f.properties.pop_est), 0);
  main.innerHTML = `<h2>${esc(state.city.name)} · genel bakış</h2>${kindsLine(state.city.source_kinds)}
    <div class="grid">
      ${card("Core nüfus tahmini", `${num(s.core_total_pop)} kişi`, "nüfus model tahmini; anlık kişi sayısı değil")}
      ${card("Ağa bağlanamayan (unmapped)", `${num(s.core_unmapped_pop_drive)} kişi`, "erişilemez değil, eşlenemedi")}
      ${card("Hastane", num(fc.hospital || 0))}
      ${card("Serinleme adayı / mevcut", `${num(fc.cooling_candidate || 0)} / ${num(fc.cooling_existing || 0)}`)}
      ${card("Su noktası adayı / mevcut", `${num(fc.water_point_candidate || 0)} / ${num(fc.water_point_existing || 0)}`)}
      ${card("Araç ağı", `${num(s.drive_nodes)} düğüm · ${num(s.drive_edges)} kenar`)}
    </div>
    <div class="two"><div><div class="map" id="ov-map"></div>
      ${legend([["#13294b", "Core AOI"], ["#7d8796", "Ana yollar"], ["#fff", "Hastane", 1], ["#e9c46a", "Serinleme adayı", 1], ["#93c5fd", "Su noktası adayı", 1], ["rgba(135,60,40,.55)", "Nüfus yoğunluğu (koyu = yüksek)"]])}</div>
    <div><h3>Modül hazırlık durumu</h3>
      ${table(["Modül", "Durum", "Neden / gerekli veri"], Object.entries(readiness.modules).map(([k, m]) =>
        [esc(MODULE_TEXT[k] || k), badge(m.status), esc([m.reason, ...(m.needs || [])].filter(Boolean).join(" · ") || "—")]))}
      <p class="small muted">READY: veriyle çalışır · DEGRADED: yedek yöntemle çalışır · MISSING: veri yok, modül kapalı.</p>
    </div></div>`;
  makeMap($("#ov-map"), [{ data: pop, popMax }, { data: roads }, { data: core }, { data: fac }], state.city.bbox);
}

async function pageFlood(main) {
  const readiness = await cityJSON("readiness.json");
  const list = state.city.scenarios.flood || [];
  if (!list.length) { main.innerHTML = `<h2>Sel</h2>${missingBox("flood", readiness)}`; return; }
  const roadScenarios = list.filter(s => s.scenario_group !== "hospital_outage_sensitivity");
  const hospitalScenario = list.find(s => s.scenario_group === "hospital_outage_sensitivity");
  const severityLabel = s => s.label || s.scenario_id || ({low: "Düşük etki", medium: "Merkez", high: "Yüksek etki"}[s.severity]);
  const severityOrder = {low: 0, medium: 1, high: 2};
  const ordered = [...roadScenarios].sort((a, b) => (severityOrder[a.severity] ?? 3) - (severityOrder[b.severity] ?? 3));
  const defaultBudget = state.city.plan_grid?.default_budget ?? 5;
  const defaultThreshold = state.city.plan_grid?.default_threshold_min ?? 30;
  const allScenarios = [...ordered, ...(hospitalScenario ? [hospitalScenario] : [])];
  const planDocs = new Map(await Promise.all(allScenarios.map(async s => [s.scenario_id,
    await cityJSON(`scenarios/flood/${s.scenario_id}/plans.json`)])));
  const populationFocus = planDocs.get(ordered[0]?.scenario_id)?.population_focus;
  const comparison = ordered.map(s => {
    const doc = planDocs.get(s.scenario_id);
    const plan = pickPlan(doc, defaultBudget, defaultThreshold);
    return [esc(severityLabel(s)), num(plan.disrupted.accessible_pop_est),
      num(plan.before.accessible_pop_est - plan.disrupted.accessible_pop_est),
      num(plan.after.accessible_pop_est), num(plan.after.accessible_pop_est - plan.disrupted.accessible_pop_est)];
  });
  const exposureComparison = ordered.map(s => {
    const exposure = planDocs.get(s.scenario_id)?.flood_exposure_analysis;
    if (!exposure) return [esc(severityLabel(s)), "—", "—", "—", "—", "—"];
    return [esc(severityLabel(s)), num(exposure.population_focus.total_population_est),
      num(exposure.slower_route_population_est), num(exposure.additional_travel_time_person_minutes_est),
      num(exposure.no_route_population_est), num(exposure.repair_access_gain_pop_est)];
  });
  const highestPlan = pickPlan(planDocs.get(ordered.at(-1)?.scenario_id), defaultBudget, defaultThreshold);
  const highestScenarioLoss = Math.max(0, highestPlan.before.accessible_pop_est - highestPlan.disrupted.accessible_pop_est);
  const highestRecovered = Math.max(0, highestPlan.after.accessible_pop_est - highestPlan.disrupted.accessible_pop_est);
  const highestResidual = Math.max(0, highestScenarioLoss - highestRecovered);
  const centralExposure = planDocs.get(ordered.find(s => s.scenario_case === "cautious")?.scenario_id)?.flood_exposure_analysis;
  const crewPlan = centralExposure?.crew_recovery;
  main.innerHTML = `<h2>Sel · yol erişimi ve müdahale planı</h2>
    <div class="controls"><label>Senaryo <select id="fl-s"><optgroup label="Yol geçişi senaryoları">${ordered.map(s => `<option value="${esc(s.scenario_id)}" ${s.scenario_case === "central" ? "selected" : ""}>${esc(severityLabel(s))}</option>`).join("")}</optgroup>${hospitalScenario ? `<optgroup label="Ek tesis duyarlılığı"><option value="${esc(hospitalScenario.scenario_id)}">${esc(severityLabel(hospitalScenario))}</option></optgroup>` : ""}</select></label></div>
    <p class="small muted">Merkez senaryo en iyi desteklenen rekonstrüksiyondur; istatistiksel medyan/olasılık değildir. Resmî yol kapanışı ile uydu hasar sınıfı ayrı gösterilir. Copernicus sınıflarının geçişe etkisi açık senaryo varsayımıdır. Hastane kapanışı yol senaryolarından ayrı değerlendirilir.</p>
    ${populationFocus ? `<div class="note"><strong>Nüfus odağı:</strong> ${esc(populationFocus.label)} · ${num(populationFocus.total_population_est)} kişi tahmini. ${esc(populationFocus.weighting_method)}. ${esc(populationFocus.scope_note)} ${esc(populationFocus.facility_scope || "")}</div>` : `<p class="small muted">Nüfus odağı: tüm core AOI.</p>`}
    <h3>Senaryoların sonucu · ${num1(defaultBudget)} bütçe birimi, ${num1(defaultThreshold)} dk</h3>
    ${table(["Yol senaryosu", "Kesinti sonrası erişen", "Senaryo kaynaklı erişim kaybı", "Onarım sonrası erişen", "Onarımla geri kazanılan"], comparison, [1, 2, 3, 4])}
    <p class="small muted">Kıyas aynı nüfus odağı, bütçe ve erişim eşiğini kullanır. Erişim kaybı, senaryo öncesi ile kesinti sonrası farkıdır; onarım kazancı bu kaybın ne kadarının geri alındığını gösterir. Sayılar tahmini nüfustur.</p>
    <h3>Sel izindeki nüfus için yol etkisi</h3>
    ${table(["Yol senaryosu", "Sel izi içindeki tahmini nüfus", "Yolu uzayan nüfus", "Ek yol süresi (kişi-dakika)", "Hastaneye rota bulamayan", "Onarımla erişimi dönen"], exposureComparison, [1, 2, 3, 4, 5])}
    <p class="small muted">Sel izi nüfusu, gözlenen CEMS Flooded area + Flood trace poligonlarının mevcut proje alanıyla kesişimidir; tüm l’Horta Sud değildir. Kişi-dakika yalnız kesinti öncesi ve sonrası ikisinde de rota bulunan hücrelerdeki tahmini ek sürüş süresidir; rotasız kalan nüfus ayrıca sayılır. Onarım seçimi hâlâ 30 dk içinde erişen nüfusu artırır. Bütçe birimleri ekip sayısı veya ölçülmüş onarım saati değildir.</p>
    <p class="small"><strong>Yüksek etki duyarlılığı:</strong> ${num1(highestScenarioLoss)} tahmini erişim kaybının ${num1(highestRecovered)} kadarı bu bütçe planıyla geri kazanılır; ${num1(highestResidual)} kişilik senaryo kaynaklı kayıp sürer.</p>
    ${crewPlan ? `<section class="note"><h3>Örnek ekip vardiyası · ${num(crewPlan.crew_count)} ekip × ${num(crewPlan.shift_hours)} saat</h3>
      <p>${num(crewPlan.work_package_count)} iş paketi · ${num(crewPlan.spent_crew_hours)} ekip-saat. Bu, gözlenmiş ekip kaydı değil; açıkça tanımlı bir senaryo varsayımıdır. Ekiplerin iş yerine yolculuk süresi hesaba katılmamıştır.</p>
      <p>Görev dağılımı: 2 ekip hasarlı kesimlerde onarım; 1 ekip muhtemel hasarlı kesimlerde geçiş kontrolü. ${num(crewPlan.destroyed_held_closed_count)} “destroyed” kesim bu vardiyada kapalı tutulur (senaryo varsayımı).</p>
      ${table(["Ekip", "Görev türü", "Yol işi", "Başlangıç (saat)", "Bitiş (saat)"], (crewPlan.assignments || []).map(a => [num(a.crew), esc(a.crew_role), esc(a.label), num(a.start_h), num(a.finish_h)]), [0, 1, 2, 3, 4])}
      <p class="small muted">30 dk içinde erişen tahmini nüfus: ${num(crewPlan.disrupted_accessible_pop_est)} → ${num(crewPlan.after_accessible_pop_est)}. Erişebilen nüfus için tahmini rota süresi değişimi: ${num(crewPlan.reduced_travel_time_person_minutes_est)} kişi-dakika azalma. Arama durumu: ${esc(crewPlan.status)}. “Possibly damaged” doğrulanmış hasar değil, daha düşük yorum güveni sınıfıdır.</p></section>` : ""}
    <div id="fl-body"></div>`;
  const show = async () => {
    const sid = $("#fl-s").value;
    const [hazard, fac] = await Promise.all([cityJSON(`scenarios/flood/${sid}/hazard.geojson`), cityJSON("layers/facilities.geojson")]);
    const doc = planDocs.get(sid);
    const selectedScenario = allScenarios.find(s => s.scenario_id === sid);
    const hospitalNotice = selectedScenario?.scenario_group === "hospital_outage_sensitivity" && selectedScenario.scenario_status !== "ACTIVE"
      ? `<div class="missing" role="status"><strong>Hastane kapanması ek senaryosu uygulanamadı.</strong> Gözlenen sel poligonuyla kesişen kayıtlı hastane bulunmadı (${num(selectedScenario.summary?.hospitals_disabled)}). Bu nedenle hastane kapatma etkisi eklenmedi; haritadaki yollar merkez yol senaryosunu gösterir.</div>` : "";
    const hospitals = { ...fac, features: fac.features.filter(f => f.properties.type === "hospital"
      && f.properties.facility_id?.startsWith("gva_hospital_")) };
    await planSection($("#fl-body"), doc, async (plan, step) => [{ data: hazard,
      chosen: new Set(plan.steps.slice(0, step).map(s => s.intervention_id)) }, { data: hospitals }], {
      simulation: true,
      noticeHTML: hospitalNotice,
      disruptedLabel: "Sel senaryosu sonrası",
      legend: legend([["#4a90d9", "Sel alanı"], ["#00a896", "Nüfus odağı: CEMS AOI03"], ["#751b1b", "Copernicus: destroyed"], ["#d17416", "Copernicus: damaged"], ["#c3a63d", "Copernicus: possibly damaged"], ["#c62828", "Senaryoda kapalı"], ["#ef8a17", "Senaryoda yavaş"], ["#1b9e3e", "Plan müdahalesi"], ["#fff", "Hastane", 1]]),
    });
  };
  $("#fl-s").addEventListener("change", show);
  await show();
}

async function pageEarthquake(main) {
  const readiness = await cityJSON("readiness.json");
  const list = state.city.scenarios.earthquake || [];
  if (!list.length) { main.innerHTML = `<h2>Deprem</h2>${missingBox("earthquake", readiness)}`; return; }
  main.innerHTML = `<h2>Deprem · “olursa” senaryosu</h2>
    <div class="warn">Deprem tahmin edilmez. Büyüklük ve merkez kullanıcı tanımlı senaryodur; yer sarsıntısı ve hasar
      modeli gösterim amaçlı, kalibre edilmemiş parametrelerle hesaplanır.</div>
    <div class="controls"><label>Senaryo <select id="eq-s">${list.map(s => `<option>${esc(s.scenario_id)}</option>`).join("")}</select></label></div>
    <div id="eq-info" class="small"></div><div id="eq-body"></div>`;
  const show = async () => {
    const sid = $("#eq-s").value;
    const [doc, hazard] = await Promise.all([cityJSON(`scenarios/earthquake/${sid}/plans.json`), cityJSON(`scenarios/earthquake/${sid}/hazard.geojson`)]);
    $("#eq-info").innerHTML = `M${num1(doc.scenario.magnitude)} · derinlik ${num1(doc.scenario.depth_km)} km · ${num(doc.realizations)} Monte Carlo tekrarı ·
      GMPE: ${esc(doc.gmpe.status)} · kaynak: ${esc(doc.scenario.source)}`;
    await planSection($("#eq-body"), doc, async plan => [{ data: hazard, chosen: new Set(plan.chosen_ids) }], {
      disruptedLabel: "Deprem sonrası (tekrarların ortalaması)",
      legend: legend([["#b71c1c", "Kapanma olasılığı ≥ %30"], ["#ef6c00", "%10–30"], ["#fbc02d", "< %10"], ["#1b9e3e", "Sağlam onarım sırasında"], ["#000", "Merkez üssü", 1]]),
    });
  };
  $("#eq-s").addEventListener("change", show);
  await show();
}

async function pageHeat(main) {
  const readiness = await cityJSON("readiness.json");
  if (!(state.city.scenarios.heat || []).length) { main.innerHTML = `<h2>Sıcak hava</h2>${missingBox("heat", readiness)}`; return; }
  const [doc, fc, fac] = await Promise.all([cityJSON("scenarios/heat/heat/plans.json"), cityJSON("scenarios/heat/heat/forecast.json"), cityJSON("layers/facilities.geojson")]);
  const days = fc.daily.map(d => [esc(d.date), d.temperature_2m_max === null ? "unknown" : `${num1(d.temperature_2m_max)} °C`]);
  main.innerHTML = `<h2>Sıcak hava · yavaş afet, öncesi</h2>
    <p>${kindsLine([fc.kind])} <span class="small muted">Sağlayıcı: ${esc(fc.provenance.provider || "unknown")} · ${esc(fc.provenance.note || "")}</span></p>
    <div class="two"><div>${table(["Gün", "Günlük en yüksek"], days)}</div>
    <div class="warn">${esc(doc.weighted_note)} Şehir çapında tek hava girdisi tüm hücrelere eşit uygulanır; mahalle ölçümü değildir.</div></div>
    <div id="heat-body"></div>`;
  await planSection($("#heat-body"), doc, async plan => {
    const chosen = new Set(plan.chosen_ids);
    return [{ data: { ...fac, features: fac.features.filter(f => f.properties.type.startsWith("cooling") && (f.properties.type === "cooling_existing" || chosen.has(f.properties.facility_id))) } }];
  }, { legend: legend([["#2a9d8f", "Mevcut serinleme merkezi", 1], ["#e9c46a", "Planda açılan aday", 1]]) });
  if (!(state.city.scenarios.greening || []).length) {
    main.insertAdjacentHTML("beforeend", `<h2>Isı adası ve ağaçlandırma</h2>${missingBox("greening", readiness)}`);
    return;
  }
  const [gdoc, gcand, hgrid] = await Promise.all([cityJSON("scenarios/greening/greening/plans.json"),
    cityJSON("scenarios/greening/greening/candidates.geojson"), cityJSON("layers/heat_priority_grid.geojson")]);
  main.insertAdjacentHTML("beforeend", `<h2>Isı adası ve ağaçlandırma / gölgelendirme önceliği</h2>
    <p class="warn">${esc(gdoc.no_temperature_claim)}</p>
    ${gdoc.drought_conflict ? `<p class="missing">${esc(gdoc.plans[0].warnings.find(w => w.startsWith("Kuraklık riski")) || "")}</p>` : ""}
    <p class="small muted">${esc(gdoc.weighted_note)} Öncelik S = ısı aşımı (LST) + yeşil açığı (1 − NDVI) + nüfus/yaşlı oranı; katsayılar config'te.</p>
    <div id="green-body"></div>`);
  await planSection($("#green-body"), gdoc, async plan => {
    const chosen = new Set(plan.chosen_ids);
    return [{ data: hgrid }, { data: { ...gcand, features: gcand.features.map(f => ({ ...f, properties: { ...f.properties,
      type: chosen.has(f.properties.facility_id) ? "cooling_existing" : "cooling_candidate" } })) } }];
  }, { legend: legend([["rgba(255,60,20,.6)", "Isı önceliği yüksek"], ["rgba(255,210,110,.6)", "Düşük"], ["#2a9d8f", "Planda seçilen alan", 1], ["#e9c46a", "Aday alan", 1]]) });
}

async function pageDrought(main) {
  const readiness = await cityJSON("readiness.json");
  const info = (state.city.scenarios.drought || [])[0];
  if (!info || info.readiness === "MISSING") { main.innerHTML = `<h2>Kuraklık ve su</h2>${missingBox("drought", readiness)}`; return; }
  const [fc, bt] = await Promise.all([cityJSON("scenarios/drought/drought_water/forecast.json"), cityJSON("scenarios/drought/drought_water/backtest.json")]);
  const res = fc.reservoir, ff = fc.fill_forecast, rf = fc.rainfall_forecast;
  const ttl = Object.entries(fc.time_to_levels || {}).map(([lvl, t]) => [esc(lvl), `%${num1(t.threshold_pct)}`,
    ...["pessimistic", "median", "optimistic"].map(k => t[k] ? `${num(t[k].months)} ay (${esc(t[k].month)})` : "ufukta yok")]);
  const btRows = r => (r?.rows || []).map(x => [esc(x.model), num1(x.mae), num1(x.smape_pct),
    x.hit_rate === null ? "—" : frac(x.hit_rate), x.false_alarm_ratio === null ? "—" : frac(x.false_alarm_ratio), num(x.origins)]);
  main.innerHTML = `<h2>Kuraklık ve su · yavaş afet, öncesi</h2>${kindsLine(fc.source_kinds)} ${badge(fc.readiness)}
    ${fc.reason ? `<p class="warn">${esc(fc.reason)}</p>` : ""}
    <div class="grid">
      ${res ? card("Güncel baraj doluluğu", `%${num1(fc.current_fill_pct)}`, `${esc(fc.current_month)} · kapasite ağırlıklı`) : ""}
      ${res ? card("Güncel seviye", fc.current_level, fc.alarm_levels_note) : ""}
      ${card("SPI-3", num1(fc.spi.spi_3), fc.spi.category_3)}
      ${card("SPI-6", num1(fc.spi.spi_6), `son ay ${fc.spi.latest_month}`)}
      ${card("Tahmin modeli", (ff || rf).model, (ff || rf).timesfm_ran ? "TimesFM çalıştı" : "TimesFM bu çıktıda çalıştırılmadı")}
    </div>
    ${res ? `<h3>Baraj doluluğu ve tahmin (q0.1–q0.9 bandı)</h3><div id="fill-chart"></div>
      <h3>Alarm seviyesine kalan tahmini süre</h3>
      ${table(["Seviye", "Eşik", "Kötümser (q0.1)", "Medyan", "İyimser (q0.9)"], ttl)}` : ""}
    <h3>Aylık yağış ve tahmin</h3><div id="rain-chart"></div>
    <h3>Tahmin sınaması (kayan başlangıç, geçmişte tahmin)</h3>
    <p class="small"><strong>Baraj:</strong> ${esc(bt.reservoir?.verdict || "—")}</p>
    ${bt.reservoir ? table(["Model", "MAE", "sMAPE %", "Alarm yakalama", "Yanlış alarm", "Başlangıç sayısı"], btRows(bt.reservoir), [1, 2, 5]) : ""}
    <p class="small"><strong>Yağış:</strong> ${esc(bt.rainfall?.verdict || "—")}</p>
    ${table(["Model", "MAE", "sMAPE %", "Alarm yakalama", "Yanlış alarm", "Başlangıç sayısı"], btRows(bt.rainfall), [1, 2, 5])}
    <p class="small muted">Yağış/baraj tahmini su kesintisi demek değildir. Litre/kişi ihtiyacı ve kesinti tarihi hesaplanmaz. ${esc(fc.alarm_levels_note || "")}</p>
    <h3>Su dağıtım noktası planı</h3><div id="dr-body"></div>`;
  const levelColors = { dikkat: "#b8860b", alarm: "#c0392b", acil: "#7b1010" };
  if (res) {
    lineChart($("#fill-chart"), [
      { dates: res.rows.map(r => r.month), values: res.rows.map(r => r.fill_pct), color: "#1f5fa8" },
      { dates: ff.dates, values: ff.point, color: "#6b3fa0", dash: true, band: { lo: ff.quantiles["0.1"], hi: ff.quantiles["0.9"] } },
    ], { min: 0, max: 100, label: "baraj doluluğu", hlines: (fc.alarm_levels || []).map(l => ({ y: l.below_pct, label: l.level, color: levelColors[l.level] || "#999" })) });
  }
  lineChart($("#rain-chart"), [
    { dates: fc.rainfall.rows.map(r => r.month), values: fc.rainfall.rows.map(r => r.precip_mm), color: "#2b6cb0" },
    { dates: rf.dates, values: rf.point, color: "#6b3fa0", dash: true, band: { lo: rf.quantiles["0.1"], hi: rf.quantiles["0.9"] } },
  ], { min: 0, label: "aylık yağış" });
  if (!info.has_plans) { $("#dr-body").innerHTML = missingBox("drought", readiness); return; }
  const [doc, fac] = await Promise.all([cityJSON("scenarios/drought/drought_water/plans.json"), cityJSON("layers/facilities.geojson")]);
  await planSection($("#dr-body"), doc, async plan => {
    const chosen = new Set(plan.chosen_ids);
    return [{ data: { ...fac, features: fac.features.filter(f => f.properties.type === "water_point_existing" || chosen.has(f.properties.facility_id)) } }];
  }, { legend: legend([["#1d4ed8", "Mevcut su noktası", 1], ["#93c5fd", "Planda açılan aday", 1]]) });
  $("#dr-body").insertAdjacentHTML("afterbegin", `<p class="warn">${esc(doc.weighted_note)}</p>`);
}

async function pageAction(main) {
  const a = await cityJSON("action_plan.json");
  const section = sec => `<h3>${esc(sec.label)} · ${esc(sec.scenario_id)}</h3>${kindsLine(sec.source_kinds)}
    ${table(["Sıra", "Ne", "Ne zaman", "Maliyet", "Ek erişim (kişi)", "Kümülatif (kişi)", "Senaryolar"], sec.steps.map(s => [
      String(s.order), `${esc(s.label)} ${s.priority ? '<span class="badge priority">öncelikli</span>' : ""}${s.note ? `<br><span class="small">${esc(s.note)}</span>` : ""}`, esc(s.deadline),
      num1(s.cost_units), num(s.gain_pop_est), num(s.cumulative_pop_est), esc(s.scenarios.join(", "))]), [3, 4, 5])}`;
  const totals = Object.entries(a.totals.per_hazard).map(([h, t]) => [esc(h), num1(t.budget_units), num1(t.spent_units), num1(t.threshold_s / 60), num(t.gain_pop_est)]);
  main.innerHTML = `<h2>Şehir eylem planı · ${esc(state.city.name)}</h2>${kindsLine(a.source_kinds)}
    <p class="small muted">Her tehlike kendi bütçesiyle planlandı (varsayılan bütçe/eşik). ${esc(a.totals.combined_note)}</p>
    <h2>1 · Önceden hazırlık</h2>${a.preparedness.length ? a.preparedness.map(section).join("") : '<p class="muted">Hazırlık planı yok (modüller eksik).</p>'}
    <h2>2 · Afet sonrası müdahale</h2>${a.response.length ? a.response.map(section).join("") : '<p class="muted">Müdahale planı yok (modüller eksik).</p>'}
    <h3>Özet</h3>${table(["Tehlike", "Bütçe", "Harcanan", "Eşik (dk)", "Ek erişim (kişi)"], totals, [1, 2, 3, 4])}
    <h3>Müdahale türüne göre maliyet</h3>${table(["Tür", "Adım", "Maliyet (senaryo birimi)"],
      Object.entries(a.totals.spent_by_type || {}).map(([t, v]) => [esc(t), num(v.steps), num1(v.cost_units)]), [1, 2])}
    ${Object.keys(a.missing_modules).length ? `<h3>Planda olmayan modüller</h3><ul class="tight">${Object.entries(a.missing_modules).map(([k, m]) => `<li>${esc(MODULE_TEXT[k] || k)}: ${badge(m.status)} ${esc(m.reason || "")}</li>`).join("")}</ul>` : ""}
    <h3>Notlar</h3><ul class="tight small">${a.warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul>`;
}

async function pageSources(main) {
  const c = state.city;
  let climatePacks = null;
  try { climatePacks = await getJSON("climate_packs/index.json"); } catch (_) { /* export may predate climate packs */ }
  const climateRows = climatePacks?.datasets || [];
  const climateAnalyses = climatePacks?.analysis || [];
  main.innerHTML = `<h2>Kaynaklar ve sınırlar</h2>
    ${table(["Kaynak", "Tür", "Sürüm/tarih", "Birim", "Çözünürlük", "Lisans", "Durum", "Sınırlamalar"], c.sources.map(s => [
      s.url ? `<a href="${esc(s.url)}" rel="noopener">${esc(s.id)}</a>` : esc(s.id), `<span class="badge ${s.kind === "SYNTHETIC" ? "SYNTHETIC" : ""}">${esc(s.kind)}</span>`,
      esc(s.version), esc(s.units), esc(s.resolution), esc(s.license), esc(s.status), esc((s.limitations || []).join(" · "))]))}
    <h3>Sınırlar</h3><ul class="tight">${c.limitations.map(l => `<li>${esc(l)}</li>`).join("")}</ul>
    <h3>Veri türleri</h3><ul class="tight small">
      <li><strong>OBSERVED</strong>: gözlem/kayıt (ör. OSM, Copernicus EMS olay haritası)</li>
      <li><strong>MODEL_ESTIMATE</strong>: model tahmini (ör. WorldPop nüfus, ERA5 reanaliz)</li>
      <li><strong>FORECAST</strong>: ileriye dönük tahmin (Open-Meteo, TimesFM veya baseline)</li>
      <li><strong>SCENARIO</strong>: varsayıma dayalı senaryo çıktısı</li>
      <li><strong>SYNTHETIC</strong>: sentetik gösterim verisi; gerçek sonuç değildir</li></ul>
    <h3>Lisans ve atıflar</h3><ul class="tight small">
      <li>© OpenStreetMap contributors, ODbL 1.0</li><li>WorldPop, CC BY 4.0</li>
      <li>© European Union, Copernicus Emergency Management Service</li>
      <li>Weather data by Open-Meteo.com, CC BY 4.0 (ücretsiz API ticari olmayan kullanım içindir); ERA5: Copernicus Climate Change Service</li>
      <li>CHIRPS: Climate Hazards Center, UC Santa Barbara</li>
      <li>Google TimesFM: kod Apache-2.0; TimesFM 3.0 ağırlıkları ticari olmayan lisanslı, 2.5 ve öncesi Apache-2.0</li></ul>
    <h3>İklim veri paketleri</h3>
    <p class="small muted">Gözlem ve yeniden analizler şehir nüfusu veya hizmet erişimi sonucu değildir. GloFAS akışı model tahminidir; kıyı/nehir kimliği ve yakalama noktası doğrulanmalıdır.</p>
    ${table(["Paket", "Tür", "Dönem", "Kayıt", "Durum", "Veri"], climateRows.map(p => [
      esc(p.id), `<span class="badge ${p.kind === "SYNTHETIC" ? "SYNTHETIC" : ""}">${esc(p.kind || "unknown")}</span>`,
      esc((p.period || []).join(" – ") || "unknown"), num(p.record_count), esc(p.status),
      p.status === "available" ? `<a href="${DATA}/climate_packs/${encodeURIComponent(p.id)}.json" rel="noopener">JSON</a>` : esc(p.error || "veri yok")]))}
    ${climateAnalyses.length ? `<h4>TimesFM 2.5 · yağış/ET0 kovaryatlı akış tahmini</h4>${table(["Analiz", "Geçmiş ay", "Durum", "Çıktı / açıklama"], climateAnalyses.map(a => [
      esc(a.id), num(a.history_count), esc(a.status), a.path ? `<a href="${DATA}/climate_packs/${encodeURIComponent(a.path)}" rel="noopener">JSON</a>` : esc(a.reason || a.error || "çıktı yok")]))}` : ""}
    <p class="small muted">Alım zamanı: ${esc(climatePacks?.acquired_at || "paket henüz alınmadı")}. Kaynak manifesti ve sınırlamalar her JSON paketinde bulunur.</p>
    <p class="small muted">Dosyalar: ${c.files.map(esc).join(", ")}</p>`;
}

const PAGES = { genel: pageOverview, sel: pageFlood, deprem: pageEarthquake, sicak: pageHeat, kuraklik: pageDrought, eylem: pageAction, kaynaklar: pageSources };

async function route() {
  const tab = (location.hash || "#genel").slice(1);
  const page = PAGES[tab] ? tab : "genel";
  document.querySelectorAll("#tabs a").forEach(a => a.classList.toggle("active", a.dataset.tab === page));
  const main = $("#page");
  main.innerHTML = '<p class="muted">Yükleniyor…</p>';
  try { await PAGES[page](main); } catch (err) {
    main.innerHTML = `<div class="missing">Bu sayfanın verisi okunamadı: ${esc(err.message)}. Önce <code>scripts/run_scenarios.py</code> ve <code>scripts/export_web.py</code> çalıştırın.</div>`;
  }
}

async function selectCity(cityId) {
  state.cityId = cityId;
  state.city = await getJSON(`${cityId}/city.json`);
  const banner = $("#kind-banner");
  banner.hidden = state.city.kind !== "SYNTHETIC";
  banner.textContent = "SENTETİK GÖSTERİM: bu şehir ve sayıları sentetik test verisidir; gerçek sonuç değildir.";
  const url = new URL(location.href);
  url.searchParams.set("city", cityId);
  history.replaceState(null, "", url);
  await route();
}

async function init() {
  if (window.leafletReady) await Promise.race([window.leafletReady, new Promise(r => setTimeout(r, 5000))]);
  try { state.index = await getJSON("index.json"); } catch (err) {
    $("#page").innerHTML = `<div class="missing">public/data/index.json bulunamadı (${esc(err.message)}). Önce
      <code>python scripts/export_web.py --city &lt;config&gt;</code> çalıştırın ve siteyi <code>python -m http.server -d web 8000</code> ile açın.</div>`;
    return;
  }
  const sel = $("#city-select");
  const cities = [...state.index.cities].sort((a, b) => (a.kind === "SYNTHETIC") - (b.kind === "SYNTHETIC") || a.name.localeCompare(b.name, "tr"));
  sel.innerHTML = cities.map(c => `<option value="${esc(c.city_id)}">${esc(c.name)}${c.kind === "SYNTHETIC" ? " · sentetik" : ""}</option>`).join("");
  const wanted = new URL(location.href).searchParams.get("city");
  sel.value = cities.some(c => c.city_id === wanted) ? wanted : cities[0].city_id;
  sel.addEventListener("change", () => selectCity(sel.value));
  window.addEventListener("hashchange", route);
  await selectCity(sel.value);
}

init();

"use strict";
// Resilience Atlas · sunum sayfası. Every number on the page is read from public/data at runtime.

const DATA = "public/data";
const NS = "http://www.w3.org/2000/svg";
const REDUCED = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const NUM = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 0 });
const num = v => NUM.format(Math.round(Number(v) || 0));
const WORDS = ["sıfır", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz", "on"];
const word = k => WORDS[k] || num(k);
const cap = s => s.charAt(0).toLocaleUpperCase("tr-TR") + s.slice(1);
const $ = (sel, root = document) => root.querySelector(sel);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function getJSON(path) {
  const res = await fetch(`${DATA}/${path}`);
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json();
}

// ---------- number tween ----------
function tween(el, to, { prefix = "" } = {}) {
  if (!el) return;
  const from = Number(el.dataset.value || 0);
  el.dataset.value = to;
  if (REDUCED || from === to) { el.textContent = prefix + num(to); return; }
  const start = performance.now(), dur = 700;
  const step = t => {
    const k = Math.min(1, (t - start) / dur), e = 1 - Math.pow(1 - k, 3);
    el.textContent = prefix + num(from + (to - from) * e);
    if (k < 1 && Number(el.dataset.value) === to) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// ---------- map ----------
const DISTRICT_FILL = {
  "Yeni Yaka": "#e3eadc", "Eski Merkez": "#efe2cf", "Kuzey Sırtı": "#e8e3d8",
  "Nehir Ovası": "#dde7ee", "Sulama Havzası": "#e4ebdd",
};
const ROAD_WIDTH = { arterial: 7, local: 4, residential: 3.4, living_street: 2.4 };

function el(name, attrs = {}, parent) {
  const node = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) node.setAttribute(k, v);
  if (parent) parent.appendChild(node);
  return node;
}

function makeMap(svg, base, { extra = [], labels = true, draw = false } = {}) {
  const xs = [], ys = [];
  for (const r of base.roads) for (const [x, y] of r.coords) { xs.push(x); ys.push(y); }
  for (const [x, y] of extra) { xs.push(x); ys.push(y); }
  const pad = base.spacing_deg * 1.2;
  const minx = Math.min(...xs) - pad, maxx = Math.max(...xs) + pad, miny = Math.min(...ys) - pad, maxy = Math.max(...ys) + pad;
  const W = 1000, k = W / (maxx - minx), H = (maxy - miny) * k;
  svg.setAttribute("viewBox", `0 0 ${W} ${H.toFixed(1)}`);
  svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
  const P = ([x, y]) => [+((x - minx) * k).toFixed(1), +((maxy - y) * k).toFixed(1)];
  const line = coords => "M" + coords.map(c => P(c).join(",")).join("L");
  const ring = coords => line(coords) + "Z";
  const cell = base.spacing_deg * k;

  const g = name => el("g", { class: `m-layer m-${name}-layer` }, svg);
  const layers = {
    districts: g("districts"), heat: g("heat"), water: g("water"), roads: g("roads"), flood: g("flood"),
    hazard: g("hazard"), focus: g("focus"), fixes: g("fixes"), sites: g("sites"), labels: g("labels"),
  };

  for (const d of base.districts) {
    el("path", { d: ring(d.ring), class: "m-district", fill: DISTRICT_FILL[d.name] || "#ebe7df" }, layers.districts);
  }
  for (const w of base.water) {
    el("path", { d: line(w.coords), class: "m-water", "stroke-width": w.kind === "river" ? cell * 0.62 : cell * 0.2 }, layers.water);
  }
  const roadById = new Map();
  for (const pass of ["case", "fill"]) {
    for (const r of base.roads) {
      const w = (ROAD_WIDTH[r.class] || 2) + (pass === "case" ? 2.4 : 0);
      el("path", { d: line(r.coords), class: `m-road m-road-${pass} ${r.class}${r.bridge ? " bridge" : ""}${draw ? " draw" : ""}`,
        "stroke-width": r.bridge ? w + 2 : w, pathLength: draw ? 1 : null }, layers.roads);
      roadById.set(r.id, r);
    }
  }
  if (labels) {
    for (const d of base.districts) {
      const cx = d.ring.reduce((s, c) => s + c[0], 0) / d.ring.length, cy = d.ring.reduce((s, c) => s + c[1], 0) / d.ring.length;
      const [px, py] = P([cx, cy]);
      const t = el("text", { x: px, y: py, "text-anchor": "middle", class: "m-district-label" }, layers.labels);
      t.textContent = d.name.toLocaleUpperCase("tr-TR");
    }
  }
  if (draw) requestAnimationFrame(() => requestAnimationFrame(() => {
    layers.roads.querySelectorAll(".draw").forEach(p => p.classList.add("on"));
  }));

  const api = {
    svg, layers, P, line, ring, cell, roadById,
    clear(...names) { for (const n of names) layers[n].replaceChildren(); },
    show(name, on) { layers[name].classList.toggle("off", !on); },
    segment(coords, cls, parent, width) {
      return el("path", { d: line(coords), class: cls, "stroke-width": width, pathLength: 1 }, layers[parent]);
    },
    polygon(geom, cls, parent) {
      const rings = geom.type === "Polygon" ? [geom.coordinates[0]] : geom.coordinates.map(p => p[0]);
      for (const r of rings) el("path", { d: ring(r), class: cls }, layers[parent]);
    },
    site(f, kind, { label = null, state = "" } = {}) {
      const [x, y] = P(f.geometry.coordinates);
      const outer = el("g", { transform: `translate(${x},${y})` }, layers.sites);
      const grp = el("g", { class: `m-site ${state}` }, outer);
      const s = cell * 0.36;
      if (kind === "hospital") {
        el("rect", { x: -s, y: -s, width: 2 * s, height: 2 * s, rx: s * 0.45, fill: state.includes("disabled") ? "#9a9a9f" : "#d93a4a", stroke: "#fff", "stroke-width": 2.5 }, grp);
        el("path", { d: `M${-s * 0.5},0H${s * 0.5}M0,${-s * 0.5}V${s * 0.5}`, stroke: "#fff", "stroke-width": s * 0.32, "stroke-linecap": "round" }, grp);
        if (state.includes("disabled")) el("path", { d: `M${-s * 1.3},${-s * 1.3}L${s * 1.3},${s * 1.3}`, stroke: "#1d1d1f", "stroke-width": 3 }, grp);
      } else {
        const color = kind === "water" ? "#2f7fc1" : "#16857a";
        const r = s * 0.72, chosen = state.includes("chosen"), existing = state.includes("existing");
        if (chosen) el("circle", { r: r * 2.1, fill: color, opacity: 0.16 }, grp);
        el("circle", { r, fill: chosen || existing ? color : "#fff", stroke: chosen || existing ? "#fff" : color,
          "stroke-width": chosen || existing ? 2.5 : 2 }, grp);
      }
      if (label) {
        const t = el("text", { x: s * 1.5, y: 4, class: "m-label" }, grp);
        t.textContent = label;
      }
      return grp;
    },
  };
  return api;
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
const featureById = (fc, id) => fc.features.find(f => (f.id ?? f.properties.facility_id ?? f.properties.intervention_id) === id);
const variantName = label => {
  const m = /·\s*([^()·]+?)\s*\(/.exec(label || "");
  return m ? m[1].trim() : label;
};
const panelUrl = params => "index.html?" + new URLSearchParams(params).toString();

// ---------- main ----------
async function init() {
  const [base, city, facilities] = await Promise.all([
    getJSON("sunum/atlasova_map.json"), getJSON("atlasova/city.json"), getJSON("atlasova/layers/facilities.geojson"),
  ]);
  const grid = city.plan_grid;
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
  const defaultCase = city.default_cases.flood;

  // hero
  makeMap($("#hero-svg"), base, { labels: false, draw: !REDUCED });

  story(base, city, facilities, floodDocs[defaultCase], hazards[defaultCase], grid);
  lab(base, city, facilities, floodCases, floodDocs, hazards, grid);
  hazardsSection(base, city, facilities, grid).catch(err => showError($("#hazard-text"), err));
  evidence().catch(err => showError($("#evidence-cards"), err));

  const notes = $("#limit-notes");
  notes.innerHTML = (city.limitations || []).map(t => `<li>${esc(t)}</li>`).join("");
  const atlasLink = panelUrl({ city: "atlasova", case: defaultCase, budget: grid.default_budget, threshold: grid.default_threshold_min }) + "#sel";
  $("#panel-link").href = atlasLink;
  $("#closing-link").href = atlasLink;
  reveal();
}

function showError(target, err) {
  target.innerHTML = `<p class="muted">Bu bölümün verisi okunamadı (${esc(err.message)}). Ayrıntılı panel aynı veriyi gösterir.</p>`;
}

// ---------- 2 · story ----------
function story(base, city, facilities, doc, hazard, grid) {
  const map = makeMap($("#story-svg"), base, { draw: !REDUCED });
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
  $("#bottleneck-steps").innerHTML = pair.map(s => `<li>${esc(s.label.replace(/ onarımı$/, ""))} <span class="muted">· ${num(s.cost_units)} birim</span></li>`).join("");

  // layers
  for (const f of hazard.features) {
    if (f.properties.layer === "flood_extent") map.polygon(f.geometry, "m-flood", "flood");
  }
  const closed = hazard.features.filter(f => f.properties.status === "closed");
  for (const f of closed) map.segment(f.geometry.coordinates, "m-closed", "hazard", map.cell * 0.13);
  const pairIds = new Set(pair.flatMap(s => s.segment_ids || [s.intervention_id]));
  for (const f of closed.filter(f => pairIds.has(f.id))) map.segment(f.geometry.coordinates, "m-focus", "focus", map.cell * 0.9);
  const fixes = plan.steps.map(s => featureById(hazard, s.intervention_id)).filter(Boolean)
    .map(f => map.segment(f.geometry.coordinates, "m-fix", "fixes", map.cell * 0.2));
  const hospitalNodes = hospitals.map(f => map.site(f, "hospital", { label: f.properties.name, state: "hidden" }));

  const caption = $("#story-caption"), leg = $("#story-legend");
  const states = {
    city: () => { set({ flood: 0, hazard: 0, fixes: 0, labels: 1 }); hospitalNodes.forEach(n => n.classList.add("hidden")); caption.textContent = "Atlasova · sentetik test şehri"; legend(leg, []); },
    districts: () => { states.city(); legend(leg, [["#4a8fc9", "Nehir ve kanal"]]); },
    hospitals: () => { set({ flood: 0, hazard: 0, fixes: 0, labels: 1 }); hospitalNodes.forEach(n => n.classList.remove("hidden"));
      caption.textContent = `Afet öncesi · ${num(plan.threshold_min)} dk araçla hastane`; legend(leg, [["#d93a4a", "Hastane", true]]); },
    flood: () => { states.hospitals(); set({ flood: 1, hazard: 1, labels: 0 });
      caption.textContent = `${doc.label} · senaryo`; legend(leg, [["rgba(74,143,201,.45)", "Taşkın alanı"], ["#c9302c", "Kapalı yol"], ["#d93a4a", "Hastane", true]]); },
    bottleneck: () => { states.flood(); focus(true); },
    plan: () => { states.flood(); fixes.forEach(f => f.classList.add("on")); set({ fixes: 1 });
      caption.textContent = `Plan · bütçe ${num(plan.budget_units)} birim`; legend(leg, [["#c9302c", "Kapalı yol"], ["#1f7a3a", "Onarılan yol"], ["#d93a4a", "Hastane", true]]); },
  };
  function focus(on) { map.layers.focus.querySelectorAll(".m-focus").forEach(p => p.classList.toggle("on", on)); }
  function set(vis) {
    focus(false);
    if (!vis.fixes) fixes.forEach(f => f.classList.remove("on"));
    for (const [k, v] of Object.entries(vis)) map.show(k, !!v);
  }
  states.city();

  const steps = [...document.querySelectorAll(".step")];
  const io = new IntersectionObserver(entries => {
    for (const e of entries) if (e.isIntersecting) {
      steps.forEach(s => s.classList.toggle("active", s === e.target));
      (states[e.target.dataset.step] || states.city)();
    }
  }, { rootMargin: "-45% 0px -45% 0px" });
  steps.forEach(s => io.observe(s));
}

// ---------- 3 · lab ----------
function lab(base, city, facilities, cases, docs, hazards, grid) {
  const map = makeMap($("#lab-svg"), base, { labels: false });
  const state = { caseId: city.default_cases.flood, budget: grid.default_budget };
  const threshold = grid.default_threshold_min;
  const hospitals = facilities.features.filter(f => f.properties.type === "hospital");

  const seg = (target, items, current, onPick) => {
    target.innerHTML = items.map(([value, text]) =>
      `<button role="radio" aria-checked="${value === current}" data-v="${esc(value)}">${esc(text)}</button>`).join("");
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
    if (!bars.children.length) bars.innerHTML = rows.map(([k, t]) => `<div class="bar-row ${k}"><span>${t}</span><b data-k="${k}">0</b><div class="track"><div class="fill"></div></div></div>`).join("");
    for (const [k, , v] of rows) {
      tween(bars.querySelector(`b[data-k="${k}"]`), v);
      bars.querySelector(`.${k} .fill`).style.width = `${(100 * v / max).toFixed(1)}%`;
    }

    // steps
    const list = $("#lab-steps");
    list.innerHTML = plan.steps.length ? plan.steps.map(s =>
      `<li tabindex="0" data-id="${esc(s.intervention_id)}"><span>${esc(s.label)}${s.step_group ? ' <em class="muted">· birlikte</em>' : ""}</span><small>${num(s.cost_units)} birim · +${num(s.gain_pop_est)}</small></li>`).join("")
      : `<li class="empty">${plan.budget_units > 0 ? "Bu bütçe, birlikte açılması gereken parçalara yetmiyor. Hiçbir onarım erişimi geri getirmiyor." : "Bütçe yok, onarım yapılmıyor."}</li>`;
    if (!plan.steps.length && gain === 0 && plan.disrupted.accessible_pop_est === plan.before.accessible_pop_est) {
      list.innerHTML = `<li class="empty">Bu senaryoda yol kapanması erişimi düşürmüyor. Onarıma gerek kalmıyor.</li>`;
    }

    // methods
    const names = { greedy: "Önerilen plan", cheapest: "En ucuz önce", random: "Rastgele", exhaustive: "Tam arama" };
    const comps = (plan.comparisons || []).filter(c => names[c.method]);
    const best = Math.max(1, ...comps.map(c => c.gain_accessible_pop_est || 0));
    $("#lab-methods").innerHTML = comps.map(c => {
      const v = c.gain_accessible_pop_est || 0;
      const extra = c.method === "random" && c.completed_runs ? ` <small class="muted">(${num(c.completed_runs)} deneme)</small>` : "";
      return `<div class="method ${c.method === "greedy" ? "best" : ""}"><span>${names[c.method]}${extra}</span><div class="track"><div class="fill" style="width:${(100 * v / best).toFixed(1)}%"></div></div><b>+${num(v)}</b></div>`;
    }).join("");

    // map
    map.clear("flood", "hazard", "fixes", "sites", "focus");
    for (const f of hazard.features) if (f.properties.layer === "flood_extent") map.polygon(f.geometry, "m-flood", "flood");
    const closed = hazard.features.filter(f => f.properties.status === "closed");
    const chosen = new Set(plan.steps.map(s => s.intervention_id));
    for (const f of closed) if (!chosen.has(f.id)) map.segment(f.geometry.coordinates, "m-closed", "hazard", map.cell * 0.13);
    const fixes = closed.filter(f => chosen.has(f.id)).map(f => map.segment(f.geometry.coordinates, "m-fix", "fixes", map.cell * 0.2));
    requestAnimationFrame(() => requestAnimationFrame(() => fixes.forEach(p => p.classList.add("on"))));
    const disabled = new Set(plan.disabled_facility_ids || []);
    for (const h of hospitals) map.site(h, "hospital", { state: disabled.has(h.properties.facility_id) ? "disabled" : "" });

    list.querySelectorAll("li[data-id]").forEach(li => {
      const go = () => {
        map.clear("focus");
        const f = featureById(hazard, li.dataset.id);
        if (f) map.segment(f.geometry.coordinates, "m-focus on", "focus", map.cell * 0.9);
      };
      li.addEventListener("mouseenter", go); li.addEventListener("focus", go); li.addEventListener("click", go);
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
    const link = panelUrl({ city: "atlasova", case: state.caseId, budget: plan.budget_units, threshold }) + "#sel";
    $("#panel-link").href = link;
  }
  update();
}

// ---------- 4 · other hazards ----------
async function hazardsSection(base, city, facilities, grid) {
  const eqId = city.default_cases.earthquake;
  const [eqDoc, eqHaz, heatDoc, heatGrid, drDoc, drFc] = await Promise.all([
    getJSON(`atlasova/scenarios/earthquake/${eqId}/plans.json`), getJSON(`atlasova/scenarios/earthquake/${eqId}/hazard.geojson`),
    getJSON("atlasova/scenarios/heat/heat/plans.json"), getJSON("atlasova/layers/heat_priority_grid.geojson"),
    getJSON("atlasova/scenarios/drought/drought_water/plans.json"), getJSON("atlasova/scenarios/drought/drought_water/forecast.json"),
  ]);
  const resCoords = base.reservoirs.map(r => r.coords);
  const map = makeMap($("#hazard-svg"), base, { labels: false, extra: resCoords });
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
      map.show("heat", false);
      for (const f of eqHaz.features) {
        if (f.properties.layer === "segment") {
          const p = Number(f.properties.closure_probability) || 0;
          if (p < 0.05) continue;
          const path = map.segment(f.geometry.coordinates, "m-closed", "hazard", map.cell * (0.06 + 0.22 * p));
          path.setAttribute("opacity", (0.25 + 0.75 * p).toFixed(2));
          path.removeAttribute("stroke-dasharray");
          path.style.strokeDasharray = "none";
        } else if (f.properties.layer === "epicenter") {
          const [x, y] = map.P(f.geometry.coordinates);
          for (const r of [1, 2.2, 3.4]) el("circle", { cx: x, cy: y, r: map.cell * r, fill: "none", stroke: "#c9302c", "stroke-width": 1.5, opacity: 0.6 / r }, map.layers.hazard);
          el("circle", { cx: x, cy: y, r: map.cell * 0.22, fill: "#c9302c" }, map.layers.hazard);
        }
      }
      const fixes = plan.steps.map(s => featureById(eqHaz, s.intervention_id)).filter(Boolean)
        .map(f => map.segment(f.geometry.coordinates, "m-fix", "fixes", map.cell * 0.22));
      requestAnimationFrame(() => requestAnimationFrame(() => fixes.forEach(p => p.classList.add("on"))));
      byType("hospital").forEach(h => map.site(h, "hospital"));
      text.innerHTML = `<p class="eyebrow">Deprem · “olursa” senaryosu</p>
        <h3>${esc(variantName(eqDoc.label))} senaryoda ${sc.magnitude ? `M${esc(String(sc.magnitude).replace(".", ","))} ` : ""}sarsıntı.</h3>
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
      map.clear("heat");
      for (const f of heatGrid.features) {
        const t = (f.properties.heat_priority || 0) / maxS;
        const path = el("path", { d: map.ring(f.geometry.coordinates[0]), class: "m-cell",
          fill: `rgba(${Math.round(244 - 30 * t)},${Math.round(170 - 110 * t)},${Math.round(90 - 60 * t)},${(0.08 + 0.5 * t).toFixed(2)})` }, map.layers.heat);
        path.setAttribute("stroke", "none");
      }
      map.show("heat", true);
      byType("cooling_existing").forEach(f => map.site(f, "cooling", { state: "existing" }));
      byType("cooling_candidate").forEach(f => map.site(f, "cooling", { state: chosen.has(f.properties.facility_id) ? "chosen" : "" }));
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
      map.show("heat", false);
      byType("water_point_existing").forEach(f => map.site(f, "water", { state: "existing" }));
      byType("water_point_candidate").forEach(f => map.site(f, "water", { state: chosen.has(f.properties.facility_id) ? "chosen" : "" }));
      for (const r of base.reservoirs) {
        const [x, y] = map.P(r.coords);
        el("ellipse", { cx: x, cy: y, rx: map.cell * 1.1, ry: map.cell * 0.7, fill: "#4a8fc9", opacity: 0.55 }, map.layers.hazard);
        const right = x > 820;
        const t = el("text", { x: right ? x + map.cell * 1.1 : x, y: y + map.cell * 1.35, "text-anchor": right ? "end" : "middle", class: "m-label" }, map.layers.hazard);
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
      legend(leg, [["#2f7fc1", "Mevcut veya önerilen", true], ["hollow:#2f7fc1", "Diğer aday", true], ["#4a8fc9", "Baraj", true]]);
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
  const x0 = L;
  const band = lo.map((v, i) => `${X(i)},${Y(hi[i])}`).join(" ") + " " + lo.map((v, i) => `${X(n - 1 - i)},${Y(lo[n - 1 - i])}`).join(" ");
  const pt = [`${x0},${Y(fc.current_fill_pct)}`, ...f.point.map((v, i) => `${X(i)},${Y(v)}`)].join(" ");
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" role="img" aria-label="Baraj doluluk tahmini">
    <polygon points="${band}" fill="rgba(74,143,201,.18)"/>
    ${typeof thr === "number" ? `<line x1="${L}" x2="${W - R}" y1="${Y(thr)}" y2="${Y(thr)}" stroke="#c9302c" stroke-dasharray="4 4"/>
      <text x="${W - R}" y="${Y(thr) - 5}" text-anchor="end">alarm eşiği %${num(thr)}</text>` : ""}
    <polyline points="${pt}" fill="none" stroke="#2f7fc1" stroke-width="2.5" stroke-linejoin="round"/>
    <circle cx="${x0}" cy="${Y(fc.current_fill_pct)}" r="4" fill="#2f7fc1"/>
    <text x="${x0}" y="${H - 6}">${esc(fc.current_month || "")}</text>
    <text x="${W - R}" y="${H - 6}" text-anchor="end">${esc(f.dates[n - 1])}</text>
    <text x="2" y="${Y(maxV - 3) + 4}">%${num(maxV - 3)}</text>
    <text x="2" y="${Y(minV + 3) + 4}">%${num(minV + 3)}</text>
  </svg>`;
}

// ---------- 5 · evidence ----------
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
      ${(d.result_or_gap?.metrics || []).slice(0, 2).map(m => `<div class="metric"><b>${esc(m.value)}</b><span>${esc(m.label)}</span></div>`).join("")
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

/* Resilience Atlas static site. Every number comes from public/data/ (scripts/export_web.py). */
"use strict";

const nf = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const pct = new Intl.NumberFormat("tr-TR", { style: "percent", maximumFractionDigits: 1 });
const STATUS_TEXT = { READY: "✓ hazır", DEGRADED: "⚠ kısıtlı", MISSING: "✕ veri yok", SOURCE_ONLY: "Kaynak kartı" };
const MODULE_TEXT = { city: "Şehir verisi", flood: "Sel", earthquake: "Deprem", heat: "Sıcak hava", drought: "Kuraklık ve su",
  greening: "Ağaçlandırma ve gölgelendirme", heat_observation: "Isı gözlemi", health_context: "Sağlık bağlamı" };
const METHOD_TEXT = { greedy: "Greedy (bizim yöntem)", random: "Rastgele (10 seed ort.)", cheapest: "En ucuz önce", exhaustive: "Tam arama" };
const SERVICE_TEXT = { hospital: "Hastane (araç)", cooling: "Serinleme merkezi (yaya)", water: "Su dağıtım noktası (yaya)", greening: "Ağaçlandırma / gölgelik (yaya)" };
const ALARM_MISSING_TEXT = "Alarm zamanı hesaplanamadı (baraj doluluk verisi yok)";
const isOsmProxy = () => Boolean(state.city && state.city.heat_context_file);
const stepTypeLabel = (type, proxy = isOsmProxy()) =>
  (proxy && type === "cooling_center") ? "gölgeleme/serinleme müdahale adayı" : (type || "");
const stepLabel = (label, type, proxy = isOsmProxy()) => {
  const text = String(label || "");
  return (proxy && type === "cooling_center")
    ? text.replace(/noktasını aç/gi, "gölgeleme/serinleme müdahale adayı")
    : text;
};
// F04: where an unnamed road step is: nearest named road or coordinate (from the published plan file).
const stepPlaceHtml = s => !/^Yol segmenti /.test(String(s.label || "")) ? ""
  : s.near_road ? `<br><span class="small muted">${esc(s.near_road)} yakını</span>`
  : Array.isArray(s.location) ? `<br><span class="small muted">${s.location[1].toFixed(4)}, ${s.location[0].toFixed(4)}</span>` : "";
const state = {
  index: null, city: null, cityId: null, cache: new Map(), maps: [], leafletMaps: [],
  citySeq: 0, routeSeq: 0, guideHidden: true, verMismatch: false,
  sel: { case: null, variant: null, service: null, budget: null, threshold: null, method: "greedy", stage: "after", version: null, focus: null, objective: null },
};
function loadGuidePref() {
  try { return localStorage.getItem("ra_guide_open") !== "1"; } catch { return true; }
}
function saveGuidePref(hidden) {
  try { localStorage.setItem("ra_guide_open", hidden ? "0" : "1"); } catch { /* ignore */ }
}

const $ = (sel, root = document) => (root && root.querySelector ? root.querySelector(sel) : null);
const $$ = (sel, root = document) => (root && root.querySelectorAll ? [...root.querySelectorAll(sel)] : []);
const num = v => (v === null || v === undefined || Number.isNaN(v)) ? "unknown" : nf.format(v);
const num1 = v => (v === null || v === undefined) ? "unknown" : nf1.format(v);
const num2 = v => (v === null || v === undefined || Number.isNaN(v)) ? "unknown" : nf2.format(v);
const frac = v => (v === null || v === undefined) ? "unknown" : pct.format(v);
const badge = s => `<span class="badge ${esc(s)}">${esc(STATUS_TEXT[s] || s)}</span>`;

function readUrlSelection() {
  try {
    const p = new URL(location.href).searchParams;
    state.sel.case = p.get("case") || null;
    state.sel.variant = p.get("variant") || null;
    state.sel.service = p.get("service") || null;
    state.sel.budget = p.get("budget") !== null ? Number(p.get("budget")) : null;
    state.sel.threshold = p.get("threshold") !== null ? Number(p.get("threshold")) : null;
    state.sel.method = p.get("method") || "greedy";
    state.sel.stage = p.get("stage") || "after";
    state.sel.version = p.get("version") || null;
    state.sel.focus = p.get("focus") || null;
    state.sel.objective = p.get("objective") === "heat_weighted" ? "heat_weighted" : null;
  } catch { /* non-URL environment */ }
}
function syncUrl(updates = {}) {
  Object.assign(state.sel, updates);
  try {
    const url = new URL(location.href);
    if (state.cityId) url.searchParams.set("city", state.cityId);
    for (const k of ["case", "variant", "service", "budget", "threshold", "method", "stage", "version", "objective"]) {
      const v = state.sel[k];
      if (v === null || v === undefined || v === "" || Number.isNaN(v)) url.searchParams.delete(k);
      else url.searchParams.set(k, String(v));
    }
    history.replaceState(null, "", url);
  } catch { /* stub */ }
}
function cleanupMaps() {
  for (const m of state.leafletMaps) { try { if (m && m.remove) m.remove(); } catch { /* ignore */ } }
  state.leafletMaps = [];
  state.maps = [];
}

async function getJSON(path) {
  if (!state.cache.has(path)) {
    state.cache.set(path, fetch(`${DATA}/${path}`).then(r => {
      if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
      return r.json();
    }).catch(err => { state.cache.delete(path); throw err; })); // a failed request can be retried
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
  return `<div class="table-wrap"><table><thead><tr>${th}</tr></thead><tbody>${tr || `<tr><td colspan="${headers.length}" class="muted">kayıt yok</td></tr>`}</tbody></table></div>`;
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

function sourceLink(url, label) {
  try {
    const target = new URL(url);
    if (target.protocol === "https:" || target.protocol === "http:") {
      return `<a href="${esc(target.href)}" rel="noopener">${esc(label)}</a>`;
    }
  } catch (_) { /* Kaynak URL'si eksik veya geçersiz. */ }
  return esc(label);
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
  cooling_proposed: "#6b3fa0", water_point_existing: "#1d4ed8", water_point_candidate: "#93c5fd" };
const ACCESS_COLOR = { existing: "#3269a8", gained: "#18834a", inaccessible: "#b54035", unmapped: "#8c8c8c" };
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
  // Point layers keep their own colours: access cells by status, facilities by type
  // (otherwise the population or core fallback below hides them on the Leaflet map).
  if (f.geometry?.type === "Point" && p.access_status) {
    return { stroke: false, fillColor: ACCESS_COLOR[p.access_status] || "#999", fillOpacity: p.access_status === "gained" ? 0.95 : 0.6 };
  }
  if (f.geometry?.type === "Point" && FAC_COLOR[p.type]) {
    const proposed = p.type === "cooling_proposed";
    return { color: proposed ? "#fff" : "#222", weight: proposed ? 2 : 1, fillColor: FAC_COLOR[p.type], fillOpacity: 0.95 };
  }
  if (p.closure_probability !== undefined) {
    const t = p.closure_probability;
    return { color: t >= 0.3 ? "#b71c1c" : t >= 0.1 ? "#ef6c00" : "#fbc02d", weight: p.class === "bridge" ? 5 : 3 };
  }
  if (p.status === "closed") return STYLE.closed;
  if (p.status === "slow") return STYLE.slow;
  if (opts.uhiMode === "persistent_heat_island" && window.BarcelonaMultidate) {
    return window.BarcelonaMultidate.stylePersistentHeatFeature(f);
  }
  if (opts.uhiMode) {
    const v = p[opts.uhiMode];
    if (v === null || v === undefined) {
      return { color: "#94a3b8", weight: 0.5, fillColor: "#cbd5e1", fillOpacity: 0.45 };
    }
    const st = opts.uhiStats || {};
    const [lo, hi] = opts.uhiMode === "lst_c" ? [st.lst_min_c, st.lst_max_c]
      : opts.uhiMode === "ndvi" ? [st.ndvi_min, st.ndvi_max]
      : [st.priority_min, st.priority_max];
    const span = (hi !== undefined && lo !== undefined && hi > lo) ? (hi - lo) : 1;
    const t = Math.max(0, Math.min(1, (v - (lo ?? 0)) / span));
    if (opts.uhiMode === "ndvi") {
      const r = Math.round(217 - 196 * t), g = Math.round(160 - 32 * t + 40 * Math.sin(Math.PI * t)), b = Math.round(80 - 19 * t);
      return { color: "#475569", weight: 0.4, fillColor: `rgb(${r},${Math.min(255, g)},${b})`, fillOpacity: 0.72 };
    }
    const r = Math.round(254 - 69 * t), g = Math.round(240 - 212 * t), b = Math.round(138 - 110 * t);
    return { color: "#475569", weight: 0.4, fillColor: `rgb(${r},${g},${b})`, fillOpacity: 0.72 };
  }
  if (p.heat_priority !== undefined) {
    const t = p.heat_priority;
    return { stroke: false, fillColor: `rgba(${Math.round(255)},${Math.round(220 - 190 * t)},${Math.round(120 - 110 * t)},0.6)`, fillOpacity: 1 };
  }
  if (p.debris_risk_index !== undefined && p.closure_probability === undefined) {
    const t = Math.max(0, Math.min(1, Number(p.debris_risk_index) || 0));
    return { color: "#64748b", weight: 1, fillColor: `rgba(${Math.round(254 - 70 * t)},${Math.round(226 - 175 * t)},${Math.round(170 - 145 * t)},0.48)`, fillOpacity: 1 };
  }
  if (p.pop_est !== undefined) return { stroke: false, fillColor: popColor(p.pop_est, opts.popMax), fillOpacity: 1 };
  if (p.highway !== undefined) return STYLE.road;
  return STYLE.core;
}
function describe(p) {
  if (p && (p.persistent_heat_island !== undefined || p.lst_median_c !== undefined) && window.BarcelonaMultidate) return window.BarcelonaMultidate.describePersistentHeatFeature(p);
  if (p?.facility_role) return `<strong>${esc(p.name||p.facility_id)}</strong><br>${esc(({official:"Resmî kayıtlı merkez",osm_proxy:"OSM proxy",candidate:"Varsayımsal aday"})[p.facility_role])}<br>${esc(p.facility_typology||p.osm_tag||"unknown")} · ${esc(p.space_type||"unknown")}<br>Saat: ${esc(Array.isArray(p.hours)?p.hours.join(" · "):p.hours||"unknown")}<br>Kapasite: ${esc(p.capacity??"unknown")}<br>${sourceLink(p.detail_url||p.source_url||p.source,"Kaynak")}`;
  if (p && p.debris_risk_index !== undefined && (p.mahalle_adi || p.ilce_adi) && p.closure_probability === undefined) {
    const title = p.mahalle_adi ? `${esc(p.ilce_adi || "")} · ${esc(p.mahalle_adi)}` : esc(p.ilce_adi);
    const lines = [
      `<strong>${title}</strong>`,
      `Bina toplamı: ${num(p.bina_toplam)} (1980 öncesi: ${frac(p.share_pre1980)})`,
      `Kat dağılımı: 1–4 kat ${num(p.kat_1_4)} · 5–9 kat ${num(p.kat_5_9)} · 9–19 kat ${num(p.kat_9_19)}`,
      `5+ kat oranı: ${frac(p.share_5plus_kat)}`,
      `İBB Mw 7,5 çok ağır+ağır hasarlı bina: ${num((p.cok_agir_hasarli || 0) + (p.agir_hasarli || 0))}`,
      `Moloz risk indeksi (SCENARIO): ${num1((p.debris_risk_index || 0) * 100)} / 100`,
    ];
    return lines.join("<br>");
  }
  const parts = [];
  for (const [k, v] of Object.entries(p || {})) {
    if (v !== null && v !== "" && typeof v !== "object") parts.push(`${esc(k)}: ${esc(v)}`);
  }
  return parts.slice(0, 8).join("<br>");
}
const ASSUMPTION_TR = {
  "All 155 registered official facilities treated as usable hypothetically; unknown hours and closures not resolved.": "Kayıtlı 155 resmî tesisin tamamı açık varsayıldı; bilinmeyen saatler ve kapanışlar çözülmedi.",
  "OSM proxy assumes parks/gardens available; no measured cooling effectiveness.": "OSM kıyası park ve bahçeleri kullanılabilir sayar; ölçülmüş serinletme etkisi yok.",
  "2025 WorldPop and Landsat with 2026 OSM and municipal registry; retrospective scenario not observed event access.": "Nüfus ve uydu verisi 2025, yol ağı ve tesis kaydı 2026 tarihli; gözlenmiş erişim değil, geriye dönük senaryo.",
  "One scenario cost unit per square point; no verified monetary or engineering costs, capacities or physical intervention effects.": "Her meydan 1 senaryo birimi; doğrulanmış para, mühendislik maliyeti, kapasite veya fiziksel etki yok.",
};
const featureKey = p => (p && (p.intervention_id || p.facility_id)) || null;
const HIGHLIGHT = { color: "#7c3aed", weight: 9, opacity: 1 };
function makeMap(el, layers, bbox) {
  // Returns { focus(key, label), remove() }: zoom to and highlight the features of one plan step.
  state.maps.push(el);
  if (window.L) {
    if (el._resilienceMap) { if (el._resilienceMap.stop) el._resilienceMap.stop(); el._resilienceMap.remove(); el._resilienceMap = null; }
    const map = L.map(el, { preferCanvas: true });
    el._resilienceMap = map;
    state.leafletMaps.push(map);
    // Synthetic cities sit at lon/lat ~0 (open sea on OSM tiles): draw them on a plain land background instead.
    if (state.city && state.city.kind === "SYNTHETIC") el.style.background = "#f4f1ea";
    else L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18, attribution: "© OpenStreetMap contributors (ODbL)" }).addTo(map);
    if (state.streets) {
      const st = state.streets, ring = r => [r.map(([x, y]) => [y, x])];
      for (const d of st.districts) L.polygon(ring(d.ring), { stroke: false, fillColor: "#e9e3d6", fillOpacity: 0.7, interactive: false }).addTo(map);
      for (const w of st.water) L.polyline(w.coords.map(([x, y]) => [y, x]), { color: "#9cc3e4", weight: w.kind === "river" ? 10 : 4, interactive: false }).addTo(map);
      for (const r of st.roads) L.polyline(r.coords.map(([x, y]) => [y, x]), { color: r.bridge ? "#8a8378" : "#ffffff",
        weight: r.class === "arterial" ? 4 : 2, interactive: false }).addTo(map);
    }
    const byKey = new Map();
    for (const layer of layers) {
      if (!layer.data) continue;
      L.geoJSON(layer.data, {
        style: f => featureStyle(f, layer),
        pointToLayer: (f, latlng) => L.circleMarker(latlng, {
          radius: f.properties.layer === "epicenter" ? 9 : f.properties.access_status === "gained" ? 4.5 : f.properties.access_status ? 3 : f.properties.type === "cooling_proposed" ? 9 : f.properties.type === "cooling_candidate" ? 3.5 : 5, weight: 1, color: "#222",
          fillColor: f.properties.layer === "epicenter" ? "#000" : (ACCESS_COLOR[f.properties.access_status] || FAC_COLOR[f.properties.type] || "#999"),
          fillOpacity: 0.95 }),
        onEachFeature: (f, l) => {
          l.bindPopup(describe(f.properties));
          const k = featureKey(f.properties);
          if (k) {
            if (!byKey.has(k)) byKey.set(k, []); byKey.get(k).push({ l, f, layer });
            // D3: let the page select the matching list row when a feature is clicked on the map.
            if (l.on) l.on("click", () => el.dispatchEvent(new CustomEvent("map-select", { detail: { key: k } })));
          }
        },
      }).addTo(map);
    }
    map.fitBounds([[bbox[1], bbox[0]], [bbox[3], bbox[2]]], { padding: [10, 10] });
    let lit = [];
    return {
      has(key) { return Boolean(byKey.get(key)?.length); },
      remove() { try { if (map && map.remove) map.remove(); } catch { /* ignore */ } },
      focus(key, label) {
        for (const { l, f, layer } of lit) l.setStyle(l.setRadius ? { radius: 5, weight: 1, color: "#222" } : featureStyle(f, layer));
        lit = byKey.get(key) || [];
        if (!lit.length) return false;
        for (const { l } of lit) {
          l.setStyle(l.setRadius ? { radius: 10, weight: 3, color: HIGHLIGHT.color } : HIGHLIGHT);
          if (l.bringToFront) l.bringToFront();
        }
        const group = L.featureGroup(lit.map(x => x.l));
        map.fitBounds(group.getBounds(), { padding: [40, 40], maxZoom: 16, animate: false });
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
        out += `<circle${dk} cx="${X(g.coordinates[0])}" cy="${Y(g.coordinates[1])}" r="${f.properties.access_status ? 3 : 5}" fill="${ACCESS_COLOR[f.properties.access_status] || FAC_COLOR[f.properties.type] || "#000"}" stroke="#222"/>`;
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
  const svgEl = el.querySelector ? el.querySelector("svg") : null;
  if (svgEl && svgEl.addEventListener) svgEl.addEventListener("click", ev => {
    const k = ev.target?.closest?.("[data-key]")?.getAttribute("data-key");
    if (k) el.dispatchEvent(new CustomEvent("map-select", { detail: { key: k } }));
  });
  return {
    has(key) { return extent.has(key); },
    remove() {},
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
function howCalculatedHtml(doc, plan) {
  const c = state.city || {};
  const srcs = (c.sources || []).map(s => `${s.id} (${s.kind}${s.version ? `, ${s.version}` : ""})`).join(" · ") || "—";
  const impactNote = doc.hazard === "flood"
    ? (doc.assumptions || []).slice(0, 3).join(" ") || "Taşkın poligonu kesişim oranına göre kapalı/yavaş yol ve varsa devre dışı hastane."
    : doc.hazard === "earthquake"
      ? `M${num1(doc.scenario?.magnitude)} · derinlik ${num1(doc.scenario?.depth_km)} km · ${num(doc.realizations)} Monte Carlo tekrarı · GMPE: ${doc.gmpe?.status || "varsayımsal"}.`
      : doc.hazard === "drought"
        ? (doc.weighted_note || "Yağış/baraj göstergesi ve yaya su noktası kapsaması.")
        : (doc.weighted_note || "Şehir düzeyi ısı girdisi ve yaya serinleme/gölgelendirme kapsaması.");
  const net = (doc.hazard === "flood" || doc.hazard === "earthquake") ? "yönlü araç ağı (drive)" : "yönlü yaya ağı (walk)";
  const svc = SERVICE_TEXT[doc.service_type] || doc.service_type || "temel hizmet";
  const accessNote = `${svc} · ${net} · ${num1(plan.threshold_min)} dk eşik · core toplam ${num(plan.before.total_pop)} (eşlenen ${num(plan.before.mapped_pop)}, eşlenemeyen ${num(plan.before.unmapped_pop)}). Kapasite kısıtı yok (uncapacitated).`;
  const optNote = `Yöntem: ${METHOD_TEXT[state.sel.method] || "Greedy"} · bütçe ${num1(plan.budget_units)} (harcanan ${num1(plan.spent_units)}) · kısa liste: ${plan.shortlist_policy || "—"} (${num(plan.candidate_count)} / ${num(plan.total_candidate_count)} aday). Aynı bütçede rastgele (10 seed) ve en ucuz önce ile kıyaslandı.`;
  return `<details class="how-panel"><summary>Nasıl hesaplandı? · yöntem kaydı (4 durak · ${esc(c.run_id || doc.generated_at)})</summary>
    <div class="how-stops">
      <div class="how-stop"><strong>1 · Girdi ve veri tarihi</strong><p>${esc(srcs)}</p><p class="muted">Türler: ${(doc.source_kinds || []).map(esc).join(", ")} · koşu: <code>${esc(c.run_id || doc.generated_at)}</code></p></div>
      <div class="how-stop"><strong>2 · Yol / tesis etkisi</strong><p>${esc(impactNote)}</p>${plan.disabled_facility_ids?.length ? `<p class="muted">Devre dışı tesis (${plan.disabled_facility_ids.map(esc).join(", ")}): <strong>senaryo varsayımıdır (yapısal model çıktısı değildir)</strong>.</p>` : ""}</div>
      <div class="how-stop"><strong>3 · Erişim hesabı</strong><p>${esc(accessNote)}</p></div>
      <div class="how-stop"><strong>4 · Müdahale seçimi</strong><p>${esc(optNote)}</p><p class="muted"><a href="#kaynaklar">Tüm kaynak ve sınırları aç →</a></p></div>
    </div></details>`;
}
function planControls(doc, id) {
  const b = doc.budgets.map(v => `<option value="${v}">${num1(v)} birim</option>`).join("");
  const t = doc.thresholds_min.map(v => `<option value="${v}">${num1(v)} dk</option>`).join("");
  return `<div class="controls"><label>Bütçe <select id="${id}-b">${b}</select></label>
    <label>Erişim eşiği <select id="${id}-t">${t}</select></label>
    <button type="button" class="btn secondary" id="${id}-share">Bağlantıyı paylaş</button>
    <span class="share-msg" id="${id}-share-msg" aria-live="polite"></span>
    <span class="small muted">Önceden hesaplanmış seçenekler (scripts/run_scenarios.py)</span></div>`;
}
const VARIANT_LABEL = { cok_iyi: "Çok iyi · elverişli", orta: "Orta · referans", cok_kotu: "Çok kötü · stres", seri_eksik: "Baraj serisi eksik" };
const VARIANT_ORDER = { cok_iyi: 0, orta: 1, cok_kotu: 2, seri_eksik: 3 };
const sortVariants = list => [...list].sort((a, b) => (VARIANT_ORDER[a.variant] ?? 9) - (VARIANT_ORDER[b.variant] ?? 9));
function basisCardHtml(bc, open = false) {
  if (!bc) return "";
  const rows = [
    ["Değişen değişken", bc.decision_variable],
    ["Dayanak türü", bc.basis_type],
    ["Eşik ve yöntem", bc.threshold_method],
    ["Maliyet tablosu", bc.cost_table],
    ["Gerçek referans", bc.real_reference],
    ["Atlasova'ya aktarım", bc.transfer_to_atlasova],
    ["Model kuralı", bc.model_rule],
    ["Sentetik notu", bc.synthetic_notice],
  ].filter(([, v]) => v);
  return `<details class="basis-card"${open ? " open" : ""}><summary>Neden bu düzey? · senaryo dayanak kartı (${esc(VARIANT_LABEL[bc.variant_level] || bc.variant_level || "senaryo")})</summary>
    <dl class="basis-dl">${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl></details>`;
}
function renderHeroGuide() {
  const host = $("#hero-guide");
  if (!host) return;
  const hasAtlasova = state.index?.cities?.some(c => c.city_id === "atlasova");
  if (state.guideHidden) {
    host.innerHTML = `<div class="hero-inner"><div class="hero-top hero-compact"><p class="hero-lead small"><strong>Ne hesaplıyoruz?</strong> Afet senaryolarında temel hizmet erişiminin nerede bozulduğunu ve sabit bütçeyle ilk müdahaleleri karşılaştırır.</p>
      <div class="hero-actions">${hasAtlasova ? `<button type="button" class="btn secondary btn-sm" id="guide-try">Atlasova (kurgusal şehir)</button>` : ""}
        <a href="#kanit" class="btn secondary btn-sm">Gerçek şehirlerden kanıt</a>
        <button type="button" class="btn secondary btn-sm" id="guide-open" aria-expanded="false">Rehberi aç</button></div></div></div>`;
    const btn = $("#guide-open", host);
    if (btn) btn.addEventListener("click", () => { state.guideHidden = false; saveGuidePref(false); renderHeroGuide(); });
    const tryBtn = $("#guide-try", host);
    if (tryBtn) tryBtn.addEventListener("click", async () => {
      if (hasAtlasova) { state.sel.case = "atlasova_a1_sel_orta"; state.sel.budget = 4; state.sel.threshold = 10; location.hash = "#sel"; await selectCity("atlasova", { preserveSelection: true }); }
    });
    return;
  }
  const hasValencia = state.index?.cities?.some(c => c.city_id === "valencia_south");
  const steps = [
    { id: 1, title: "1 · Erişim kaybını gör", desc: "Atlasova orta sel: afet öncesi → sonrası fark", run: async () => {
      if (hasAtlasova) { state.sel.case = "atlasova_a1_sel_orta"; state.sel.budget = 4; state.sel.threshold = 10; location.hash = "#sel"; await selectCity("atlasova", { preserveSelection: true }); }
    }},
    { id: 2, title: "2 · Bütçeyi değiştir", desc: "Hazır bütçeyi 2 ↔ 4 değiştir; seri darboğaz ve KPI farkını gör", run: async () => {
      if (hasAtlasova) { state.sel.case = "atlasova_a1_sel_orta"; state.sel.budget = state.sel.budget === 2 ? 4 : 2; state.sel.threshold = 10; location.hash = "#sel"; await selectCity("atlasova", { preserveSelection: true }); }
    }},
    { id: 3, title: "3 · İlk müdahaleyi aç", desc: "Kuzey Köprüsü + yaklaşım yolunu haritada vurgula", run: async () => {
      if (hasAtlasova) { state.sel.case = "atlasova_a1_sel_orta"; state.sel.budget = 4; state.sel.threshold = 10; state.sel.focus = "ATL-S001"; location.hash = "#sel"; await selectCity("atlasova", { preserveSelection: true }); }
    }},
    { id: 4, title: "4 · Neden bu düzey?", desc: "Dayanak kartı ve 4 duraklı hesap zincirini aç", run: () => {
      const d = $(".basis-card") || $(".how-panel");
      if (d) { d.open = true; if (d.scrollIntoView) d.scrollIntoView({ behavior: "smooth", block: "nearest" }); }
    }},
    { id: 5, title: "5 · Gerçek şehir kanıtı", desc: "Gerçek şehirlerde aynı akışın kanıt kartlarını ve València/Manisa koşularını aç", run: async () => {
      location.hash = "#kanit";
      await route();
    }},
  ];
  host.innerHTML = `<div class="hero-inner">
    <div class="hero-top">
      <p class="hero-lead"><strong>Ne hesaplıyoruz?</strong> Afet senaryolarında hastane, su ve serinleme erişiminin nerede değiştiğini görün; aynı bütçeyle müdahaleleri karşılaştırın.</p>
      <div style="display:flex;gap:.4rem;flex-wrap:wrap">
        ${hasAtlasova ? `<button type="button" class="btn" id="guide-try">Atlasova'da dene</button>` : ""}
        <a href="#kanit" class="btn secondary">Gerçek şehirlerden kanıt</a>
        <button type="button" class="btn secondary" id="guide-close" aria-label="Rehberi kapat">Rehberi kapat</button>
      </div>
    </div>
    <div class="guide-steps" role="list">${steps.map(s => `<button type="button" class="guide-step${state.guideDone?.has(s.id) ? " done" : ""}" data-gstep="${s.id}"><strong>${esc(s.title)}</strong><span>${esc(s.desc)}</span></button>`).join("")}</div>
  </div>`;
  const closeBtn = $("#guide-close", host);
  if (closeBtn) closeBtn.addEventListener("click", () => { state.guideHidden = true; saveGuidePref(true); renderHeroGuide(); });
  const tryBtn = $("#guide-try", host);
  if (tryBtn) tryBtn.addEventListener("click", () => steps[0].run());
  for (const btn of $$("[data-gstep]", host)) {
    btn.addEventListener("click", async () => {
      const id = Number(btn.getAttribute("data-gstep"));
      state.guideDone = state.guideDone || new Set();
      state.guideDone.add(id);
      const st = steps.find(x => x.id === id);
      if (st) await st.run();
      renderHeroGuide();
    });
  }
}
function droughtDeadlineLabel(step, plan) {
  const st = step.deadline_status || plan?.drought_alarm_status?.status;
  if (st === "missing_evidence") return ALARM_MISSING_TEXT;
  if (st === "already_exceeded") return step.deadline_basis || `Eşik zaten aşıldı (${step.deadline_month || "güncel"})`;
  if (st === "date_computed" && step.deadline_month) return step.deadline_month;
  if (st === "not_crossed_in_horizon") return step.deadline_basis || "Hesaplandı: tahmin ufkunda eşik geçilmiyor";
  return step.deadline_month || ALARM_MISSING_TEXT;
}
function mapTitleHtml(cityName, caseName, serviceType, thresholdMin, extra = "") {
  const svc = SERVICE_TEXT[serviceType] || serviceType || "hizmet";
  const parts = [cityName, caseName, svc, thresholdMin !== null && thresholdMin !== undefined ? `${num1(thresholdMin)} dk eşik` : null, extra || null].filter(Boolean);
  return `<div class="map-title">${esc(parts.join(" · "))}</div>`;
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
      doc.u4_weighted_comparison ? "Isı ağırlıklı (SCENARIO, birimsiz) · DEGRADED (OSM proxy)" : plan.weighting === "uniform" ? "üniform ağırlık (DEGRADED): nüfus kapsamasıyla aynı" : "hücre bazlı öncelik; kişi değildir"),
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
    esc(METHOD_TEXT[c.method] || c.method), esc(c.status === "skipped" ? "Çalıştırılmadı (aday sayısı > 12)" : c.status === "timeout" ? "Eksik (süre doldu)" : "Tamamlandı"),
    c.status === "skipped" ? "Çalıştırılmadı" : c.status === "timeout" ? "Eksik" : c.gain_accessible_pop_est === null || c.gain_accessible_pop_est === undefined
      ? "Bilinmiyor" : num(c.gain_accessible_pop_est),
    c.min_gain_accessible_pop_est !== null && c.min_gain_accessible_pop_est !== undefined
      ? `${num(c.min_gain_accessible_pop_est)} – ${num(c.max_gain_accessible_pop_est)}` : "",
    c.spent_units === null || c.spent_units === undefined ? "" : num1(c.spent_units)]);
  const proxy = doc.access_basis === "osm_proxy" || isOsmProxy();
  const steps = plan.steps.map(s => [String(s.order),
    `${esc(stepLabel(s.label, s.type, proxy))}${s.step_group ? ` <span class="badge">${esc(s.step_group)}</span>` : ""}${stepPlaceHtml(s)}`,
    esc(stepTypeLabel(s.type, proxy)), num1(s.cost_units), num(s.gain_pop_est),
    num(s.cumulative_pop_est), num1(s.cumulative_cost), esc(doc.hazard === "drought" ? droughtDeadlineLabel(s, plan) : (s.deadline_month || ""))]);
  const stepHeaders = ["Sıra", "Müdahale", "Tür", "Maliyet", "Ek erişim (kişi)", "Kümülatif (kişi)", "Kümülatif maliyet"];
  if (doc.hazard === "drought") stepHeaders.push("En geç kurulum / alarm durumu");
  const disabled = plan.disabled_facility_ids?.length
    ? `<p class="warn">Afet alanında kalan ${num(plan.disabled_facility_ids.length)} hastane senaryo boyunca devre dışı sayıldı: ${plan.disabled_facility_ids.map(esc).join(", ")}</p>` : "";
  const cap = plan.capacity_utilization;
  const capHtml = cap?.facilities?.length ? `<details><summary class="small">Tesis yükü (planın ardından en yakın tesise atanan kişi)${cap.overloaded_ids.length ? ` · <span class="warn">${num(cap.overloaded_ids.length)} tesis kapasite üstünde</span>` : ""}</summary>
    ${table(["Tesis", "Atanan (kişi)", "Kapasite", "Doluluk"], cap.facilities.map(f => [esc(f.facility_id), num(f.assigned_pop_est),
      f.capacity === null || f.capacity === undefined ? "bilinmiyor" : num(f.capacity),
      f.utilization_ratio === null || f.utilization_ratio === undefined ? "—" : `%${num1(f.utilization_ratio * 100)}`]), [1, 2, 3])}
    <p class="small muted">Plan kapasiteyi kısıt olarak kullanmaz; bu tablo yalnız yük dağılımını gösterir.</p></details>` : "";
  return `${disabled}<div class="grid">${cards.join("")}</div>
    ${howCalculatedHtml(doc, plan)}
    <h3>Yol haritası (adım adım)</h3><div id="${opts.id || ""}-focus-warn" class="warn" hidden></div>
    <div class="steps">${table(stepHeaders, steps.map(r => doc.hazard === "drought" ? r : r.slice(0, 7)), [3, 4, 5, 6])}</div>
    ${plan.steps.length ? `<p class="small muted">Bir adıma tıklayınca harita o müdahaleye yaklaşır ve vurgular. <a href="#eylem">Şehir eylem planında aç →</a></p>` : ""}
    ${capHtml}
    <h3>Aynı bütçe ve aday havuzuyla yöntem kıyası</h3>
    ${table(["Yöntem", "Durum", "Ek erişim (kişi)", "Rastgele aralığı", "Harcanan"], comp, [2, 3, 4])}
    <p class="small muted"><strong>Model içi kıyas:</strong> aynı varsayımlar altında yöntemler arası fark. Gerçek olayla dış doğrulama değildir.
      Aday listesi politikası: ${esc(plan.shortlist_policy || "unknown")} · aday ${num(plan.candidate_count)} / ${num(plan.total_candidate_count)}.
      Greedy optimum garantisi vermez.</p>
    ${plan.warnings?.length ? `<details><summary class="small">Uyarılar (${plan.warnings.length})</summary><ul class="tight small">${plan.warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul></details>` : ""}
    ${doc.u4_weighted_comparison ? u4ComparisonHtml(doc.u4_weighted_comparison, plan) : ""}`;
}
function u4ComparisonHtml(u4, plan) {
  const row = (u4.plan_comparisons || []).find(
    r => Number(r.threshold_min) === Number(plan.threshold_min) && Number(r.budget_units) === Number(plan.budget_units)
  );
  if (!row) return "";
  const sens = (u4.sensitivity || []).find(
    s => Number(s.threshold_min) === Number(plan.threshold_min) && Number(s.budget_units) === Number(plan.budget_units)
  );
  const wm = u4.weight_metadata || {};
  const p = wm.params || {};
  const pa = row.plan_a_uniform || {};
  const pb = row.plan_b_heat_weighted || {};
  const bl = Object.fromEntries((pb.comparisons || []).map(c => [c.method, c]));
  const signed = (v, fn) => (v === null || v === undefined ? "—" : `${v > 0 ? "+" : ""}${fn(v)}`);
  const changed = (row.only_in_plan_a?.length || row.only_in_plan_b?.length)
    ? `Plan A: ${row.only_in_plan_a.map(esc).join(", ") || "—"} → Plan B: ${row.only_in_plan_b.map(esc).join(", ") || "—"}`
    : "İki plan aynı aday kümesini seçti.";
  const bLen = (pb.chosen_ids || []).length;
  const blText = bl.greedy && bl.random && bl.cheapest
    ? `Greedy: ${num1(bl.greedy.weighted_gain_accessible_pop_est)} · Rastgele (10 seed ort.): ${num1(bl.random.weighted_gain_accessible_pop_est)} (${num1(bl.random.min_weighted_gain_accessible_pop_est)}–${num1(bl.random.max_weighted_gain_accessible_pop_est)}) · En ucuz: ${num1(bl.cheapest.weighted_gain_accessible_pop_est)}`
    : "—";
  const sensText = sens
    ? `Yalnız LST ∩ Birleşik: ${sens.common_lst_vs_combined}/${sens.combined_chosen_ids.length} · Yalnız NDVI ∩ Birleşik: ${sens.common_ndvi_vs_combined}/${sens.combined_chosen_ids.length} · Yalnız LST ∩ Yalnız NDVI: ${sens.common_lst_vs_ndvi}/${sens.combined_chosen_ids.length} · Üçünde ortak: ${sens.common_all_three}/${sens.combined_chosen_ids.length}`
    : "Bütçe 0 birim için aday seçimi yapılmadı.";
  const sceneDate = wm.scene_date ? String(wm.scene_date).slice(0, 10) : "unknown";
  return `<section class="u4-comparison" id="u4-comparison-card">
    <h3>Yalnız Nüfus (Plan A) vs. Isı Ağırlıklı (Plan B) Karşılaştırma ve Duyarlılık</h3>
    <p>${badge("SCENARIO")} ${badge("DEGRADED")} <span class="small muted">Yüzey ısısı ve yeşillik eksikliği yüksek alanlara öncelik veren senaryo (${esc(wm.params_label || "varsayımsal")} ağırlık parametreleri).</span></p>
    <div class="grid">
      ${card("Ortak aday sayısı", `${row.common_count} / ${bLen}`, `ortak aday havuzu: ${num(row.shared_candidate_count)}`)}
      ${card("Nüfus kapsaması farkı (B − A)", `${signed(row.pop_gain_diff_b_minus_a, num1)} kişi`, `${signed(row.pop_coverage_diff_pp_b_minus_a, num2)} yp · A: ${num1(pa.gain_pop_est)} / B: ${num1(pb.gain_pop_est)}`)}
      ${card("Isı ağırlıklı kapsama farkı (B − A)", `${signed(row.weighted_gain_diff_b_minus_a, num1)} birim`, `SCENARIO, birimsiz · ${signed(row.weighted_coverage_diff_pp_b_minus_a, num2)} yp`)}
    </div>
    <p class="small"><strong>Değişen adaylar:</strong> ${changed}</p>
    <p class="small"><strong>Plan B baseline kıyası (SCENARIO, birimsiz):</strong> ${esc(blText)}</p>
    <p class="small"><strong>Duyarlılık (LST / NDVI / birleşik ortak aday):</strong> ${esc(sensText)}</p>
    <p class="small muted">Ağırlık (${esc(wm.params_label || "varsayımsal")}): w = clip(1 + a_lst·z(LST) + b_ndvi·(−z(NDVI)), w_min, w_max); a_lst=${num1(p.a_lst)}, b_ndvi=${num1(p.b_ndvi)}, w_min=${num1(p.w_min)}, w_max=${num1(p.w_max)} (nüfus ağırlığa dahil edilmez). Sahne: ${esc(sceneDate)} (anlık yüzey sıcaklığı, hava sıcaklığı değildir; düşük NDVI az bitki örtüsünü gösterir). Nötr (1,0) ağırlığa düşen bayraklı talep: %${num2((wm.flagged_demand_fraction || 0) * 100)} talep (${num(wm.flagged_demand_cells)}/${num(wm.core_demand_cells)}) / %${num2((wm.flagged_pop_fraction || 0) * 100)} nüfus (${num1(wm.flagged_pop_est)} kişi).</p>
  </section>`;
}
async function planSection(root, doc, mapLayersFor, opts = {}) {
  const id = `p${Math.random().toString(36).slice(2, 8)}`;
  const routeToken = state.routeSeq;
  const simulationControls = opts.simulation ? `<div class="controls sim-controls">
    <label for="${id}-sim">Onarım adımı</label><input id="${id}-sim" type="range" min="0" max="0" value="0" step="1">
    <span id="${id}-sim-label" class="small" aria-live="polite">Sel etkisi · onarım öncesi</span>
    <button id="${id}-play" type="button" aria-pressed="false">Simülasyonu oynat</button>
  </div>` : "";
  root.innerHTML = `${opts.noticeHTML || ""}${planControls(doc, id)}${simulationControls}<div class="two"><div><div id="${id}-mtitle"></div><div class="map" id="${id}-map"></div>${opts.legend || ""}</div><div id="${id}-body"></div></div>`;
  const bSel = $(`#${id}-b`, root), tSel = $(`#${id}-t`, root);
  const simSlider = opts.simulation ? $(`#${id}-sim`, root) : null;
  const playButton = opts.simulation ? $(`#${id}-play`, root) : null;
  let timer = null;
  const stop = () => { if (timer) clearInterval(timer); timer = null; if (playButton) { playButton.textContent = "Simülasyonu oynat"; playButton.setAttribute("aria-pressed", "false"); } };
  const grid = state.city.plan_grid || {};
  if (state.sel.budget !== null && doc.budgets.includes(state.sel.budget)) bSel.value = state.sel.budget;
  else if (doc.budgets.includes(grid.default_budget)) bSel.value = grid.default_budget;
  if (state.sel.threshold !== null && doc.thresholds_min.includes(state.sel.threshold)) tSel.value = state.sel.threshold;
  else if (doc.thresholds_min.includes(grid.default_threshold_min)) tSel.value = grid.default_threshold_min;
  let localSeq = 0;
  let activeHandle = null;
  let simInitialized = false;
  const render = async ({ resetSimToEnd = false } = {}) => {
    const seq = ++localSeq;
    const budgetVal = Number(bSel.value), thrVal = Number(tSel.value);
    syncUrl({ case: doc.scenario_id, service: doc.service_type || null, budget: budgetVal, threshold: thrVal });
    const plan = pickPlan(doc, budgetVal, thrVal);
    let simStep = plan.steps.length;
    if (simSlider) {
      simSlider.max = String(plan.steps.length);
      if (!simInitialized || resetSimToEnd) {
        simSlider.value = String(plan.steps.length);
        simInitialized = true;
      } else {
        simSlider.value = String(Math.min(Number(simSlider.value), plan.steps.length));
      }
      simStep = Number(simSlider.value);
      opts.simulationState = { step: simStep };
      const lbl = $(`#${id}-sim-label`, root);
      if (lbl) lbl.textContent = simStep === 0
        ? "Sel etkisi · onarım öncesi"
        : `Onarım adımı ${simStep}/${plan.steps.length} · ${plan.steps[simStep - 1].label}`;
      if (playButton) playButton.disabled = plan.steps.length === 0;
    }
    const layers = await mapLayersFor(plan, simStep);
    if (seq !== localSeq || routeToken !== state.routeSeq) { stop(); return; }
    const titleEl = $(`#${id}-mtitle`, root);
    if (titleEl) titleEl.innerHTML = mapTitleHtml(state.city.name, opts.caseLabel || doc.scenario_id, doc.service_type, plan.threshold_min, `bütçe ${num1(plan.budget_units)}`);
    $(`#${id}-body`, root).innerHTML = planView(doc, plan, { ...opts, id });
    if (activeHandle && activeHandle.remove) activeHandle.remove();
    const mapEl = $(`#${id}-map`, root);
    if (mapEl && mapEl._leaflet_id && window.L && mapEl.replaceWith) { mapEl.replaceWith(mapEl.cloneNode(false)); }
    const fresh = $(`#${id}-map`, root);
    const handle = makeMap(fresh, layers, state.city.bbox);
    activeHandle = handle;
    const warnEl = $(`#${id}-focus-warn`, root);
    const rows = $$(`#${id}-body .steps tbody tr`, root);
    rows.forEach((tr, i) => {
      const step = plan.steps[i];
      if (!step || !handle) return;
      const hasGeom = handle.has ? handle.has(step.intervention_id) : true;
      if (!hasGeom && tr.classList && tr.classList.add) tr.classList.add("unresolved");
      tr.tabIndex = 0;
      if (tr.classList && tr.classList.add) tr.classList.add("clickable");
      const go = () => {
        for (const r of rows) r.classList.toggle("active", r === tr);
        const focusLbl = stepLabel(step.label, step.type, doc.access_basis === "osm_proxy" || isOsmProxy());
        const ok = handle.focus(step.intervention_id, focusLbl);
        if (ok) {
          if (warnEl) warnEl.hidden = true;
          if (fresh && fresh.scrollIntoView) fresh.scrollIntoView({ block: "nearest", behavior: "smooth" });
        } else if (warnEl) {
          warnEl.hidden = false;
          warnEl.textContent = `⚠ Konum haritada çözülemedi (${step.intervention_id}): geometri referansı (${step.geometry_ref || "yok"}) katmanlarda bulunamadı.`;
        }
      };
      tr.addEventListener("click", go);
      tr.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); go(); } });
      if (state.sel.focus && state.sel.focus === step.intervention_id) {
        state.sel.focus = null;
        go();
      }
    });
  };
  bSel.addEventListener("change", () => { stop(); render({ resetSimToEnd: true }); });
  tSel.addEventListener("change", () => { stop(); render({ resetSimToEnd: true }); });
  if (simSlider) simSlider.addEventListener("input", () => { stop(); render(); });
  if (playButton) playButton.addEventListener("click", () => {
    if (timer) { stop(); return; }
    if (Number(simSlider.value) >= Number(simSlider.max)) simSlider.value = "0";
    playButton.textContent = "Durdur";
    playButton.setAttribute("aria-pressed", "true");
    timer = setInterval(() => {
      if (routeToken !== state.routeSeq || Number(simSlider.value) >= Number(simSlider.max)) { stop(); return; }
      simSlider.value = String(Number(simSlider.value) + 1);
      render();
    }, 1100);
    render();
  });
  const shareBtn = $(`#${id}-share`, root), shareMsg = $(`#${id}-share-msg`, root);
  if (shareBtn) {
    shareBtn.addEventListener("click", async () => {
      const href = String(location.href);
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(href);
        if (shareMsg) shareMsg.textContent = "Bağlantı kopyalandı";
      } catch {
        if (shareMsg) shareMsg.textContent = href;
      }
    });
  }
  await render({ resetSimToEnd: true });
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
function pageHeatContext(main, context = state.city) {
  const { heat_observation: obs, cooling_access: access, health_context: health } = context;
  const calculated = !context.context_only && access.status !== "MISSING";
  const t = obs.thresholds;
  const interval = health.confidence_interval_95;
  const denied = new Set(access.source_failures.filter(s => s.http_status === 403).map(s => s.id));
  const bothDenied = denied.has("bcn_administrative_boundaries") && denied.has("bcn_climate_refuges");
  const observationSource = context.sources.find(s => s.id === "station_observations");
  const limitList = limits => `<ul class="tight small">${(limits || []).map(l => `<li>${esc(l)}</li>`).join("")}</ul>`;
  const obsHtml = `    <section class="context-section" aria-labelledby="heat-observation-heading">
      <h2 id="heat-observation-heading">${esc(obs.heading)}</h2>
      <h3>${esc(obs.title)}</h3>${badge(obs.status)} ${kindsLine(obs.source_kinds)}
      <p class="small muted">İstasyon: ${esc(obs.station.name || "unknown")} · ${esc(obs.station.id || "unknown")}.
        İstasyon konumu doğrulanmadığı için gözlemler tablo olarak gösterilir.</p>
      ${observationSource?.limitations?.length ? `<p class="small muted">${esc(observationSource.limitations[0])}</p>` : ""}
      ${obs.reason ? `<p class="warn">${esc(obs.reason)}</p>` : ""}
      <div class="table-scroll">${table(["Gün", "Günlük maksimum", "Gözlem türü", "Sunum sınıfı", "Kaynak"],
        obs.rows.map(r => [`${esc(r.date)} · ${esc(r.day_definition || "unknown")}`, `${num1(r.value)} ${esc(r.unit)}`,
          esc(r.kind), r.classification ? `<strong>${esc(r.classification.label)}</strong> · ${esc(r.classification.kind)}` : "unknown",
          sourceLink(r.source_url, "Meteocat XEMA")]), [1])}</div>
      ${t ? `<p class="small"><strong>Sunum eşikleri · ${esc(t.kind)}</strong>:
        ≤ ${num1(t.favorable_max)} ${esc(t.unit)} — ${esc(t.labels.favorable)};
        &gt; ${num1(t.favorable_max)} – ≤ ${num1(t.reference_max)} ${esc(t.unit)} — ${esc(t.labels.reference)};
        &gt; ${num1(t.reference_max)} ${esc(t.unit)} — ${esc(t.labels.stress)}.
        ${sourceLink(t.source_url, "Eşik kaynağı (ASPB PDF)")}</p>` : ""}
      <p>${esc(obs.classification_description)}</p>${limitList(obs.limitations)}
    </section>`;
  const accessHtml = `    <section class="context-section" aria-labelledby="cooling-access-heading">
      <h2 id="cooling-access-heading">${esc(access.heading)}</h2>
      <div class="${calculated ? "warn" : "missing"}">${badge(access.status)} <strong>${esc(access.status)} · ${state.city.registry_analysis ? "Resmî tesis senaryosu · OSM proxy senaryosu kıyası" : calculated ? "OSM proxy senaryosu" : "hesaplanamadı"}</strong>
        <details class="small"><summary>Veri durumu ve kaynak notları</summary>
        ${state.city.registry_analysis ? `<p>Generalitat belediye kaynaklı tesis kayıtları ve B3 hesapları kullanılıyor. Doğrudan belediye dağıtımı 403 Forbidden; alternatif kaynak doğrulandı. Kapasite ve fiilî açıklık bilinmiyor.</p>` : `
        <p>Şehir verisi durumu: ${esc(access.city_data_status)}. ${esc(access.reason)}</p>
        ${bothDenied ? "<p>Resmî idari sınır ve iklim sığınağı verileri 403 Forbidden nedeniyle alınamadı.</p>" : ""}
        <ul class="tight">${access.source_failures.map(s =>
          `<li>${sourceLink(s.url, s.name || s.id)} — ${esc(s.reason)} (${esc(s.download_status)})</li>`).join("")}</ul>
        <p>${calculated ? "OSM park ve bahçeleri mevcut açık alan proxy'sidir; adaylar gölgeleme/ağaçlandırma önerileridir. Resmî sığınak statüsü, kapasite ve sıcaklık etkisi doğrulanmadı. Varsayımsal erişim yalnız çekirdek nüfusu kapsar." : "Onaylı çekirdek AOI ve belgeli iklim sığınakları sağlandığında serinlemeye erişim hesaplanabilir."}</p>`}
        </details>
      </div>
      ${calculated ? '<div id="proxy-access-body"></div>' : ""}
    </section>`;
  const healthHtml = `    <section class="context-section" aria-labelledby="health-context-heading">
      <h2 id="health-context-heading">${esc(health.heading)}</h2>
      ${badge(health.status)} ${kindsLine(health.source_kinds)}
      ${health.status === "MISSING" ? `<p class="missing">${esc(health.reason || "Sağlık bağlamı eksik.")}</p>` :
        `<div class="grid">${card(health.label, `${num(health.estimate_value)} ${health.unit}`,
          `${health.period} · ${health.geographic_scope}`)}
          ${card("%95 güven aralığı", interval ? `${num(interval[0])}–${num(interval[1])}` : "unknown", "MODEL_ESTIMATE")}</div>
          <p>${sourceLink(health.source_url, "ASPB yayımlanmış rapor (PDF)")} · ${esc(health.note || "")}</p>
          ${limitList(health.limitations)}`}
    </section>`;
  // Design: where a cooling plan exists the decision comes first, observations and health context after it.
  const order = state.city.registry_analysis ? [accessHtml, obsHtml, healthHtml] : [obsHtml, accessHtml, healthHtml];
  main.innerHTML = `<h2>${esc(state.city.name)}</h2>\n${order.join("\n")}`;
}

function fmtDischarge(v) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  const n = Number(v);
  return Math.abs(n) < 1 ? n.toLocaleString("tr-TR", { maximumFractionDigits: 4 }) : num1(n);
}

function renderTimesfmSvg(ds) {
  const hist = ds.recent_history || [];
  const fc = ds.forecast_12m || {};
  const pts = fc.point || [];
  if (!hist.length || !pts.length) return "";
  const allVals = [...hist.map(h => h.value), ...pts, ...(fc.q10 || []), ...(fc.q90 || [])].filter(v => typeof v === "number" && isFinite(v));
  const maxV = Math.max(0.01, ...allVals) * 1.15;
  const W = 680, H = 225, L = 50, R = 16, T = 18, B = 26;
  const totalN = hist.length + pts.length;
  const X = i => L + (W - L - R) * i / Math.max(1, totalN - 1);
  const Y = v => T + (H - T - B) * (1 - v / maxV);
  const hLine = hist.map((h, i) => `${X(i).toFixed(1)},${Y(h.value).toFixed(1)}`).join(" ");
  const xNow = X(hist.length - 1), yNow = Y(hist[hist.length - 1].value || 0);
  const fLine = [`${xNow.toFixed(1)},${yNow.toFixed(1)}`, ...pts.map((v, i) => `${X(hist.length + i).toFixed(1)},${Y(v).toFixed(1)}`)].join(" ");
  let band = "";
  if (fc.q10?.length === pts.length && fc.q90?.length === pts.length) {
    const up = fc.q90.map((v, i) => `${X(hist.length + i).toFixed(1)},${Y(v).toFixed(1)}`);
    const dn = fc.q10.map((v, i) => `${X(hist.length + i).toFixed(1)},${Y(v).toFixed(1)}`).reverse();
    band = `<polygon points="${[...up, ...dn].join(" ")}" fill="rgba(0,102,204,.16)"/>`;
  }
  const grid = [0, 0.5, 1].map(f => {
    const v = maxV * f;
    return `<line x1="${L}" x2="${W - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="rgba(0,0,0,.08)"/><text x="${L - 5}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">${esc(fmtDischarge(v))}</text>`;
  }).join("");
  return `<svg class="forecast-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="TimesFM 2.5 akış tahmini">
    ${grid}
    <rect x="${xNow.toFixed(1)}" y="${T}" width="${(W - R - xNow).toFixed(1)}" height="${H - T - B}" fill="rgba(0,102,204,.06)"/>
    ${band}
    <polyline points="${hLine}" fill="none" stroke="#1e293b" stroke-width="2"/>
    <polyline points="${fLine}" fill="none" stroke="#0066cc" stroke-width="2.6"/>
    <circle cx="${xNow.toFixed(1)}" cy="${yNow.toFixed(1)}" r="3.5" fill="#1e293b"/>
    <text x="${L}" y="${H - 7}">${esc(hist[0].month)}</text>
    <text x="${(xNow - 6).toFixed(1)}" y="${H - 7}" text-anchor="end">${esc(hist[hist.length - 1].month)}</text>
    <text x="${W - R}" y="${H - 7}" text-anchor="end">${esc((fc.dates || [])[pts.length - 1] || "")}</text>
  </svg>`;
}

function renderBcnTrendSvg(bcn) {
  const yrs = bcn?.yearly || [];
  if (!yrs.length) return "";
  const maxD = Math.max(1, ...yrs.map(y => y.days_ge_34_3 || 0));
  const W = 680, H = 200, L = 30, R = 12, T = 18, B = 26;
  const bw = (W - L - R) / yrs.length;
  const Y = v => T + (H - T - B) * (1 - v / (maxD + 1));
  const bars = yrs.map((y, i) => {
    const x = L + i * bw + 2, w = Math.max(5, bw - 4);
    const y34 = Y(y.days_ge_34_3 || 0), h34 = (H - B) - y34;
    const y36 = Y(y.days_ge_36_3 || 0), h36 = (H - B) - y36;
    return `<rect x="${x.toFixed(1)}" y="${y34.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(1, h34).toFixed(1)}" rx="2" fill="#e67e22"/>
      ${y.days_ge_36_3 > 0 ? `<rect x="${x.toFixed(1)}" y="${y36.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(1, h36).toFixed(1)}" rx="2" fill="#c9302c"/>` : ""}
      ${y.days_ge_34_3 > 0 ? `<text x="${(x + w / 2).toFixed(1)}" y="${(y34 - 3).toFixed(1)}" text-anchor="middle">${num(y.days_ge_34_3)}</text>` : ""}
      ${(i % 2 === 0 || i === yrs.length - 1) ? `<text x="${(x + w / 2).toFixed(1)}" y="${H - 7}" text-anchor="middle">${esc(String(y.year).slice(2))}</text>` : ""}`;
  }).join("");
  return `<svg class="forecast-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Barcelona 18 yıllık aşırı sıcak gün grafiği">
    <line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" stroke="rgba(0,0,0,.15)"/>${bars}</svg>`;
}

function renderForecastBriefHtml(cityId, brief, tel, regPlans = null) {
  if (!brief) return "";
  const cardData = (brief.city_cards || []).find(c => c.city_id === cityId);
  const tfm = (brief.timesfm_summary?.datasets || []).find(d => d.city_id === cityId && !d.excluded_reason);
  const jucar = cityId === "valencia_south" ? brief.jucar_reservoirs : null;
  const bcn = cityId === "barcelona_ciutat_vella" ? brief.barcelona_heat_trend : null;
  const atlasProof = cityId === "atlasova" ? brief.atlasova_mitigation_proof : null;
  const telCity = (tel?.cities || []).find(c => c.city_id === cityId);

  const telBadge = telCity ? (() => {
    const w = telCity.weather || {}, s = telCity.seismic || {}, al = telCity.alert || { label: "Normal" };
    const bits = [];
    if (typeof w.temp_c === "number") bits.push(`${num1(w.temp_c)} °C`);
    if (typeof w.forecast_5d_total_rain_mm === "number") bits.push(`5g yağış: ${num1(w.forecast_5d_total_rain_mm)} mm`);
    if (typeof w.forecast_5d_max_temp_c === "number") bits.push(`5g maks: ${num1(w.forecast_5d_max_temp_c)} °C`);
    if (s && s.count_30d_m25 > 0) bits.push(`30g USGS: ${num(s.count_30d_m25)} deprem (M${num1(s.max_mag_30d)})`);
    // B10: this is the stored snapshot, never live data.
    const when = tel.fetched_at ? String(tel.fetched_at).slice(0, 16).replace("T", " ") : "tarih yok";
    return `<div class="forecast-tel"><strong>Kayıtlı açık veri, canlı değil (${esc(when)} UTC · ${esc(al.label)}):</strong> <span>${esc(bits.join(" · "))}</span></div>`;
  })() : "";

  if (tfm) {
    const bt = tfm.backtest_summary || {}, fc = tfm.forecast_12m || {};
    const rows = (bt.comparison_rows || []).slice().sort((a, b) => (a.mae ?? 1e9) - (b.mae ?? 1e9));
    const jucarHtml = jucar ? `<div style="margin-top:.75rem"><strong>CHJ Júcar 30 Gözlenen Baraj (${esc(jucar.date)}):</strong> Toplam <strong>${num1(jucar.total_volume_hm3)} / ${num1(jucar.total_capacity_hm3)} hm³ (%${num1(jucar.basin_fill_pct)})</strong>
      <div class="jucar-mini">${(jucar.lowest_reservoirs || []).map(r => `<div><b>%${num1(r.fill_pct)}</b><span>${esc(r.name)} (${num1(r.volume_hm3)}/${num1(r.capacity_hm3)} hm³)</span></div>`).join("")}</div></div>` : "";
    return `<section class="forecast-box" id="panel-forecast-brief">
      <h3>Afet Öncesi Öngörü ve Hazırlık · Google TimesFM 2.5 (${esc(tfm.model)})</h3>
      <p class="small">${badge("FORECAST")} ${badge("MODEL_ESTIMATE")} <strong>${esc(cardData?.forecast_signal?.badge || "TimesFM 2.5+xreg")}</strong> · ${esc(tfm.label)} (${num(tfm.history_count)} ay geçmiş · <code>timesfm_ran=true</code>)</p>
      ${telBadge}
      <div class="grid">
        ${card("Öngörülen pik akış", `${fmtDischarge(fc.peak_value)} ${tfm.units}`, `beklenen ay: ${fc.peak_month || "—"}`)}
        ${card("Öngörülen düşük akış", `${fmtDischarge(fc.low_value)} ${tfm.units}`, `beklenen ay: ${fc.low_month || "—"}`)}
        ${card("TimesFM 2.5+xreg MAE", fmtDischarge(bt.xreg_mae), `${num(bt.origins)} başlangıç · tek değ.: ${fmtDischarge(bt.univariate_mae)}`)}
        ${card("En iyi basit taban", fmtDischarge(bt.best_baseline_mae), `${bt.best_baseline_model || "—"} · ${bt.beats_best_baseline ? "TimesFM tabanı geçti" : "kovaryat hatayı düşürdü"}`)}
      </div>
      <div class="forecast-two">
        <div><strong>36 ay geçmiş + 12 ay TimesFM 2.5+xreg öngörüsü (p10–p90 bandı)</strong>${renderTimesfmSvg(tfm)}</div>
        <div>
          <strong>Kayan başlangıç model kıyası (36 ay holdout · 3 ay ufuk)</strong>
          ${table(["Model", `MAE (${tfm.units})`, "sMAPE"], rows.map(r => [esc(r.model), esc(fmtDischarge(r.mae)), r.smape_pct != null ? `%${num1(r.smape_pct)}` : "—"]), [1, 2])}
          ${cardData?.preparedness_actions?.length ? `<strong>Afet öncesi öncelikli hazırlık adımları:</strong><ul class="forecast-actions">${cardData.preparedness_actions.map(a => `<li>${esc(a)}</li>`).join("")}</ul>` : ""}
        </div>
      </div>
      ${jucarHtml}
      <p class="small muted" style="margin-top:.55rem">${esc(brief.timesfm_summary?.scientific_note || "")}</p>
    </section>`;
  }

  if (bcn) {
    const p55 = (regPlans?.plans || []).find(p => Number(p.threshold_min) === 5 && Number(p.budget_units) === 5);
    const bcnGainVal = p55 ? `+${num(p55.gain_pop_est)} kişi` : "—";
    const bcnGainNote = p55 ? `${num(p55.chosen_ids?.length ?? p55.spent_units)} yeni nokta · 5 dk yürüme · resmî tesis senaryosu` : "resmî tesis senaryosu";
    return `<section class="forecast-box" id="panel-forecast-brief">
      <h3>Afet Öncesi Öngörü ve Hazırlık · 18 Yıllık Aşırı Sıcak Gün Gözlemi (${esc(bcn.station)})</h3>
      <p class="small">${badge("OBSERVED")} <strong>${num(bcn.record_count)} günlük temsilî Tmax gözlemi</strong> (${esc((bcn.period || []).join(" – "))})</p>
      ${telBadge}
      <div class="grid">
        ${card("İlk 5 yıl ort. (≥34,3 °C)", `${num1(bcn.avg_days_ge_34_3_first_5y)} gün/yıl`, "2009–2013")}
        ${card("Son 5 yıl ort. (≥34,3 °C)", `${num1(bcn.avg_days_ge_34_3_last_5y)} gün/yıl`, bcn.peak_days_year ? `yalnız ${bcn.peak_days_year} yılında ${num(bcn.peak_days)} gün; kesin eğilim kanıtı değil` : "")}
        ${card("Gözlenen en yüksek", `${num1(bcn.peak_observed_c)} °C`, esc(bcn.peak_observed_date || "—"))}
        ${card("Hazır planla ek erişim", bcnGainVal, bcnGainNote)}
      </div>
      <div class="forecast-two">
        <div><strong>Yıllık yoğun sıcak gün sayısı (turuncu ≥34,3 °C · kırmızı ≥36,3 °C)</strong>${renderBcnTrendSvg(bcn)}</div>
        <div>
          <strong>Afet öncesi öncelikli hazırlık adımları:</strong>
          <ul class="forecast-actions">${(cardData?.preparedness_actions || []).map(a => `<li>${esc(a)}</li>`).join("")}</ul>
          <p class="small muted" style="margin-top:.5rem">${esc(bcn.note || "")}</p>
        </div>
      </div>
    </section>`;
  }

  if (cardData) {
    return `<section class="forecast-box" id="panel-forecast-brief">
      <h3>Afet Öncesi Öngörü ve Hazırlık · ${esc(cardData.name)}</h3>
      <p class="small">${badge(cardData.forecast_signal?.kind || "SCENARIO")} <strong>${esc(cardData.forecast_signal?.badge || "")}</strong> — ${esc(cardData.forecast_signal?.headline || "")}</p>
      ${telBadge}
      <p class="small muted">${esc(cardData.forecast_signal?.evidence || "")}</p>
      <strong>Afet öncesi öncelikli hazırlık adımları:</strong>
      <ul class="forecast-actions">${(cardData.preparedness_actions || []).map(a => `<li>${esc(a)}</li>`).join("")}</ul>
      <p class="small muted" style="margin-top:.45rem"><strong>Kriz anı opsiyonu:</strong> ${esc(cardData.crisis_option || "")}</p>
    </section>`;
  }

  if (atlasProof) {
    return `<section class="forecast-box" id="panel-forecast-brief">
      <h3>${esc(atlasProof.headline)}</h3>
      <p class="small">${badge("SYNTHETIC")} ${esc(atlasProof.summary)}</p>
      <div class="grid">
        ${card("1× Taşkın · Önlemsiz", `${num(atlasProof.baseline_loss_1x)} kayıp`, "köprü yükseltilince: 0 kayıp")}
        ${card("2× Aşırı Taşkın · Önlemsiz", `${num(atlasProof.baseline_loss_2x)} kayıp`, "yalnız köprü: 8.379 kayıp")}
        ${card("2× · Köprü + Hastane Bariyeri", `${num(atlasProof.mitigated_bridge_plus_hospital_loss_2x)} kayıp`, "erişim kaybı tamamen önlendi")}
      </div>
    </section>`;
  }
  return "";
}

async function pageOverview(main, token = state.routeSeq) {
  const [regPlans, readiness, pop, fac, roads, core, brief, tel, n1Doc] = await Promise.all([
    state.city.registry_analysis ? cityJSON(state.city.registry_analysis.replace("results.json", "plans.json")).catch(() => null) : Promise.resolve(null),
    cityJSON("readiness.json"),
    cityJSON("layers/population_grid.geojson"),
    cityJSON(state.city.registry_analysis ? "scenarios/heat/registry/facilities.geojson" : "layers/facilities.geojson"),
    cityJSON("layers/roads_major.geojson"), cityJSON("layers/core.geojson"),
    getJSON("preparedness_brief.json").catch(() => null),
    getJSON("live_telemetry_snapshot.json").catch(() => null),
    state.city.bottleneck_n1 ? cityJSON(state.city.bottleneck_n1).catch(() => null) : Promise.resolve(null),
  ]);
  if (token !== state.routeSeq) return;
  const s = state.city.summary, fc = s.facility_counts || {};
  const walkOnly = state.city.network === "walk";
  // Water points in real cities are hypothetical test sites, not a proposal: keep them off the overview.
  const realCity = state.city.kind !== "SYNTHETIC";
  if (realCity) fac.features = fac.features.filter(f => !String(f.properties.type).startsWith("water_point"));
  const popMax = Math.max(...pop.features.map(f => f.properties.pop_est), 0);
  const forecastHtml = renderForecastBriefHtml(state.cityId, brief, tel, regPlans);
  main.innerHTML = `<h2>${esc(state.city.name)} · genel bakış</h2>${kindsLine(state.city.source_kinds)}
    <div class="grid">
      ${card("Core nüfus tahmini", `${num(s.core_total_pop)} kişi`, "nüfus model tahmini; anlık kişi sayısı değil")}
      ${card("Ağa bağlanamayan (unmapped)", `${num(walkOnly ? s.core_unmapped_pop_walk : s.core_unmapped_pop_drive)} kişi`, "erişilemez değil, eşlenemedi")}
      ${walkOnly ? card("Yaya ağına eşlenen nüfus", `${num(s.core_mapped_pop_walk)} kişi`) : card("Hastane", num(fc.hospital || 0))}
      ${state.city.registry_counts ? card("Resmî tesis / aday",`${num(state.city.registry_counts.official)} / ${num(state.city.registry_counts.candidate)}`,"OSM proxy karşılaştırması sıcak hava sekmesinde") : card("Serinleme adayı / mevcut", `${num(fc.cooling_candidate || 0)} / ${num(fc.cooling_existing || 0)}`)}
      ${walkOnly || realCity ? "" : card("Su noktası adayı / mevcut", `${num(fc.water_point_candidate || 0)} / ${num(fc.water_point_existing || 0)}`)}
      ${walkOnly ? card("Yaya ağı", `${num(s.walk_nodes)} düğüm · ${num(s.walk_edges)} kenar`) : card("Araç ağı", `${num(s.drive_nodes)} düğüm · ${num(s.drive_edges)} kenar`)}
    </div>
    <div class="two"><div>${mapTitleHtml(state.city.name, "Genel envanter", walkOnly ? (state.city.registry_analysis?"Nüfus · yaya ağı · resmî tesisler":"Nüfus · yaya ağı · OSM proxy") : "Nüfus · yol · tesis", null)}<div class="map" id="ov-map"></div>
      ${walkOnly ? legend([["#13294b", "OSM core AOI"], ["#7d8796", "Yaya ağı"], ["#2a9d8f", state.city.registry_analysis?"Resmî merkez":"Mevcut OSM proxy", 1], ["#e9c46a", "Senaryo adayı", 1], ["rgba(135,60,40,.55)", "Nüfus yoğunluğu"]]) :
        legend([["#13294b", "Core AOI"], ["#7d8796", "Ana yollar"], ["#fff", "Hastane", 1], ["#e9c46a", "Serinleme adayı", 1], ...(realCity ? [] : [["#93c5fd", "Su noktası adayı", 1]]), ["rgba(135,60,40,.55)", "Nüfus yoğunluğu (koyu = yüksek)"], ...(n1Doc ? [["#c62828", "Tek başına kapanınca erişimi en çok azaltan yol"]] : [])])}</div>
    <div><h3>Modül hazırlık durumu</h3>
      ${table(["Modül", "Durum", "Neden / gerekli veri"], Object.entries(readiness.modules).map(([k, m]) =>
        [esc(MODULE_TEXT[k] || k), badge(m.status), esc([m.reason, ...(m.needs || [])].filter(Boolean).join(" · ") || "—")]))}
      <p class="small muted">Haritada ne var: nüfus, yollar ve tesisler. Bu sayfa envanterdir; öneriler yukarıdaki kutudan açılan sekmededir.</p>
      <p class="small muted">READY: veriyle çalışır · DEGRADED: sınırlı/yedek yöntemle çalışır · MISSING: veri yok, modül kapalı.</p>
    </div></div>`;
  const n1Valid = Boolean(n1Doc && window.BottleneckN1 && window.BottleneckN1.isValidBottleneckDoc(n1Doc));
  const ovLayers = [{ data: pop, popMax }, { data: roads }, { data: core }, { data: state.city.registry_analysis?{...fac,features:fac.features.filter(f=>f.properties.facility_role!=="osm_proxy")}:fac }];
  if (n1Valid) ovLayers.push({ data: window.BottleneckN1.buildBottleneckGeoJSON(n1Doc) });
  const ovMap = makeMap($("#ov-map"), ovLayers, state.city.bbox);
  if (n1Valid) {
    const n1Html = window.BottleneckN1.renderBottleneckCard(n1Doc);
    if (n1Html) {
      main.insertAdjacentHTML("beforeend", n1Html);
      for (const btn of $$("[data-n1-key]", main)) {
        btn.addEventListener("click", () => {
          ovMap.focus(btn.dataset.n1Key, btn.dataset.n1Label);
          const mapEl = $("#ov-map", main);
          if (mapEl && mapEl.scrollIntoView) mapEl.scrollIntoView({ behavior: "smooth", block: "center" });
        });
      }
    }
  }
  if (forecastHtml) main.insertAdjacentHTML("beforeend", `<details class="ek-bilgi"><summary>Ek bilgi: öngörü ve izleme (planı değiştirmez)</summary>${forecastHtml}</details>`);
  await appendAtlasovaCompound(main, token);
}

function pickScenarioId(hazard, list) {
  const ids = list.map(s => s.scenario_id);
  if (state.sel.case && ids.includes(state.sel.case)) return state.sel.case;
  const def = (state.city.default_cases || {})[hazard];
  if (def && ids.includes(def)) return def;
  return ids[0];
}

function renderFloodWhatIf(host, wi) {
  const fw = wi?.flood_whatif;
  if (!host || !fw || !fw.matrix?.length) return;
  let inten = "2x";
  let mit = "kuzey_kopru";
  const draw = () => {
    const cur = fw.matrix.find(r => r.intensity_id === inten && r.mitigation_id === mit) || fw.matrix[0];
    const iMeta = fw.intensities.find(x => x.id === cur.intensity_id) || {};
    const mMeta = fw.mitigations.find(x => x.id === cur.mitigation_id) || {};
    const rows = fw.mitigations.map(m => {
      const r = fw.matrix.find(x => x.intensity_id === cur.intensity_id && x.mitigation_id === m.id);
      if (!r) return null;
      return {
        active: m.id === cur.mitigation_id,
        cells: [
          esc(m.label),
          esc(m.cost_note),
          `${num(r.with_mitigation.accessible_pop_est)} kişi`,
          `${num(r.with_mitigation.residual_loss_pop_est)} kişi`,
          `+${num(r.mitigation_protected_pop_est)} kişi`,
          r.recovery_plan ? `${num(r.recovery_plan.after_accessible_pop_est)} kişi` : "—",
        ],
      };
    }).filter(Boolean);
    const rec = cur.recovery_plan;
    host.innerHTML = `<section class="whatif-box" id="whatif-a2" aria-label="Belediye önlemi ve stres testi">
      <h3>${esc(fw.title)}</h3>
      <p class="small">${kindsLine(wi.source_kinds || [wi.kind])} <span>Belediye afet öncesi önlem uyguladığında 1× beklenen taşkın ile 2× beklenenden şiddetli taşkında erişimin nasıl değiştiğini karşılaştırın (${num1(fw.threshold_min)} dk araç eşiği).</span></p>
      <div class="whatif-row" role="group" aria-label="Taşkın şiddeti">
        <span class="small muted">Taşkın şiddeti:</span>
        ${fw.intensities.map(x => `<button type="button" class="pill${x.id === cur.intensity_id ? " active" : ""}" data-wi-int="${esc(x.id)}">${esc(x.label)}</button>`).join("")}
      </div>
      <div class="whatif-row" role="group" aria-label="Belediye önlemi">
        <span class="small muted">Belediye çözümü:</span>
        ${fw.mitigations.map(m => `<button type="button" class="pill${m.id === cur.mitigation_id ? " active" : ""}" data-wi-mit="${esc(m.id)}">${esc(m.label)}</button>`).join("")}
      </div>
      <p class="small muted"><strong>Seçili koşul:</strong> ${esc(iMeta.note || "")} · <strong>Önlem:</strong> ${esc(mMeta.label || "")} (${esc(mMeta.cost_note || "")}).</p>
      <div class="grid">
        ${card("Önlemsiz erişim kaybı", `${num(cur.no_mitigation.loss_pop_est)} kişi`, `önlemsiz erişen ${num(cur.no_mitigation.accessible_pop_est)} / ${num(cur.before_accessible_pop_est)}`)}
        ${card("Önlemin koruduğu tahmini erişim", `+${num(cur.mitigation_protected_pop_est)} kişi`, "senaryoda korunan erişim; kurtarılan kişi değildir")}
        ${card("Belediye çözümüyle kalan kayıp", `${num(cur.with_mitigation.residual_loss_pop_est)} kişi`, `önlemli erişen ${num(cur.with_mitigation.accessible_pop_est)} kişi`)}
        ${card("Afet sonrası planla ulaşılan", rec ? `${num(rec.after_accessible_pop_est)} kişi` : `${num(cur.with_mitigation.accessible_pop_est)} kişi`, rec ? `bütçe ${num1(rec.budget_units)} birim · ek +${num(rec.recovery_gain_pop_est)} kişi` : "ek onarım gerekmiyor")}
      </div>
      <div class="table-wrap"><table><thead><tr><th>Belediye önlemi (${esc(cur.intensity_id)})</th><th>Önlem notu</th><th class="num">Önlemli erişen</th><th class="num">Kalan kayıp</th><th class="num">Korunan erişim</th><th class="num">Afet sonrası plan</th></tr></thead>
      <tbody>${rows.map(r => `<tr class="${r.active ? "wi-active" : ""}">${r.cells.map((c, i) => `<td class="${i >= 2 ? "num" : ""}">${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      <p class="small muted">${esc(fw.disclaimer)}</p>
    </section>`;
    for (const b of $$("[data-wi-int]", host)) b.addEventListener("click", () => { inten = b.getAttribute("data-wi-int"); draw(); });
    for (const b of $$("[data-wi-mit]", host)) b.addEventListener("click", () => { mit = b.getAttribute("data-wi-mit"); draw(); });
  };
  draw();
}

function renderDroughtWhatIf(host, wi) {
  const dw = wi?.drought_whatif;
  if (!host || !dw || !dw.multipliers?.length) return;
  let activeId = "2x";
  const draw = () => {
    const cur = dw.multipliers.find(x => x.id === activeId) || dw.multipliers[0];
    const b = cur.baseline || {}, s = cur.stressed || {};
    host.innerHTML = `<section class="whatif-box" id="whatif-drought" aria-label="Yağış stresi testi">
      <h3>${esc(dw.title)}</h3>
      <p class="small">${kindsLine(wi.source_kinds || [wi.kind])} <span>Son ${num(dw.tail_months)} aylık yağışı 0,5× ile 2× arasında değiştirerek SPI-3, baraj doluluğu ve alarm durumunun duyarlılığını görün.</span></p>
      <div class="whatif-row" role="group" aria-label="Yağış çarpanı">
        <span class="small muted">Yağış çarpanı:</span>
        ${dw.multipliers.map(x => `<button type="button" class="pill${x.id === cur.id ? " active" : ""}" data-wi-rain="${esc(x.id)}">${esc(x.label)}</button>`).join("")}
      </div>
      <div class="grid">
        ${card("Stresli SPI-3", num1(s.spi_3), `referans ${num1(b.spi_3)} · ${esc(s.category_3 || "")}`)}
        ${card("Stresli baraj doluluğu", s.current_fill_pct !== null && s.current_fill_pct !== undefined ? `%${num1(s.current_fill_pct)}` : "veri yok", `referans %${num1(b.current_fill_pct)}`)}
        ${card("Stresli seviye", s.current_level || "—", `referans ${b.current_level || "—"}`)}
        ${card("Stresli alarm durumu", s.alarm_status?.label || "—", s.alarm_status?.text || "")}
      </div>
      <p class="small muted">${esc(dw.disclaimer)}</p>
    </section>`;
    for (const btn of $$("[data-wi-rain]", host)) btn.addEventListener("click", () => { activeId = btn.getAttribute("data-wi-rain"); draw(); });
  };
  draw();
}

async function pageFlood(main, token = state.routeSeq) {
  const readiness = await cityJSON("readiness.json");
  if (token !== state.routeSeq) return;
  const list = sortVariants(state.city.scenarios.flood || []);
  if (!list.length) { main.innerHTML = `<h2>Sel</h2>${missingBox("flood", readiness)}`; return; }
  const hasVariants = list.some(s => s.variant);
  const hasCemsCases = list.some(s => s.scenario_case || s.scenario_group);
  const roadScenarios = list.filter(s => s.scenario_group !== "hospital_outage_sensitivity");
  const hospitalScenario = list.find(s => s.scenario_group === "hospital_outage_sensitivity");
  const severityLabel = s => s.label || s.scenario_id || ({ low: "Düşük etki", medium: "Merkez", high: "Yüksek etki" }[s.severity]);
  const severityOrder = { low: 0, medium: 1, high: 2 };
  const ordered = hasCemsCases
    ? [...roadScenarios].sort((a, b) => (severityOrder[a.severity] ?? 3) - (severityOrder[b.severity] ?? 3))
    : list;
  const allScenarios = hasCemsCases ? [...ordered, ...(hospitalScenario ? [hospitalScenario] : [])] : list;
  const initialSid = pickScenarioId("flood", allScenarios);

  let cemsSummaryHtml = "";
  let planDocs = null;
  if (hasCemsCases) {
    const defaultBudget = state.city.plan_grid?.default_budget ?? 5;
    const defaultThreshold = state.city.plan_grid?.default_threshold_min ?? 30;
    planDocs = new Map(await Promise.all(allScenarios.map(async s => [s.scenario_id,
      await cityJSON(`scenarios/flood/${s.scenario_id}/plans.json`)])));
    if (token !== state.routeSeq) return;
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
    const highestDoc = planDocs.get(ordered[ordered.length - 1]?.scenario_id);
    const highestPlan = highestDoc ? pickPlan(highestDoc, defaultBudget, defaultThreshold) : null;
    const highestScenarioLoss = highestPlan ? Math.max(0, highestPlan.before.accessible_pop_est - highestPlan.disrupted.accessible_pop_est) : 0;
    const highestRecovered = highestPlan ? Math.max(0, highestPlan.after.accessible_pop_est - highestPlan.disrupted.accessible_pop_est) : 0;
    const highestResidual = Math.max(0, highestScenarioLoss - highestRecovered);
    const centralExposure = planDocs.get(ordered.find(s => s.scenario_case === "cautious")?.scenario_id)?.flood_exposure_analysis;
    const crewPlan = centralExposure?.crew_recovery;
    cemsSummaryHtml = `
      ${populationFocus ? `<div class="note"><strong>Nüfus odağı:</strong> ${esc(populationFocus.label)} · ${num(populationFocus.total_population_est)} kişi tahmini. ${esc(populationFocus.weighting_method)}. ${esc(populationFocus.scope_note)} ${esc(populationFocus.facility_scope || "")}</div>` : ""}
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
        ${table(["Ekip", "Görev türü", "Yol işi", "Başlangıç (saat)", "Bitiş (saat)"], (crewPlan.assignments || []).map(a => [num(a.crew), esc(a.crew_role), esc(a.label), num1(a.start_h), num1(a.finish_h)]), [0, 3, 4])}
        <p class="small muted">30 dk içinde erişen tahmini nüfus: ${num(crewPlan.disrupted_accessible_pop_est)} → ${num(crewPlan.after_accessible_pop_est)}. Erişebilen nüfus için tahmini rota süresi değişimi: ${num(crewPlan.reduced_travel_time_person_minutes_est)} kişi-dakika azalma. Arama durumu: ${esc(crewPlan.status)}. “Possibly damaged” doğrulanmış hasar değil, daha düşük yorum güveni sınıfıdır.</p></section>` : ""}`;
  }

  const selectHtml = hasCemsCases
    ? `<optgroup label="Yol geçişi senaryoları">${ordered.map(s => `<option value="${esc(s.scenario_id)}">${esc(severityLabel(s))}</option>`).join("")}</optgroup>${hospitalScenario ? `<optgroup label="Ek tesis duyarlılığı"><option value="${esc(hospitalScenario.scenario_id)}">${esc(severityLabel(hospitalScenario))}</option></optgroup>` : ""}`
    : list.map(s => `<option value="${esc(s.scenario_id)}">${esc(s.label || s.scenario_id)}</option>`).join("");

  main.innerHTML = `<h2>${hasCemsCases ? "Sel · yol erişimi ve müdahale planı" : "Sel · ani afet, sonrası"}</h2>
    ${hasVariants ? `<div class="variant-bar" role="group" aria-label="Şiddet varyantı"><span class="small muted">Varyant:</span>${list.map(s =>
      `<button type="button" class="pill" data-fl-sid="${esc(s.scenario_id)}">${esc(VARIANT_LABEL[s.variant] || s.label || s.scenario_id)}</button>`).join("")}
      ${state.city.has_whatif ? `<a class="pill" href="#whatif-a2" id="fl-jump-wi">Önlem + 2× stres testi ↓</a>` : ""}</div>` : ""}
    <div class="controls"><label>Senaryo <select id="fl-s">${selectHtml}</select></label></div>
    <p class="small muted">${hasCemsCases
      ? "Merkez senaryo en iyi desteklenen rekonstrüksiyondur; istatistiksel medyan/olasılık değildir. Resmî yol kapanışı ile uydu hasar sınıfı ayrı gösterilir. Copernicus sınıflarının geçişe etkisi açık senaryo varsayımıdır. Hastane kapanışı yol senaryolarından ayrı değerlendirilir."
      : "Sel alanı yol kapanması demek değildir; kesişim kuralı senaryo varsayımıdır. Köprüler kapatılmaz, yavaşlatılır."}</p>
    <div id="fl-basis"></div><div id="fl-body"></div>${cemsSummaryHtml}<div id="fl-whatif"></div>`;
  const jumpBtn = $("#fl-jump-wi", main);
  if (jumpBtn) jumpBtn.addEventListener("click", ev => {
    ev.preventDefault();
    const target = $("#whatif-a2", main);
    if (target && target.scrollIntoView) target.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  const selEl = $("#fl-s");
  if (selEl) selEl.value = initialSid;
  let showSeq = 0;
  const show = async () => {
    const mySeq = ++showSeq;
    const sid = (selEl && selEl.value) || initialSid;
    const meta = allScenarios.find(s => s.scenario_id === sid) || {};
    for (const b of $$("[data-fl-sid]", main)) b.classList.toggle("active", b.getAttribute("data-fl-sid") === sid);
    syncUrl({ case: sid, variant: meta.variant || null });
    const [doc, hazard, fac] = await Promise.all([
      planDocs ? Promise.resolve(planDocs.get(sid)) : cityJSON(`scenarios/flood/${sid}/plans.json`),
      cityJSON(`scenarios/flood/${sid}/hazard.geojson`),
      cityJSON("layers/facilities.geojson"),
    ]);
    if (mySeq !== showSeq || token !== state.routeSeq) return;
    if ($("#fl-basis")) $("#fl-basis").innerHTML = basisCardHtml(doc.basis_card);
    const hasGva = fac.features.some(f => f.properties.type === "hospital" && String(f.properties.facility_id || "").startsWith("gva_hospital_"));
    const hospitals = { ...fac, features: fac.features.filter(f => f.properties.type === "hospital"
      && (!hasGva || String(f.properties.facility_id || "").startsWith("gva_hospital_"))) };
    const hospitalNotice = meta.scenario_group === "hospital_outage_sensitivity" && meta.scenario_status !== "ACTIVE"
      ? `<div class="missing" role="status"><strong>Hastane kapanması ek senaryosu uygulanamadı.</strong> Gözlenen sel poligonuyla kesişen kayıtlı hastane bulunmadı (${num(meta.summary?.hospitals_disabled)}). Bu nedenle hastane kapatma etkisi eklenmedi; haritadaki yollar merkez yol senaryosunu gösterir.</div>` : "";
    const floodLegend = hasCemsCases
      ? legend([["#4a90d9", "Sel alanı"], ["#00a896", "Nüfus odağı: CEMS AOI03"], ["#751b1b", "Copernicus: destroyed"], ["#d17416", "Copernicus: damaged"], ["#c3a63d", "Copernicus: possibly damaged"], ["#c62828", "Senaryoda kapalı"], ["#ef8a17", "Senaryoda yavaş"], ["#1b9e3e", "Plan müdahalesi"], ["#7c3aed", "Seçili adım"], ["#fff", "Hastane", 1]])
      : legend([["#4a90d9", "Sel alanı"], ["#c62828", "Kapalı yol"], ["#ef8a17", "Yavaşlayan yol"], ["#1b9e3e", "Plan müdahalesi"], ["#7c3aed", "Seçili adım"], ["#fff", "Hastane", 1]]);
    await planSection($("#fl-body"), doc, async (plan, step) => {
      const activeIds = hasCemsCases ? plan.steps.slice(0, step).map(s => s.intervention_id) : plan.chosen_ids;
      return [{ data: hazard, chosen: new Set(activeIds) }, { data: hospitals }];
    }, {
      simulation: hasCemsCases,
      noticeHTML: hospitalNotice,
      disruptedLabel: "Sel senaryosu sonrası",
      caseLabel: meta.label || sid,
      legend: floodLegend,
    });
  };
  if (selEl) selEl.addEventListener("change", show);
  for (const b of $$("[data-fl-sid]", main)) {
    b.addEventListener("click", () => { if (selEl) selEl.value = b.getAttribute("data-fl-sid"); show(); });
  }
  await show();
  if (state.city.has_whatif && token === state.routeSeq) {
    try {
      const wi = await getJSON(`${state.cityId}/whatif.json`);
      if (token === state.routeSeq) renderFloodWhatIf($("#fl-whatif", main), wi);
    } catch { /* optional whatif */ }
  }
}

async function pageEarthquake(main, token = state.routeSeq) {
  const readiness = await cityJSON("readiness.json");
  if (token !== state.routeSeq) return;
  const list = sortVariants(state.city.scenarios.earthquake || []);
  if (!list.length) { main.innerHTML = `<h2>Deprem</h2>${missingBox("earthquake", readiness)}`; return; }
  const initialSid = pickScenarioId("earthquake", list);
  const hasVariants = list.some(s => s.variant);
  main.innerHTML = `<h2>Deprem · “olursa” senaryosu</h2>
    <div class="warn">Deprem tahmin edilmez. Büyüklük ve merkez kullanıcı tanımlı senaryodur; yer sarsıntısı ve hasar
      modeli gösterim amaçlı, kalibre edilmemiş parametrelerle hesaplanır.</div>
    ${hasVariants ? `<div class="variant-bar" role="group" aria-label="Şiddet varyantı"><span class="small muted">Varyant:</span>${list.map(s =>
      `<button type="button" class="pill" data-eq-sid="${esc(s.scenario_id)}">${esc(VARIANT_LABEL[s.variant] || s.label || s.scenario_id)}</button>`).join("")}</div>` : ""}
    <div class="controls"><label>Senaryo <select id="eq-s">${list.map(s => `<option value="${esc(s.scenario_id)}">${esc(s.label || (s.magnitude ? `${s.scenario_id} (M${num1(s.magnitude)})` : s.scenario_id))}</option>`).join("")}</select></label></div>
    <div id="eq-info" class="small"></div><div id="eq-basis"></div><div id="eq-body"></div>`;
  const selEl = $("#eq-s");
  if (selEl) selEl.value = initialSid;
  let showSeq = 0;
  const show = async () => {
    const mySeq = ++showSeq;
    const sid = (selEl && selEl.value) || initialSid;
    const meta = list.find(s => s.scenario_id === sid) || {};
    for (const b of $$("[data-eq-sid]", main)) b.classList.toggle("active", b.getAttribute("data-eq-sid") === sid);
    syncUrl({ case: sid, variant: meta.variant || null });
    const reqs = [cityJSON(`scenarios/earthquake/${sid}/plans.json`),
      cityJSON(`scenarios/earthquake/${sid}/hazard.geojson`), cityJSON("layers/facilities.geojson")];
    if (state.city.has_building_exposure) reqs.push(getJSON(`${state.cityId}/layers/building_exposure.geojson`).catch(() => null));
    const [doc, hazard, fac, bexp] = await Promise.all(reqs);
    if (mySeq !== showSeq || token !== state.routeSeq) return;
    if ($("#eq-basis")) $("#eq-basis").innerHTML = basisCardHtml(doc.basis_card);
    const hospitals = { ...fac, features: fac.features.filter(f => f.properties.type === "hospital") };
    const bexpNote = doc.building_exposure
      ? `<br><strong>Bina katı & yaşı moloz ağırlığı (İBB):</strong> ${esc(doc.building_exposure.status)} · ${num(doc.building_exposure.matched_segments)} / ${num(doc.building_exposure.total_segments)} yol segmenti mahalle stoğuyla eşlendi.`
      : (state.city.has_building_exposure ? `<br><strong>Kıyas modu:</strong> bu senaryoda bina katı/yaşı moloz ağırlığı KAPALI (yalnız yol/köprü GMPE).` : "");
    $("#eq-info").innerHTML = `M${num1(doc.scenario.magnitude)} · derinlik ${num1(doc.scenario.depth_km)} km · ${num(doc.realizations)} Monte Carlo tekrarı ·
      GMPE: ${esc(doc.gmpe.status)} · kaynak: ${esc(doc.scenario.source)}${bexpNote}`;
    const eqLegend = [["#b71c1c", "Kapanma olasılığı ≥ %30"], ["#ef6c00", "%10–30"], ["#fbc02d", "< %10"], ["#1b9e3e", "Sağlam onarım sırasında"], ["#7c3aed", "Seçili adım"], ["#000", "Merkez üssü", 1], ["#fff", "Hastane", 1]];
    if (bexp) eqLegend.unshift(["rgba(210,105,65,.55)", "Mahalle bina katı/yaşı moloz riski (İBB)"]);
    await planSection($("#eq-body"), doc, async plan => {
      const ly = [];
      if (bexp) ly.push({ data: bexp });
      ly.push({ data: hazard, chosen: new Set(plan.chosen_ids) }, { data: hospitals });
      return ly;
    }, {
      disruptedLabel: "Deprem sonrası (tekrarların ortalaması)",
      caseLabel: meta.label || `${sid} (M${num1(doc.scenario.magnitude)})`,
      legend: legend(eqLegend),
    });
  };
  if (selEl) selEl.addEventListener("change", show);
  for (const b of $$("[data-eq-sid]", main)) {
    b.addEventListener("click", () => { if (selEl) selEl.value = b.getAttribute("data-eq-sid"); show(); });
  }
  await show();
}

// G05: station air temperature, satellite surface temperature and the access weight are three different
// signals; they are shown apart, and the table says how many chosen sites change when the weight is used.
function renderHeatSignals(host, { d, grid, heatCtx, network, t, b }) {
  if (!host) return;
  const obs = heatCtx?.heat_observation, rows = obs?.rows || [];
  const cells = (grid?.features || []).map(f => f.properties);
  const lst = cells.map(c => c.lst_c).filter(v => typeof v === "number").sort((x, y) => x - y);
  const w = cells.map(c => c.heat_weight).filter(v => typeof v === "number");
  const wThr = grid?.metadata?.high_priority_weight_threshold;
  const scene = (heatCtx?.sources || []).find(s => s.id === "landsat_c2_l2_urban_heat_grid");
  const wm = d.weight_metadata || {};
  const med = a => a.length ? a[Math.floor(a.length / 2)] : null;
  const stationCard = rows.length
    ? card("İstasyon hava sıcaklığı", `${num1(Math.min(...rows.map(r => r.value)))}–${num1(Math.max(...rows.map(r => r.value)))} ${rows[0].unit}`,
        `${obs.station?.name || ""} · günlük maksimum · ${rows[0].date} – ${rows[rows.length - 1].date} · tek nokta, OBSERVED`)
    : card("İstasyon hava sıcaklığı", "yok", "istasyon gözlemi bu pakette yok");
  const lstCard = lst.length
    ? card("Uydu yüzey sıcaklığı (LST)", `${num1(lst[0])}–${num1(lst[lst.length - 1])} °C`,
        `medyan ${num1(med(lst))} °C · ${num(lst.length)} hücre · ${(scene?.scene_date || "").slice(0, 10)} geçişi · yüzey, hava değil`)
    : card("Uydu yüzey sıcaklığı (LST)", "yok", "LST grid'i yok");
  const wCard = w.length
    ? card("Erişim ağırlığı", `${num1(Math.min(...w))}–${num1(Math.max(...w))}`,
        `${wThr != null ? `${num(w.filter(v => v >= wThr).length)} hücre ≥ ${num1(wThr)} · ` : ""}birimsiz, ${wm.kind || "SCENARIO"} · nüfus ağırlığa girmez`)
    : card("Erişim ağırlığı", "yok", "");
  const rowsCmp = d.objective_comparison.filter(r => r.basis === network && r.threshold_s === t * 60 && r.budget_units > 0);
  host.innerHTML = `<h3>Üç ayrı sinyal</h3>
    <div class="grid">${stationCard}${lstCard}${wCard}</div>
    <p class="small muted">Ağırlık formülü: <code>${esc(wm.formula || "")}</code>${wm.params ? ` · ${Object.entries(wm.params).map(([k, v]) => `${esc(k)}=${num1(v)}`).join(", ")} (${esc(wm.params_label || "varsayım")})` : ""}. İstasyon değeri plana girmez; yalnız bağlam içindir.</p>
    <h4>Ağırlık kullanılınca seçilen yerler ne kadar değişiyor? · ${num(t)} dk · ${network === "official_registry" ? "resmî tesisler" : "OSM proxy"}</h4>
    ${table(["Bütçe", "Nüfus planında", "Isı planında değişen", "Ek kişi farkı (ısı − nüfus)"], rowsCmp.map(r => [
      `${r.budget_units === b ? "<strong>" : ""}${num(r.budget_units)}${r.budget_units === b ? "</strong>" : ""}`,
      `${num(r.uniform_chosen_ids.length)} yer`, `${num(r.only_heat.length)} yer`,
      `${r.delta_pop_heat_minus_uniform > 0 ? "+" : ""}${num(r.delta_pop_heat_minus_uniform)}`]), [1, 2, 3])}
    <p class="small muted">Değişen yer: ısı ağırlıklı planda olup nüfus planında olmayan aday sayısı. Ayrıntılı parametre duyarlılığı (yalnız LST, yalnız NDVI, baskın varyantlar) B3 raporunun 5. bölümündedir.</p>`;
}

async function registryCoolingPage(root, token) {
  const path = "scenarios/heat/registry/";
  const [d, fac, official, proxy, grid, pop, core, multidateSummary, multidateLayer] = await Promise.all([cityJSON(state.city.registry_analysis),
    ...["facilities.geojson", "official.geojson", "proxy.geojson", "priority.geojson"].map(f => cityJSON(path + f)),
    cityJSON("layers/population_grid.geojson"), cityJSON("layers/core.geojson"),
    state.city.multidate_heat_analysis ? cityJSON(state.city.multidate_heat_analysis).catch(() => null) : Promise.resolve(null),
    state.city.multidate_heat_layer ? cityJSON(state.city.multidate_heat_layer).catch(() => null) : Promise.resolve(null)]);
  const hasMultidateLayer = Boolean(multidateLayer && Array.isArray(multidateLayer.features) && multidateLayer.features.length);
  // H02: show which exported data version this result comes from.
  const registry = await getJSON("package_registry.json").catch(() => null);
  const dataVersion = (registry?.cities || []).find(c => c.city_id === state.cityId)?.data_version || "bilinmiyor";
  const heatCtx = state.city.heat_context_file ? await cityJSON(state.city.heat_context_file).catch(() => null) : null;
  if (token !== state.routeSeq) return;
  const opts = (a, fmt = x => x) => a.map(x => `<option value="${esc(x)}">${esc(fmt(x))}</option>`).join("");
  root.innerHTML = `<p class="small muted">${num(d.counts.official)} resmî kayıt · ${num(d.counts.osm_proxy)} OSM proxy · ${num(d.counts.candidate)} ortak aday · ${num(d.schedule_counts.unknown)} tesisin saati bilinmiyor. Çekirdek: ${num(d.plans[0].before.total_pop)} tahmini kişi.</p>
    <div class="controls"><label>Tesis ağı <select id="reg-basis"><option value="official_registry">Resmî tesisler</option><option value="osm_proxy">OSM proxy</option></select></label>
    <label>Yürüme süresi <select id="reg-threshold">${opts(d.thresholds_min, x => x + " dk")}</select></label><label class="budget-control">Bütçe (senaryo birimi) <select id="reg-budget">${opts(d.budgets)}</select><input type="range" id="reg-budget-range" min="0" max="${d.budgets.length - 1}" step="1" aria-label="Bütçe kaydırıcısı"></label>
    <label>Plan <select id="reg-weight"><option value="uniform">Nüfus odaklı</option><option value="heat_weighted">Isı odaklı (LST/NDVI)</option></select></label>
    <label>Harita katmanı <select id="reg-layer"><option value="access">Erişim</option><option value="lst_c">LST (°C)</option><option value="ndvi">NDVI</option><option value="population">Nüfus</option><option value="heat_weight">Isı önceliği</option>${hasMultidateLayer ? '<option value="persistent_heat_island">Kalıcı Isı Adası (2025 Yaz)</option>' : ""}</select></label></div>
    <p id="reg-selection" class="selection-line" aria-live="polite"></p>
    <div id="reg-kpis"></div><div id="reg-diff" class="reg-diff"></div>
    <p class="small reg-links"><button type="button" id="reg-print">Yazdır (tek sayfa özet)</button> · <a href="yontem.html">Yöntem</a> · <a href="#kaynaklar">Veri kaynakları ve sınırlar</a> <span class="muted">(seçiminiz adres çubuğunda saklanır; geri dönünce aynı plan açılır)</span></p>
    <section id="reg-print-summary" class="print-summary" aria-hidden="true"></section><div class="two two-equal"><div><h3>Bugün</h3><div class="map" id="reg-before"></div></div><div><h3>Önerimizden sonra</h3><div class="map" id="reg-after"></div></div></div>
    ${legend([[FAC_COLOR.cooling_proposed,"Önerdiğimiz yeni yer",1],[FAC_COLOR.cooling_existing,"Bugünkü serinleme tesisi",1],...Object.entries(ACCESS_COLOR).map(([k,v])=>[v,({existing:"Bugün de ulaşıyor",gained:"Önerimizle ulaşmaya başlıyor",inaccessible:"Hâlâ ulaşamıyor",unmapped:"Eşlenemedi"})[k],1])])}<p id="reg-scale" class="small muted"></p>
    <section id="reg-signals" class="signals" aria-label="Üç ayrı sinyal"></section>
    <div id="reg-steps"></div><div id="reg-comparison"></div>
    <div id="reg-multidate" hidden></div><details><summary>Veri kaynakları ve sınırlar</summary><p>2025 WorldPop ve Landsat, 2026 OSM ve belediye kayıtları. Yalnız Ciutat Vella çekirdeği; tampon tesisleri de ağda kullanılır. Kapasitesiz erişim, açıklık varsayımı, gerçek para maliyeti ve fiziksel gölge etkisi bilinmiyor.</p><ul>${d.sources.filter(s=>s.url && ["bcn_b1_generalitat_csv","bcn_b1_municipal_details","osm_osmnx_walk","worldpop_esp_2025_100m_constrained","landsat_c2_l2_urban_heat_grid"].includes(s.id)).map(s=>`<li>${sourceLink(s.url,s.name||s.id)} · ${esc(s.kind)} · ${esc(s.version)} · ${esc(s.license)}</li>`).join("")}</ul></details>`;
  const el = id => $("#reg-" + id), basis=el("basis"), threshold=el("threshold"), budget=el("budget"), weight=el("weight"), layer=el("layer");
  const sourceDate = id => (d.sources || []).find(s => s.id === id)?.version
    ?.match(/\d{4}-\d{2}-\d{2}|\b20\d{2}\b/)?.[0] || "bilinmiyor";
  const populationDate = sourceDate("worldpop_esp_2025_100m_constrained");
  const landsatDate = sourceDate("landsat_c2_l2_urban_heat_grid");
  const osmDate = sourceDate("osm_osmnx_walk");
  const facById=new Map(fac.features.map(f=>[f.properties.facility_id,f]));
  basis.value=state.sel.case==="heat"?"osm_proxy":"official_registry"; threshold.value=d.thresholds_min.includes(state.sel.threshold)?state.sel.threshold:d.thresholds_min[0];budget.value=d.budgets.includes(state.sel.budget)?state.sel.budget:state.city.plan_grid.default_budget;weight.value=state.sel.objective||"uniform";layer.value="access";
  // D3: list -> map and map -> list select the same candidate.
  let regHandle=null;
  const selectRegStep=key=>{
    let label=null;
    const buttons=$$('[data-reg-focus]',el("steps"));
    if(!buttons.some(b=>b.dataset.regFocus===key))return;  // a map feature that is not a plan step
    for(const b of buttons){const on=b.dataset.regFocus===key;const row=b.closest?b.closest("tr"):null;if(row&&row.classList)row.classList.toggle("selected",on);if(on){label=b.textContent;if(b.scrollIntoView)b.scrollIntoView({block:"nearest"});}}
    if(regHandle)regHandle.focus(key,label);
  };
  for(const host of [el("before"),el("after")])if(host&&host.addEventListener)host.addEventListener("map-select",e=>selectRegStep(e.detail.key));
  const render=()=>{
    if(token!==state.routeSeq)return;
    const t=Number(threshold.value),b=Number(budget.value),mode=weight.value,network=basis.value,p=d.plans.find(r=>r.basis===network&&r.threshold_s===t*60&&r.budget_units===b&&r.weighting===mode);
    if(!p)return;syncUrl({case:network==="official_registry"?"registry":"heat",budget:b,threshold:t,
      objective:mode==="heat_weighted"?mode:null});
    const br=el("budget-range");if(br)br.value=String(Math.max(0,d.budgets.indexOf(b)));
    const objective=mode==="uniform"?"Nüfus hedefi":"Isı hedefi (LST/NDVI)";
    const pair=d.objective_comparison.find(r=>r.basis===network&&r.threshold_s===t*60&&r.budget_units===b);
    const signed=(value, format)=>`${value < 0 ? "−" : value > 0 ? "+" : ""}${format(Math.abs(value))}`;
    const tradeoff=pair ? `<p class="small" id="reg-objective-delta">Isı hedefinin nüfus hedefine göre farkı · ${signed(pair.heat_gain_pop_est-pair.uniform_gain_pop_est,num)} tahmini kişi · ${signed(pair.heat_reference_heat_gain_units-pair.uniform_reference_heat_gain_units,num1)} ısı puanı · ${num(pair.only_uniform.length)} aday değişiyor.</p>` : "";
    el("selection").textContent=`Seçim: ${objective} · bütçe ${num(b)} birim · ${num(t)} dk yürüme · ${network==="official_registry"?"resmî tesisler":"OSM proxy"} · veri sürümü ${dataVersion}`;
    // C05: baseline, after, gain and the remaining gap together; unmapped population is reported apart, never as outside the threshold.
    // Design: four headline numbers, the rest in one quiet line; "scenario estimate" is said once.
    el("kpis").innerHTML=`<div class="kpi-main">${card("Başlangıç (erişen)",`${num(p.before.accessible_pop_est)} kişi`,"")+card("Plan sonrası (erişen)",`${num(p.after.accessible_pop_est)} kişi`,"")+card("Ek erişim",`+${num(p.gain_pop_est)} kişi`,"").replace('class="card"','class="card gain"')+card("Kalan açık (eşik dışında)",`${num(p.after.inaccessible_mapped_pop_est)} kişi`,"ağa eşlenmiş nüfus").replace('class="card"','class="card loss"')}</div>
      <p class="small" id="reg-gap-share">Bugün ${num(p.before.inaccessible_mapped_pop_est)} kişi eşiğin dışında; bu plan onların %${num1(p.before.inaccessible_mapped_pop_est>0?100*p.gain_pop_est/p.before.inaccessible_mapped_pop_est:0)} kadarına ulaşıyor.</p>
      <p class="kpi-aside">Ağa eşlenmeyen ${num(p.after.unmapped_pop||0)} kişi (eşik dışında sayılmaz) · Ek ısı puanı ${num1(p.reference_heat_gain_units)} (birimsiz; sıcaklık düşüşü değil) · Harcanan bütçe ${num(p.spent_units)} / ${num(b)} senaryo birimi (para değil) · Tüm kişi sayıları senaryo tahminidir.</p>${tradeoff}`;
    const diff=el("diff");if(diff){const cm=p.comparisons.filter(c=>["greedy","random","cheapest"].includes(c.method)&&Number.isFinite(c.gain_accessible_pop_est)),mx=Math.max(1,...cm.map(c=>c.gain_accessible_pop_est));
      diff.innerHTML=b>0?`<h3>Farkımız: aynı bütçe, daha çok kişi</h3>${cm.map(c=>`<div class="diff-row ${c.method}"><span>${({greedy:"Önerimiz",random:"Rastgele seçim",cheapest:"En ucuz önce"})[c.method]}</span><i style="width:${(60*c.gain_accessible_pop_est/mx).toFixed(1)}%"></i><b>+${num(c.gain_accessible_pop_est)} kişi</b></div>`).join("")}
      <p class="small"><b>Serinleme noktası nedir?</b> Sıcak günde herkesin ücretsiz dinlenebileceği yer. Buradaki adaylar meydanlardır; gölge, su ve oturma yeri kurulabilir. <b>Nasıl seçtik?</b> Her meydanın seçili yürüme süresi içinde kaç yeni kişiye ulaştığını hesapladık, en çok kişi kazandırandan başladık.</p>`:"";}
    const access=network==="official_registry"?official:proxy,chosen=new Set(p.chosen_ids),key=`${t}|${b}|${mode}`;
    const sites=after=>({...fac,features:fac.features.filter(f=>(after&&f.properties.facility_role==="candidate"&&chosen.has(f.properties.facility_id))||f.properties.facility_role===(network==="official_registry"?"official":"osm_proxy")).map(f=>({...f,properties:{...f.properties,type:after&&chosen.has(f.properties.facility_id)?"cooling_proposed":f.properties.type}}))});
    const layers=after=>{let overlay;if(layer.value==="access"){overlay={data:{...access,features:access.features.map(f=>{let s=f.properties.access_by_plan[key];if(!after&&s==="gained")s="inaccessible";return {...f,properties:{cell_id:f.properties.cell_id,pop_est:f.properties.pop_est,access_status:s,erişim:({existing:"Mevcut erişim",gained:"Ek erişim",inaccessible:"Erişemiyor",unmapped:"Eşlenemedi"})[s]}};})}};}else if(layer.value==="population"){overlay={data:pop,popMax:Math.max(...pop.features.map(f=>f.properties.pop_est))};}else if(layer.value==="persistent_heat_island"&&hasMultidateLayer){overlay={data:multidateLayer,uhiMode:"persistent_heat_island"};}else{const values=grid.features.map(f=>f.properties[layer.value]).filter(v=>typeof v==="number");const lo=Math.min(...values),hi=Math.max(...values);overlay={data:grid,uhiMode:layer.value,uhiStats:{lst_min_c:lo,lst_max_c:hi,ndvi_min:lo,ndvi_max:hi,priority_min:lo,priority_max:hi}};el("scale").textContent=`Katman aralığı ${num1(lo)} – ${num1(hi)}; gri = bilinmiyor.`;}return [overlay,{data:core},{data:sites(after)}];};
    const bounds=state.city.bbox; // both maps show the same area, so the difference is visible
    el("scale").textContent=layer.value==="population"?"Koyu renk = daha yüksek tahmini nüfus.":layer.value==="persistent_heat_island"?"Koyu kırmızı = kalıcı ısı adası (SCENARIO); turuncu/sarı = kalıcı değil; gri = yetersiz gözlem. Hücreye tıklayıp medyan LST, std/IQR ve gözlem sayısını gör.":"";makeMap(el("before"),layers(false),bounds);const handle=makeMap(el("after"),layers(true),bounds);regHandle=handle;
    const mdHost=el("multidate");if(mdHost){const mdHtml=window.BarcelonaMultidate?window.BarcelonaMultidate.renderMultidateStabilityCard(multidateSummary,{thresholdMin:t,budgetUnits:b}):"";mdHost.innerHTML=mdHtml;mdHost.hidden=!mdHtml;}
    renderHeatSignals(el("signals"),{d,grid,heatCtx,network,t,b});
    const popCell=c=>c.min_gain_accessible_pop_est!==undefined&&c.max_gain_accessible_pop_est!==undefined?`${num(c.gain_accessible_pop_est)} (${num(c.min_gain_accessible_pop_est)}–${num(c.max_gain_accessible_pop_est)})`:num(c.gain_accessible_pop_est);
    const heatCell=c=>c.reference_heat_min_gain_units!==undefined&&c.reference_heat_max_gain_units!==undefined?`${num1(c.reference_heat_gain_units)} (${num1(c.reference_heat_min_gain_units)}–${num1(c.reference_heat_max_gain_units)})`:num1(c.reference_heat?.gain_units??c.reference_heat_gain_units);
    const changed=new Set(mode==="uniform"?pair.only_uniform:pair.only_heat);
    const statusCell=c=>c.status==="skipped"?"Çalıştırılmadı":c.status==="timeout"?"Eksik":null;
    el("comparison").innerHTML=`<h3>Nüfus ve ısı odaklı plan karşılaştırması</h3>${table(["Plan","Ek tahmini kişi","Ek ısı puanı"],[["Nüfus",num(pair.uniform_gain_pop_est),num1(pair.uniform_reference_heat_gain_units)],["Isı",num(pair.heat_gain_pop_est),num1(pair.heat_reference_heat_gain_units)]])}<p class="small">Amaç değişince ${num(pair.only_uniform.length)} yer değişir: ${pair.only_uniform.map(id=>esc(facById.get(id)?.properties.name||id)).join(", ")||"—"} → ${pair.only_heat.map(id=>esc(facById.get(id)?.properties.name||id)).join(", ")||"—"}.</p><h3>Yöntem kıyası · ${num(t)} dk · bütçe ${num(b)}</h3>${table(["Yöntem","Ek tahmini kişi","Ek ısı puanı"],p.comparisons.map(c=>[esc(({greedy:"Önerilen (greedy)",random:"Rastgele (10 seed)",cheapest:"En ucuz önce",exhaustive:"Tam arama"})[c.method]||c.method),statusCell(c)||popCell(c),statusCell(c)||heatCell(c)]))}<p class="small muted">Bütün adaylar 1 birim; “en ucuz önce” eşit maliyette kimlik sırası kullanır, fiyat avantajı değildir.</p><details open><summary class="small">Bu sonucun veri sınırları</summary><ul class="small">${(d.assumptions||[]).map(a=>`<li>${esc(ASSUMPTION_TR[a]||a)}</li>`).join("")}</ul></details>`;
    const loc=id=>{const g=facById.get(id)?.geometry;return g&&g.type==="Point"?`${g.coordinates[0].toFixed(5)}, ${g.coordinates[1].toFixed(5)}`:"—";};
    el("steps").innerHTML=`<h3>Aday sırası (haritada seçmek için tıklayın)</h3>${p.steps.length?table(["Sıra","Aday","Konum (lon, lat)","Birim maliyet","Ek katkı (kişi)","Amaç değişince"],p.steps.map(s=>[String(s.order),`<button type="button" data-reg-focus="${esc(s.intervention_id)}">${esc(s.label)}</button>`,loc(s.intervention_id),num(s.cost_units),num(s.gain_pop_est),changed.has(s.intervention_id)?'<span class="badge">değişir</span>':"aynı"])):'<p class="small muted">Bütçe 0: yeni nokta seçilmedi.</p>'}`;for(const button of $$('[data-reg-focus]',el("steps")))button.addEventListener("click",()=>selectRegStep(button.dataset.regFocus));
    // C08: one-page printable summary of the selected plan.
    el("print-summary").innerHTML=`<h2>Ciutat Vella · ${esc(objective)} · bütçe ${num(b)} · ${num(t)} dk yürüme</h2>
      <p>Başlangıç ${num(p.before.accessible_pop_est)} kişi → plan sonrası ${num(p.after.accessible_pop_est)} kişi. Ek erişim ${num(p.gain_pop_est)} kişi; kalan açık ${num(p.after.inaccessible_mapped_pop_est)} kişi (senaryo tahmini).</p>
      ${table(["Sıra","Aday","Konum","Ek katkı (kişi)","Saha kontrolü"],p.steps.map(s=>[String(s.order),esc(s.label),loc(s.intervention_id),num(s.gain_pop_est),"☐ saat ☐ kapasite ☐ yetki"]))}
      <p class="small">Plan üretim tarihi ${esc((d.generated_at||"").slice(0,10)||"bilinmiyor")} · veri sürümü ${esc(dataVersion)}.
      WorldPop ${esc(populationDate)} · Landsat ${esc(landsatDate)} · OSM yaya ağı ${esc(osmDate)}
      ${network==="official_registry"?`· Generalitat tesis kaydı ${esc(sourceDate("bcn_b1_generalitat_csv"))} · Belediye tesis detayları ${esc(sourceDate("bcn_b1_municipal_details"))}`:
      `· OSM aday kayıtları ${esc(sourceDate("osm_osmnx_cooling_proxy"))}`}.</p>
      <p class="small">Hazır senaryo. Açılış saatleri, kapasite ve gerçek maliyet hesap dışında. Maliyetler planlama birimiyle gösterilir.</p>`;
  };for(const control of [basis,threshold,budget,weight,layer])control.addEventListener("change",render);
  // Design: a slider over the same budget steps; dragging it re-renders the plan like the dropdown.
  // Renders are debounced: rebuilding both Leaflet maps on every drag step races their canvas redraw.
  const budgetRange=el("budget-range");let rangeTimer=null;
  if(budgetRange)budgetRange.addEventListener("input",()=>{budget.value=String(d.budgets[Number(budgetRange.value)]);clearTimeout(rangeTimer);rangeTimer=setTimeout(render,150);});
  const pr=el("print");if(pr)pr.addEventListener("click",()=>window.print());
  render();
}

async function pageHeat(main, token = state.routeSeq) {
  if (state.city.heat_context_file) {
    const [regPlans, context, brief, tel] = await Promise.all([
      state.city.registry_analysis ? cityJSON(state.city.registry_analysis.replace("results.json", "plans.json")).catch(() => null) : Promise.resolve(null),
      cityJSON(state.city.heat_context_file),
      getJSON("preparedness_brief.json").catch(() => null),
      getJSON("live_telemetry_snapshot.json").catch(() => null),
    ]);
    if (token !== state.routeSeq) return;
    pageHeatContext(main, context);
    const bcnTrendHtml = state.cityId === "barcelona_ciutat_vella" ? renderForecastBriefHtml(state.cityId, brief, tel, regPlans) : "";
    if (bcnTrendHtml) main.insertAdjacentHTML("beforeend", bcnTrendHtml);
    if (state.city.registry_analysis) {
      await registryCoolingPage($("#proxy-access-body"), token);
      // C02: the home page button deep-links here; open on the decision, not on the trend card.
      if (state.sel.case === "registry" && !state.decisionScrolled && token === state.routeSeq) {
        state.decisionScrolled = true;
        const sel = $("#reg-selection");
        if (sel && sel.scrollIntoView) sel.scrollIntoView({ block: "start" });
      }
      return;
    }
    const info = (state.city.scenarios?.heat || [])[0];
    if (context.cooling_access.status === "MISSING" || !info) return;
    const [doc, access, fac, core] = await Promise.all([cityJSON("scenarios/heat/heat/plans.json"),
      cityJSON(info.access_layer), cityJSON("layers/facilities.geojson"), cityJSON("layers/core.geojson")]);
    if (token !== state.routeSeq) return;
    const accessLabels = { existing: "Mevcut erişim", gained: "Ek erişim", inaccessible: "Eşik dışında", unmapped: "Ağa eşlenemedi" };
    await planSection($("#proxy-access-body"), doc, async plan => {
      const key = `${plan.threshold_min}|${plan.budget_units}`;
      const chosen = new Set(plan.chosen_ids);
      return [{ data: core }, { data: { ...access, features: access.features.map(f => {
        const status = f.properties.access_by_plan[key];
        return { ...f, properties: { cell_id: f.properties.cell_id, pop_est: f.properties.pop_est,
          access_status: status, erişim: accessLabels[status] || "unknown" } };
      }) } }, { data: { ...fac, features: fac.features.map(f => ({ ...f,
        properties: { ...f.properties, type: chosen.has(f.properties.facility_id) ? "cooling_proposed" : f.properties.type } })) } }];
    }, { disruptedLabel: "Mevcut proxy erişimi", caseLabel: "OSM proxy serinleme erişimi", legend: legend([
      ["#13294b", "OSM AOI"], ["#2a9d8f", "Mevcut park/bahçe proxy", 1], ["#e9c46a", "Aday nokta", 1],
      ["#6b3fa0", "Önerilen gölge/ağaçlandırma noktası", 1],
      ...Object.entries(accessLabels).map(([k, label]) => [ACCESS_COLOR[k], label, 1])]) });
    if (state.city.urban_heat_grid_layer) await renderUrbanHeatGrid(main, core);
    return;
  }
  const readiness = await cityJSON("readiness.json");
  if (token !== state.routeSeq) return;
  if (!(state.city.scenarios.heat || []).length) { main.innerHTML = `<h2>Sıcak hava</h2>${missingBox("heat", readiness)}`; return; }
  const [doc, fc, fac] = await Promise.all([cityJSON("scenarios/heat/heat/plans.json"), cityJSON("scenarios/heat/heat/forecast.json"), cityJSON("layers/facilities.geojson")]);
  if (token !== state.routeSeq) return;
  const days = fc.daily.map(d => [esc(d.date), d.temperature_2m_max === null ? "unknown" : `${num1(d.temperature_2m_max)} °C`]);
  main.innerHTML = `<h2>Sıcak hava · yavaş afet, öncesi</h2>
    <p>${kindsLine([fc.kind])} ${badge(readiness.modules.heat?.status || "DEGRADED")} <span class="small muted">Sağlayıcı: ${esc(fc.provenance.provider || "unknown")} · ${esc(fc.provenance.note || "")}</span></p>
    <div class="two"><div>${table(["Gün", "Günlük en yüksek"], days)}</div>
    <div class="warn">${esc(doc.weighted_note)} Şehir çapında tek hava girdisi tüm hücrelere eşit uygulanır; mahalle ölçümü değildir.</div></div>
    <div id="heat-body"></div>`;
  await planSection($("#heat-body"), doc, async plan => {
    const chosen = new Set(plan.chosen_ids);
    return [{ data: { ...fac, features: fac.features.filter(f => f.properties.type.startsWith("cooling") && (f.properties.type === "cooling_existing" || chosen.has(f.properties.facility_id))) } }];
  }, { caseLabel: "Sıcak hava · serinleme planı", legend: legend([["#2a9d8f", "Mevcut serinleme merkezi", 1], ["#e9c46a", "Planda açılan aday", 1], ["#7c3aed", "Seçili adım", 1]]) });
  if (token !== state.routeSeq) return;
  if (!(state.city.scenarios.greening || []).length) {
    main.insertAdjacentHTML("beforeend", `<h2>Isı adası ve ağaçlandırma</h2>${missingBox("greening", readiness)}`);
    return;
  }
  const [gdoc, gcand, hgrid] = await Promise.all([cityJSON("scenarios/greening/greening/plans.json"),
    cityJSON("scenarios/greening/greening/candidates.geojson"), cityJSON("layers/heat_priority_grid.geojson")]);
  if (token !== state.routeSeq) return;
  main.insertAdjacentHTML("beforeend", `<h2>Isı adası ve ağaçlandırma / gölgelendirme önceliği</h2>
    <p class="warn">${esc(gdoc.no_temperature_claim)}</p>
    ${gdoc.drought_conflict ? `<p class="missing">${esc(gdoc.plans[0].warnings.find(w => w.startsWith("Kuraklık riski")) || "")}</p>` : ""}
    <p class="small muted">${esc(gdoc.weighted_note)} Öncelik S = ısı aşımı (LST) + yeşil açığı (1 − NDVI) + nüfus/yaşlı oranı; katsayılar config'te.</p>
    <div id="green-body"></div>`);
  await planSection($("#green-body"), gdoc, async plan => {
    const chosen = new Set(plan.chosen_ids);
    return [{ data: hgrid }, { data: { ...gcand, features: gcand.features.map(f => ({ ...f, properties: { ...f.properties,
      type: chosen.has(f.properties.facility_id) ? "cooling_existing" : "cooling_candidate" } })) } }];
  }, { caseLabel: "Isı adası · ağaçlandırma", legend: legend([["rgba(255,60,20,.6)", "Isı önceliği yüksek"], ["rgba(255,210,110,.6)", "Düşük"], ["#2a9d8f", "Planda seçilen alan", 1], ["#e9c46a", "Aday alan", 1]]) });
  await appendAtlasovaCapacity(main, "heat", token);
}

async function appendAtlasovaCapacity(main, serviceKey, token) {
  if (!state.city?.capacity_analysis || !window.AtlasovaCapacity) return;
  const doc = await cityJSON(state.city.capacity_analysis).catch(() => null);
  if (token !== state.routeSeq || !doc) return;
  const html = window.AtlasovaCapacity.renderAtlasovaCapacityCard(doc, serviceKey);
  if (html) main.insertAdjacentHTML("beforeend", html);
}

async function appendAtlasovaCompound(main, token) {
  if (!state.city?.compound_hazard || !window.AtlasovaCompound) return;
  const doc = await cityJSON(state.city.compound_hazard).catch(() => null);
  if (token !== state.routeSeq || !doc) return;
  const html = window.AtlasovaCompound.renderAtlasovaCompoundCard(doc);
  if (html) main.insertAdjacentHTML("beforeend", html);
}

async function renderUrbanHeatGrid(main, core) {
  const uhi = await cityJSON(state.city.urban_heat_grid_layer);
  const prov = uhi.provenance || {};
  const s = prov.summary || {};
  const sceneDate = prov.scene_date ? String(prov.scene_date).slice(0, 10) : "unknown";
  const cloudLabel = prov.cloud_cover_pct !== null && prov.cloud_cover_pct !== undefined ? `%${num1(prov.cloud_cover_pct)}` : "unknown";
  const lstRange = s.lst_min_c !== null && s.lst_max_c !== null ? `${num1(s.lst_min_c)}–${num1(s.lst_max_c)} °C` : "unknown";
  const ndviRange = s.ndvi_min !== null && s.ndvi_max !== null ? `${num2(s.ndvi_min)}–${num2(s.ndvi_max)}` : "unknown";
  const seenLimits = new Set();
  const safeLimits = (prov.limitations || []).filter(t => {
    if (/sıcaklık düşüşü|önlenen ölüm|dikim noktası/i.test(t)) return false;
    const norm = String(t).trim().replace(/[.!?]+$/, "").toLocaleLowerCase("tr-TR");
    if (!norm || seenLimits.has(norm)) return false;
    seenLimits.add(norm);
    return true;
  });
  main.insertAdjacentHTML("beforeend", `<section id="uhi-inspection-section">
    <h3>Öncelikli inceleme alanı (LST &amp; NDVI)</h3>
    <p>${kindsLine(uhi.source_kinds)} ${badge("READY")}
      <span class="small muted">Kaynak: ${esc(prov.sensor || "Landsat 9 C2 L2")} / Planetary Computer STAC · Sahne: ${esc(prov.scene_id || "unknown")} (${esc(sceneDate)}) · Çözünürlük: ${esc(prov.resolution || "30 m")} · Izgara: ${num(prov.cell_size_m || 100)} m · Bulut: ${esc(cloudLabel)}</span></p>
    <div class="grid">
      ${card("Öncelikli inceleme alanı", `${num(s.ranked_cells)} / ${num(s.cells)} hücre`, "SCENARIO · boyutsuz z-skor")}
      ${card("Yüzey sıcaklığı (LST)", lstRange, `OBSERVED · medyan ${s.lst_median_c !== null ? num1(s.lst_median_c) + " °C" : "unknown"}`)}
      ${card("Yeşillik (NDVI)", ndviRange, `OBSERVED · medyan ${s.ndvi_median !== null ? num2(s.ndvi_median) : "unknown"} · −1..1`)}
      ${card("Sahne tarihi", sceneDate, "anlık uydu geçişi · olay günü değil")}
    </div>
    <div class="controls"><label>Harita katmanı <select id="uhi-metric">
      <option value="priority_score">Öncelikli inceleme alanı skoru (SCENARIO · boyutsuz)</option>
      <option value="lst_c">Isı dağılımı — LST (°C · OBSERVED)</option>
      <option value="ndvi">Yeşillik — NDVI (−1..1 · OBSERVED)</option>
    </select></label></div>
    <div id="uhi-map" class="map"></div>
    <div id="uhi-legend"></div>
    <ul class="tight small">${safeLimits.map(t => `<li>${esc(t)}</li>`).join("")}</ul>
  </section>`);
  const host = $("#uhi-map");
  let uhiGeoLayer = null;
  if (window.L) {
    if (host._resilienceMap) { host._resilienceMap.remove(); host._resilienceMap = null; }
    const map = L.map(host, { preferCanvas: true });
    host._resilienceMap = map;
    state.leafletMaps.push(map);
    state.maps.push(host);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18, attribution: "© OpenStreetMap contributors (ODbL)" }).addTo(map);
    if (core) L.geoJSON(core, { style: f => featureStyle(f, {}) }).addTo(map);
    uhiGeoLayer = L.geoJSON(uhi, {
      style: f => featureStyle(f, { uhiMode: $("#uhi-metric").value, uhiStats: s }),
      onEachFeature: (f, l) => l.bindPopup(describe(f.properties)),
    }).addTo(map);
    const bbox = state.city.bbox;
    map.fitBounds([[bbox[1], bbox[0]], [bbox[3], bbox[2]]], { padding: [10, 10] });
  }
  const updateLegend = mode => {
    const items = mode === "lst_c"
      ? [["#b91c1c", `Yüksek LST (${s.lst_max_c !== null ? num1(s.lst_max_c) : "—"} °C · OBSERVED)`],
         ["#f97316", "Orta LST (°C)"],
         ["#fef08a", `Düşük LST (${s.lst_min_c !== null ? num1(s.lst_min_c) : "—"} °C)`],
         ["#cbd5e1", "Eşik altı / maskeli hücre"]]
      : mode === "ndvi"
      ? [["#15803d", `Yüksek NDVI (${s.ndvi_max !== null ? num2(s.ndvi_max) : "—"} · OBSERVED)`],
         ["#a3e635", "Orta NDVI (−1..1)"],
         ["#d97706", `Düşük NDVI (${s.ndvi_min !== null ? num2(s.ndvi_min) : "—"})`],
         ["#cbd5e1", "Eşik altı / maskeli hücre"]]
      : [["#b91c1c", "Yüksek öncelikli inceleme alanı (SCENARIO · boyutsuz z-skor)"],
         ["#f97316", "Orta öncelik skoru"],
         ["#fef08a", "Düşük öncelik skoru"],
         ["#cbd5e1", "Skor dışı / maskeli hücre"]];
    $("#uhi-legend").innerHTML = legend([["#13294b", "OSM AOI"], ...items]);
  };
  const update = () => {
    const mode = $("#uhi-metric").value;
    if (uhiGeoLayer) {
      uhiGeoLayer.setStyle(f => featureStyle(f, { uhiMode: mode, uhiStats: s }));
    } else {
      svgMap(host, [{ data: core }, { data: uhi, uhiMode: mode, uhiStats: s }], state.city.bbox);
    }
    updateLegend(mode);
  };
  $("#uhi-metric").addEventListener("change", update);
  update();
}

async function pageDrought(main, token = state.routeSeq) {
  const readiness = await cityJSON("readiness.json");
  if (token !== state.routeSeq) return;
  const drMod = readiness.modules.drought || { status: "MISSING", reason: "Kuraklık verisi yok." };
  const info = (state.city.scenarios.drought || [])[0];
  if (!info || info.readiness === "MISSING" || drMod.status === "MISSING") { main.innerHTML = `<h2>Kuraklık ve su</h2>${missingBox("drought", readiness)}`; return; }
  const [fc, bt, brief, tel] = await Promise.all([
    cityJSON("scenarios/drought/drought_water/forecast.json"),
    cityJSON("scenarios/drought/drought_water/backtest.json"),
    getJSON("preparedness_brief.json").catch(() => null),
    getJSON("live_telemetry_snapshot.json").catch(() => null),
  ]);
  if (token !== state.routeSeq) return;
  const tfmDroughtHtml = (brief?.timesfm_summary?.datasets || []).some(d => d.city_id === state.cityId && !d.excluded_reason)
    ? renderForecastBriefHtml(state.cityId, brief, tel) : "";
  const variants = fc.variants || [];
  let activeVariant = variants.find(v => v.variant === state.sel.variant) || variants.find(v => v.variant === "orta") || variants[0] || null;

  const renderTop = () => {
    const src = activeVariant || fc;
    const res = src.reservoir, ff = src.fill_forecast, rf = fc.rainfall_forecast;
    const effStatus = activeVariant ? (activeVariant.readiness || drMod.status) : drMod.status;
    const displayReason = activeVariant ? activeVariant.reason : (drMod.reason || fc.reason);
    const alarm = src.alarm_status || (res ? null : { status: "missing_evidence", label: "Alarm zamanı hesaplanamadı", text: ALARM_MISSING_TEXT });
    const ttl = Object.entries(src.time_to_levels || {}).map(([lvl, t]) => [
      esc(lvl), `%${num1(t.threshold_pct)}`,
      t.status === "already_exceeded" ? "<strong>Eşik zaten aşıldı</strong>"
        : t.pessimistic ? `${num(t.pessimistic.months)} ay (${esc(t.pessimistic.month)})` : "Hesaplandı: ufukta eşik geçilmedi",
      t.status === "already_exceeded" ? "Eşik zaten aşıldı"
        : t.median ? `${num(t.median.months)} ay (${esc(t.median.month)})` : "Hesaplandı: ufukta eşik geçilmedi",
      t.status === "already_exceeded" ? "Eşik zaten aşıldı"
        : t.optimistic ? `${num(t.optimistic.months)} ay (${esc(t.optimistic.month)})` : "Hesaplandı: ufukta eşik geçilmedi",
    ]);
    const topEl = $("#dr-top", main);
    if (!topEl) return;
    topEl.innerHTML = `${badge(effStatus)} ${displayReason ? `<p class="warn">${esc(displayReason)}</p>` : ""}
      ${activeVariant ? basisCardHtml(activeVariant.basis_card) : ""}
      <div class="grid">
        ${res ? card("Güncel baraj doluluğu", `%${num1(src.current_fill_pct)}`, `${esc(src.current_month)} · kapasite ağırlıklı`) : card("Baraj doluluğu", "veri yok", "baraj doluluk serisi yüklenmedi")}
        ${alarm ? card("Su alarm durumu", alarm.label, alarm.text) : ""}
        ${res ? card("Güncel seviye", src.current_level, fc.alarm_levels_note) : ""}
        ${card("SPI-3", num1(fc.spi.spi_3), fc.spi.category_3)}
        ${card("SPI-6", num1(fc.spi.spi_6), `son ay ${fc.spi.latest_month}`)}
        ${card("Tahmin modeli", (ff || rf).model, (ff || rf).timesfm_ran ? "TimesFM çalıştı" : "TimesFM bu çıktıda çalıştırılmadı")}
      </div>
      ${res ? `<h3>Baraj doluluğu ve tahmin (q0.1–q0.9 bandı)</h3><div id="fill-chart"></div>
        <h3>Alarm seviyesine kalan tahmini süre</h3>
        ${table(["Seviye", "Eşik", "Kötümser (q0.1)", "Medyan", "İyimser (q0.9)"], ttl)}`
        : `<div class="warn"><strong>${esc(ALARM_MISSING_TEXT)}</strong>. Bu görünümde yalnız aylık yağış (SPI) analiz edildi; baraj eşik tarihi üretilmedi.</div>`}`;
    const levelColors = { dikkat: "#b8860b", alarm: "#c0392b", acil: "#7b1010" };
    if (res && $("#fill-chart", main)) {
      lineChart($("#fill-chart", main), [
        { dates: res.rows.map(r => r.month), values: res.rows.map(r => r.fill_pct), color: "#1f5fa8" },
        { dates: ff.dates, values: ff.point, color: "#6b3fa0", dash: true, band: { lo: ff.quantiles["0.1"], hi: ff.quantiles["0.9"] } },
      ], { min: 0, max: 100, label: "baraj doluluğu", hlines: (fc.alarm_levels || []).map(l => ({ y: l.below_pct, label: l.level, color: levelColors[l.level] || "#999" })) });
    }
    for (const b of $$("[data-dr-var]", main)) b.classList.toggle("active", activeVariant && b.getAttribute("data-dr-var") === activeVariant.variant);
  };

  const btRows = r => (r?.rows || []).map(x => [esc(x.model), num1(x.mae), num1(x.smape_pct),
    x.hit_rate === null ? "—" : frac(x.hit_rate), x.false_alarm_ratio === null ? "—" : frac(x.false_alarm_ratio), num(x.origins)]);
  const rf = fc.rainfall_forecast;
  main.innerHTML = `<h2>Kuraklık ve su · yavaş afet, öncesi</h2>${kindsLine(fc.source_kinds)}
    ${tfmDroughtHtml}
    ${variants.length ? `<div class="variant-bar" role="group" aria-label="Kuraklık varyantı"><span class="small muted">Varyant (A5):</span>${variants.map(v =>
      `<button type="button" class="pill" data-dr-var="${esc(v.variant)}">${esc(VARIANT_LABEL[v.variant] || v.label)}</button>`).join("")}</div>` : ""}
    <div id="dr-top"></div>
    <div id="dr-whatif"></div>
    <h3>Aylık yağış ve tahmin</h3><div id="rain-chart"></div>
    <h3>Tahmin sınaması (kayan başlangıç, geçmişte tahmin)</h3>
    <p class="small"><strong>Baraj:</strong> ${esc(bt.reservoir?.verdict || "Baraj serisi yok — sınama yapılamadı.")}</p>
    ${bt.reservoir ? table(["Model", "MAE", "sMAPE %", "Alarm yakalama", "Yanlış alarm", "Başlangıç sayısı"], btRows(bt.reservoir), [1, 2, 5]) : ""}
    <p class="small"><strong>Yağış:</strong> ${esc(bt.rainfall?.verdict || "—")}</p>
    ${table(["Model", "MAE", "sMAPE %", "Alarm yakalama", "Yanlış alarm", "Başlangıç sayısı"], btRows(bt.rainfall), [1, 2, 5])}
    <p class="small muted">Yağış/baraj tahmini su kesintisi demek değildir. Litre/kişi ihtiyacı ve kesinti tarihi hesaplanmaz. ${esc(fc.alarm_levels_note || "")}</p>
    <h3>Su dağıtım noktası planı</h3><div id="dr-body"></div>`;
  renderTop();
  if (state.city.has_whatif && token === state.routeSeq) {
    try {
      const wi = await getJSON(`${state.cityId}/whatif.json`);
      if (token === state.routeSeq) renderDroughtWhatIf($("#dr-whatif", main), wi);
    } catch { /* optional whatif */ }
  }
  for (const b of $$("[data-dr-var]", main)) {
    b.addEventListener("click", () => {
      activeVariant = variants.find(v => v.variant === b.getAttribute("data-dr-var")) || activeVariant;
      if (activeVariant) syncUrl({ variant: activeVariant.variant });
      renderTop();
    });
  }
  lineChart($("#rain-chart"), [
    { dates: fc.rainfall.rows.map(r => r.month), values: fc.rainfall.rows.map(r => r.precip_mm), color: "#2b6cb0" },
    { dates: rf.dates, values: rf.point, color: "#6b3fa0", dash: true, band: { lo: rf.quantiles["0.1"], hi: rf.quantiles["0.9"] } },
  ], { min: 0, label: "aylık yağış" });
  if (!info.has_plans) { $("#dr-body").innerHTML = missingBox("drought", readiness); return; }
  const [doc, fac] = await Promise.all([cityJSON("scenarios/drought/drought_water/plans.json"), cityJSON("layers/facilities.geojson")]);
  if (token !== state.routeSeq) return;
  await planSection($("#dr-body"), doc, async plan => {
    const chosen = new Set(plan.chosen_ids);
    return [{ data: { ...fac, features: fac.features.filter(f => f.properties.type === "water_point_existing" || chosen.has(f.properties.facility_id)) } }];
  }, { caseLabel: "Kuraklık ve su · dağıtım noktası planı", legend: legend([["#1d4ed8", "Mevcut su noktası", 1], ["#93c5fd", "Planda açılan aday", 1], ["#7c3aed", "Seçili adım", 1]]) });
  $("#dr-body").insertAdjacentHTML("afterbegin", `<p class="warn">${esc(doc.weighted_note)}</p>`);
  await appendAtlasovaCapacity(main, "drought", token);
}

async function pageAction(main, token = state.routeSeq) {
  const cid = state.cityId;
  const [a, readiness] = await Promise.all([cityJSON("action_plan.json"), cityJSON("readiness.json")]);
  if (token !== state.routeSeq) return;
  const sc = state.city.scenarios || {};
  const grid = state.city.plan_grid || { budgets: [5], thresholds_min: [30], default_budget: 5, default_threshold_min: 30 };
  const flList = sc.flood || [], eqList = sc.earthquake || [];
  const initFl = flList.length ? pickScenarioId("flood", flList) : null;
  const initEq = eqList.length ? pickScenarioId("earthquake", eqList) : null;
  const initBudget = state.sel.budget !== null && (grid.budgets || []).includes(state.sel.budget) ? state.sel.budget : grid.default_budget;
  const initThr = state.sel.threshold !== null && (grid.thresholds_min || []).includes(state.sel.threshold) ? state.sel.threshold : grid.default_threshold_min;
  const ctrlParts = [];
  if (flList.length) ctrlParts.push(`<label>Sel senaryosu <select id="act-fl">${flList.map(s => `<option value="${esc(s.scenario_id)}">${esc(s.label || s.scenario_id)}</option>`).join("")}</select></label>`);
  if (eqList.length) ctrlParts.push(`<label>Deprem senaryosu <select id="act-eq">${eqList.map(s => `<option value="${esc(s.scenario_id)}">${esc(s.label || s.scenario_id)}</option>`).join("")}</select></label>`);
  ctrlParts.push(`<label>Bütçe <select id="act-b">${(grid.budgets || [initBudget]).map(v => `<option value="${v}">${num1(v)} birim</option>`).join("")}</select></label>`);
  const thrLabel = state.city.network === "walk" ? "Yürüme eşiği" : "Araç eşiği";
  ctrlParts.push(`<label>${thrLabel} <select id="act-t">${(grid.thresholds_min || [initThr]).map(v => `<option value="${v}">${num1(v)} dk</option>`).join("")}</select></label>`);
  ctrlParts.push(`<button type="button" class="btn secondary" id="act-share">Bağlantıyı paylaş</button><span class="share-msg" id="act-share-msg" aria-live="polite"></span>`);
  main.innerHTML = `<h2>Şehir eylem planı · ${esc(state.city.name)}</h2>${kindsLine(a.source_kinds)}
    ${state.city.registry_analysis ? '<p class="warn">Bu birleşik eylem planı B3 resmî serinleme merkezleri senaryosunu (kapasitesiz, DEGRADED) kullanır. Isı ağırlıklı (LST/NDVI) plan ve OSM proxy kıyası için <a href="#sicak">sıcak hava sekmesini aç</a>.</p>' : state.city.heat_context_file ? '<p class="warn">Bu birleşik eylem planı arşiv OSM proxy koşusudur. Resmî tesis B3 yol haritası için <a href="#sicak">sıcak hava sekmesini aç</a>.</p>' : ""}
    <div class="controls">${ctrlParts.join("")}</div>
    <p class="small muted">Eylem planı seçili senaryo, bütçe ve eşikle aynı <code>plans.json</code> kaydından okunur. ${esc(a.totals.combined_note)}</p>
    <div id="act-body"></div>`;
  if ($("#act-fl")) $("#act-fl").value = initFl;
  if ($("#act-eq")) $("#act-eq").value = initEq;
  if ($("#act-b")) $("#act-b").value = initBudget;
  if ($("#act-t")) $("#act-t").value = initThr;

  let actSeq = 0;
  const renderAction = async () => {
    const mySeq = ++actSeq;
    const flSid = $("#act-fl")?.value || initFl;
    const eqSid = $("#act-eq")?.value || initEq;
    const budget = Number($("#act-b")?.value ?? initBudget);
    const threshold = Number($("#act-t")?.value ?? initThr);
    const activeCase = eqSid || flSid || state.sel.case;
    syncUrl({ case: activeCase, budget, threshold });

    const loads = [];
    if (flSid) loads.push(cityJSON(`scenarios/flood/${flSid}/plans.json`).then(d => ["flood", d]).catch(() => null));
    if (eqSid) loads.push(cityJSON(`scenarios/earthquake/${eqSid}/plans.json`).then(d => ["earthquake", d]).catch(() => null));
    if ((sc.heat || []).length) loads.push(cityJSON(state.city.registry_analysis ? "scenarios/heat/registry/plans.json" : "scenarios/heat/heat/plans.json").then(d => ["heat", d]).catch(() => null));
    if ((sc.drought || []).some(d => d && d.has_plans)) loads.push(cityJSON("scenarios/drought/drought_water/plans.json").then(d => ["drought", d]).catch(() => null));
    if ((sc.greening || []).length) loads.push(cityJSON("scenarios/greening/greening/plans.json").then(d => ["greening", d]).catch(() => null));
    const loaded = Object.fromEntries((await Promise.all(loads)).filter(Boolean));
    if (mySeq !== actSeq || token !== state.routeSeq) return;

    const tabOf = { flood: "sel", earthquake: "deprem", heat: "sicak", drought: "kuraklik", greening: "sicak" };
    const prepHazards = ["drought", "heat", "greening"];
    const respHazards = ["flood", "earthquake"];
    const buildSec = (hazard) => {
      const doc = loaded[hazard];
      if (!doc) return null;
      const effThr = doc.thresholds_min.includes(threshold) ? threshold : doc.thresholds_min[0];
      const effBudget = doc.budgets.includes(budget) ? budget : doc.budgets[doc.budgets.length - 1];
      const plan = pickPlan(doc, effBudget, effThr);
      const gain = plan.after.accessible_pop_est - plan.disrupted.accessible_pop_est;
      const steps = plan.steps.map(s => {
        const deadline = hazard === "drought" ? droughtDeadlineLabel(s, plan)
          : hazard === "heat" ? "sıcak sezon öncesi"
          : hazard === "greening" ? "dikim/kurulum sezonu"
          : "afet sonrası, sıra numarasına göre";
        const jumpUrl = `?city=${encodeURIComponent(cid)}&case=${encodeURIComponent(doc.scenario_id)}&budget=${encodeURIComponent(plan.budget_units)}&threshold=${encodeURIComponent(plan.threshold_min)}&focus=${encodeURIComponent(s.intervention_id)}#${tabOf[hazard]}`;
        return { ...s, deadline, jumpUrl };
      });
      return { hazard, label: MODULE_TEXT[hazard] || hazard, scenario_id: doc.scenario_id, source_kinds: doc.source_kinds,
               plan, gain, steps };
    };
    const prep = prepHazards.map(buildSec).filter(Boolean);
    const resp = respHazards.map(buildSec).filter(Boolean);
    const renderSec = sec => `<h3>${esc(sec.label)} · ${esc(sec.scenario_id)} <span class="small muted">(bütçe ${num1(sec.plan.budget_units)} · eşik ${num1(sec.plan.threshold_min)} dk · toplam erişim ${num(sec.plan.after.accessible_pop_est)} kişi · ek +${num(sec.gain)})</span></h3>${kindsLine(sec.source_kinds)}
      ${table(["Sıra", "Müdahale", "Kimlik", "Ne zaman", "Maliyet", "Ek erişim (kişi)", "Kümülatif (kişi)", "Harita"], sec.steps.map(s => [
        String(s.order), esc(stepLabel(s.label, s.type)), `<code>${esc(s.intervention_id)}</code>`, esc(s.deadline),
        num1(s.cost_units), num(s.gain_pop_est), num(s.cumulative_pop_est),
        `<a href="${s.jumpUrl}">Haritada aç</a>`]), [4, 5, 6])}`;
    const allSecs = [...prep, ...resp];
    const totals = allSecs.map(sec => [esc(sec.label), esc(sec.scenario_id), num1(sec.plan.budget_units), num1(sec.plan.spent_units),
      num1(sec.plan.threshold_min), num(sec.plan.after.accessible_pop_est), num(sec.gain)]);
    const byType = {};
    for (const sec of allSecs) for (const st of sec.steps) {
      byType[st.type] = byType[st.type] || { steps: 0, cost_units: 0 };
      byType[st.type].steps += 1; byType[st.type].cost_units += st.cost_units;
    }
    const missingEntries = Object.entries(readiness.modules).filter(([k, m]) => k !== "city" && m.status === "MISSING");
    const alarmBanner = a.water_alarm_status_text
      ? `<p class="small"><strong>Su alarm durumu:</strong> ${esc(a.water_alarm_status_text)}</p>` : "";
    $("#act-body").innerHTML = `${alarmBanner}
      <h2>1 · Önceden hazırlık</h2>${prep.length ? prep.map(renderSec).join("") : '<p class="muted">Hazırlık planı yok (modüller eksik).</p>'}
      <h2>2 · Afet sonrası müdahale</h2>${resp.length ? resp.map(renderSec).join("") : '<p class="muted">Müdahale planı yok (modüller eksik).</p>'}
      <h3>Özet (seçili senaryo / bütçe / eşik)</h3>${table(["Tehlike", "Senaryo", "Bütçe", "Harcanan", "Eşik (dk)", "Plan sonrası erişim", "Ek erişim (kişi)"], totals, [2, 3, 4, 5, 6])}
      <h3>Müdahale türüne göre maliyet</h3>${table(["Tür", "Adım", "Maliyet (senaryo birimi)"],
        Object.entries(byType).map(([t, v]) => [esc(stepTypeLabel(t)), num(v.steps), num1(v.cost_units)]), [1, 2])}
      ${missingEntries.length ? `<h3>Planda olmayan modüller</h3><ul class="tight">${missingEntries.map(([k, m]) => `<li>${esc(MODULE_TEXT[k] || k)}: ${badge(m.status)} ${esc(m.reason || "")}</li>`).join("")}</ul>` : ""}
      <h3>Notlar</h3><ul class="tight small">${a.warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul>`;
  };
  for (const sid of ["#act-fl", "#act-eq", "#act-b", "#act-t"]) {
    const el = $(sid);
    if (el) el.addEventListener("change", renderAction);
  }
  const actShare = $("#act-share"), actShareMsg = $("#act-share-msg");
  if (actShare) {
    actShare.addEventListener("click", async () => {
      const href = String(location.href);
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(href);
        if (actShareMsg) actShareMsg.textContent = "Bağlantı kopyalandı";
      } catch {
        if (actShareMsg) actShareMsg.textContent = href;
      }
    });
  }
  await renderAction();
  await appendAtlasovaCompound(main, token);
}

async function pageSources(main, token = state.routeSeq) {
  const c = state.city;
  let mr = null;
  let climatePacks = null;
  try { mr = await getJSON("method_report.json"); } catch { mr = null; }
  try { climatePacks = await getJSON("climate_packs/index.json"); } catch (_) { climatePacks = null; }
  if (token !== state.routeSeq) return;
  const climateRows = climatePacks?.datasets || [];
  const climateAnalyses = climatePacks?.analysis || [];
  const optHtml = mr?.optimization_rows?.length ? `<h3>Yöntem başarısı · Optimizasyon (tüm şehirler × tehlikeler, bütçe &gt; 0)</h3>
    <p class="warn small"><strong>${esc(mr.disclaimer)}</strong></p>
    ${mr.totals_by_kind ? `<p class="small">Gerçek şehir senaryosu: <strong>${num(mr.totals_by_kind.real.rows)}</strong> satır, greedy iki alternatifi kesin geçiyor <strong>${num(mr.totals_by_kind.real.greedy_strictly_beats_both)}</strong> satırda (${num(mr.totals_by_kind.real.rows_with_a_tie_or_loss)} satırda eşitlik). Sentetik: <strong>${num(mr.totals_by_kind.synthetic.rows)}</strong> satır, kesin üstünlük <strong>${num(mr.totals_by_kind.synthetic.greedy_strictly_beats_both)}</strong>. İki grup toplanmaz.</p>` : ""}
    ${table(
      ["Şehir", "Tür", "Tehlike", "Satır", "Greedy ≥ Rastgele", "Greedy ≥ En ucuz", "İkisini kesin geçen", "Rastgeleye kat", "Kayıp geri kazanımı", "Tam arama (maks fark)", "Zaman aşımı"],
      mr.optimization_rows.map(r => [
        esc(r.city_name), `<span class="badge ${r.city_kind === "SYNTHETIC" ? "SYNTHETIC" : ""}">${esc(r.city_kind)}</span>`,
        esc(r.hazard_label || r.hazard), num(r.rows),
        `${num(r.greedy_ge_random)}/${num(r.rows)}`, `${num(r.greedy_ge_cheapest)}/${num(r.rows)}`,
        `${num(r.greedy_beats_both)}/${num(r.rows)}`,
        r.median_vs_random_x === null || r.median_vs_random_x === undefined ? "—" : `${num1(r.median_vs_random_x)}×`,
        r.median_loss_recovered_pct === null || r.median_loss_recovered_pct === undefined ? "—" : `%${num1(r.median_loss_recovered_pct)}`,
        r.exhaustive_rows > 0 ? `${num(r.exhaustive_rows)} · %${num1(r.max_exhaustive_gap_pct)}` : "—",
        num(r.timeout_rows),
      ]), [3, 4, 5, 6, 7, 8, 10])}` : "";
  const fcHtml = mr?.forecast_rows?.length ? `<h3>Yöntem başarısı · Tahmin sınaması (kayan başlangıç)</h3>
    <p class="small muted">TimesFM satırı yalnız gerçek koşu yapılmışsa (<code>timesfm_ran: true</code>) görünür.</p>
    ${table(
      ["Şehir", "Seri", "Tür", "En iyi model", "MAE", "sMAPE", "Alarm yakalama", "Yanlış alarm", "Başlangıç"],
      mr.forecast_rows.map(f => [
        esc(f.city_name), esc(f.series), `<span class="badge ${f.kind === "SYNTHETIC" ? "SYNTHETIC" : ""}">${esc(f.kind)}</span>`,
        `<code>${esc(f.best_model)}</code>`, num1(f.mae), `%${num1(f.smape_pct)}`,
        f.hit_rate === null || f.hit_rate === undefined ? "—" : frac(f.hit_rate),
        f.false_alarm_ratio === null || f.false_alarm_ratio === undefined ? "—" : frac(f.false_alarm_ratio),
        num(f.origins),
      ]), [4, 5, 6, 7, 8])}` : "";
  main.innerHTML = `<h2>Kaynaklar, yöntem başarısı ve sınırlar</h2>
    ${optHtml}${fcHtml}
    <h3>Veri kaynakları (${esc(c.name)})</h3>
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
    <h3>İklim veri paketleri ve TimesFM 2.5 çıktıları</h3>
    <p class="small muted">Gözlem ve yeniden analizler şehir nüfusu veya hizmet erişimi sonucu değildir. GloFAS akışı model tahminidir; kıyı/nehir kimliği ve yakalama noktası doğrulanmalıdır.</p>
    ${table(["Paket", "Tür", "Dönem", "Kayıt", "Durum", "Veri"], climateRows.map(p => [
      esc(p.id), `<span class="badge ${p.kind === "SYNTHETIC" ? "SYNTHETIC" : ""}">${esc(p.kind || "unknown")}</span>`,
      esc((p.period || []).join(" – ") || "unknown"), num(p.record_count), esc(p.status),
      p.status === "available" ? `<a href="${DATA}/climate_packs/${encodeURIComponent(p.id)}.json" rel="noopener">JSON</a>` : esc(p.error || "veri yok")]))}
    ${climateAnalyses.length ? `<h4>TimesFM 2.5 · yağış/ET0 kovaryatlı akış tahmini</h4>${table(["Analiz", "Geçmiş ay", "Durum", "Çıktı / açıklama"], climateAnalyses.map(a => [
      esc(a.id), num(a.history_count), esc(a.status), a.path ? `<a href="${DATA}/climate_packs/${encodeURIComponent(a.path)}" rel="noopener">JSON</a>` : esc(a.reason || a.error || "çıktı yok")]))}` : ""}
    <p class="small muted">Alım zamanı: ${esc(climatePacks?.acquired_at || "paket henüz alınmadı")}. Koşu kimliği: ${esc(c.run_id || c.generated_at)} · Dosyalar: ${c.files.map(esc).join(", ")}</p>`;
}

const LEVEL_LABEL = { run_available: "Etkileşimli koşu hazır", series_backtest: "Zaman serisi sınaması", source_card: "Kaynak / girdi kartı" };
async function pageEvidence(main, token = state.routeSeq) {
  const idx = await getJSON("evidence/index.json");
  if (token !== state.routeSeq) return;
  const cards = await Promise.all((idx.cities || []).map(c => getJSON(c.file)));
  if (token !== state.routeSeq) return;
  const renderCard = c => {
    const modBadge = `${esc(MODULE_TEXT[c.evaluated_module] || c.evaluated_module)}: ${badge(c.module_status)}`;
    const metricsHtml = c.result_or_gap.metrics?.length
      ? `<div class="grid">${c.result_or_gap.metrics.map(m => card(m.label, m.value, m.note)).join("")}</div>` : "";
    const tbl = c.result_or_gap.table;
    const tblHtml = tbl ? table(tbl.headers, tbl.rows.map(r => r.map(esc))) : "";
    const gaps = c.result_or_gap.missing_for_next_step?.length
      ? `<p class="small"><strong>Sonraki hesap için gereken veri:</strong></p><ul class="tight small">${c.result_or_gap.missing_for_next_step.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
    const unv = c.result_or_gap.unverified_notes?.length
      ? `<p class="warn small">${c.result_or_gap.unverified_notes.map(esc).join(" · ")}</p>` : "";
    const srcHtml = `<ul class="tight small">${c.sources.map(s => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a> <span class="badge ${s.kind === "SYNTHETIC" ? "SYNTHETIC" : ""}">${esc(s.kind)}</span> ${s.verified ? "✓ doğrulandı" : "⚠ erişim kısıtlı"}${s.license ? ` · ${esc(s.license)}` : ""}${s.sha256 ? ` · <code>${esc(s.sha256.slice(0, 10))}…</code>` : ""}${s.status_note ? ` — ${esc(s.status_note)}` : ""}</li>`).join("")}</ul>`;
    const atlUrl = `?city=atlasova${c.atlasova_link.case_id ? `&case=${encodeURIComponent(c.atlasova_link.case_id)}` : ""}#${c.atlasova_link.tab}`;
    const appBtn = c.app_link
      ? `<button type="button" class="btn" data-open-city="${esc(c.app_link.city_id)}" data-open-tab="${esc(c.app_link.tab)}" data-open-case="${esc(c.app_link.case_id || "")}">${esc(c.app_link.label)}</button>` : "";
    const actBtn = c.app_link
      ? `<button type="button" class="btn secondary" data-open-city="${esc(c.app_link.city_id)}" data-open-tab="eylem" data-open-case="${esc(c.app_link.case_id || "")}">Eylem planı</button>` : "";
    const mapSlot = c.map_layer ? `<div class="ev-sec"><div class="ev-sec-title">39 İlçe Haritası (İBB bina katı + yaşı + Mw 7,5)</div><div class="map ev-map" id="ev-map-${esc(c.city_id)}"></div>${legend([["rgba(254,226,170,.7)", "Düşük moloz riski"], ["rgba(210,105,65,.7)", "Orta–yüksek (5+ kat & 1980 öncesi & İBB ağır hasar)"]])}</div>` : "";
    return `<article class="ev-card ${esc(c.evidence_level)}" data-ev-level="${esc(c.evidence_level)}">
      <div class="ev-head">
        <div><h3>${esc(c.name)}</h3><div class="small muted">${esc(c.hazard_label || c.hazard)} · ${esc(LEVEL_LABEL[c.evidence_level] || c.evidence_level)}</div></div>
        <div class="small">${modBadge}</div>
      </div>
      ${kindsLine(c.source_kinds)}
      <div class="ev-sec"><div class="ev-sec-title">1 · Soru</div><div>${esc(c.question)}</div></div>
      <div class="ev-sec"><div class="ev-sec-title">2 · Yerel veri ve tarihi</div>
        <div>${esc(c.local_data.summary)}</div>
        <div class="small muted">Dönem: ${esc(c.local_data.period)} · Çözünürlük: ${esc(c.local_data.resolution)}${c.local_data.latest_observation ? ` · <strong>Son gözlem:</strong> ${esc(c.local_data.latest_observation)}${c.local_data.freshness_label ? ` (${esc(c.local_data.freshness_label)})` : ""}` : ""}</div>
      </div>
      <div class="ev-sec"><div class="ev-sec-title">3 · Atlasova ile bağı</div>
        <div>${esc(c.atlasova_link.relation)}</div>
      </div>
      <div class="ev-sec"><div class="ev-sec-title">4 · Sonuç veya eksik girdi</div>
        <div>${esc(c.result_or_gap.summary)}</div>
        ${metricsHtml}${tblHtml}${gaps}${unv}
        <p class="small muted"><strong>İddia sınırı:</strong> ${esc(c.result_or_gap.claim_limit)}</p>
      </div>
      ${mapSlot}
      <div class="ev-sec"><div class="ev-sec-title">5 · Kaynaklar</div>${srcHtml}</div>
      <div class="ev-actions">${appBtn}${actBtn}<a href="${atlUrl}" class="btn secondary" data-open-city="atlasova" data-open-tab="${esc(c.atlasova_link.tab)}" data-open-case="${esc(c.atlasova_link.case_id || "")}">Atlasova karşılığını aç</a></div>
    </article>`;
  };
  main.innerHTML = `<h2>Gerçek şehirlerden kanıt</h2>
    <p class="small muted">Her kart aynı sırayı izler: <strong>soru · yerel veri ve tarihi · Atlasova ile bağı · sonuç veya eksik girdi · kaynak</strong>. READY / DEGRADED / MISSING yalnız değerlendirilen modül için kullanılır; eksik verili şehirlerde sahte hesap sonucu gösterilmez.</p>
    <div class="variant-bar" role="group" aria-label="Kanıt düzeyi filtresi">
      <button type="button" class="pill active" data-ev-filter="all">Tümü (${cards.length})</button>
      <button type="button" class="pill" data-ev-filter="run_available">Etkileşimli koşu (${cards.filter(c => c.evidence_level === "run_available").length})</button>
      <button type="button" class="pill" data-ev-filter="series_backtest">Seri sınaması (${cards.filter(c => c.evidence_level === "series_backtest").length})</button>
      <button type="button" class="pill" data-ev-filter="source_card">Kaynak kartı (${cards.filter(c => c.evidence_level === "source_card").length})</button>
    </div>
    <div class="ev-grid">${cards.map(renderCard).join("")}</div>`;
  for (const btn of $$("[data-ev-filter]", main)) {
    btn.addEventListener("click", () => {
      const f = btn.getAttribute("data-ev-filter");
      for (const b of $$("[data-ev-filter]", main)) b.classList.toggle("active", b === btn);
      for (const el of $$("[data-ev-level]", main)) el.hidden = f !== "all" && el.getAttribute("data-ev-level") !== f;
    });
  }
  for (const el of $$("[data-open-city]", main)) {
    el.addEventListener("click", async ev => {
      ev.preventDefault();
      const cid = el.getAttribute("data-open-city"), tab = el.getAttribute("data-open-tab") || "genel", cs = el.getAttribute("data-open-case") || null;
      state.sel.case = cs; state.sel.budget = null; state.sel.threshold = null; state.sel.focus = null;
      location.hash = `#${tab}`;
      await selectCity(cid, { preserveSelection: true });
    });
  }
  for (const c of cards) {
    if (!c.map_layer || !c.map_bbox) continue;
    const host = $(`#ev-map-${c.city_id}`, main);
    if (!host) continue;
    try {
      const geo = await getJSON(c.map_layer);
      if (token !== state.routeSeq) return;
      makeMap(host, [{ data: geo }], c.map_bbox);
    } catch { /* optional map */ }
  }
}

const PAGES = { genel: pageOverview, sel: pageFlood, deprem: pageEarthquake, sicak: pageHeat, kuraklik: pageDrought, eylem: pageAction, kanit: pageEvidence, kaynaklar: pageSources };

function updateKindBanner(page) {
  const banner = $("#kind-banner");
  if (!banner) return;
  // On "Gerçek şehirlerden kanıt", hide the synthetic banner regardless of selected city; each card carries its own kind badge.
  if (page === "kanit") {
    banner.hidden = true;
    banner.textContent = "";
    return;
  }
  banner.className = "banner";
  const isSyn = state.city && state.city.kind === "SYNTHETIC";
  const parts = [];
  if (isSyn) parts.push("SENTETİK GÖSTERİM: bu şehir ve sayıları sentetik test verisidir; gerçek sonuç değildir.");
  if (state.verMismatch && state.city) {
    const curVer = state.city.run_id || state.city.generated_at || "";
    parts.push(`Paylaşılan bağlantı sürümü (${state.sel.version}) güncel paketten (${curVer}) farklı; mevcut paket gösteriliyor.`);
  }
  banner.hidden = parts.length === 0;
  banner.textContent = parts.join(" · ");
}

// One plain box on top of every hazard tab: what we propose, on what basis, and whether this tab is the city's main case.
const PAGE_HAZARD = { sel: "flood", deprem: "earthquake", sicak: "heat", kuraklik: "drought" };
const CITY_MAIN = { valencia_south: ["sel", "València'da 2024 selinin kestiği yollar için onarım sırası öneriyoruz."], manisa_center: ["deprem", "Manisa Fayı'nda bir deprem olursa önce açılacak yolları öneriyoruz."],
  istanbul_kadikoy_uskudar: ["deprem", "Marmara Fayı'nda büyük bir deprem olursa önce açılacak yolları öneriyoruz."], barcelona_ciutat_vella: ["sicak", "Ciutat Vella'da yeni serinleme noktaları için incelenecek yerleri öneriyoruz."] };
function adviceHtml(page) {
  if (typeof ONERI === "undefined" || !state.city) return "";
  const mainCase = CITY_MAIN[state.cityId], hz = PAGE_HAZARD[page];
  if (page === "genel" && mainCase) return `<section class="oneri-box" id="tab-advice"><p><b>Bu şehirde ne öneriyoruz?</b> ${esc(mainCase[1])} <a href="#${mainCase[0]}">Önerimizi aç</a></p><p><b>Neye dayanıyor?</b> ${esc(ONERI[PAGE_HAZARD[mainCase[0]]].basis)}</p></section>`;
  if (!hz) return "";
  const side = mainCase && mainCase[0] !== page && (state.city.scenarios?.[hz] || []).length
    ? `<p class="warn"><b>Bu sekme bir deneme.</b> ${hz === "drought" ? "Su noktaları haritadaki meydanlardan alınmış varsayımsal yerlerdir. Bu şehirde su kesintisini simüle etmedik; buradan bir öneri çıkarmıyoruz." : "Adaylar varsayımsaldır; bu şehir için ana önerimiz değildir."} <a href="#${mainCase[0]}">Ana önerimize geç</a></p>` : "";
  return `<section class="oneri-box" id="tab-advice">${side}<p><b>Ne öneriyoruz?</b> ${esc(ONERI[hz].what)}</p><p><b>Neye dayanıyor?</b> ${esc(ONERI[hz].basis)}</p></section>`;
}

async function renderPage(page, main, token = state.routeSeq) {
  const done = await renderPageBody(page, main, token);
  if (token === state.routeSeq && main.insertAdjacentHTML && !(state.city?.drought_only)) {
    const box = adviceHtml(page), h2 = main.querySelector ? main.querySelector("h2") : null;
    if (box && h2 && h2.insertAdjacentHTML) h2.insertAdjacentHTML("afterend", box);
  }
  return done;
}

async function renderPageBody(page, main, token = state.routeSeq) {
  if (state.city?.drought_only && page !== "kanit") {
    const triggerDoc = state.city.drought_triggers ? await cityJSON(state.city.drought_triggers).catch(() => null) : null;
    if (token !== state.routeSeq) return;
    main.innerHTML = window.CapeTownTriggers
      ? window.CapeTownTriggers.renderCapeTownDroughtPanel(state.city.drought_series, triggerDoc)
      : `<div class="missing">Kuraklık modülü yüklenemedi.</div>`;
    return;
  }
  if (!state.city?.context_only || page === "kanit") return PAGES[page](main, token);
  if (page === "genel" || page === "sicak") return pageHeatContext(main);
  if (page === "kaynaklar") return pageSources(main, token);
  const modules = { sel: "flood", deprem: "earthquake", kuraklik: "drought", eylem: "city" };
  const label = page === "eylem" ? "Şehir eylem planı" : MODULE_TEXT[modules[page]];
  const readiness = await cityJSON("readiness.json");
  if (token !== state.routeSeq) return;
  main.innerHTML = `<h2>${esc(label)}</h2>${missingBox(modules[page], readiness)}
    <p><a href="#sicak">Isı gözlemi ve sağlık bağlamı</a></p>`;
}

async function route() {
  const token = ++state.routeSeq;
  cleanupMaps();
  const tab = (location.hash || "#genel").slice(1);
  let page = PAGES[tab] ? tab : "genel";
  const isDroughtOnly = Boolean(state.city?.drought_only);
  if (isDroughtOnly && page !== "kuraklik" && page !== "kanit") {
    page = "kuraklik";
    if (location.hash !== "#kuraklik") history.replaceState(null, "", `${location.pathname}${location.search}#kuraklik`);
  }
  updateKindBanner(page);
  // F01/D4: a hazard tab whose module is MISSING stays visible but marked; its page shows MISSING and the reason.
  const TAB_HAZARD = { sel: "flood", deprem: "earthquake", sicak: "heat", kuraklik: "drought" };
  const readiness = (state.index?.cities || []).find(c => c.city_id === state.cityId)?.readiness || {};
  const unsupported = t => TAB_HAZARD[t] && readiness[TAB_HAZARD[t]] === "MISSING";
  document.querySelectorAll("#tabs a").forEach(a => {
    const t = a.dataset.tab;
    a.hidden = isDroughtOnly && t !== "kuraklik" && t !== "kanit";
    const missing = Boolean(unsupported(t));
    if (a.classList) a.classList.toggle("missing-tab", missing);
    if (missing) a.title = "Bu şehirde veri yok (MISSING); sayfa nedenini gösterir."; else if (a.removeAttribute) a.removeAttribute("title");
    a.classList.toggle("active", t === page);
  });
  const main = $("#page");
  main.innerHTML = '<p class="muted">Yükleniyor…</p>';
  try {
    await renderPage(page, main, token);
  } catch (err) {
    if (token !== state.routeSeq) return;
    main.innerHTML = `<div class="missing">Bu sayfanın verisi okunamadı: ${esc(err.message)}. Önce <code>scripts/run_scenarios.py</code> ve <code>scripts/export_web.py</code> çalıştırın.</div>`;
  }
}

async function loadCityView(cityId) {
  if (cityId === "cape_town") {
    const ds = await getJSON("cape_town/drought_series.json");
    return {
      city_id: "cape_town", name: ds.name || "Cape Town · Big-6 Baraj Sistemi",
      kind: "SCENARIO", source_kinds: ["OBSERVED", "MODEL_ESTIMATE", "SCENARIO"],
      generated_at: ds.generated_at || null, drought_only: true,
      drought_triggers: "drought_triggers.json", drought_series: ds,
    };
  }
  const entry = state.index.cities.find(c => c.city_id === cityId);
  return getJSON(`${cityId}/${entry?.context_only ? "heat_context.json" : "city.json"}`);
}

async function selectCity(cityId, { preserveSelection = false } = {}) {
  const myCitySeq = ++state.citySeq;
  let cityDoc;
  try {
    cityDoc = await loadCityView(cityId);
  } catch (err) {
    if (myCitySeq !== state.citySeq) return;
    // K1: a failed load never leaves another city's result under the new name. The selector goes back
    // to the city that is still on screen and a visible notice says what failed.
    const sel = $("#city-select");
    if (sel) sel.value = state.cityId || "";
    const banner = $("#kind-banner");
    const name = (state.index?.cities || []).find(c => c.city_id === cityId)?.name || cityId;
    if (banner) { banner.hidden = false; banner.className = "banner load-error"; banner.textContent = `${name} verisi okunamadı (${err.message}). ${state.cityId ? "Ekrandaki sonuç önceki şehre ait; seçici geri alındı." : ""}`; }
    if (!state.cityId) { const page = $("#page"); if (page) page.innerHTML = `<div class="missing">${esc(name)} verisi okunamadı: ${esc(err.message)}.</div>`; }
    return;
  }
  if (myCitySeq !== state.citySeq) return;
  cleanupMaps();
  if (!preserveSelection) {
    state.sel.case = null;
    state.sel.variant = null;
    state.sel.focus = null;
    state.sel.objective = null;
  }
  // Atlasova has no OSM basemap: its full street grid (same file the presentation page uses) is drawn under every map.
  state.streets = cityId === "atlasova" ? await getJSON("site/atlasova_map.json").catch(() => null) : null;
  if (myCitySeq !== state.citySeq) return;
  state.cityId = cityId;
  state.city = cityDoc;
  const sel = $("#city-select");
  if (sel && sel.value !== cityId) sel.value = cityId;
  const curVer = cityDoc.run_id || cityDoc.generated_at || null;
  state.verMismatch = Boolean(preserveSelection && state.sel.version && curVer && state.sel.version !== curVer);
  syncUrl({ version: curVer });
  await route();
}

async function init() {
  if (window.leafletReady) await Promise.race([window.leafletReady, new Promise(r => setTimeout(r, 5000))]);
  state.guideHidden = loadGuidePref();
  readUrlSelection();
  try { state.index = await getJSON("index.json"); } catch (err) {
    $("#page").innerHTML = `<div class="missing">public/data/index.json bulunamadı (${esc(err.message)}). Önce
      <code>python scripts/export_web.py --city &lt;config&gt;</code> çalıştırın ve siteyi <code>python -m http.server -d web 8000</code> ile açın.</div>`;
    return;
  }
  const sel = $("#city-select");
  const rank = c => c.city_id === "atlasova" ? 0 : (c.kind === "SYNTHETIC" ? 2 : 1);
  const cities = [...state.index.cities].sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name, "tr"));
  sel.innerHTML = cities.map(c => `<option value="${esc(c.city_id)}">${esc(c.name)}${c.kind === "SYNTHETIC" && !c.name.includes("sentetik") ? " · sentetik" : ""}</option>`).join("");
  if (!cities.some(c => c.city_id === "cape_town")) {
    sel.insertAdjacentHTML("beforeend", '<option value="cape_town">Cape Town · Big-6 Baraj Sistemi</option>');
  }
  const wanted = new URL(location.href).searchParams.get("city");
  const defaultCity = cities.some(c => c.city_id === "atlasova")
    ? "atlasova"
    : (cities.find(c => !c.context_only) || cities[0]).city_id;
  sel.value = (wanted === "cape_town" || cities.some(c => c.city_id === wanted)) ? wanted : defaultCity;
  if (!location.hash && sel.value === "atlasova") location.hash = "#sel";
  if (!location.hash && sel.value === "cape_town") location.hash = "#kuraklik";
  renderHeroGuide();
  sel.addEventListener("change", () => selectCity(sel.value));
  window.addEventListener("hashchange", route);
  await selectCity(sel.value, { preserveSelection: true });
}

// C08/D2: whenever the Barcelona plan summary is on screen, any print (button or Ctrl+P) prints only
// that summary as a top-level block so it fits one A4 sheet.
if (typeof window !== "undefined" && window.addEventListener) {
  window.addEventListener("beforeprint", () => {
    const summary = document.getElementById("reg-print-summary");
    if (!summary) return;
    let rootEl = document.getElementById("print-root");
    if (!rootEl) { rootEl = document.createElement("div"); rootEl.id = "print-root"; document.body.appendChild(rootEl); }
    rootEl.innerHTML = summary.innerHTML;
    document.body.classList.add("printing-plan");
  });
  window.addEventListener("afterprint", () => document.body.classList.remove("printing-plan"));
}

init();

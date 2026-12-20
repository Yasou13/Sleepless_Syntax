// Step -> map focus check for web/app.js makeMap (Leaflet path with a fake L, and the SVG fallback).
const fs = require("fs"), path = require("path"), vm = require("vm");
const src = fs.readFileSync(path.join(process.argv[2], "shared.js"), "utf8") + "\n" + fs.readFileSync(path.join(process.argv[2], "app.js"), "utf8").replace(/\ninit\(\);\s*$/, "\n");
const result = {};
function context(L) {
  const ctx = { document: { querySelector: () => null }, location: { hash: "" }, console, URL, Intl, Math, JSON, Number,
    String, Set, Map, Object, Array, Promise, history: { replaceState() {} }, setTimeout };
  ctx.window = ctx; if (L) ctx.L = L;
  vm.createContext(ctx); vm.runInContext(src + "\nglobalThis.__makeMap = makeMap;", ctx);
  return ctx;
}
const fc = { type: "FeatureCollection", features: [
  { type: "Feature", properties: { intervention_id: "G1", status: "closed" }, geometry: { type: "LineString", coordinates: [[0.01, 0.01], [0.02, 0.01]] } },
  { type: "Feature", properties: { intervention_id: "G1", status: "closed" }, geometry: { type: "LineString", coordinates: [[0.02, 0.01], [0.03, 0.02]] } },
  { type: "Feature", properties: { facility_id: "C7", type: "cooling_candidate" }, geometry: { type: "Point", coordinates: [0.05, 0.05] } }] };
const bbox = [0, 0, 0.06, 0.06];

// Leaflet path
const calls = { fit: [], styled: 0, popup: 0 };
function fakeLayer(feature) {
  return { feature, setStyle() { calls.styled++; }, bindPopup() { return { openPopup() { calls.popup++; } }; },
           bringToFront() {}, getBounds() { return feature.geometry.coordinates; } };
}
const L = {
  map: () => ({ fitBounds: (b, o) => calls.fit.push([b, o]) }),
  tileLayer: () => ({ addTo() {} }),
  circleMarker: () => ({}),
  geoJSON: (data, opts) => { for (const f of data.features) { const l = fakeLayer(f); if (f.geometry.type === "Point") l.setRadius = () => {}; opts.onEachFeature(f, l); } return { addTo() {} }; },
  featureGroup: ls => ({ getBounds: () => ls.length }),
};
let ctx = context(L);

let h = ctx.__makeMap({}, [{ data: fc }], bbox);
result.leaflet = { focusG1: h.focus("G1", "Adım 1"), groupSize: calls.fit.at(-1)[0], styled: calls.styled, popup: calls.popup,
                   focusMissing: h.focus("nope") };

// SVG fallback
ctx = context(null);
const el = { innerHTML: "" };
let viewBox = null;
const nodes = [];
el.querySelector = () => {
  if (!nodes.length) for (const m of el.innerHTML.matchAll(/data-key="([^"]+)"/g)) {
    const n = { key: m[1], lit: false, getAttribute: () => m[1], classList: { toggle(c, on) { n.lit = on; } } }; nodes.push(n);
  }
  return { setAttribute: (k, v) => { if (k === "viewBox") viewBox = v; }, querySelectorAll: () => nodes };
};
h = ctx.__makeMap(el, [{ data: fc }], bbox);
result.svg = { focusC7: h.focus("C7"), lit: nodes.filter(n => n.lit).map(n => n.key), viewBox, focusMissing: h.focus("nope") };
console.log(JSON.stringify(result));

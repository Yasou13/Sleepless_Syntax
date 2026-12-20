// Runs the Barcelona registry decision flow of web/app.js (panel #sicak) in a DOM stub and
// walks budget 3 -> 5 -> 0 -> 5 and objective changes (plan C04-C07, D01/D03). No browser.
const fs = require("fs"), path = require("path"), vm = require("vm");
const WEB = process.argv[2];
const els = new Map();
function el(sel) {
  if (!els.has(sel)) {
    const node = { sel, innerHTML: "", textContent: "", value: "", hidden: false, dataset: {}, style: {}, listeners: {},
      classList: { toggle() {}, add() {}, remove() {} }, insertAdjacentHTML(_, h) { this.innerHTML = h + this.innerHTML; },
      addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
      fire(type) { for (const fn of this.listeners[type] || []) fn(); },
      replaceWith() {}, cloneNode() { return this; }, querySelector: s => el(s), appendChild() {}, setAttribute() {} };
    els.set(sel, node);
  }
  return els.get(sel);
}
const document = { querySelector: s => el(s), querySelectorAll: () => [], body: el("body"), createElement: () => el("_tmp") };
const location = { hash: "#sicak", href: "http://x/panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak", pathname: "/panel.html", search: "" };
const ctx = { document, location, window: {}, console, URL, Intl, Promise, Math, JSON, Number, String, Set, Map, Object, Array,
  history: { replaceState(_, __, url) { location.href = String(url); } }, setTimeout,
  fetch: async p => { if (ctx.__failPath && p.endsWith(ctx.__failPath)) { ctx.__failPath = null; return { ok: false, status: 500 }; }
    const f = path.join(WEB, p); return fs.existsSync(f) ? { ok: true, json: async () => JSON.parse(fs.readFileSync(f, "utf8")) } : { ok: false, status: 404 }; } };
ctx.window = ctx; vm.createContext(ctx);
let src = fs.readFileSync(path.join(WEB, "shared.js"), "utf8") + "\n" + fs.readFileSync(path.join(WEB, "app.js"), "utf8").replace(/\ninit\(\);\s*$/, "\n");
src += `
globalThis.__flow = async () => {
  state.index = await getJSON("index.json");
  readUrlSelection();
  state.cityId = "barcelona_ciutat_vella"; state.city = await loadCityView(state.cityId);
  const root = document.querySelector("#proxy-access-body");
  await registryCoolingPage(root, state.routeSeq);
  const snap = label => ({ label, url: location.href, selection: document.querySelector("#reg-selection").textContent,
    kpis: document.querySelector("#reg-kpis").innerHTML, steps: document.querySelector("#reg-steps").innerHTML,
    comparison: document.querySelector("#reg-comparison").innerHTML, print: document.querySelector("#reg-print-summary").innerHTML });
  const out = [snap("initial")];
  const budget = document.querySelector("#reg-budget"), weight = document.querySelector("#reg-weight");
  for (const b of ["3", "5", "0", "5"]) { budget.value = b; budget.fire("change"); out.push(snap("budget " + b)); }
  weight.value = "heat_weighted"; weight.fire("change"); out.push(snap("heat"));
  readUrlSelection();
  await registryCoolingPage(root, state.routeSeq);
  out.push(snap("reopened heat URL"));
  // K1: a failed city load keeps selector and state on the city that is on screen.
  globalThis.__failPath = "manisa_center/city.json";
  const sel = document.querySelector("#city-select"); sel.value = "manisa_center";
  await selectCity("manisa_center");
  out.push({ label: "failed_load", select: sel.value, cityId: state.cityId, banner: document.querySelector("#kind-banner").textContent,
             cached: state.cache.has("manisa_center/city.json") });
  return out;
};`;
vm.runInContext(src, ctx);
ctx.__flow().then(r => console.log(JSON.stringify(r))).catch(e => { console.error(e.stack); process.exit(1); });

// Minimal DOM stub to execute web/app.js page renderers against exported data (no browser). Used by tests/test_web_site.py.
const fs = require("fs"), path = require("path"), vm = require("vm");
const WEB = process.argv[2];
const els = new Map();
function el(sel) {
  if (!els.has(sel)) els.set(sel, { sel, innerHTML: "", textContent: "", value: "", hidden: false, dataset: {},
    classList: { toggle() {} }, addEventListener() {}, insertAdjacentHTML(_, h) { this.innerHTML = h + this.innerHTML; },
    replaceWith() {}, cloneNode() { return this; }, querySelector: s => el(s) });
  return els.get(sel);
}
const errors = [];
const document = { querySelector: s => el(s), querySelectorAll: () => [] };
const location = { hash: "", href: "http://x/index.html" };
const ctx = { document, location, window: {}, console, URL, Intl, Promise, Math, JSON, Number, String, Set, Map, Object, Array,
  history: { replaceState() {} }, setTimeout,
  fetch: async p => { const f = path.join(WEB, p); return fs.existsSync(f) ? { ok: true, json: async () => JSON.parse(fs.readFileSync(f, "utf8")) } : { ok: false, status: 404 }; } };
ctx.window = ctx; vm.createContext(ctx);
let src = fs.readFileSync(path.join(WEB, "shared.js"), "utf8") + "\n" + fs.readFileSync(path.join(WEB, "app.js"), "utf8").replace(/\ninit\(\);\s*$/, "\n");
src += `
globalThis.__run = async (city) => {
  state.index = await getJSON("index.json");
  for (const c of [city]) {
    state.cityId = c; state.city = await loadCityView(c);
    if (!state.city.context_only) {
      document.querySelector("#fl-s").value = (state.city.scenarios.flood[0]||{}).scenario_id;
      document.querySelector("#eq-s").value = (state.city.scenarios.earthquake[0]||{}).scenario_id;
    }
    for (const [name, fn] of Object.entries(PAGES)) {
      const main = { innerHTML: "", querySelector: s => document.querySelector(s), insertAdjacentHTML(_, h) { this.innerHTML += h; } };
      try {
        await renderPage(name, main);
        out.push([c, name, "ok", main.innerHTML.length, (main.innerHTML.match(/unknown/g)||[]).length,
                  state.city.context_only || state.city.heat_context_file ? main.innerHTML : null]);
      }
      catch (e) { out.push([c, name, "ERROR " + e.stack]); }
    }
  }
};
const out = []; globalThis.__out = out;`;
vm.runInContext(src, ctx);
(async () => { for (const c of process.argv.slice(3)) await ctx.__run(c); console.log(JSON.stringify(ctx.__out)); })();
setTimeout(() => { const bad = []; for (const [k, v] of els) if (/undefined|NaN/.test(v.innerHTML)) bad.push(k); console.error(JSON.stringify(bad)); }, 500);

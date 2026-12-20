// D03 on a packaged live server: real headless Chromium against scripts/serve.py (Atlasova package is in the
// repository; other cities fall back to ready plans). Checks that a slow live answer or a failed live request
// never paints over the city that is on screen. Usage:
//   python scripts/serve.py --port 8765 &   # then
//   CHROME_PATH=/path/to/chrome BASE=http://127.0.0.1:8765 node tests/live_browser_check.cjs [out_dir]
const fs = require("fs"), path = require("path"), os = require("os"), { spawn } = require("child_process"), assert = require("assert");
const base = process.env.BASE || "http://127.0.0.1:8765";
const chrome = process.env.CHROME_PATH;
if (!chrome) { console.error("CHROME_PATH is required"); process.exit(2); }
const outDir = path.resolve(process.argv[2] || path.join(__dirname, "../reports/screens/final"));
fs.mkdirSync(outDir, { recursive: true });
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "atlas-live-"));
const port = 9343;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const report = { base, checks: [], errors: [] };
const ok = (name, detail = "") => report.checks.push({ name, status: "pass", detail });
let browser, ws;

async function main() {
  const health = await (await fetch(base + "/api/health")).json();
  assert(health.cities?.atlasova?.package_ready, "live server without the Atlasova package");
  browser = spawn(chrome, ["--headless=new", "--no-sandbox", "--disable-gpu", "--single-process", "--no-zygote", "--no-first-run",
    `--user-data-dir=${profile}`, `--remote-debugging-port=${port}`, "about:blank"], { stdio: "ignore" });
  let tabs;
  for (let i = 0; i < 80; i++) { try { tabs = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); if (tabs.length) break; } catch {} await sleep(250); }
  ws = new WebSocket(tabs.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
  let id = 0; const pending = new Map();
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id) { const q = pending.get(m.id); pending.delete(m.id); m.error ? q.reject(m.error) : q.resolve(m.result); }
    else if (m.method === "Runtime.exceptionThrown") report.errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => { pending.set(++id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })); });
  const ev = async expression => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result.value;
  const wait = async (expression, what) => { for (let i = 0; i < 150; i++) { if (await ev(expression)) return; await sleep(200); } throw Error("Timed out: " + (what || expression)); };
  const text = sel => ev(`document.querySelector(${JSON.stringify(sel)})?.innerText || ""`);
  await send("Runtime.enable"); await send("Page.enable"); await send("Network.enable");
  await send("Network.setBlockedURLs", { urls: ["https://*"] });
  await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });

  // Live engine is detected and a live plan for Atlasova is shown.
  await send("Page.navigate", { url: base + "/plan.html?city=atlasova" });
  await wait('document.querySelector("#engine-pill")?.classList.contains("live")', "engine pill live");
  await wait('!!document.querySelector("#studio-run-live") && !document.querySelector("#studio-whatif")?.hidden', "Atlasova live controls");
  await ev('document.querySelector("#studio-run-live").click(); true');
  await wait('/Canlı hesaplandı/.test(document.querySelector("#studio-runtime")?.innerText || "")', "live result");
  ok("Live plan for Atlasova", await text("#studio-runtime"));

  // The visible result belongs to the last calculation, even while the next threshold is being edited.
  const setThreshold = value => ev(`(()=>{const e=document.querySelector("#studio-thr");e.value=${value};e.dispatchEvent(new Event("input"));e.dispatchEvent(new Event("change"));return true})()`);
  const initialCaption = await text("#lab-caption");
  assert(initialCaption.includes("10 dk"));
  await setThreshold(20);
  assert.equal(await ev('document.querySelector("#studio-thr").value'), "20");
  assert((await text("#studio-runtime")).includes("hesaplama gerekli"), await text("#studio-runtime"));
  assert((await text("#lab-caption")).includes("Hazır plan"));
  assert(!(await text("#decision-body")).includes("20 dk"));
  const savedSelection = await ev(`(async()=>{
    const original=URL.createObjectURL;let result;
    URL.createObjectURL=blob=>{result=blob;return original(blob);};
    try { document.querySelector("#studio-save-json").click(); return JSON.parse(await result.text()); }
    finally { URL.createObjectURL=original; }
  })()`);
  assert.equal(savedSelection.threshold_min, 20);
  assert.equal(savedSelection.result.source, "ready_plan");
  await setThreshold(10);
  await ev('document.querySelector("#studio-run-live").click(); true');
  await wait('/Canlı hesaplandı/.test(document.querySelector("#studio-runtime")?.innerText || "")', "restored threshold live result");
  ok("Changing the threshold marks a new calculation as needed and labels the ready result");

  // F05: rejecting the first step recomputes the plan without it and says what changed.
  const firstId = await ev('document.querySelector("#lab-steps li[data-id]")?.dataset.id || ""');
  assert(firstId && await ev('!!document.querySelector("#lab-steps button[data-act=reject]")'), "no reject button on a live step");
  await ev('document.querySelector("#lab-steps button[data-act=reject]").click(); true');
  await wait('!document.querySelector("#lab-change").hidden && /reddedildi/.test(document.querySelector("#lab-change").innerText)', "change note");
  const ids = await ev('[...document.querySelectorAll("#lab-steps li[data-id]")].map(l => l.dataset.id)');
  assert(!ids.includes(firstId), JSON.stringify({ firstId, ids }));
  ok("Rejected step leaves the live plan and the change is explained", (await text("#lab-change")).replace(/\s+/g, " "));
  // F06: own list compared with the recommendation and no intervention under the same cap.
  await ev('const d=document.querySelector("#lab-mylist"); d.open=true; d.querySelector("input[type=checkbox]").checked=true; d.querySelector("#mylist-run").click(); true');
  await wait('!!document.querySelector("#lab-mylist .mylist-table")', "own-list table");
  const rows = await ev('[...document.querySelectorAll("#lab-mylist .mylist-table tbody tr")].map(r => r.cells[0].innerText)');
  assert.deepStrictEqual(rows, ["Önerilen plan", "Benim listem", "Müdahalesiz"]);
  ok("Own list compared at the same budget cap", (await text("#lab-mylist .mylist-table")).replace(/\s+/g, " "));
  // F07: the address now holds every choice; opening it in a new session gives the same live plan.
  const shared = await ev("location.href");
  const sharedIds = await ev('[...document.querySelectorAll("#lab-steps li[data-id]")].map(l => l.dataset.id)');
  assert(/[?&]rej=/.test(shared) && /[?&]mine=/.test(shared) && /[?&]dv=/.test(shared), shared);
  await send("Page.navigate", { url: "about:blank" });
  await send("Page.navigate", { url: shared });
  await wait('/Canlı hesaplandı/.test(document.querySelector("#studio-runtime")?.innerText || "")', "shared link live result");
  const reopened = await ev('[...document.querySelectorAll("#lab-steps li[data-id]")].map(l => l.dataset.id)');
  assert.deepStrictEqual(reopened, sharedIds);
  assert(await ev('!!document.querySelector("#lab-mylist .mylist-table")'), "own list not restored");
  ok("Shared link reopens the same live plan and own list", JSON.stringify(reopened));
  // A link made with another data version still opens and says so.
  await send("Page.navigate", { url: shared.replace(/dv=[^&]+/, "dv=000000000000") });
  await wait('!document.querySelector("#studio-share-note").hidden && /veri sürümü/.test(document.querySelector("#studio-share-note").innerText)', "data version note");
  ok("Old data version in a link is reported", await text("#studio-share-note"));

  await send("Page.navigate", { url: base + "/plan.html?city=atlasova" });
  await wait('!!document.querySelector("#studio-run-live") && !document.querySelector("#studio-whatif")?.hidden', "Atlasova reload");
  await ev('document.querySelector("#studio-run-live").click(); true');
  await wait('/Canlı hesaplandı/.test(document.querySelector("#studio-runtime")?.innerText || "")', "live result again");

  // A slow live answer that arrives after the user switched city is dropped.
  const cityBtn = id => `[...document.querySelectorAll("#studio-cities [data-id]")].find(b => b.dataset.id === ${JSON.stringify(id)})`;
  await ev(`(()=>{const f=window.fetch;window.__origFetch=f;window.fetch=(u,o)=>String(u).includes("/api/plan/live")?new Promise(r=>setTimeout(r,2500)).then(()=>f(u,o)):f(u,o);return true})()`);
  await ev('document.querySelector("#studio-run-live").click(); true');
  await sleep(200);
  await ev(`${cityBtn("manisa_center")}.click(); true`);
  await wait(`${cityBtn("manisa_center")}.getAttribute("aria-checked") === "true" && !!document.querySelector("#lab-gain")`, "Manisa selected");
  await sleep(1200);
  const manisaGain = await text("#lab-gain");
  await sleep(2500); // the delayed Atlasova answer arrives now
  const after = { gain: await text("#lab-gain"), runtime: await text("#studio-runtime"),
    checked: await ev(`${cityBtn("manisa_center")}.getAttribute("aria-checked")`) };
  assert(after.checked === "true" && after.gain === manisaGain, JSON.stringify({ manisaGain, after }));
  ok("Late live answer after city switch is not shown", JSON.stringify({ manisaGain, ...after }));

  // A failed live request keeps the ready plan of the city on screen and says so.
  await ev('window.fetch = window.__origFetch; true');
  await ev(`${cityBtn("atlasova")}.click(); true`);
  await wait(`${cityBtn("atlasova")}.getAttribute("aria-checked") === "true" && !document.querySelector("#studio-whatif")?.hidden`, "back to Atlasova");
  await sleep(800);
  const readyGain = await text("#lab-gain");
  await ev(`(()=>{const f=window.__origFetch;window.fetch=(u,o)=>String(u).includes("/api/plan/live")?Promise.resolve(new Response("{}",{status:500})):f(u,o);return true})()`);
  await ev('document.querySelector("#studio-run-live").click(); true');
  await wait('/Hata/.test(document.querySelector("#studio-runtime")?.innerText || "")', "error shown");
  const failed = { gain: await text("#lab-gain"), runtime: await text("#studio-runtime") };
  assert(failed.gain === readyGain, JSON.stringify({ readyGain, failed }));
  ok("Failed live request keeps the ready plan and shows the error", JSON.stringify({ readyGain, ...failed }));

  // Loading a different city must also be transactional when its prepared data fails.
  await ev(`(()=>{const f=window.__origFetch;window.fetch=(u,o)=>String(u).endsWith("istanbul_kadikoy_uskudar/city.json")?Promise.resolve(new Response("{}",{status:500})):f(u,o);return true})()`);
  await ev(`${cityBtn("istanbul_kadikoy_uskudar")}.click(); true`);
  await wait('document.querySelector("#studio-mode-note")?.innerText.includes("okunamadı")', "city load error");
  assert(await ev(`${cityBtn("atlasova")}.getAttribute("aria-checked") === "true"`), await text("#studio-mode-note"));
  assert((await text("#studio-mode-note")).includes("okunamadı"));
  assert((await text("#lab-gain")) === readyGain);
  assert(await ev('new URL(location.href).searchParams.get("city") === "atlasova"'));
  await ev('window.fetch = window.__origFetch; true');
  await ev(`${cityBtn("istanbul_kadikoy_uskudar")}.click(); true`);
  await wait('new URL(location.href).searchParams.get("city") === "istanbul_kadikoy_uskudar" && document.querySelector("#lab-caption")?.innerText.includes("İstanbul")', "successful city retry");
  ok("A failed studio city load keeps the city, address and result and allows a retry");

  await ev(`${cityBtn("cape_town")}.click(); true`);
  await wait('!document.querySelector("#studio-drought").hidden && !!document.querySelector("#ct-rates tbody tr")', "Cape Town readied before city switch");
  await ev('(()=>{const slider=document.querySelector("#ct-cut");slider.value="10";slider.dispatchEvent(new Event("input"));return true})()');
  await wait('document.querySelector("#ct-cut-v")?.innerText === "%10"', "Cape Town sliders work after attaching the panel");
  await ev(`${cityBtn("atlasova")}.click(); true`);
  await wait('document.querySelector("#studio-drought").hidden && document.querySelector("#lab-caption")?.innerText.includes("Atlasova")', "return from Cape Town");
  ok("Cape Town policy controls work and the studio returns to Atlasova");

  // Panel on the live server: rapid city switch ends on the last city chosen.
  await ev('window.fetch = window.__origFetch; true');
  await send("Page.navigate", { url: base + "/panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak" });
  await wait('!!document.querySelector("#reg-kpis .card")', "panel Barcelona");
  await ev('(()=>{const s=document.querySelector("#city-select");for(const c of ["manisa_center","atlasova","barcelona_ciutat_vella"]){s.value=c;s.dispatchEvent(new Event("change"));}return true})()');
  await wait('!!document.querySelector("#reg-kpis .card") && new URL(location.href).searchParams.get("city")==="barcelona_ciutat_vella"', "panel after rapid switch");
  assert(await ev('document.querySelector("#city-select").value') === "barcelona_ciutat_vella");
  ok("Panel rapid city switch on live server ends on Barcelona");

  assert.strictEqual(report.errors.length, 0, report.errors.join("\n"));
  fs.writeFileSync(path.join(outDir, "live_browser_check.json"), JSON.stringify(report, null, 2));
  console.log(`${report.checks.length} live checks passed, 0 JS exceptions`);
}

main().catch(err => { console.error(err); process.exitCode = 1; }).finally(() => { try { ws?.close(); } catch {} try { browser?.kill(); } catch {} });

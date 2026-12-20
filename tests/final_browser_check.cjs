// Final delivery browser check (plan D02-D04). Real headless Chromium via CDP, local static server,
// every https:// request blocked (offline). Usage:
//   CHROME_PATH=/path/to/chrome node tests/final_browser_check.cjs [screenshot_dir]
// Writes <screenshot_dir>/final_browser_check.json and four screenshots (desktop + 390 px).
const fs = require("fs"), path = require("path"), http = require("http"), os = require("os"), { spawn } = require("child_process"), assert = require("assert");
const web = path.resolve(__dirname, "../web");
const outDir = path.resolve(process.argv[2] || path.join(__dirname, "../reports/screens/final"));
const chrome = process.env.CHROME_PATH;
if (!chrome) { console.error("CHROME_PATH is required"); process.exit(2); }
fs.mkdirSync(outDir, { recursive: true });
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "atlas-final-"));
const port = 9341;
const mime = { ".html": "text/html", ".js": "application/javascript", ".css": "text/css", ".json": "application/json", ".geojson": "application/json", ".png": "image/png", ".svg": "image/svg+xml" };
let failNext = null; // D03: make one data request fail on purpose
const server = http.createServer((req, res) => {
  const pathname = decodeURIComponent(new URL(req.url, "http://localhost").pathname);
  if (failNext && pathname.endsWith(failNext)) { failNext = null; res.writeHead(500); res.end(); return; }
  const p = path.resolve(web, "." + pathname);
  if (!p.startsWith(web + path.sep) || !fs.existsSync(p) || !fs.statSync(p).isFile()) { res.writeHead(404); res.end(); return; }
  res.setHeader("Content-Type", mime[path.extname(p)] || "application/octet-stream");
  fs.createReadStream(p).pipe(res);
});
const sleep = ms => new Promise(r => setTimeout(r, ms));
let browser, ws;
const report = { checks: [], errors: [], blocked_requests: 0 };
const ok = (name, detail = "") => report.checks.push({ name, status: "pass", detail });

async function main() {
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  browser = spawn(chrome, ["--headless=new", "--no-sandbox", "--disable-gpu", "--single-process", "--no-zygote", "--no-first-run",
    `--user-data-dir=${profile}`, `--remote-debugging-port=${port}`, "about:blank"], { stdio: "ignore" });
  let tabs;
  for (let i = 0; i < 80; i++) { try { tabs = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); if (tabs.length) break; } catch {} await sleep(250); }
  assert(tabs?.length, "Chromium CDP unavailable");
  ws = new WebSocket(tabs.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
  let id = 0; const pending = new Map();
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id) { const q = pending.get(m.id); pending.delete(m.id); m.error ? q.reject(m.error) : q.resolve(m.result); }
    else if (m.method === "Runtime.exceptionThrown") report.errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
    else if (m.method === "Network.loadingFailed" && m.params.blockedReason) report.blocked_requests++;
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => { pending.set(++id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })); });
  const ev = async expression => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result.value;
  const wait = async (expression, what) => { for (let i = 0; i < 150; i++) { if (await ev(expression)) return; await sleep(200); } throw Error("Timed out: " + (what || expression) + "; errors " + JSON.stringify(report.errors)); };
  const shot = async name => { const r = await send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(path.join(outDir, name), Buffer.from(r.data, "base64")); };
  const viewport = (width, height, mobile) => send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile });
  const select = (sel, value) => ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event('change'));return true})()`);
  const text = sel => ev(`document.querySelector(${JSON.stringify(sel)})?.innerText || ""`);

  await send("Runtime.enable"); await send("Network.enable"); await send("Page.enable");
  await send("Network.setBlockedURLs", { urls: ["https://*", "http://tile.*"] }); // D02: no external resources

  // D02/C01: home opens with the decision question; data card is filled offline.
  await viewport(1280, 800, false);
  await send("Page.navigate", { url: base + "/index.html" });
  await wait('document.querySelector("#decision-card .decision-nums")', "home decision card");
  const home = await text("main");
  assert(home.includes("Beş serinleme noktasını nereye kuralım?") && home.includes("Planı karşılaştır"));
  assert((await text("#decision-card")).includes("1.976"));
  ok("C01 home question + decision card offline", (await text("#decision-card")).split("\n").slice(0, 3).join(" | "));
  await shot("index_1280x800.png");

  // C02: the main button opens the panel on registry + population, budget 5, 5 min.
  await ev('document.querySelector("#decision-cta").click()');
  await wait('!!document.querySelector("#reg-kpis .card")', "panel KPIs");
  assert((await text("#reg-selection")).startsWith("Seçim: Nüfus hedefi · bütçe 5 birim · 5 dk"));
  assert((await ev('document.querySelector("#reg-basis").value')) === "official_registry");
  ok("C02 CTA -> panel registry/population/5/5", await text("#reg-selection"));

  // C04-C07: 3 -> 5 -> 0 -> 5 leaves no stale points or counters; map is drawn without tiles.
  const counts = [];
  for (const b of ["3", "5", "0", "5"]) {
    await select("#reg-budget", b); await sleep(150);
    counts.push(await ev('document.querySelectorAll("#reg-steps [data-reg-focus]").length'));
  }
  assert.deepStrictEqual(counts, [3, 5, 0, 5]);
  assert((await text("#reg-kpis")).includes("1.976") && (await text("#reg-kpis")).includes("Kalan açık"));
  assert(await ev('!!document.querySelector("#reg-after .leaflet-container, #reg-after.leaflet-container, #reg-after svg, #reg-after canvas")'));
  ok("C04/C05 budget 3->5->0->5", JSON.stringify(counts));
  await select("#reg-weight", "heat_weighted"); await sleep(150);
  assert((await ev('document.querySelectorAll("#reg-steps .badge").length')) === 1);
  assert((await text("#reg-kpis")).includes("1.952"));
  const heatUrl = await ev("location.href");
  assert(new URL(heatUrl).searchParams.get("objective") === "heat_weighted");
  await send("Page.navigate", { url: "about:blank" });
  await send("Page.navigate", { url: heatUrl });
  await wait('document.querySelector("#reg-weight")?.value === "heat_weighted" && /1.952/.test(document.querySelector("#reg-kpis")?.innerText || "")', "shared heat objective");
  assert((await text("#reg-objective-delta")).includes("−23 tahmini kişi · +108,4 ısı puanı · 1 aday"));
  ok("C06 heat objective marks one changed site and survives reopening its URL");
  await select("#reg-weight", "uniform"); await sleep(150);
  assert((await text("#reg-comparison")).includes("Rastgele (10 seed)"));
  ok("C07 method comparison visible");

  // Design: the budget slider drives the same plan as the dropdown.
  const slide = async v => { await ev(`(()=>{const r=document.querySelector("#reg-budget-range");const opts=[...document.querySelectorAll("#reg-budget option")].map(o=>o.value);
    for (const s of ["1","10",${JSON.stringify(v)}]) { r.value=String(opts.indexOf(s)); r.dispatchEvent(new Event("input",{bubbles:true})); } return true;})()`); await sleep(600); };
  await slide("3");
  const slid = { n: await ev('document.querySelectorAll("#reg-steps [data-reg-focus]").length'), sel: await ev('document.querySelector("#reg-budget").value') };
  await slide("5");
  slid.back = await ev('document.querySelectorAll("#reg-steps [data-reg-focus]").length');
  assert(slid.n === 3 && slid.sel === "3" && slid.back === 5, JSON.stringify(slid));
  ok("Budget slider 3 -> 5 matches dropdown", JSON.stringify(slid));

  // D3: clicking a chosen site on the map selects its row in the list.
  const mapSel = await ev(`(()=>{const id=document.querySelector("#reg-steps [data-reg-focus]:not([data-reg-focus=''])").dataset.regFocus;
    const host=document.querySelector("#reg-after");const node=[...host.querySelectorAll("[data-key]")].find(n=>n.getAttribute("data-key")===id);
    if(node){node.dispatchEvent(new MouseEvent("click",{bubbles:true}));}
    let fired=false;
    if(!node&&host._resilienceMap){host._resilienceMap.eachLayer(l=>{const p=l.feature&&l.feature.properties;if(!fired&&p&&p.facility_id===id&&l.fire){l.fire("click");fired=true;}});}
    const row=document.querySelector("#reg-steps tr.selected [data-reg-focus]");return {id,node:!!node,leaflet:fired,sel:row?row.dataset.regFocus:null};})()`);
  assert(mapSel.sel === mapSel.id, JSON.stringify(mapSel));
  ok("D3 map click selects list row", JSON.stringify(mapSel));

  // C08: one-page A4 print preview of the summary.
  // D2: the print event alone (Ctrl+P) must select the summary, not only the button.
  assert(await ev('!!document.querySelector("#reg-print")'));
  await ev('window.dispatchEvent(new Event("beforeprint")); true');
  await send("Emulation.setEmulatedMedia", { media: "print" });
  const pr = await ev('(()=>{const e=document.querySelector("#print-root");const r=e.getBoundingClientRect();return {h:r.height,w:r.width,rows:e.querySelectorAll("tbody tr").length,vis:getComputedStyle(e).display}})()');
  const pdf = await send("Page.printToPDF", { paperWidth: 8.27, paperHeight: 11.69, marginTop: 0.55, marginBottom: 0.55, marginLeft: 0.55, marginRight: 0.55, printBackground: false });
  const pages = (Buffer.from(pdf.data, "base64").toString("latin1").match(/\/Type\s*\/Page[^s]/g) || []).length;
  await send("Emulation.setEmulatedMedia", { media: "" });
  await ev('document.body.classList.remove("printing-plan")');
  assert(pr.vis === "block" && pr.rows === 5, JSON.stringify(pr));
  const printable = await ev('document.querySelector("#print-root").textContent');
  assert(printable.includes("Plan üretim tarihi") && printable.includes("Landsat 2025-08-15"));
  assert(pages === 1, `print pages ${pages}`);
  ok("C08 A4 print summary is one page with 5 candidates", JSON.stringify({ ...pr, pages }));

  // C09: method link and back keeps the selection.
  await select("#reg-budget", "3"); await sleep(150);
  await ev('document.querySelector(".reg-links a[href=\\"yontem.html\\"]").click()');
  await wait('location.pathname.endsWith("yontem.html")', "method page");
  await send("Page.navigate", { url: "about:blank" }); await sleep(100);
  await ev("history.go(-2)");
  await wait('!!document.querySelector("#reg-kpis .card")', "panel after back");
  assert((await ev('document.querySelector("#reg-budget").value')) === "3");
  ok("C09 back from method page keeps budget 3");

  // D03: a failed request (fresh page, nothing cached) and a rapid city switch never show another city's result.
  await send("Page.navigate", { url: base + "/panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak" });
  await wait('!!document.querySelector("#reg-kpis .card")', "panel reload");
  // K1: a failed city load must not show the previous city's result under the new name.
  failNext = "manisa_center/city.json";
  await ev(`(()=>{const s=document.querySelector("#city-select");s.value="manisa_center";s.dispatchEvent(new Event("change"));return true})()`);
  await sleep(2500);
  assert(failNext === null, "the injected failure was not triggered");
  const afterFail = { select: await ev('document.querySelector("#city-select").value'),
    urlCity: await ev('new URL(location.href).searchParams.get("city")'), banner: await text("#kind-banner"),
    bcnKpis: await ev('!!document.querySelector("#reg-kpis .card")') };
  assert.strictEqual(afterFail.select, afterFail.urlCity, JSON.stringify(afterFail));
  if (afterFail.bcnKpis) assert.strictEqual(afterFail.select, "barcelona_ciutat_vella", JSON.stringify(afterFail));
  assert(afterFail.banner.includes("okunamadı"), JSON.stringify(afterFail));
  await ev(`(()=>{const s=document.querySelector("#city-select");s.value="manisa_center";s.dispatchEvent(new Event("change"));return true})()`);
  await wait('new URL(location.href).searchParams.get("city") === "manisa_center"', "Manisa after retry");
  assert(!(await ev('!!document.querySelector("#reg-kpis .card")')), "Barcelona KPIs still shown for Manisa");
  await ev(`(()=>{const s=document.querySelector("#city-select");s.value="barcelona_ciutat_vella";s.dispatchEvent(new Event("change"));return true})()`);
  await wait('!!document.querySelector("#reg-kpis .card")', "panel after failed request");
  ok("D03/K1 failed request keeps selector, URL and screen on one city; retry loads Manisa", JSON.stringify(afterFail));
  await ev(`(()=>{const s=document.querySelector("#city-select");for(const c of ["manisa_center","valencia_south","barcelona_ciutat_vella"]){s.value=c;s.dispatchEvent(new Event("change"));}return true})()`);
  await wait('!!document.querySelector("#reg-kpis .card")', "panel after rapid switch");
  await sleep(1500);
  assert((await ev('new URL(location.href).searchParams.get("city")')) === "barcelona_ciutat_vella");
  assert((await text("#reg-kpis")).includes("Başlangıç"));
  ok("D03 rapid city switch ends on Barcelona result");
  await shot("panel_sicak_1280x800.png");

  // F09: Atlasova studio explains step by step why the two northern links only help together.
  await send("Page.navigate", { url: base + "/plan.html?city=atlasova" });
  await wait('!!document.querySelector("#studio-pair") && !document.querySelector("#studio-pair").hidden', "pair explainer");
  const pair = await ev('[...document.querySelectorAll("#studio-pair tbody tr")].map(r => [r.cells[0].textContent, r.cells[2].textContent])');
  assert.strictEqual(pair.length, 4, JSON.stringify(pair));
  assert(pair[1][1] === "0" && pair[2][1] === "0" && pair[3][1].startsWith("+"), JSON.stringify(pair));
  assert.strictEqual(await ev('document.querySelectorAll("#studio-pair .pair-steps li").length'), 5);
  ok("F09 Atlasova single vs both links compared step by step", JSON.stringify(pair));

  // F08: decision output; on-screen priority ids, the CSV and the GeoJSON carry the same intervention ids.
  await send("Page.navigate", { url: base + "/plan.html?city=atlasova" });
  await wait('document.querySelectorAll("#decision-steps tbody tr").length > 0', "decision output");
  const blobText = async btn => ev(`(async()=>{const o=URL.createObjectURL;let b=null;URL.createObjectURL=x=>{b=x;return o.call(URL,x)};document.querySelector(${JSON.stringify(btn)}).click();for(let i=0;i<50&&!b;i++)await new Promise(r=>setTimeout(r,50));URL.createObjectURL=o;return b?await b.text():""})()`);
  const screenIds = await ev('[...document.querySelectorAll("#decision-steps tbody tr")].map(r => r.dataset.id)');
  const listIds = await ev('[...document.querySelectorAll("#lab-steps li[data-id]")].map(l => l.dataset.id)');
  const csv = await blobText("#decision-csv");
  const csvIds = csv.split("\n").filter(l => /^\d+,/.test(l)).map(l => l.split(",")[1]);
  const geo = JSON.parse(await blobText("#decision-geojson") || "{}");
  const geoIds = [...new Set((geo.features || []).map(f => f.properties.id))];
  assert.deepStrictEqual(csvIds, screenIds); assert.deepStrictEqual(geoIds, screenIds); assert.deepStrictEqual(listIds, screenIds);
  const heads = await ev('[...document.querySelectorAll("#decision-body h4")].map(h => h.textContent)');
  assert.deepStrictEqual(heads, ["Yönetici özeti", "Öncelikler", "Alternatifler (aynı bütçe)", "Sınırlamalar"]);
  ok("F08 decision output: screen, CSV and GeoJSON ids match", JSON.stringify(screenIds));

  // F02: desktop studio is inputs | map | decision summary; technical controls start closed.
  await viewport(1440, 900, false);
  await send("Page.navigate", { url: base + "/plan.html?city=atlasova" });
  await wait('document.querySelectorAll("#lab-steps li[data-id]").length > 0', "studio 1440");
  const cols = await ev('["#studio-network-wrap .lab-controls", "#studio-network-wrap .lab-map", "#studio-network-wrap .lab-decision"].map(s => Math.round(document.querySelector(s).getBoundingClientRect().left))');
  assert(cols[0] < cols[1] && cols[1] < cols[2], JSON.stringify(cols));
  assert.strictEqual(await ev('document.querySelector("#studio-tech").open'), false);
  ok("F02 studio: inputs, map, decision side by side; technical controls closed", JSON.stringify(cols));
  await viewport(1280, 800, false);

  // F03: before, event and plan on one shared scale; 2D map is the default view, 3D on request.
  await send("Page.navigate", { url: base + "/sehirler.html" });
  await wait('document.querySelectorAll("#real-text .stage-scale .bar-row").length === 3', "stage scale");
  const view = await ev('[...document.querySelectorAll("#real-view button")].find(b => b.getAttribute("aria-checked") === "true")?.dataset.v');
  assert.strictEqual(view, "map");
  const widths = await ev('[...document.querySelectorAll("#real-text .stage-scale .fill")].map(f => parseFloat(f.style.width))');
  assert(widths.every(w => w >= 0 && w <= 100) && widths[1] <= widths[0], JSON.stringify(widths));
  ok("F03 stages on one shared scale, 2D default", JSON.stringify(widths));

  // G03: Cape Town compares no policy with several savings rates and keeps a decision record.
  await send("Page.navigate", { url: base + "/plan.html?city=cape_town" });
  await wait('document.querySelectorAll("#ct-rates tbody tr").length === 4', "Cape Town rates");
  const rates = await ev('[...document.querySelectorAll("#ct-rates tbody tr")].map(r => [...r.cells].map(c => c.textContent))');
  assert.strictEqual(rates[0][0], "Müdahalesiz", JSON.stringify(rates));
  const mins = rates.map(r => Number(r[1].replace("%", "").replace(",", ".")));
  assert(mins.every((v, i) => i === 0 || v >= mins[i - 1]), JSON.stringify(rates)); // more savings never lowers the reserve
  const rec = await ev('[document.querySelector("#ct-record-facts").textContent, document.querySelector("#ct-cancel").value, document.querySelector("#ct-owner").placeholder]');
  assert(/Eşik/.test(rec[0]) && /SCENARIO/.test(rec[0]) && /Tahmini eşik tarihi/.test(rec[0]) && rec[1] && rec[2] === "Atanmadı", JSON.stringify(rec));
  ok("G03 Cape Town no-policy vs savings rates and decision record", JSON.stringify(rates));

  // G02: forecast against observed by month, with the band's past coverage.
  await send("Page.navigate", { url: base + "/ongoru.html" });
  await wait('/Geçmiş kapsama: \\d+\\/\\d+ ay/.test(document.querySelector("#fva-coverage")?.textContent || "")', "forecast vs actual");
  const cov = await text("#fva-coverage");
  ok("G02 forecast vs observed by month with band coverage", cov);

  // G05: station air temperature, satellite LST and access weight are shown apart, with the site change table.
  await send("Page.navigate", { url: base + "/panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak" });
  await wait('document.querySelectorAll("#reg-signals .card").length === 3', "three signals");
  const sig = await ev('[...document.querySelectorAll("#reg-signals .card .label")].map(e => e.textContent)');
  assert.deepStrictEqual(sig, ["İstasyon hava sıcaklığı", "Uydu yüzey sıcaklığı (LST)", "Erişim ağırlığı"]);
  assert(await ev('document.querySelectorAll("#reg-signals tbody tr").length') >= 1);
  ok("G05 three signals apart and weight-change table", (await text("#reg-signals tbody")).replace(/\s+/g, " "));

  // D04: 390 px layout, keyboard focus, no horizontal overflow.
  await viewport(390, 844, true);
  await send("Page.navigate", { url: base + "/index.html" });
  await wait('document.querySelector("#decision-card .decision-nums")', "home 390");
  const overflow = await ev("document.documentElement.scrollWidth - window.innerWidth");
  assert(overflow <= 1, `home overflow ${overflow}px`);
  await ev('document.querySelector("#decision-cta").focus()');
  assert(await ev('document.activeElement && document.activeElement.id === "decision-cta"'));
  await shot("index_390.png");
  await send("Page.navigate", { url: base + "/panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak" });
  await wait('!!document.querySelector("#reg-kpis .card")', "panel 390");
  const pOverflow = await ev("document.documentElement.scrollWidth - window.innerWidth");
  const listOutsideMap = await ev('document.querySelectorAll("#reg-steps [data-reg-focus]").length');
  assert(listOutsideMap === 5);
  await shot("panel_sicak_390.png");
  ok("D04 390 px home/panel, focusable CTA, list outside the map", JSON.stringify({ home_overflow_px: overflow, panel_overflow_px: pOverflow }));

  assert.strictEqual(report.errors.length, 0, report.errors.join("; "));
  report.summary = `${report.checks.length} checks passed, 0 JS exceptions, ${report.blocked_requests} external requests blocked`;
}
main().then(() => {
  fs.writeFileSync(path.join(outDir, "final_browser_check.json"), JSON.stringify(report, null, 2) + "\n");
  console.log(report.summary);
}).catch(e => {
  report.failure = String(e && e.stack || e);
  fs.writeFileSync(path.join(outDir, "final_browser_check.json"), JSON.stringify(report, null, 2) + "\n");
  console.error(e); process.exitCode = 1;
}).finally(() => { server.close(); ws?.close(); browser?.kill(); });

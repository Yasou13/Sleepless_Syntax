"use strict";
// Resilience Atlas — decision and stress-test studio (plan.html)
// Works live against resilience/server.py AND seamlessly offline against public/data/.

(function () {
  const STUDIO_CITIES = [
    { id: "atlasova", name: "Atlasova (sentetik)", tag: "Sel · gerçek şehir değil", hazard: "flood" },
    { id: "valencia_south", name: "València", tag: "2024 seli · senaryo", hazard: "flood" },
    { id: "istanbul_kadikoy_uskudar", name: "İstanbul", tag: "Varsayımsal deprem", hazard: "earthquake" },
    { id: "manisa_center", name: "Manisa", tag: "Varsayımsal deprem", hazard: "earthquake" },
    { id: "cape_town", name: "Cape Town", tag: "Kuraklık · 26 yıl", hazard: "drought" },
  ];

  const $ = (sel, root = document) => root.querySelector(sel);

  window.__initResilienceStudio = async function initStudio(atlasBase, atlasBounds) {
    if (!$("#studio-cities") || !window.ResilienceKit) return;
    const K = window.ResilienceKit;
    // B10: the live engine can only recompute a city whose network package is installed.
    const cityLive = () => K.engineState.live && !(K.engineState.info?.missing_package_cities || []).includes(st.cityId);
    const isEq = () => st.hazard === "earthquake";
    const params = new URLSearchParams(location.search);
    const startCity = STUDIO_CITIES.some(c => c.id === params.get("city")) ? params.get("city") : "atlasova";
    const startMode = params.get("mode") === "crisis" ? "crisis" : "prep";

    const st = {
      mode: startMode,
      cityId: startCity,
      hazard: "flood",
      caseId: null,
      budget: 4,
      threshold: 10,
      stress: 1.0,
      protectedSegments: new Set(),
      disabledHospitals: new Set(),
      excluded: new Set(),   // F05: candidates the user rejected
      pinned: new Set(),     // F05: candidates the user requires
      userList: [],          // F06: the user's own list to compare
      prevPlan: null,        // F05: plan shown before the last reject/pin
      liveResult: null,
      crewResult: null,
      cityData: null,
      map: null,
      simTimer: 0,
    };

    const modeBar = $("#studio-mode");
    function applyModeUI() {
      const isPrep = st.mode === "prep";
      if (modeBar) [...modeBar.children].forEach(b => b.setAttribute("aria-checked", String(b.dataset.mode === st.mode)));
      const t = $("#studio-mode-title"), d = $("#studio-mode-desc");
      if (t) t.textContent = isPrep ? "Mod 1 · Olay sonrası onarım sırası (hazır plan)" : "Mod 2 · Afet Sonrası Acil Yol & Ekip Vardiyası (Opsiyon)";
      if (d) d.textContent = isPrep
        ? "Hazır plandaki onarım adımları hangi sırayla yapılırsa senaryoda erişim kaybı en çok azalır?"
        : "Önlemlere rağmen afet gerçekleşirse: sınırlı bütçe ve ekip saatiyle saatlik yol açma / enkaz kaldırma tatbikat taslağını (GeoJSON · CSV) inceleyin. İş emri değildir.";
      const rl = $("#lab-result-label"), stitle = $("#lab-steps-title");
      if (rl) rl.textContent = isPrep ? "Senaryoda ek erişim kazanan tahmini nüfus" : "Afet sonrası onarımla yeniden erişen tahmini nüfus";
      if (stitle) stitle.textContent = isPrep ? "Önerilen onarım sırası (hazır plan)" : "Afet sonrası acil onarım sırası";
      const crewBox = $("#studio-crew");
      if (crewBox && st.crewResult) crewBox.hidden = isPrep;
    }
    if (modeBar) {
      modeBar.onclick = e => {
        const b = e.target.closest("button");
        if (!b || b.dataset.mode === st.mode) return;
        st.mode = b.dataset.mode;
        applyModeUI();
        if (typeof syncUrl === "function" && st.cityData) syncUrl();
      };
    }
    applyModeUI();

    const cityBar = $("#studio-cities");
    cityBar.innerHTML = STUDIO_CITIES.map(c =>
      `<button type="button" role="radio" aria-checked="${c.id === st.cityId}" data-id="${K.esc(c.id)}">${K.esc(c.name)} <small>${K.esc(c.tag)}</small></button>`
    ).join("");
    cityBar.onclick = e => {
      const b = e.target.closest("button");
      if (b) selectCity(b.dataset.id);
    };

    const modeNote = $("#studio-mode-note");
    function paintModeNote() {
      if (!modeNote) return;
      if (K.engineState.live && !cityLive()) modeNote.textContent = "Bu şehrin ağ paketi sunucuda yok · hazır plan gösteriliyor, canlı hesap kapalı.";
      else if (cityLive()) modeNote.textContent = isEq()
        ? "Canlı yeniden hesap, standart seçimde hazır deprem planının gerçekleşmelerini kullanır. Ne Olursa? değişikliklerinde eşik modeli kullanılır."
        : "Canlı Python karar motoru bağlı · 'Ne Olursa?' değişiklikleri yeniden hesaplanabilir.";
      else modeNote.textContent = "Hazır plan gösteriliyor. Yeniden hesaplama için yerel sunucu ve bu şehrin veri paketi gerekir.";
    }

    function seg(target, items, current, onPick) {
      if (!target) return;
      target.innerHTML = items.map(([v, t]) =>
        `<button type="button" role="radio" aria-checked="${String(v) === String(current)}" data-v="${K.esc(v)}">${K.esc(t)}</button>`
      ).join("");
      target.onclick = e => { const b = e.target.closest("button"); if (b) onPick(b.dataset.v); };
    }

    function stopCrewSim() {
      if (st.simTimer) clearInterval(st.simTimer);
      st.simTimer = 0;
      const p = $("#studio-crew .sim-play");
      if (p) p.textContent = "Oynat";
    }

    async function loadCityBundle(cityMeta) {
      const c = cityMeta.id;
      const [city, fac, core] = await Promise.all([
        K.getJSON(`${c}/city.json`),
        K.getJSON(`${c}/layers/facilities.geojson`),
        K.getJSON(`${c}/layers/core.geojson`),
      ]);
      const pop = c === "atlasova" ? null : await K.getJSON(`${c}/layers/population_grid.geojson`);
      const roads = c === "atlasova" ? null : await K.getJSON(`${c}/layers/roads_major.geojson`);
      const cases = (city.scenarios[cityMeta.hazard] || []).slice();
      if (c === "atlasova") {
        const ord = ["cok_iyi", "orta", "cok_kotu"];
        cases.sort((a, b) => ord.indexOf(a.variant) - ord.indexOf(b.variant));
      }
      const bounds = c === "atlasova" ? atlasBounds : K.bboxOf(core.features.map(f => f.geometry));
      return { meta: cityMeta, city, fac, core, pop, roads, cases, bounds, caseCache: new Map() };
    }

    async function loadCaseData(bundle, caseId) {
      if (!bundle.caseCache.has(caseId)) {
        const root = `${bundle.meta.id}/scenarios/${bundle.meta.hazard}/${caseId}`;
        const [plans, hazard] = await Promise.all([K.getJSON(`${root}/plans.json`), K.getJSON(`${root}/hazard.geojson`)]);
        bundle.caseCache.set(caseId, { plans, hazard });
      }
      return bundle.caseCache.get(caseId);
    }

    // D03: a slower city load or live answer must never paint over the city now on screen.
    let citySeq = 0;
    let caseSeq = 0;
    let planSeq = 0;
    let resultKey = null;
    const liveKey = () => JSON.stringify([st.cityId, st.caseId, st.budget, st.threshold, st.stress,
      [...st.protectedSegments].sort(), [...st.disabledHospitals].sort(), [...st.excluded].sort(), [...st.pinned], st.userList]);
    const currentLiveResult = () => resultKey === liveKey() ? st.liveResult : null;
    const clearChoices = () => { st.excluded.clear(); st.pinned.clear(); st.userList = []; st.prevPlan = null; };

    // F07: every active choice goes into the address and the scenario JSON. A link made with another
    // data package still opens, but says so, because the same choices can give another result.
    const registry = await K.getJSON("package_registry.json").catch(() => null);
    const dataVersion = id => (registry?.cities || []).find(c => c.city_id === id)?.data_version || null;
    const listParam = k => params.has(k) ? (params.get(k) || "").split(",").filter(Boolean) : null;
    let pendingShare = params.has("case") ? {
      city: startCity, caseId: params.get("case"), budget: Number(params.get("budget")), threshold: Number(params.get("thr")),
      stress: Number(params.get("stress")), prot: listParam("prot") || [], off: listParam("off"), rej: listParam("rej") || [],
      pin: listParam("pin") || [], mine: listParam("mine") || [], dv: params.get("dv"),
    } : null;

    function shareState() {
      return {
        schema: "resilience_studio_selection/v1", city_id: st.cityId, mode: st.mode, case_id: st.caseId,
        budget_units: st.budget, threshold_min: st.threshold, stress_multiplier: st.stress,
        protected_segments: [...st.protectedSegments], disabled_facility_ids: [...st.disabledHospitals],
        exclude_candidates: [...st.excluded], pin_candidates: [...st.pinned], user_list: [...st.userList],
        data_version: dataVersion(st.cityId), live_result: Boolean(currentLiveResult()),
      };
    }
    function syncUrl() {
      const s = shareState(), q = new URLSearchParams({ city: s.city_id, mode: s.mode });
      if (s.case_id) {
        q.set("case", s.case_id); q.set("budget", s.budget_units); q.set("thr", s.threshold_min); q.set("stress", s.stress_multiplier);
        q.set("off", s.disabled_facility_ids.join(","));
        for (const [k, v] of [["prot", s.protected_segments], ["rej", s.exclude_candidates], ["pin", s.pin_candidates], ["mine", s.user_list]]) {
          if (v.length) q.set(k, v.join(","));
        }
      }
      if (s.data_version) q.set("dv", s.data_version);
      history.replaceState(null, "", `${location.pathname}?${q}${location.hash}`);
    }
    function shareNote(text) {
      const n = $("#studio-share-note");
      if (n) { n.textContent = text; n.hidden = !text; }
    }
    // Returns true when the shared choices need the live engine to give the same plan.
    function applyShare(share, plans) {
      const notes = [];
      if (share.caseId !== st.caseId) notes.push("Bağlantıdaki senaryo bu veri paketinde yok; varsayılan senaryo açıldı.");
      const cur = dataVersion(st.cityId);
      if (share.dv && cur && share.dv !== cur) notes.push(`Bağlantı başka bir veri sürümüyle (${share.dv}) yapılmış; şimdiki sürüm ${cur}. Seçimler uygulandı, sonuç değişmiş olabilir.`);
      if ((plans.budgets || []).includes(share.budget)) st.budget = share.budget;
      if (Number.isFinite(share.threshold) && share.threshold >= 5 && share.threshold <= 45) st.threshold = share.threshold;
      if (isEq() && Number.isFinite(share.stress) && share.stress >= 1 && share.stress <= 2.5) st.stress = share.stress;
      const preparedHospitals = [...st.disabledHospitals].sort().join(",");
      if (share.off) { st.disabledHospitals.clear(); share.off.forEach(id => st.disabledHospitals.add(id)); }
      const hospitalsChanged = [...st.disabledHospitals].sort().join(",") !== preparedHospitals;
      share.prot.forEach(id => st.protectedSegments.add(id));
      share.rej.forEach(id => st.excluded.add(id));
      share.pin.forEach(id => st.pinned.add(id));
      st.userList = share.mine.slice();
      const needsLive = hospitalsChanged || st.stress > 1 || st.protectedSegments.size || st.excluded.size || st.pinned.size || st.userList.length
        || st.threshold !== st.cityData.city.plan_grid.default_threshold_min;
      if (needsLive && !cityLive()) notes.push("Bu bağlantıdaki seçimler canlı motor ister; şu an hazır plan gösteriliyor.");
      shareNote(notes.join(" "));
      return needsLive && cityLive();
    }

    async function selectCity(cityId) {
      const mySeq = ++citySeq;
      const meta = STUDIO_CITIES.find(c => c.id === cityId) || STUDIO_CITIES[0];
      const share = pendingShare && pendingShare.city === cityId ? pendingShare : null;
      const netWrap = $("#studio-network-wrap"), droughtWrap = $("#studio-drought");
      let bundle, pairDoc, caseId, plans, droughtContent;
      if (modeNote) modeNote.textContent = `${meta.name} yükleniyor…`;
      try {
        if (meta.hazard === "drought") {
          droughtContent = document.createElement("div");
          await K.renderCapeTownDrought(droughtContent);
        } else {
          bundle = await loadCityBundle(meta);
          const defCase = bundle.city.default_cases?.[meta.hazard];
          const hasCase = id => bundle.cases.some(s => s.scenario_id === id);
          caseId = hasCase(share?.caseId) ? share.caseId : hasCase(defCase) ? defCase : bundle.cases[0]?.scenario_id;
          if (!caseId) throw new Error("Hazır senaryo bulunamadı.");
          [{ plans }, pairDoc] = await Promise.all([
            loadCaseData(bundle, caseId),
            cityId === "atlasova" ? K.getJSON("atlasova/pair_explainer.json").catch(() => null) : null,
          ]);
        }
      } catch {
        if (mySeq !== citySeq) return;
        if (modeNote) modeNote.textContent = `${meta.name} verisi okunamadı. Tekrar deneyebilirsiniz.`;
        if (!st.cityData && droughtWrap.hidden) netWrap.hidden = true;
        return;
      }
      if (mySeq !== citySeq) return;

      // Commit the selection only once its plans can be shown under the matching city name.
      ++planSeq;
      ++caseSeq;
      $("#studio-run-live").disabled = false;
      $("#studio-runtime").textContent = "";
      stopCrewSim();
      st.cityId = cityId;
      st.hazard = meta.hazard;
      st.caseId = caseId || null;
      st.cityData = bundle || null;
      st.pairDoc = pairDoc || null;
      st.liveResult = null;
      st.crewResult = null;
      st.protectedSegments.clear();
      st.disabledHospitals.clear();
      clearChoices();
      st.stress = 1.0;
      pendingShare = null;
      shareNote("");
      [...cityBar.children].forEach(b => b.setAttribute("aria-checked", String(b.dataset.id === cityId)));
      netWrap.hidden = Boolean(droughtContent);
      droughtWrap.hidden = !droughtContent;
      if (droughtContent) {
        droughtWrap.replaceChildren(droughtContent);
        if (modeNote) modeNote.textContent = "Kayıtlı baraj serisi ve kuraklık senaryosu.";
        syncUrl();
        return;
      }

      st.budget = bundle.city.plan_grid.default_budget;
      st.threshold = bundle.city.plan_grid.default_threshold_min;
      paintModeNote();
      const basePlan = K.pickPlan(plans, st.budget, st.threshold);
      (basePlan.disabled_facility_ids || []).forEach(id => st.disabledHospitals.add(id));
      const shareNeedsLive = share ? applyShare(share, plans) : false;

      setupSlidersAndWhatIf();
      renderView();
      if (shareNeedsLive) await runLivePlan();
      if (mySeq !== citySeq) return;
      await loadAndRenderCrew();
    }

    function setupSlidersAndWhatIf() {
      const b = st.cityData;
      const thrIn = $("#studio-thr"), thrVal = $("#studio-thr-val");
      const strIn = $("#studio-stress"), strVal = $("#studio-stress-val");
      thrIn.value = st.threshold;
      thrVal.textContent = `${K.num(st.threshold)} dk`;
      strIn.value = st.stress;
      strVal.textContent = `${K.NUM1.format(st.stress)}×`;
      thrIn.disabled = !cityLive();
      strIn.disabled = !cityLive();
      const strWrap = $("#studio-stress-wrap");
      if (strWrap) strWrap.hidden = !isEq();

      thrIn.oninput = () => { st.threshold = Number(thrIn.value); thrVal.textContent = `${K.num(st.threshold)} dk`; };
      strIn.oninput = () => { st.stress = Number(strIn.value); strVal.textContent = `${K.NUM1.format(st.stress)}×`; };
      thrIn.onchange = strIn.onchange = renderPendingSelection;

      const whatifBox = $("#studio-whatif");
      const actionsBox = $("#studio-actions");
      if (actionsBox) actionsBox.hidden = !cityLive();
      if (whatifBox) {
        whatifBox.hidden = !cityLive();
        if (cityLive()) renderWhatIfChips();
      }
      const runBtn = $("#studio-run-live");
      if (runBtn) runBtn.onclick = runLivePlan;
      const presetBtn = $("#studio-preset-harden");
      if (presetBtn) {
        presetBtn.onclick = () => {
          const chips = [...$("#whatif-corridors").querySelectorAll("button")];
          if (!chips.length) return;
          // If Atlasova serial bottleneck (ATL-S001 + ATL-S002), harden the full bottleneck pair together
          const toPick = st.cityId === "atlasova" ? chips.slice(0, 2) : chips.slice(0, 1);
          toPick.forEach(ch => (ch.dataset.segs || "").split(",").filter(Boolean).forEach(id => st.protectedSegments.add(id)));
          renderWhatIfChips();
          runLivePlan();
        };
      }
      const resetBtn = $("#studio-reset");
      if (resetBtn) {
        resetBtn.onclick = () => {
          st.liveResult = null;
          st.protectedSegments.clear();
          st.disabledHospitals.clear();
          clearChoices();
          st.stress = 1.0;
          st.threshold = b.city.plan_grid.default_threshold_min;
          st.budget = b.city.plan_grid.default_budget;
          const { plans } = b.caseCache.get(st.caseId);
          (K.pickPlan(plans, st.budget, st.threshold).disabled_facility_ids || []).forEach(id => st.disabledHospitals.add(id));
          setupSlidersAndWhatIf();
          renderView();
          $("#studio-runtime").textContent = "";
        };
      }
    }

    function renderPendingSelection() {
      renderView();
      if (!currentLiveResult()) $("#studio-runtime").textContent =
        "Yeni seçim için canlı hesaplama gerekli. Aşağıda hazır plan gösteriliyor.";
    }

    function renderWhatIfChips() {
      const b = st.cityData;
      const { plans } = b.caseCache.get(st.caseId);
      const corBox = $("#whatif-corridors"), hospBox = $("#whatif-hospitals");

      // Top impacted corridors from scenario plans
      const seen = new Map();
      for (const pl of plans.plans || []) {
        for (const s of pl.steps || []) {
          if (!seen.has(s.intervention_id)) seen.set(s.intervention_id, s);
          if (seen.size >= 6) break;
        }
        if (seen.size >= 6) break;
      }
      corBox.innerHTML = [...seen.values()].map(s => {
        const segIds = s.segment_ids?.length ? s.segment_ids : [s.intervention_id];
        const on = segIds.every(id => st.protectedSegments.has(id));
        return `<button type="button" class="chip-toggle shield" aria-pressed="${on}" data-segs="${K.esc(segIds.join(","))}">${on ? "✓ " : ""}${K.esc(K.stepName(s))}</button>`;
      }).join("") || `<span class="muted small">Bu senaryoda seçilebilir koridor yok.</span>`;
      corBox.querySelectorAll("button").forEach(btn => {
        btn.onclick = () => {
          const segs = btn.dataset.segs.split(",").filter(Boolean);
          const allOn = segs.every(id => st.protectedSegments.has(id));
          segs.forEach(id => allOn ? st.protectedSegments.delete(id) : st.protectedSegments.add(id));
          renderWhatIfChips();
          renderPendingSelection();
        };
      });

      const hosps = b.fac.features.filter(f => f.properties.type === "hospital").slice(0, 8);
      hospBox.innerHTML = hosps.map(h => {
        const id = h.properties.facility_id;
        const off = st.disabledHospitals.has(id);
        const nm = h.properties.name || id;
        return `<button type="button" class="chip-toggle danger" aria-pressed="${off}" data-hid="${K.esc(id)}">${off ? "✕ " : ""}${K.esc(nm)}</button>`;
      }).join("");
      hospBox.querySelectorAll("button").forEach(btn => {
        btn.onclick = () => {
          const id = btn.dataset.hid;
          if (st.disabledHospitals.has(id)) st.disabledHospitals.delete(id); else st.disabledHospitals.add(id);
          renderWhatIfChips();
          renderPendingSelection();
        };
      });
    }

    async function runLivePlan() {
      if (st.cityData?.meta.id !== st.cityId || !st.cityData.caseCache.has(st.caseId)) return;
      const request = ++planSeq;
      const key = liveKey();
      if (!currentLiveResult()) renderView();
      const btn = $("#studio-run-live"), rt = $("#studio-runtime");
      if (btn) btn.disabled = true;
      if (rt) rt.textContent = "Canlı optimizasyon çalışıyor…";
      try {
        const res = await fetch("/api/plan/live", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            city_id: st.cityId,
            hazard: st.hazard,
            scenario_id: st.caseId,
            budget: st.budget,
            threshold_min: st.threshold,
            stress_multiplier: st.stress,
            protected_segments: [...st.protectedSegments],
            disabled_facility_ids: [...st.disabledHospitals],
            exclude_candidates: [...st.excluded],
            pin_candidates: [...st.pinned],
            user_list: st.userList,
          }),
        });
        if (!res.ok) {
          const msg = await res.json().then(d => d.error).catch(() => null);
          throw new Error(msg || `HTTP ${res.status}`);
        }
        const doc = await res.json();
        if (request !== planSeq) return;
        if (key !== liveKey()) { if (rt) rt.textContent = "Seçim değişti; eski canlı sonuç gösterilmedi."; return; }
        st.liveResult = doc;
        resultKey = key;
        if (rt) rt.textContent = doc.plan_status === "timeout"
          ? "Eksik · Arama süre sınırına ulaştı."
          : `Canlı hesaplandı · ${K.NUM1.format(st.liveResult.runtime_s)} sn`;
        renderView();
      } catch (err) {
        if (rt && request === planSeq && key === liveKey()) rt.textContent = `Hata: ${err.message}`;
      } finally {
        if (btn && request === planSeq) btn.disabled = false;
      }
    }

    // F05/F06: what the last reject/pin changed, and the user's own list against the recommendation.
    function renderChoiceBox(steps, gainPop, live) {
      const box = $("#lab-change"), mine = $("#lab-mylist");
      if (!box || !mine) return;
      const canEdit = cityLive() && !isEq();
      for (const b of $("#lab-steps").querySelectorAll("button[data-act]")) {
        b.onclick = ev => {
          ev.stopPropagation();
          st.prevPlan = { gain: gainPop, ids: steps.map(s => s.intervention_id), label: K.stepName(steps.find(s => s.intervention_id === b.dataset.id) || { label: b.dataset.id }) };
          if (b.dataset.act === "reject") { st.excluded.add(b.dataset.id); st.pinned.delete(b.dataset.id); st.prevPlan.act = "reject"; }
          else if (st.pinned.has(b.dataset.id)) { st.pinned.delete(b.dataset.id); st.prevPlan.act = "unpin"; }
          else { st.pinned.add(b.dataset.id); st.prevPlan.act = "pin"; }
          runLivePlan();
        };
      }
      const lines = [];
      if (live && st.prevPlan) {
        const diff = gainPop - st.prevPlan.gain;
        const verb = { reject: "reddedildi", pin: "zorunlu yapıldı", unpin: "zorunluluktan çıkarıldı" }[st.prevPlan.act] || "değişti";
        const names = steps.map(s => K.stepName(s)).join(", ") || "onarım seçilmedi";
        lines.push(`<p><strong>${K.esc(st.prevPlan.label)} ${verb}.</strong> Yeni öneri: ${K.esc(names)}.</p>`,
          `<p>Önceki plana göre ek erişim: ${K.num(st.prevPlan.gain)} → ${K.num(gainPop)} kişi (${diff >= 0 ? "+" : "−"}${K.num(Math.abs(diff))}). Gerekçe: yöntem aynı bütçeyle kalan adaylardan yeniden seçti${st.pinned.size ? "; zorunlu adaylar önce açıldı" : ""}.</p>`);
      }
      if (st.excluded.size) lines.push(`<p class="small">Reddedilenler: ${[...st.excluded].map(id => `<button type="button" class="link" data-undo="${K.esc(id)}">${K.esc(id)} · geri al</button>`).join(" ")}</p>`);
      box.innerHTML = lines.join("");
      box.hidden = !lines.length;
      for (const u of box.querySelectorAll("button[data-undo]")) u.onclick = () => { st.excluded.delete(u.dataset.undo); st.prevPlan = null; runLivePlan(); };

      const opts = live?.candidate_options || [];
      mine.hidden = !(canEdit && opts.length);
      if (mine.hidden) return;
      const cmp = live.user_list_comparison;
      const chosen = new Set(st.userList);
      mine.innerHTML = `<summary>Kendi listemle karşılaştır (aynı bütçe üst sınırı)</summary>
        <div class="mylist-opts">${opts.map(o => `<label><input type="checkbox" value="${K.esc(o.id)}"${chosen.has(o.id) ? " checked" : ""}> ${K.esc(o.id)} <small>${K.NUM1.format(o.cost_units)} birim</small></label>`).join("")}</div>
        <button type="button" class="btn-sm" id="mylist-run">Aynı bütçeyle karşılaştır</button>
        ${cmp ? `<table class="mylist-table"><thead><tr><th>Seçenek</th><th>Harcanan</th><th>Ek erişim</th></tr></thead><tbody>
          <tr><td>Önerilen plan</td><td>${K.NUM1.format(cmp.recommended_spent_units)}</td><td>+${K.num(cmp.recommended_gain_pop_est)}</td></tr>
          <tr><td>Benim listem</td><td>${K.NUM1.format(cmp.user_spent_units)}</td><td>+${K.num(cmp.user_gain_pop_est)}</td></tr>
          <tr><td>Müdahalesiz</td><td>0</td><td>+${K.num(cmp.no_intervention_gain_pop_est)}</td></tr></tbody></table>
          <p class="muted small">Üç seçenek aynı ${K.NUM1.format(cmp.budget_cap_units)} birim üst sınırı ve aynı senaryoyla hesaplandı; senaryo tahminidir.</p>` : ""}`;
      mine.open = Boolean(cmp) || mine.open;
      $("#mylist-run", mine).onclick = () => {
        st.userList = [...mine.querySelectorAll("input:checked")].map(i => i.value);
        st.prevPlan = null;
        runLivePlan();
      };
    }

    function renderPairExplainer() {
      const box = $("#studio-pair");
      if (!box) return;
      const c = (st.pairDoc?.cases || []).find(x => x.scenario_id === st.caseId);
      box.hidden = !c;
      if (!c) return;
      const name = l => (l?.label || l?.id || "").replace(/ onarımı$/, "");
      const [a, b] = c.links;
      const opt = id => c.options.find(o => o.id === id) || {};
      const none = opt("none"), oa = opt("only_bridge"), ob = opt("only_approach"), both = opt("both");
      const series = oa.gain_vs_none_pop_est === 0 && ob.gain_vs_none_pop_est === 0 && both.gain_vs_none_pop_est > 0;
      const thr = K.num(st.pairDoc.threshold_min);
      const row = (label, o) => `<tr><td>${label}</td><td>${K.num(o.accessible_pop_est)}</td><td>${o.gain_vs_none_pop_est > 0 ? "+" : ""}${K.num(o.gain_vs_none_pop_est)}</td></tr>`;
      box.innerHTML = `<summary>Neden iki bağlantı birlikte? Adım adım</summary>
        <ol class="pair-steps">
          <li>Bu senaryoda sel ${K.esc(name(a))} ve ${K.esc(name(b))} kesimlerini kapatıyor. Başlangıçta ${K.num(none.accessible_pop_est)} kişi hastaneye ${thr} dk içinde ulaşıyor.</li>
          <li>Yalnız ${K.esc(name(a))} açık tutulursa erişen nüfus ${K.num(oa.accessible_pop_est)} kişi olur (${oa.gain_vs_none_pop_est > 0 ? "+" : ""}${K.num(oa.gain_vs_none_pop_est)}).</li>
          <li>Yalnız ${K.esc(name(b))} açık tutulursa erişen nüfus ${K.num(ob.accessible_pop_est)} kişi olur (${ob.gain_vs_none_pop_est > 0 ? "+" : ""}${K.num(ob.gain_vs_none_pop_est)}).</li>
          <li>İkisi birlikte açık tutulunca ${K.num(both.accessible_pop_est)} kişi ulaşır (+${K.num(both.gain_vs_none_pop_est)}).${series ? " İki kesim aynı güzergâhta art arda duruyor; biri kapalıyken yol yine kesik kalıyor." : ""}</li>
          <li>Onarım maliyeti ${K.NUM1.format(a.cost_units)} + ${K.NUM1.format(b.cost_units)} = ${K.NUM1.format(a.cost_units + b.cost_units)} birim.${series ? " Bu senaryoda bütçe yalnız birine harcanırsa erişim artmaz." : ""}</li>
        </ol>
        <table class="mylist-table"><thead><tr><th>Açık tutulan</th><th>Erişen</th><th>Fark</th></tr></thead><tbody>
          ${row("Hiçbiri", none)}${row(`Yalnız ${K.esc(name(a))}`, oa)}${row(`Yalnız ${K.esc(name(b))}`, ob)}${row("İkisi birlikte", both)}
        </tbody></table>
        <p class="muted small">${K.esc(st.pairDoc.note)} Yöntem: ${K.esc(st.pairDoc.method)}</p>`;
    }

    // F08: one decision output: summary, risk map (the map above), priorities, alternatives and limits.
    // The priority table, the CSV and the GeoJSON all use the same steps and the same intervention ids.
    function renderDecisionOut(o) {
      const host = $("#decision-body");
      if (!host) return;
      const caseMeta = st.cityData.cases.find(c => c.scenario_id === st.caseId) || {};
      const caseName = caseMeta.label ? K.variantName(caseMeta.label) : K.shortCase(st.caseId);
      const remaining = Math.max(0, o.beforePop - o.afterPop);
      const dv = dataVersion(st.cityId);
      const cmp = o.live?.user_list_comparison;
      const altRows = o.compArr.map(c => [o.names[c.method] || c.method,
        c.status === "skipped" ? "çalıştırılmadı" : c.status === "timeout" ? "eksik" : `+${K.num(c.gain_accessible_pop_est ?? c.mean_gain_accessible_pop_est ?? 0)}`]);
      if (cmp) altRows.push(["Benim listem", `+${K.num(cmp.user_gain_pop_est)}`]);
      altRows.push(["Müdahalesiz", "+0"]);
      host.innerHTML = `
        <h4>Yönetici özeti</h4>
        <p>${K.esc(st.cityData.meta.name)} · ${K.esc(caseName)} · bütçe ${K.num(o.planBudget)} birim · ${K.num(o.planThreshold)} dk. Afetle birlikte ${K.num(o.lossPop)} tahmini kişi eşik içi hastane erişimini kaybediyor. Önerilen plan ${K.NUM1.format(o.spent || 0)} birim harcayarak ${K.num(o.gainPop)} kişinin erişimini geri getiriyor; olayla oluşan kayıptan ${K.num(remaining)} kişi geri kazanılamıyor. ${K.esc(o.methodName)}${dv ? ` · veri sürümü ${K.esc(dv)}` : ""}.</p>
        <p class="muted small">Risk haritası: yukarıdaki haritada kapalı yollar kırmızı, önerilen onarımlar yeşil gösterilir; yazdırınca sayfada yer alır.</p>
        <h4>Öncelikler</h4>
        ${o.steps.length ? `<table class="mylist-table" id="decision-steps"><thead><tr><th>Sıra</th><th>Kimlik</th><th>Adım</th><th>Maliyet</th><th>Ek erişim</th></tr></thead><tbody>${o.steps.map((s, i) =>
          `<tr data-id="${K.esc(s.intervention_id)}"><td>${i + 1}</td><td><code>${K.esc(s.intervention_id)}</code></td><td>${K.esc(K.stepName(s))}</td><td>${K.NUM1.format(s.cost_units ?? 0)}</td><td>${s.gain_pop_est == null || (s.step_group && !s.gain_pop_est) ? "birlikte açılır" : "+" + K.num(s.gain_pop_est)}</td></tr>`).join("")}</tbody></table>` : `<p class="muted">Bu seçimde onarım adımı yok.</p>`}
        <h4>Alternatifler (aynı bütçe)</h4>
        <table class="mylist-table"><thead><tr><th>Seçenek</th><th>Ek erişim</th></tr></thead><tbody>${altRows.map(r => `<tr><td>${K.esc(r[0])}</td><td>${r[1]}</td></tr>`).join("")}</tbody></table>
        <h4>Sınırlamalar</h4>
        <p class="small">${K.esc($("#lab-note")?.textContent || "")} Senaryo tahminidir; kurtarılan kişi değildir. Sahaya göndermeden önce yetkili doğrulama gerekir; iş emri değildir.</p>`;
      const exportSteps = fmt => K.downloadDispatch({ format: fmt, cityId: st.cityId, hazard: st.hazard, scenarioId: st.caseId, steps: o.steps, hazardGeoJson: o.hazard });
      $("#decision-csv").onclick = () => exportSteps("csv");
      $("#decision-geojson").onclick = () => exportSteps("geojson");
      $("#decision-print").onclick = () => window.print();
    }

    function renderView() {
      const b = st.cityData;
      const { plans, hazard } = b.caseCache.get(st.caseId);

      // Controls
      seg($("#variant-control"), b.cases.map(c => [c.scenario_id, c.label ? K.variantName(c.label) : K.shortCase(c.scenario_id)]), st.caseId, async v => {
        const selection = ++caseSeq;
        const city = citySeq;
        try {
          await loadCaseData(b, v);
        } catch {
          if (selection === caseSeq && city === citySeq) {
            $("#studio-runtime").textContent = "Senaryo yüklenemedi. Ekranda önceki plan gösteriliyor.";
          }
          return;
        }
        if (selection !== caseSeq || city !== citySeq) return;
        ++planSeq;
        $("#studio-run-live").disabled = false;
        st.caseId = v; st.liveResult = null; st.protectedSegments.clear(); st.disabledHospitals.clear(); clearChoices();
        $("#studio-runtime").textContent = "";
        const { plans: np } = b.caseCache.get(v);
        (K.pickPlan(np, st.budget, st.threshold).disabled_facility_ids || []).forEach(id => st.disabledHospitals.add(id));
        if (cityLive()) renderWhatIfChips();
        renderView();
      });
      const budgets = plans.budgets || [0, 2, 4, 6, 8, 10];
      seg($("#budget-control"), budgets.map(v => [String(v), K.num(v)]), String(st.budget), v => {
        st.budget = Number(v);
        if (cityLive() && !isEq() && (st.stress > 1 || st.protectedSegments.size || st.liveResult)) {
          runLivePlan();
        } else {
          st.liveResult = null;
          renderView();
        }
      });

      const availableThreshold = plans.plans.some(p => p.threshold_min === st.threshold)
        ? st.threshold : b.city.plan_grid.default_threshold_min;
      const staticPlan = K.pickPlan(plans, st.budget, availableThreshold);
      const live = currentLiveResult();
      const planThreshold = live ? live.threshold_min : staticPlan.threshold_min;
      const planBudget = live ? live.budget_units : staticPlan.budget_units;
      const beforePop = live ? live.before_accessible_pop_est : staticPlan.before.accessible_pop_est;
      const disruptedPop = live ? live.disrupted_accessible_pop_est : staticPlan.disrupted.accessible_pop_est;
      const afterPop = live ? live.after_accessible_pop_est : staticPlan.after.accessible_pop_est;
      const lossPop = Math.max(0, beforePop - disruptedPop);
      const gainPop = Math.max(0, afterPop - disruptedPop);
      const unmitDisruptedPop = live && live.unmitigated_disrupted_pop_est != null ? live.unmitigated_disrupted_pop_est : disruptedPop;
      const unmitLossPop = live && live.unmitigated_loss_pop_est != null ? live.unmitigated_loss_pop_est : lossPop;
      const mitProtectedPop = live && live.mitigation_protected_pop_est != null ? live.mitigation_protected_pop_est : 0;
      const hasMitigation = st.protectedSegments.size > 0 && mitProtectedPop > 0;
      const displayGain = hasMitigation ? (mitProtectedPop + gainPop) : gainPop;
      const steps = live ? live.steps : staticPlan.steps;
      const methodName = live
        ? ({ earthquake_robust: "Canlı deprem gerçekleşmeleri ortalaması", earthquake_threshold: "Canlı eşik modeli",
             flood_aoi03: "Canlı hesap · CEMS AOI03" }[live.plan_model] || (isEq() ? "Canlı eşik modeli" : "Canlı yeniden hesap"))
        : (isEq() ? "Hazır deprem planı" : "Hazır plan");
      const disabled = new Set(live ? live.disabled_facility_ids : staticPlan.disabled_facility_ids);

      const rl = $("#lab-result-label");
      if (rl) {
        if (hasMitigation) {
          rl.textContent = `Mevcut koruma varsayımıyla korunan tahmini nüfus · bütçe dışı, yeni yatırım etkisi 0 (korumasız kayıp ${K.num(unmitLossPop)} → kalan ${K.num(lossPop)})`;
        } else {
          rl.textContent = st.mode === "prep"
            ? "Senaryoda ek erişim kazanan tahmini nüfus"
            : "Afet sonrası onarımla yeniden erişen tahmini nüfus";
        }
      }

      const big = $("#lab-gain");
      K.tween(big, displayGain);
      big.parentElement.classList.toggle("zero", displayGain <= 0);

      const maxPop = Math.max(1, staticPlan.before.mapped_pop || staticPlan.before.total_pop || beforePop);
      const rows = hasMitigation
        ? [
          ["before", "Normal gün", beforePop],
          ["disrupted", "Önlemsiz afet", unmitDisruptedPop],
          ["after", "Koruma + onarım sonrası", afterPop],
        ]
        : [
          ["before", "Afet öncesi", beforePop],
          ["disrupted", st.hazard === "earthquake" ? "Deprem sonrası" : "Sel sonrası", disruptedPop],
          ["after", "Plan sonrası", afterPop],
        ];
      const bars = $("#lab-bars");
      if (!bars.children.length) {
        bars.innerHTML = rows.map(([key, t]) => `<div class="bar-row ${key}"><span>${t}</span><b data-k="${key}">0</b><div class="track"><div class="fill"></div></div></div>`).join("");
      } else {
        for (const [key, t] of rows) {
          const sp = bars.querySelector(`.${key} span`);
          if (sp) sp.textContent = t;
        }
      }
      for (const [key, , v] of rows) {
        K.tween(bars.querySelector(`b[data-k="${key}"]`), v);
        bars.querySelector(`.${key} .fill`).style.width = `${Math.min(100, 100 * v / maxPop).toFixed(1)}%`;
      }

      const list = $("#lab-steps");
      // F05: on a live city each step can be rejected or required; the plan is then recomputed.
      const canEdit = cityLive() && !isEq();
      const acts = s => canEdit ? `<span class="step-acts"><button type="button" data-act="reject" data-id="${K.esc(s.intervention_id)}">Reddet</button><button type="button" data-act="pin" data-id="${K.esc(s.intervention_id)}" aria-pressed="${st.pinned.has(s.intervention_id)}">${st.pinned.has(s.intervention_id) ? "Zorunlu" : "Sabitle"}</button></span>` : "";
      list.innerHTML = steps.length
        ? steps.slice(0, 8).map(s => `<li tabindex="0" data-id="${K.esc(s.intervention_id)}"><span>${K.esc(K.stepName(s))}${s.step_group ? ' <em class="muted">· birlikte</em>' : ""}${s.pinned ? ' <em class="muted">· zorunlu</em>' : ""}</span><small>${K.NUM1.format(s.cost_units ?? 0)} birim · ${s.gain_pop_est == null ? "birlikte" : "+" + K.num(s.gain_pop_est)}</small>${acts(s)}</li>`).join("")
        : hasMitigation
          ? `<li class="empty">Mevcut koruma varsayımıyla erişim kaybı ${K.num(unmitLossPop)} → ${K.num(lossPop)} kişi${lossPop === 0 ? "; bu senaryoda ek onarım seçilmedi." : "."} Bu fark bütçeden harcanmadı.</li>`
          : `<li class="empty">${planBudget > 0 ? (lossPop > 0 ? "Bu bütçe, kritik darboğazı açmaya yetmiyor." : "Bu senaryoda erişim kaybı yok, onarım gerekmiyor.") : "Bütçe sıfır, onarım seçilmedi."}</li>`;

      renderChoiceBox(steps, gainPop, live);
      renderPairExplainer();

      // Methods comparison
      const names = { greedy: "Önerilen plan", cheapest: "En ucuz önce", random: "Rastgele", exhaustive: "Tam arama" };
      let compArr = [];
      if (live && Array.isArray(live.comparisons)) {
        compArr = live.comparisons.filter(c => names[c.method]);
      } else if (live && live.comparisons && typeof live.comparisons === "object") {
        compArr.push({ method: "greedy", gain_accessible_pop_est: gainPop });
        for (const [m, obj] of Object.entries(live.comparisons)) {
          if (names[m] && obj) compArr.push({ method: m, gain_accessible_pop_est: obj.gain_accessible_pop_est ?? obj.mean_gain_accessible_pop_est ?? 0, completed_runs: obj.completed_runs });
        }
      } else {
        compArr = (staticPlan.comparisons || []).filter(c => names[c.method]);
      }
      $("#lab-methods").innerHTML = K.methodRowsHtml(compArr, names);

      // Map rendering
      const map = K.makeMap($("#lab-svg"), b.bounds);
      st.map = map;
      if (st.cityId === "atlasova") K.drawAtlasovaBase(map, atlasBase, { labels: false });
      else K.drawRealBase(map, b.roads, b.pop, b.core);

      const chosen = new Set(steps.map(s => s.intervention_id));
      const chosenSegs = new Set(steps.flatMap(s => s.segment_ids || [s.intervention_id]));
      for (const f of hazard.features) {
        if (f.properties.layer === "flood_extent") map.polygon(f.geometry, "m-flood", "flood");
        else if (f.properties.status === "closed") {
          const isFix = chosen.has(f.id) || chosen.has(f.properties.intervention_id) || chosenSegs.has(f.id);
          const isProt = live && st.protectedSegments.has(f.id);
          if (isProt) K.tip(map.line(f.geometry, "m-fix on", "fixes"), "Önceden güçlendirilmiş koridor (açık)");
          else if (!isFix) K.tip(map.line(f.geometry, "m-closed", "hazard"), `Kapalı yol${f.properties.name ? ": " + f.properties.name : ""}`);
          else K.tip(map.line(f.geometry, "m-fix on", "fixes"), `Önerilen onarım${f.properties.name ? ": " + f.properties.name : ""}`);
        } else if (f.properties.layer === "segment") {
          const p = Number(f.properties.closure_probability) || 0;
          const isFix = chosen.has(f.id) || chosen.has(f.properties.intervention_id) || chosenSegs.has(f.id);
          if (isFix) K.tip(map.line(f.geometry, "m-fix on", "fixes"), "Önerilen onarım koridoru");
          else if (p >= 0.08) for (const path of K.tip(map.line(f.geometry, "m-risk", "hazard"), `Kapanma olasılığı %${Math.round(p * 100)}`)) path.style.opacity = (0.18 + 0.8 * p).toFixed(2);
        }
      }
      // Draw any live step geometries explicitly
      for (const s of steps) {
        for (const g of s.geometries || []) map.line(g, "m-fix on", "fixes");
      }

      const hospitals = b.fac.features.filter(f => f.properties.type === "hospital");
      for (const h of hospitals) {
        const hid = h.properties.facility_id;
        const off = disabled.has(hid);
        const node = map.site(h.geometry.coordinates, "hospital", {
          state: (off ? "disabled " : "") + (cityLive() ? "clickable-site" : ""),
          title: `Hastane: ${h.properties.name || hid}${off ? " · devre dışı" : ""}${cityLive() ? " (tıklayarak değiştirin)" : ""}`,
        });
        if (cityLive()) {
          node.addEventListener("click", () => {
            if (st.disabledHospitals.has(hid)) st.disabledHospitals.delete(hid);
            else st.disabledHospitals.add(hid);
            renderWhatIfChips();
            runLivePlan();
          });
        }
      }

      list.querySelectorAll("li[data-id]").forEach(li => {
        const s = steps.find(x => x.intervention_id === li.dataset.id);
        const feats = s ? K.stepFeatures(hazard, s) : [];
        const geoms = feats.length ? feats.map(f => f.geometry) : (s?.geometries || []);
        const go = () => { map.clear("focus"); for (const g of geoms) map.line(g, "m-focus on", "focus"); };
        li.addEventListener("mouseenter", go);
        li.addEventListener("click", () => { go(); if (geoms.length) map.fit(geoms, 0.16); });
      });

      $("#lab-caption").textContent = `${b.meta.name} · ${K.num(planThreshold)} dk · bütçe ${K.num(planBudget)} · ${methodName}`;
      K.legend($("#lab-legend"), [
        ["#c9302c", st.hazard === "earthquake" ? "Yüksek kapanma riski" : "Kapalı yol"],
        ["#1f7a3a", "Önerilen onarım adımı"],
        ["#d93a4a", "Hastane", true],
      ].concat(disabled.size ? [["#9a9a9f", "Devre dışı hastane", true]] : []));

      $("#lab-note").textContent = [
        `Yöntem: ${methodName}.`,
        live && isEq() && live.plan_model !== "earthquake_robust" ? "Canlı eşik modeli hazır deprem planından farklıdır: kapanma olasılığı %35 ve üstü kapalı, %20–35 arası yavaş sayılır; onarım maliyeti yol uzunluğundan türetilir. Sonuç hazır planla doğrudan karşılaştırılmaz." : "",
        isEq() && !live && plans.realizations ? `Sıra ${K.num(plans.realizations)} deprem simülasyonunun ortalamasıdır; simülasyonlar değişince seçilen yollar ve kazanım değişebilir.` : "",
        `${K.num(planThreshold)} dakikalık araç yolculuğuyla hastaneye erişim.`,
        live && st.stress > 1 ? `Stres çarpanı ${K.NUM1.format(st.stress)}× uygulandı.` : "",
        live && st.protectedSegments.size ? `${K.num(st.protectedSegments.size)} koridor mevcut koruma varsayımıyla açık sayıldı (bütçe dışı).` : "",
        disabled.size ? `${K.num(disabled.size)} hastane senaryoda hizmet dışı.` : "",
        "Hastane kapasitesi hesaba katılmaz; sonuçlar karar destek tahmini niteliğindedir.",
      ].filter(Boolean).join(" ");

      renderDecisionOut({ steps, hazard, compArr, names, live, beforePop, lossPop, gainPop, afterPop, methodName, planBudget, planThreshold,
        spent: live ? live.spent_units : (staticPlan.spent_units ?? st.budget) });

      K.renderRoiCard($("#studio-roi"), {
        cityId: st.cityId,
        gainPop: gainPop,
        lossPop: lossPop,
        spentUnits: live ? live.spent_units : (staticPlan.spent_units ?? st.budget),
        comparisons: compArr,
        crew: st.mode === "crisis" ? st.crewResult : null,
      });

      const pLink = $("#panel-link");
      if (pLink) pLink.href = K.panelUrl({ city: st.cityId, case: st.caseId, budget: st.budget, threshold: st.threshold }) + "#" + (st.hazard === "earthquake" ? "deprem" : "sel");
      syncUrl();
    }

    async function loadAndRenderCrew(overrideCrew = null) {
      const crewCity = st.cityId, crewCase = st.caseId;
      const box = $("#studio-crew");
      if (!box) return;
      let crew = overrideCrew;
      if (!crew) {
        const b = st.cityData;
        const { plans } = b.caseCache.get(st.caseId);
        crew = plans.flood_exposure_analysis?.crew_recovery
          || await K.getJSON(`${st.cityId}/crew_recovery.json`).catch(() => null);
      }
      if (crewCity !== st.cityId || crewCase !== st.caseId) return;
      if (!crew || !crew.assignments?.length) { box.hidden = true; return; }
      st.crewResult = crew;
      box.hidden = st.mode === "prep";
      const roles = [...new Set(crew.assignments.map(a => a.crew))].sort((a, b) => a - b);
      const roleOf = c => crew.assignments.find(a => a.crew === c)?.crew_role || "";
      const H = crew.shift_hours, W = 1000, rowH = 34, top = 26, left = 228;
      const x = h => left + (W - left) * h / Math.max(1, H);
      const bars = crew.assignments.map((a, i) => {
        const r = roles.indexOf(a.crew);
        const repair = !/kontrol|doğrulama/i.test(a.crew_role || "");
        return `<rect class="gantt-bar ${repair ? "repair" : "check"}" data-i="${i}" x="${x(a.start_h).toFixed(1)}" y="${top + r * rowH + 6}" width="${Math.max(2, x(a.finish_h) - x(a.start_h) - 2).toFixed(1)}" height="${rowH - 12}" rx="4"><title>${K.esc(K.stepName(a))} · ${K.NUM1.format(a.start_h)}–${K.NUM1.format(a.finish_h)} saat</title></rect>`;
      }).join("");
      const stepTick = H > 12 ? 2 : 1;
      const tickHours = []; for (let h = 0; h <= H; h += stepTick) tickHours.push(h); if (tickHours[tickHours.length - 1] !== H) tickHours.push(H);
      const ticks = tickHours.map(h => `<line x1="${x(h)}" x2="${x(h)}" y1="${top - 4}" y2="${top + roles.length * rowH}" class="gantt-grid"/><text x="${x(h)}" y="${top - 10}" text-anchor="${h === H ? "end" : "middle"}">${h === 0 ? "başlangıç" : h + ". saat"}</text>`).join("");

      const liveCtrls = cityLive() ? `
        <div class="crew-live-controls">
          <label>Ekip sayısı <select id="st-crew-n">${[1, 2, 3, 4, 5, 6].map(n => `<option value="${n}"${n === crew.crew_count ? " selected" : ""}>${n} ekip</option>`).join("")}</select></label>
          <label>Vardiya <select id="st-crew-h">${[4, 6, 8, 12, 16].map(h => `<option value="${h}"${h === Math.round(crew.shift_hours) ? " selected" : ""}>${h} saat</option>`).join("")}</select></label>
          <button type="button" class="btn-sm primary" id="st-crew-run">Vardiyayı Canlı Hesapla</button>
          <span class="muted small" id="st-crew-msg">${crew.mode === "live" ? `Canlı hesaplandı (${K.NUM1.format(crew.runtime_s || 0)} sn)` : ""}</span>
        </div>` : "";

      box.innerHTML = `
        <div class="crew-head">
          <div><p class="eyebrow">Çoklu Ekip Vardiya Planı · ${K.esc(st.cityData.meta.name)}</p>
            <h3>${K.num(crew.crew_count)} ekip, ${K.num(crew.shift_hours)} saatlik vardiya, ${K.num(crew.work_package_count)} iş.</h3></div>
        </div>
        ${liveCtrls}
        <div class="crew-kpis">
          <div><b>${K.NUM1.format(crew.spent_crew_hours)}</b><span>ekip-saat (${K.num(crew.budget_crew_hours)} saatten)</span></div>
          <div><b>${K.NUM1.format(crew.makespan_h)} sa</b><span>vardiya bitişi</span></div>
          <div><b>+${K.num(crew.reconnected_population_est)}</b><span>yeniden erişen tahmini nüfus</span></div>
          <div><b>${K.num(crew.reduced_travel_time_person_minutes_est)}</b><span>kişi-dakika rota süresi azalması (model)</span></div>
        </div>
        <svg class="gantt" viewBox="0 -8 ${W + 10} ${top + roles.length * rowH + 4}" role="img" aria-label="Ekip vardiya çizelgesi">${ticks}
          ${roles.map((c, r) => `<text class="gantt-row" x="0" y="${top + r * rowH + rowH / 2 + 4}">Ekip ${c} · ${K.esc(roleOf(c) || "onarım")}</text>`).join("")}
          ${bars}<line class="gantt-now" x1="${x(0)}" x2="${x(0)}" y1="${top - 4}" y2="${top + roles.length * rowH}"/></svg>
        <div class="sim">
          <button type="button" class="sim-play">Oynat</button>
          <input type="range" class="sim-range" min="0" max="${crew.makespan_h}" step="0.01" value="0" aria-label="Vardiya saati">
          <span class="sim-out" aria-live="polite"></span>
        </div>
        <p class="warn drill-warn"><strong>Tatbikat taslağı, iş emri değildir.</strong> Depodan iş yerine intikal süresi modelde yok; iş süreleri planlama varsayımıdır. Sahaya göndermeden önce yetkili saha doğrulaması gerekir.</p>
        <div class="dispatch-bar">
          <span class="muted small">Tatbikat taslağı çıktıları (iş emri değildir)</span>
          <div class="dispatch-btns">
              <button type="button" class="btn-sm" data-exp="geojson">Taslak GeoJSON</button>
            <button type="button" class="btn-sm" data-exp="csv">Taslak CSV</button>
          </div>
        </div>`;

      const { hazard } = st.cityData.caseCache.get(st.caseId);
      box.querySelectorAll("[data-exp]").forEach(btn => {
        btn.onclick = () => {
          if (btn.dataset.exp === "print") { window.print(); return; }
          K.downloadDispatch({
            format: btn.dataset.exp,
            cityId: st.cityId,
            hazard: st.hazard,
            scenarioId: crew.scenario_id || st.caseId,
            assignments: crew.assignments,
            steps: st.liveResult?.steps || [],
            hazardGeoJson: hazard,
          });
        };
      });

      const runCrew = $("#st-crew-run", box);
      if (runCrew) {
        runCrew.onclick = async () => {
          runCrew.disabled = true;
          const msg = $("#st-crew-msg", box);
          if (msg) msg.textContent = "Hesaplanıyor…";
          const crewKey = liveKey();
          try {
            const res = await fetch("/api/crew/live", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                city_id: st.cityId,
                hazard: st.hazard,
                scenario_id: st.caseId,
                crew_count: Number($("#st-crew-n", box).value),
                shift_hours: Number($("#st-crew-h", box).value),
                threshold_min: st.threshold,
                stress_multiplier: st.stress,
                protected_segments: [...st.protectedSegments],
                disabled_facility_ids: [...st.disabledHospitals],
              }),
            });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const fresh = await res.json();
            if (crewKey !== liveKey() || fresh.city_id && fresh.city_id !== st.cityId) return;
            await loadAndRenderCrew(fresh);
            renderView();
          } catch (err) {
            runCrew.disabled = false;
            if (msg) msg.textContent = `Hata: ${err.message}`;
          }
        };
      }

      const range = $(".sim-range", box), out = $(".sim-out", box), play = $(".sim-play", box), now = $(".gantt-now", box);
      const showAt = t => {
        now.setAttribute("x1", x(t)); now.setAttribute("x2", x(t));
        let snap = { accessible_pop_est: crew.disrupted_accessible_pop_est };
        for (const s of crew.timeline || []) if (s.time_h <= t + 1e-6) snap = s;
        out.textContent = `${K.NUM1.format(t)}. saat · eşik içinde erişen ${K.num(snap.accessible_pop_est)}`;
        box.querySelectorAll(".gantt-bar").forEach(r => {
          const a = crew.assignments[r.dataset.i];
          r.classList.toggle("done", a.finish_h <= t);
          r.classList.toggle("running", a.start_h <= t && t < a.finish_h);
        });
      };
      range.oninput = () => { stopCrewSim(); showAt(Number(range.value)); };
      play.onclick = () => {
        if (st.simTimer) { stopCrewSim(); return; }
        let t = Number(range.value) >= crew.makespan_h ? 0 : Number(range.value);
        play.textContent = "Durdur";
        const stepH = Math.max(0.05, crew.makespan_h / 100);
        st.simTimer = setInterval(() => {
          t = Math.min(crew.makespan_h, t + stepH); range.value = t; showAt(t);
          if (t >= crew.makespan_h) stopCrewSim();
        }, 70);
      };
      out.textContent = `Vardiya hazır · başlangıç erişimi ${K.num(crew.disrupted_accessible_pop_est)}`;
    }

    const copyBtn = $("#studio-copy-link"), jsonBtn = $("#studio-save-json");
    if (copyBtn) copyBtn.onclick = async () => {
      syncUrl();
      const ok = await navigator.clipboard?.writeText(location.href).then(() => true, () => false);
      shareNote(ok ? "Bağlantı kopyalandı. Açan kişi aynı seçimleri görür." : `Bağlantı: ${location.href}`);
    };
    if (jsonBtn) jsonBtn.onclick = () => {
      syncUrl();
      const live = currentLiveResult();
      const doc = { ...shareState(), share_url: location.href, saved_at: new Date().toISOString(),
        result: live ? { source: "live", gain_pop_est: live.gain_pop_est, spent_units: live.spent_units, steps: (live.steps || []).map(s => s.intervention_id) }
          : { source: "ready_plan" } };
      const url = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 2)], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url; a.download = `resilience_atlas_secim_${st.cityId}_${st.caseId || "kuraklik"}.json`;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    };

    await selectCity(st.cityId);
  };
})();

"use strict";
// Resilience Atlas — Öngörü & Afet Öncesi Hazırlık Merkezi (ongoru.html)

(function () {
  const $ = (sel, root = document) => root.querySelector(sel);

  window.__initOngoruPage = async function initOngoru() {
    if (!$("#tfm-panel") || !window.ResilienceKit) return;
    const K = window.ResilienceKit;

    let brief = null;
    if (K.engineState.live) {
      try {
        const res = await fetch("/api/preparedness");
        if (res.ok) brief = await res.json();
      } catch (_) {}
    }
    if (!brief) brief = await K.getJSON("preparedness_brief.json");

    renderTimesFM(brief, K);
    renderBarcelonaTrend(brief.barcelona_heat_trend, K);
    K.renderCapeTownDrought($("#ongoru-drought"));
    renderForecastVsActual(await K.getJSON("forecast_vs_actual.json").catch(() => null), K);
    renderCityPrepCards(brief.city_cards || [], K);
    renderMitigationProof(brief.atlasova_mitigation_proof, K);
  };

  // G02: forecast vs observed by month, with the past coverage of the 10-90% band.
  function renderForecastVsActual(doc, K) {
    const panel = $("#fva-panel"), sTabs = $("#fva-series"), lTabs = $("#fva-lead");
    if (!panel) return;
    const series = (doc?.series || []).filter(s => s.leads?.length);
    if (!series.length) { panel.innerHTML = `<p class="muted">Tarih bazlı sınama verisi yok (veri kısıtı).</p>`; return; }
    let si = 0, li = 0;
    const tabs = (host, items, cur, on) => {
      host.innerHTML = items.map((x, i) => `<button type="button" role="radio" aria-checked="${i === cur}" data-i="${i}">${K.esc(x)}</button>`).join("");
      host.onclick = e => { const b = e.target.closest("button"); if (b) on(Number(b.dataset.i)); };
    };
    const draw = () => {
      const s = series[si], ld = s.leads[Math.min(li, s.leads.length - 1)];
      tabs(sTabs, series.map(x => x.title.split(" · ")[0]), si, i => { si = i; draw(); });
      tabs(lTabs, s.leads.map(x => `${x.lead_months} ay ileri tahmin`), li, i => { li = i; draw(); });
      const pts = ld.points;
      if (!pts.length || pts.some(p => p.q10 == null || p.q90 == null)) {
        panel.innerHTML = `<p class="muted">Bu seride belirsizlik aralığı yok; kapsama hesaplanamadı (veri kısıtı).</p>`;
        return;
      }
      const vals = pts.flatMap(p => [p.actual, p.point, p.q10, p.q90]);
      const lo = Math.min(0, ...vals), hi = Math.max(...vals) * 1.08 || 1;
      const W = 720, H = 260, L = 48, R = 14, T = 16, B = 28;
      const X = i => L + (W - L - R) * i / Math.max(1, pts.length - 1);
      const Y = v => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
      const band = pts.map((p, i) => `${X(i).toFixed(1)},${Y(p.q90).toFixed(1)}`).concat(pts.map((p, i) => [i, p]).reverse().map(([i, p]) => `${X(i).toFixed(1)},${Y(p.q10).toFixed(1)}`)).join(" ");
      const line = key => pts.map((p, i) => `${X(i).toFixed(1)},${Y(p[key]).toFixed(1)}`).join(" ");
      const ticks = [0, Math.floor(pts.length / 2), pts.length - 1].map((i, k) => `<text x="${X(i).toFixed(1)}" y="${H - 8}" text-anchor="${["start", "middle", "end"][k]}">${K.esc(pts[i].month)}</text>`).join("");
      const out = pts.map((p, i) => p.inside ? "" : `<circle cx="${X(i).toFixed(1)}" cy="${Y(p.actual).toFixed(1)}" r="3.5" fill="#c9302c"><title>${K.esc(p.month)}: gerçekleşen ${K.NUM1.format(p.actual)}, bant ${K.NUM1.format(p.q10)}–${K.NUM1.format(p.q90)}</title></circle>`).join("");
      const pct = Math.round(1000 * ld.coverage) / 10;
      panel.innerHTML = `<svg viewBox="0 0 ${W} ${H}" class="ct-chart" role="img" aria-label="${K.esc(s.title)} tahmin ve gerçekleşen">
          <polygon points="${band}" fill="rgba(0,0,0,.08)"/>
          <polyline points="${line("point")}" fill="none" stroke="#2f7fc1" stroke-width="2" stroke-dasharray="5 3"/>
          <polyline points="${line("actual")}" fill="none" stroke="#1d1d1f" stroke-width="2"/>
          ${out}${ticks}
          <text x="${L}" y="${T + 4}">${K.NUM1.format(hi)}</text><text x="${L}" y="${H - B}">${K.NUM1.format(lo)}</text>
        </svg>
        <p id="fva-coverage"><strong>Geçmiş kapsama: ${K.num(ld.inside)}/${K.num(ld.n)} ay (%${K.NUM1.format(pct)}).</strong> Beklenen %${K.num(100 * doc.nominal_coverage)}. ${pct < 100 * doc.nominal_coverage - 5 ? "Bant gerçekte olandan dar; güven aralığını olduğundan güvenli göstermeyin." : pct > 100 * doc.nominal_coverage + 5 ? "Bant gerekenden geniş." : "Bant beklenen kapsamaya yakın."}</p>
        <p class="muted small">Model: ${K.esc(ld.model)} · ${K.esc(s.title)} · siyah gerçekleşen, mavi kesikli tahmin. ${K.esc(doc.note)}</p>`;
    };
    draw();
  }

  function renderTimesFM(brief, K) {
    const all = brief.timesfm_summary?.datasets || [];
    const datasets = all.filter(d => !d.excluded_reason);
    const withheld = all.filter(d => d.excluded_reason).map(d => `<p class="note" style="margin-top:14px">${K.esc(d.excluded_reason)}</p>`).join("");
    const tabs = $("#tfm-tabs"), panel = $("#tfm-panel");
    if (!datasets.length || !panel) return;
    let activeIdx = 0;

    const draw = idx => {
      activeIdx = idx;
      const ds = datasets[idx];
      const bt = ds.backtest_summary || {};
      const fc = ds.forecast_12m || {};
      const hist = ds.recent_history || [];
      const isVal = ds.city_id === "valencia_south";
      const fmtVal = v => v == null ? "—" : (Math.abs(v) < 1 ? v.toLocaleString("tr-TR", { maximumFractionDigits: 4 }) : K.NUM1.format(v));

      const allVals = [
        ...hist.map(h => h.value),
        ...(fc.point || []),
        ...(fc.q10 || []),
        ...(fc.q90 || []),
      ].filter(v => typeof v === "number" && isFinite(v));
      const minV = 0;
      const maxV = Math.max(0.01, Math.max(...allVals) * 1.15);

      const W = 720, H = 270, L = 54, R = 18, T = 20, B = 28;
      const totalN = hist.length + (fc.dates?.length || 0);
      const X = i => L + (W - L - R) * i / Math.max(1, totalN - 1);
      const Y = v => T + (H - T - B) * (1 - (v - minV) / (maxV - minV));

      const histPts = hist.map((h, i) => `${X(i).toFixed(1)},${Y(h.value).toFixed(1)}`).join(" ");
      const xNow = X(hist.length - 1);
      const yNow = Y(hist[hist.length - 1]?.value || 0);
      const fcPts = [`${xNow.toFixed(1)},${yNow.toFixed(1)}`, ...(fc.point || []).map((v, i) => `${X(hist.length + i).toFixed(1)},${Y(v).toFixed(1)}`)].join(" ");

      let bandPoly = "";
      if (fc.q10?.length === fc.point?.length && fc.q90?.length === fc.point?.length) {
        const up = fc.q90.map((v, i) => `${X(hist.length + i).toFixed(1)},${Y(v).toFixed(1)}`);
        const dn = fc.q10.map((v, i) => `${X(hist.length + i).toFixed(1)},${Y(v).toFixed(1)}`).reverse();
        bandPoly = `<polygon points="${[...up, ...dn].join(" ")}" fill="rgba(0,102,204,.16)"/>`;
      }

      const gridSteps = [0, 0.25, 0.5, 0.75, 1].map(f => minV + (maxV - minV) * f);
      const gridLines = gridSteps.map(v => `<line x1="${L}" x2="${W - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="rgba(0,0,0,.07)"/><text x="${L - 6}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">${fmtVal(v)}</text>`).join("");

      const pkIdx = fc.dates?.indexOf(fc.peak_month);
      const peakDot = pkIdx >= 0 ? `<circle cx="${X(hist.length + pkIdx).toFixed(1)}" cy="${Y(fc.peak_value).toFixed(1)}" r="4.5" fill="#0066cc"/><text x="${X(hist.length + pkIdx).toFixed(1)}" y="${(Y(fc.peak_value) - 8).toFixed(1)}" text-anchor="middle" fill="#0066cc">Pik ${K.esc(fc.peak_month)}</text>` : "";

      const modelNames = {
        "timesfm_2.5+xreg": "TimesFM 2.5 + ERA5 (Yağış/ET0)",
        "timesfm_2.5": "TimesFM 2.5 (Tek değişkenli)",
        "climatology": "Klimatoloji (takvim ayı ort.)",
        "holt_winters_damped": "Damped Holt-Winters",
        "seasonal_naive": "Mevsimsel naif",
        "persistence_seasonal": "Mevsimsel kalıcılık",
      };
      const rows = (bt.comparison_rows || []).slice().sort((a, b) => (a.mae ?? 1e9) - (b.mae ?? 1e9));
      const bestMae = rows[0]?.mae;

      const jucar = isVal ? brief.jucar_reservoirs : null;
      const jucarHtml = jucar ? `
        <div style="margin-top:18px;padding-top:16px;border-top:1px solid var(--line)">
          <p class="eyebrow" style="margin-bottom:4px">CHJ Júcar Gözlenen Baraj Bülteni · ${K.esc(jucar.date)} (${K.num(jucar.reservoir_count)} baraj)</p>
          <p class="small muted">Toplam hacim <strong>${K.NUM1.format(jucar.total_volume_hm3)} / ${K.NUM1.format(jucar.total_capacity_hm3)} hm³</strong> (havza doluluğu <strong>%${K.NUM1.format(jucar.basin_fill_pct)}</strong>). En düşük doluluklu 5 baraj izleme listesi:</p>
          <div class="jucar-grid">${jucar.lowest_reservoirs.map(r => `<div class="jucar-item"><b>%${K.NUM1.format(r.fill_pct)}</b><span>${K.esc(r.name)} (${K.NUM1.format(r.volume_hm3)}/${K.NUM1.format(r.capacity_hm3)} hm³)</span></div>`).join("")}</div>
          <p class="muted small" style="margin-top:8px">${K.esc(jucar.note)}</p>
        </div>` : "";

      panel.innerHTML = `
        <div class="tfm-grid">
          <div>
            <p class="eyebrow" style="margin-bottom:4px">${K.esc(ds.label)} · ${K.num(ds.history_count)} aylık geçmiş (${K.esc((ds.history_period || []).join(" – "))})</p>
            <h3 style="margin:0 0 6px;font-size:22px">${K.esc(ds.model)} (${K.esc(ds.model_version)})</h3>
            <p class="muted small" style="margin-bottom:12px">Hedef: GloFAS aylık ortalama nehir akışı benzetimi (${K.esc(ds.units)}) · Kovaryatlar: ERA5 aylık yağış ve FAO ET0 · ${ds.timesfm_ran ? "model gerçekten çalıştırıldı (CPU)" : "model çalıştırılmadı"}.</p>
            <svg class="tfm-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="TimesFM 2.5 12 aylık akış projeksiyonu (sınanmamış ufuk)">
              ${gridLines}
              <rect x="${xNow.toFixed(1)}" y="${T}" width="${(W - R - xNow).toFixed(1)}" height="${H - T - B}" fill="rgba(0,102,204,.06)"/>
              ${bandPoly}
              <polyline points="${histPts}" fill="none" stroke="#1d1d1f" stroke-width="2" stroke-linejoin="round"/>
              <polyline points="${fcPts}" fill="none" stroke="#0066cc" stroke-width="2.6" stroke-linejoin="round"/>
              ${peakDot}
              <circle cx="${xNow.toFixed(1)}" cy="${yNow.toFixed(1)}" r="4" fill="#1d1d1f"/>
              <text x="${L}" y="${H - 8}">${K.esc(hist[0]?.month || "")}</text>
              <text x="${(xNow - 8).toFixed(1)}" y="${H - 8}" text-anchor="end">Son ay (${K.esc(hist[hist.length - 1]?.month || "")})</text>
              <text x="${W - R}" y="${H - 8}" text-anchor="end">${K.esc(fc.dates?.[fc.dates.length - 1] || "")}</text>
            </svg>
          </div>
          <div>
            <div class="tfm-kpis">
              <div><b style="color:#0066cc">${fmtVal(fc.peak_value)} ${K.esc(ds.units)}</b><span>Öngörülen pik akış (${K.esc(fc.peak_month)})</span></div>
              <div><b>${fmtVal(fc.low_value)} ${K.esc(ds.units)}</b><span>Öngörülen düşük akış (${K.esc(fc.low_month)})</span></div>
              <div><b style="color:${bt.beats_best_baseline ? "#1f7a3a" : "#1d1d1f"}">${fmtVal(bt.xreg_mae)}</b><span>TimesFM 2.5+xreg MAE (${K.num(bt.origins)} başlangıç)</span></div>
              <div><b style="color:${bt.beats_best_baseline ? "#1d1d1f" : "#1f7a3a"}">${fmtVal(bt.best_baseline_mae)}</b><span>En iyi basit yöntem MAE (${K.esc(modelNames[bt.best_baseline_model] || bt.best_baseline_model || "—")})</span></div>
            </div>
            <p class="small" style="margin:0 0 8px"><strong>${bt.beats_best_baseline ? "3 aylık sınamada TimesFM 2.5+xreg basit yöntemleri geçti." : `3 aylık sınamada ${K.esc(modelNames[bt.best_baseline_model] || bt.best_baseline_model)} daha iyi; TimesFM 2.5+xreg ikinci.`}</strong> Grafikteki 12 aylık projeksiyon ayrı bir ufuktur ve sınanmadı.</p>
            <table class="tfm-table">
              <thead><tr><th>Model (36 ay holdout · 3 ay ufuk)</th><th>MAE (${K.esc(ds.units)})</th><th>sMAPE</th></tr></thead>
              <tbody>${rows.map(r => `<tr class="${r.mae === bestMae ? "winner" : ""}"><td>${K.esc(modelNames[r.model] || r.model)}</td><td>${fmtVal(r.mae)}</td><td>${r.smape_pct != null ? "%" + K.NUM1.format(r.smape_pct) : "—"}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
        ${jucarHtml}
        <p class="muted small" style="margin:14px 0 0">${K.esc(brief.timesfm_summary.scientific_note)}</p>${withheld}`;

      tabs.innerHTML = datasets.map((item, i) =>
        `<button type="button" role="radio" aria-checked="${i === activeIdx}" data-i="${i}">${K.esc(item.label.split("·")[0].trim())} <small>${item.backtest_summary.beats_best_baseline ? "3 ay sınamada en düşük MAE" : "basit yöntem daha iyi"}</small></button>`
      ).join("");
      tabs.onclick = e => { const b = e.target.closest("button"); if (b) draw(Number(b.dataset.i)); };
    };
    draw(0);
  }

  function renderBarcelonaTrend(bcn, K) {
    const panel = $("#bcn-trend-panel");
    if (!panel || !bcn) return;
    const yrs = bcn.yearly || [];
    const maxDays = Math.max(1, ...yrs.map(y => y.days_ge_34_3));
    const W = 720, H = 240, L = 36, R = 16, T = 20, B = 32;
    const bw = (W - L - R) / Math.max(1, yrs.length);
    const Y = v => T + (H - T - B) * (1 - v / (maxDays + 1));
    const bars = yrs.map((y, i) => {
      const x = L + i * bw + 3;
      const w = Math.max(6, bw - 6);
      const y34 = Y(y.days_ge_34_3), h34 = (H - B) - y34;
      const y36 = Y(y.days_ge_36_3), h36 = (H - B) - y36;
      const showYr = i % 2 === 0 || i === yrs.length - 1;
      return `<g><rect x="${x.toFixed(1)}" y="${y34.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(1, h34).toFixed(1)}" rx="3" fill="#e67e22"><title>${y.year}: ${y.days_ge_34_3} gün ≥34,3 °C · ${y.days_ge_36_3} gün ≥36,3 °C · maks ${K.NUM1.format(y.max_c)} °C</title></rect>
        ${y.days_ge_36_3 > 0 ? `<rect x="${x.toFixed(1)}" y="${y36.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(1, h36).toFixed(1)}" rx="3" fill="#c9302c"/>` : ""}
        ${y.days_ge_34_3 > 0 ? `<text x="${(x + w / 2).toFixed(1)}" y="${(y34 - 4).toFixed(1)}" text-anchor="middle">${y.days_ge_34_3}</text>` : ""}
        ${showYr ? `<text x="${(x + w / 2).toFixed(1)}" y="${H - 10}" text-anchor="middle">${y.year.slice(2)}</text>` : ""}</g>`;
    }).join("");

    panel.innerHTML = `
      <div class="tfm-grid">
        <div>
          <p class="eyebrow" style="margin-bottom:4px">${K.esc(bcn.station)} · ${K.num(bcn.record_count)} gözlenen gün (${K.esc((bcn.period || []).join(" – "))})</p>
          <h3 style="margin:0 0 8px;font-size:21px">Yıllık yoğun sıcak gün sayısı (≥34,3 °C turuncu · ≥36,3 °C kırmızı)</h3>
          <svg class="tfm-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Barcelona 18 yıllık aşırı sıcak gün grafiği">
            <line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" stroke="rgba(0,0,0,.15)"/>
            ${bars}
          </svg>
        </div>
        <div>
          <div class="tfm-kpis">
            <div><b>${K.NUM1.format(bcn.avg_days_ge_34_3_first_5y)} gün/yıl</b><span>İlk 5 yıl ort. (≥34,3 °C)</span></div>
            <div><b style="color:#c9302c">${K.NUM1.format(bcn.avg_days_ge_34_3_last_5y)} gün/yıl</b><span>Son 5 yıl ort.${bcn.peak_days_year ? ` (yalnız ${K.esc(bcn.peak_days_year)} yılında ${K.num(bcn.peak_days)} gün)` : ""}</span></div>
            <div><b>${K.NUM1.format(bcn.peak_observed_c)} °C</b><span>Gözlenen en yüksek (${K.esc(bcn.peak_observed_date)})</span></div>
            <div><b style="color:#1f7a3a" id="bcn-ongoru-gain">…</b><span>5 dk · 5 yeni noktayla ek erişim (resmî ağ)</span></div>
          </div>
          <p class="small"><strong>Afet öncesi hazırlık sonucu:</strong> Belediyenin resmî serinleme merkezi kaydı<span id="bcn-official-count"></span> ve Landsat 9 uydu LST/NDVI öncelik ızgarası üzerinde 5 birimlik bütçeyle yeni nokta adayları sıralanır.</p>
          <p class="muted small">Yıllar arası oynama büyük; bu 18 yıl tek başına kesin bir artış eğilimini kanıtlamaz. ${K.esc(bcn.note)}</p>
          <p style="margin-top:10px"><a class="btn-sm primary" href="panel.html?city=barcelona_ciutat_vella&amp;case=registry&amp;budget=5&amp;threshold=5#sicak">Barcelona resmî serinleme ve ısı haritasını aç →</a></p>
        </div>
      </div>`;
    K.getJSON("barcelona_ciutat_vella/scenarios/heat/registry/plans.json").then(doc => {
      const p5 = (doc.plans || []).find(p => p.threshold_min === 5 && p.budget_units === 5);
      const el = $("#bcn-ongoru-gain");
      if (p5 && el) el.textContent = `+${K.num(p5.gain_pop_est)}`;
    }).catch(() => {});
    K.getJSON("barcelona_ciutat_vella/scenarios/heat/registry/results.json").then(doc => {
      const n = doc.counts?.official;
      const el = $("#bcn-official-count");
      if (n && el) el.textContent = ` (${K.num(n)} merkez)`;
    }).catch(() => {});
  }

  function renderCityPrepCards(cards, K) {
    const box = $("#prep-cards");
    if (!box) return;
    box.innerHTML = cards.map(c => `
      <article class="prep-card">
        <div>
          <span class="badge ready">${K.esc(c.forecast_signal?.badge || "Hazır")}</span>
          <h3 style="margin:8px 0 4px;font-size:20px">${K.esc(c.name)}</h3>
          <p class="muted small" style="margin:0">${K.esc((c.primary_hazards || []).join(" · "))}</p>
        </div>
        <div class="prep-sig">
          <strong>Öngörü / Risk Sinyali</strong>
          ${K.esc(c.forecast_signal?.headline || "")}
          ${c.forecast_signal?.evidence ? `<div class="muted small" style="margin-top:4px">${K.esc(c.forecast_signal.evidence)}</div>` : ""}
        </div>
        <div>
          <p class="small" style="font-weight:600;margin:0 0 6px">Afet Öncesi Öncelikli Hazırlık Adımları:</p>
          <ul>${(c.preparedness_actions || []).map(a => `<li>${K.esc(a)}</li>`).join("")}</ul>
        </div>
        <div class="prep-opt"><strong>Opsiyon (Afet Anı):</strong> ${K.esc(c.crisis_option || "")}</div>
        <div class="prep-foot">
          <a class="btn-sm primary" href="${K.esc(c.studio_link || "plan.html")}">Hazırlık Stüdyosu →</a>
          <a class="btn-sm" href="${K.esc(c.city_link || "sehirler.html")}">Harita &amp; 3B</a>
        </div>
      </article>`).join("");
  }

  function renderMitigationProof(proof, K) {
    const box = $("#proof-panel");
    if (!box || !proof) return;
    const maxLoss = Math.max(1, proof.baseline_loss_2x || 0);
    const rows = [
      ["1× Taşkın · Önlemsiz", proof.baseline_loss_1x, "#c9302c"],
      ["1× Taşkın · Kuzey Geçidi korunmuş varsayımı", proof.mitigated_bridge_loss_1x, "#1f7a3a"],
      ["2× Aşırı Taşkın · Önlemsiz", proof.baseline_loss_2x, "#c9302c"],
      ["2× Aşırı Taşkın · Yalnız köprü korunmuş varsayımı", proof.mitigated_bridge_only_loss_2x, "#d98a1c"],
      ["2× Aşırı Taşkın · Köprü + hastane korunmuş varsayımı", proof.mitigated_bridge_plus_hospital_loss_2x, "#1f7a3a"],
    ];
    box.innerHTML = `
      <p class="eyebrow" style="margin-bottom:4px">${K.esc(proof.headline)}</p>
      <p class="muted" style="margin-top:0">${K.esc(proof.summary)}</p>
      <div class="proof-bars">${rows.map(([lbl, val, col]) => `
        <div class="proof-row">
          <span>${K.esc(lbl)}</span>
          <div class="track"><div class="fill" style="width:${(100 * val / maxLoss).toFixed(1)}%;background:${col}"></div></div>
          <b style="color:${val === 0 ? "#1f7a3a" : col}">${K.num(val)} kayıp</b>
        </div>`).join("")}</div>
      <div class="studio-actions" style="margin-top:18px">
        <a class="btn-sm primary" href="plan.html?city=atlasova&mode=prep">Atlasova'da (sentetik) 1× / 2× stres testini aç →</a>
        <a class="btn-sm" href="atlasova.html">Atlasova rehberi</a>
      </div>`;
  }
})();

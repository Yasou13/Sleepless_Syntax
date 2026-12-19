/* Cape Town forecast-driven phased drought action trigger card.
 * Strictly data-driven: all thresholds, fill percentages, trigger months, and
 * action packages are read dynamically from cape_town/drought_triggers.json.
 * Never rendered if drought_triggers.json is missing or on any other city.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.CapeTownTriggers = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;",
  }[c]));

  const isNum = v => typeof v === "number" && Number.isFinite(v);
  const fmtInt = v => (isNum(v) ? Math.round(v).toLocaleString("tr-TR") : "—");
  const fmtDec = (v, d = 1) => (isNum(v) ? v.toLocaleString("tr-TR", {
    minimumFractionDigits: d, maximumFractionDigits: d,
  }) : "—");
  const fmtPct = v => (isNum(v) ? `%${fmtDec(v, 1)}` : "—");

  function isValidTriggerDoc(doc) {
    return Boolean(
      doc && typeof doc === "object"
      && doc.observed_status && doc.forecast_summary
      && Array.isArray(doc.trigger_tiers) && doc.trigger_tiers.length > 0
      && Array.isArray(doc.monthly_timeline) && doc.monthly_timeline.length > 0
    );
  }

  function renderCapeTownTriggerCard(doc) {
    if (!isValidTriggerDoc(doc)) return "";
    const obs = doc.observed_status;
    const fc = doc.forecast_summary;
    const obsKind = esc(obs.kind || "OBSERVED");
    const fcKind = esc(fc.kind || "MODEL_ESTIMATE");
    const scKind = esc(doc.kind || "SCENARIO");

    const tierRows = doc.trigger_tiers.map(t => {
      const actions = Array.isArray(t.action_package)
        ? `<ul class="tight">${t.action_package.map(a => `<li>${esc(a)}</li>`).join("")}</ul>`
        : "—";
      const ptFirst = t.level === 0 ? "Rutin" : (t.point_first_trigger_month ? esc(t.point_first_trigger_month) : "Ufukta geçilmedi");
      const q10First = t.level === 0 ? "Rutin" : (t.q10_first_trigger_month ? esc(t.q10_first_trigger_month) : "Ufukta geçilmedi");
      return `<tr>
        <td><strong>${esc(t.label)}</strong><div class="small muted">${esc(t.rule_text)}</div></td>
        <td>${ptFirst}</td>
        <td>${q10First}</td>
        <td>${actions}</td>
      </tr>`;
    }).join("");

    const monthRows = doc.monthly_timeline.map(m => `<tr>
      <td><strong>${esc(m.month)}</strong></td>
      <td class="num">${fmtPct(m.point_fill_pct)}</td>
      <td>${esc(m.point_tier_label)}</td>
      <td class="num">${fmtPct(m.lo_10_fill_pct)}</td>
      <td>${esc(m.q10_tier_label)}</td>
    </tr>`).join("");

    const limitations = Array.isArray(doc.limitations) ? doc.limitations : [];

    return `<section class="ct-trigger-card" aria-label="Öngörüye Dayalı Kademeli Eylem Tetikleyicisi">
      <div class="b6-header">
        <div>
          <h3>Öngörüye Dayalı Kademeli Eylem Tetikleyicisi</h3>
          <p class="small muted">${esc(doc.city_name || doc.city_id)} · ${fmtInt(obs.month_count)} aylık gözlem (${esc(obs.period)}) + ${fmtInt(fc.horizon_months)} aylık öngörü (${esc(fc.model)}).</p>
        </div>
        <div class="b6-badges">
          <span class="badge observed">${obsKind}</span>
          <span class="badge model">${fcKind}</span>
          <span class="badge scenario">${scKind}</span>
        </div>
      </div>

      ${doc.disclaimer ? `<p class="warn small">${esc(doc.disclaimer)}</p>` : ""}

      <div class="b6-metrics-grid">
        <div class="b6-metric">
          <span class="small muted">Son gözlem (${obsKind})</span>
          <strong>${fmtPct(obs.latest_fill_pct)}</strong>
          <span class="small muted">${esc(obs.latest_month)} · ${esc(obs.current_tier_label)}</span>
        </div>
        <div class="b6-metric">
          <span class="small muted">12 ay nokta en düşük (${fcKind})</span>
          <strong>${fmtPct(fc.point_min_fill_pct)}</strong>
          <span class="small muted">${esc(fc.point_min_month)} · ${esc(fc.peak_point_tier_label)}</span>
        </div>
        <div class="b6-metric">
          <span class="small muted">12 ay kötümser q10 (${fcKind})</span>
          <strong>${fmtPct(fc.q10_min_fill_pct)}</strong>
          <span class="small muted">${esc(fc.q10_min_month)} · ${esc(fc.peak_q10_tier_label)}</span>
        </div>
        <div class="b6-metric">
          <span class="small muted">Tarihsel en düşük (${obsKind})</span>
          <strong>${fmtPct(obs.historical_min_fill_pct)}</strong>
          <span class="small muted">${esc(obs.historical_min_month)} · ${fmtInt(obs.historical_months_below_30_pct)} ay kritik seviye</span>
        </div>
      </div>

      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Kademe / Eşik (${scKind})</th>
              <th>Nokta ilk tetikleme</th>
              <th>Kötümser q10 ilk tetikleme</th>
              <th>Önerilen su dağıtım eylem paketi</th>
            </tr>
          </thead>
          <tbody>${tierRows}</tbody>
        </table>
      </div>

      <details class="b6-limits">
        <summary>12 aylık öngörü ve tetikleyici takvimi (${esc(fc.horizon_start)} – ${esc(fc.horizon_end)})</summary>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Ay</th>
                <th class="num">Nokta tahmini (${fcKind})</th>
                <th>Nokta seviyesi (${scKind})</th>
                <th class="num">Alt band q10 (${fcKind})</th>
                <th>Kötümser seviye (${scKind})</th>
              </tr>
            </thead>
            <tbody>${monthRows}</tbody>
          </table>
        </div>
      </details>

      ${limitations.length ? `<details class="b6-limits"><summary>Sınırlamalar (${obsKind} / ${fcKind} / ${scKind})</summary><ul class="b6-list">${limitations.map(l => `<li>${esc(l)}</li>`).join("")}</ul></details>` : ""}
    </section>`;
  }

  function renderCapeTownDroughtPanel(seriesDoc, triggerDoc) {
    const name = esc(seriesDoc?.name || "Cape Town · Big-6 Baraj Sistemi");
    const period = esc(seriesDoc?.period || "");
    const months = isNum(seriesDoc?.month_count) ? fmtInt(seriesDoc.month_count) : "—";
    const cap = isNum(seriesDoc?.active_capacity_hm3) ? `${fmtDec(seriesDoc.active_capacity_hm3, 1)} hm³` : "—";
    const summary = seriesDoc?.evidence_summary ? `<p class="small">${esc(seriesDoc.evidence_summary)}</p>` : "";
    const triggerHtml = isValidTriggerDoc(triggerDoc) ? renderCapeTownTriggerCard(triggerDoc) : "";
    return `<h2>${name} · kuraklık ve su güvenliği</h2>
      <p class="small muted">Gözlem dönemi: ${period} (${months} ay) · Aktif kapasite: ${cap} · <a href="ongoru.html#ct-drought-section">← Öngörü &amp; Hazırlık sayfasına dön</a></p>
      ${summary}
      ${triggerHtml}`;
  }

  return {
    isValidTriggerDoc,
    renderCapeTownTriggerCard,
    renderCapeTownDroughtPanel,
  };
});

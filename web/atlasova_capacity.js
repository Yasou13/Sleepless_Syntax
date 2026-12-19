/* Atlasova SYNTHETIC defined-capacity & bottleneck analysis card.
 * Strictly data-driven: all numbers, facility names, capacities, and notes are
 * read dynamically from web/public/data/atlasova/capacity_analysis.json.
 * Only rendered for cities that explicitly export `capacity_analysis` (Atlasova SYNTHETIC).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.AtlasovaCapacity = api;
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
  const fmtPct = (v, d = 1) => (isNum(v) ? `%${fmtDec(v * 100, d)}` : "—");
  const fmtSigned = v => (isNum(v) ? `${v > 0 ? "+" : ""}${fmtInt(v)}` : "—");

  function isValidCapacityDoc(doc, serviceKey) {
    return Boolean(
      doc && typeof doc === "object"
      && doc.services && typeof doc.services === "object"
      && doc.services[serviceKey] && doc.services[serviceKey].baseline
      && Array.isArray(doc.services[serviceKey].baseline.scales)
      && doc.services[serviceKey].baseline.scales.length > 0
    );
  }

  function renderAtlasovaCapacityCard(doc, serviceKey) {
    if (!isValidCapacityDoc(doc, serviceKey)) return "";
    const svc = doc.services[serviceKey];
    const base = svc.baseline;
    const plan = svc.plan || null;
    const cmpRows = Array.isArray(svc.comparison_vs_baseline) ? svc.comparison_vs_baseline : [];
    const kindLabel = esc(doc.kind || "SYNTHETIC");

    const rowsHtml = base.scales.map(sc => {
      const cmp = cmpRows.find(r => r.scale_multiplier === sc.scale_multiplier);
      const capCell = isNum(sc.total_defined_capacity)
        ? (cmp && isNum(cmp.plan_total_capacity)
          ? `${fmtInt(sc.total_defined_capacity)} → ${fmtInt(cmp.plan_total_capacity)}`
          : fmtInt(sc.total_defined_capacity))
        : "Sınırsız";
      const planServedCell = cmp
        ? `${fmtInt(cmp.plan_served_pop_est)} <span class="small muted">(${fmtSigned(cmp.served_gain_pop_est)})</span>`
        : "—";
      const planOverflowCell = cmp ? fmtInt(cmp.plan_overflow_pop_est) : "—";
      return `<tr>
        <td><strong>${esc(sc.label)}</strong></td>
        <td class="num">${capCell}</td>
        <td class="num">${fmtInt(sc.served_pop_est)} <span class="small muted">(${fmtPct(sc.served_coverage_all_core, 1)})</span></td>
        <td class="num">${fmtInt(sc.overflow_pop_est)}</td>
        <td class="num">${planServedCell}</td>
        <td class="num">${planOverflowCell}</td>
      </tr>`;
    }).join("");

    // Show per-facility load table at defined 100% capacity (from plan if available, else baseline)
    const targetEval = plan || base;
    const defScale = targetEval.scales.find(s => s.scale_multiplier === 1.0) || targetEval.scales[0];
    const facRows = Array.isArray(defScale?.facilities) ? defScale.facilities : [];
    const facHtml = facRows.length
      ? `<div class="atl-cap-facs">
          <div class="b6-subhead"><span class="badge SYNTHETIC">${kindLabel}</span> Tesis bazlı tanımlı kapasite ve talep yükü (${esc(defScale.label)}${plan ? " · plan sonrası" : ""})</div>
          <ol class="b6-list">${facRows.map(f => `<li><strong>${esc(f.name || f.facility_id)}</strong>${f.is_added_candidate ? ' <span class="badge scenario">Plan adayı</span>' : ""}: kapasite ${fmtInt(f.effective_capacity)} kişi · atanan ${fmtInt(f.assigned_pop_est)} kişi · aşım ${fmtInt(f.overflow_pop_est)} kişi${isNum(f.utilization_ratio) ? ` (${fmtDec(f.utilization_ratio, 2)}×)` : ""}</li>`).join("")}</ol>
        </div>`
      : "";

    const note = doc.capacity_definition_note || "";
    const limitations = Array.isArray(doc.limitations) ? doc.limitations : [];

    return `<section class="atl-capacity-card" data-service="${esc(serviceKey)}" aria-label="Atlasova Tanımlı Kapasite Analizi">
      <div class="b6-header">
        <div>
          <h3>Tanımlı Kapasite ve Yığılma Analizi · ${esc(svc.label || serviceKey)}</h3>
          <p class="small muted">Atlasova sentetik şehir modelinde tanımlı tesis kapasiteleriyle en yakın tesis ataması.</p>
        </div>
        <div class="b6-badges">
          <span class="badge SYNTHETIC">${kindLabel}</span>
        </div>
      </div>

      ${note ? `<p class="warn small">${esc(note)}</p>` : ""}

      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Kapasite ölçeği</th>
              <th class="num">Toplam kapasite (başl. → plan)</th>
              <th class="num">Başlangıç karşılanan</th>
              <th class="num">Başlangıç aşım</th>
              <th class="num">Plan sonrası karşılanan</th>
              <th class="num">Plan sonrası aşım</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>

      ${facHtml}
      ${limitations.length ? `<details class="b6-limits"><summary>Sınırlamalar (${kindLabel})</summary><ul class="b6-list">${limitations.map(l => `<li>${esc(l)}</li>`).join("")}</ul></details>` : ""}
    </section>`;
  }

  return {
    isValidCapacityDoc,
    renderAtlasovaCapacityCard,
  };
});

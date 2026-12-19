/* Atlasova SYNTHETIC Compound Hazard (Multi-Crisis) Stress Test card.
 * Strictly data-driven: all numbers, overflow figures, scenario names, and facility
 * names are read dynamically from web/public/data/atlasova/compound_hazard.json.
 * Only rendered for cities that explicitly export `compound_hazard` (Atlasova SYNTHETIC).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.AtlasovaCompound = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;",
  }[c]));

  const isNum = v => typeof v === "number" && Number.isFinite(v);
  const fmtInt = v => (isNum(v) ? Math.round(v).toLocaleString("tr-TR") : "—");
  const fmtDec = (v, d = 2) => (isNum(v) ? v.toLocaleString("tr-TR", {
    minimumFractionDigits: d, maximumFractionDigits: d,
  }) : "—");
  const fmtSigned = v => (isNum(v) ? `${v > 0 ? "+" : ""}${fmtInt(v)}` : "—");

  function isValidCompoundDoc(doc) {
    return Boolean(
      doc && typeof doc === "object"
      && Array.isArray(doc.scenarios)
      && doc.scenarios.length > 0
      && doc.scenarios.every(sc => sc && typeof sc === "object" && sc.result && sc.result.compound_hazard)
    );
  }

  function _singleAndPenalty(sc) {
    const res = sc.result || {};
    if (sc.group === "flood_plus_hospital_capacity") {
      return {
        single: res.single_hazard_uncapacitated || {},
        compound: res.compound_hazard || {},
        penalty: res.compound_penalty_vs_single_uncapacitated || {},
        basePenalty: res.compound_penalty_vs_baseline_capacity || null,
      };
    }
    return {
      single: res.single_hazard || {},
      compound: res.compound_hazard || {},
      penalty: res.compound_penalty || {},
      basePenalty: null,
    };
  }

  function renderScenarioDetails(sc) {
    const res = sc.result || {};
    const comp = res.compound_hazard || {};
    const parts = [];
    if (sc.summary_note) {
      parts.push(`<p class="small">${esc(sc.summary_note)}</p>`);
    }
    if (Array.isArray(sc.disabled_facility_names) && sc.disabled_facility_names.length) {
      parts.push(`<p class="small muted">Devre dışı tesisler (senaryo varsayımı): ${sc.disabled_facility_names.map(esc).join(", ")}</p>`);
    }
    if (res.range && isNum(res.range.accessible_pop_min) && isNum(res.range.accessible_pop_max)) {
      parts.push(`<p class="small muted">${fmtInt(res.realizations)} tekrar aralığı · erişim: ${fmtInt(res.range.accessible_pop_min)} – ${fmtInt(res.range.accessible_pop_max)} kişi · kapalı segment: ${fmtInt(res.range.closed_segments_min)} – ${fmtInt(res.range.closed_segments_max)}</p>`);
    }
    if (sc.sensitivity_road_only && sc.sensitivity_road_only.compound_hazard) {
      const ro = sc.sensitivity_road_only;
      parts.push(`<p class="small muted">${esc(ro.label || "Yalnız yol kesintisi")}: erişim ${fmtInt(ro.compound_hazard.accessible_pop_est)} kişi (ek kayıp ${fmtSigned(-(ro.compound_penalty?.additional_access_loss_pop_est || 0))}), aşım ${fmtInt(ro.compound_hazard.overflow_pop_est)} kişi.</p>`);
    }
    if (res.post_repair_capacity_stress && res.post_repair_capacity_stress.snapshot) {
      const pr = res.post_repair_capacity_stress;
      const snap = pr.snapshot;
      parts.push(`<p class="small"><strong>Onarım planı sonrası kapasite stresi</strong> (${(pr.reopened_segment_ids || []).map(id => `<code>${esc(id)}</code>`).join(", ")}): ağ erişimi ${fmtSigned(pr.accessible_gain_pop_est)} kişi artarak ${fmtInt(snap.accessible_pop_est)} kişiye çıkar; ancak tanımlı kapasitede karşılanan ${fmtInt(snap.served_pop_est)} kişide kalır ve kapasite aşımı ${fmtSigned(pr.overflow_surge_pop_est)} kişi artarak ${fmtInt(snap.overflow_pop_est)} kişiye yükselir.</p>`);
    }
    const bottlenecks = Array.isArray(comp.top_bottlenecks) ? comp.top_bottlenecks.slice(0, 3) : [];
    if (bottlenecks.length) {
      const items = bottlenecks.map(f =>
        `<li><strong>${esc(f.name || f.facility_id)}</strong>: kapasite ${fmtInt(f.effective_capacity)} · atanan ${fmtInt(f.assigned_pop_est)} · aşım ${fmtInt(f.overflow_pop_est)}${isNum(f.utilization_ratio) ? ` (${fmtDec(f.utilization_ratio, 2)}×)` : ""}</li>`
      ).join("");
      parts.push(`<ul class="b6-list">${items}</ul>`);
    }
    return `<div class="atl-cmp-detail"><strong>${esc(sc.title || sc.scenario_id)}</strong>${parts.join("")}</div>`;
  }

  function renderAtlasovaCompoundCard(doc) {
    if (!isValidCompoundDoc(doc)) return "";
    const kindLabel = esc(doc.kind || "SYNTHETIC");
    const scKindLabel = esc(doc.scenario_kind || "SCENARIO");

    const rowsHtml = doc.scenarios.map(sc => {
      const { single, compound, penalty } = _singleAndPenalty(sc);
      const lossVal = isNum(penalty.additional_access_loss_pop_est) ? -penalty.additional_access_loss_pop_est : null;
      const accCell = `${fmtInt(single.accessible_pop_est)} → ${fmtInt(compound.accessible_pop_est)}`;
      const servedCell = `${fmtInt(single.served_pop_est)} → ${fmtInt(compound.served_pop_est)}`;
      return `<tr>
        <td><strong>${esc(sc.title || sc.scenario_id)}</strong><div class="small muted">${esc(sc.subtitle || "")}</div></td>
        <td class="num">${accCell}</td>
        <td class="num">${fmtSigned(lossVal)}</td>
        <td class="num">${servedCell}</td>
        <td class="num">${fmtInt(compound.overflow_pop_est)}</td>
        <td class="num">${fmtSigned(penalty.additional_total_unserved_pop_est)}</td>
      </tr>`;
    }).join("");

    const detailsHtml = doc.scenarios.map(renderScenarioDetails).join("");
    const limitations = Array.isArray(doc.limitations) ? doc.limitations : [];

    return `<section class="atl-compound-card" aria-label="Bileşik Afet Stres Testi (SYNTHETIC)">
      <div class="b6-header">
        <div>
          <h3>Bileşik Afet Stres Testi (${kindLabel})</h3>
          <p class="small muted">İki krizin aynı anda çakıştığı senaryolarda tekil afete göre ek erişim kaybı ve kapasite aşımı farkı (compound penalty).</p>
        </div>
        <div class="b6-badges">
          <span class="badge SYNTHETIC">${kindLabel}</span>
          <span class="badge scenario">${scKindLabel}</span>
        </div>
      </div>

      ${doc.disclaimer ? `<p class="warn small">${esc(doc.disclaimer)}</p>` : ""}

      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Bileşik senaryo</th>
              <th class="num">Erişim (tekil → bileşik)</th>
              <th class="num">Ek erişim kaybı</th>
              <th class="num">Karşılanan (tekil → bileşik)</th>
              <th class="num">Bileşik aşım</th>
              <th class="num">Ek karşılanmayan</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>

      <details class="b6-limits">
        <summary>Senaryo ayrıntıları ve tesis darboğazları (${kindLabel} · ${scKindLabel})</summary>
        ${detailsHtml}
        ${limitations.length ? `<ul class="b6-list">${limitations.map(l => `<li>${esc(l)}</li>`).join("")}</ul>` : ""}
      </details>
    </section>`;
  }

  return {
    isValidCompoundDoc,
    renderAtlasovaCompoundCard,
  };
});

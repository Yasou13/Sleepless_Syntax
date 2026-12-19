/* Barcelona B6 multi-date satellite stability card & persistent heat island map helpers.
 * Pure, data-driven rendering: all numbers, thresholds, dates, definitions, and limitations
 * are read dynamically from multidate_summary.json and multidate_composite.geojson.
 * Compatible with both browser (window.BarcelonaMultidate) and Node.js (module.exports).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.BarcelonaMultidate = api;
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

  function shortDate(iso) {
    if (typeof iso !== "string" || !iso.trim()) return "—";
    return iso.slice(0, 10);
  }

  function isValidSummary(summary) {
    return Boolean(
      summary && typeof summary === "object"
      && summary.scene_summary && typeof summary.scene_summary === "object"
      && summary.composite_summary && typeof summary.composite_summary === "object"
      && summary.stability && Array.isArray(summary.stability.by_setting)
    );
  }

  function formatPersistenceDefinition(def) {
    if (!def || typeof def !== "object") {
      return "Kalıcı ısı adası tanımı JSON metadatada bulunamadı.";
    }
    const parts = [];
    if (isNum(def.min_valid_scenes)) parts.push(`en az ${fmtInt(def.min_valid_scenes)} geçerli sahne`);
    if (isNum(def.persistence_ratio_threshold)) {
      parts.push(`geçerli sahnelerin en az ${fmtPct(def.persistence_ratio_threshold, 0)}'inde`);
    }
    if (isNum(def.high_priority_weight_threshold)) {
      parts.push(`ısı ağırlığı w ≥ ${fmtDec(def.high_priority_weight_threshold, 1)}`);
    }
    if (!parts.length) return "Kalıcı ısı adası tanımı JSON metadatada bulunamadı.";
    return `Tanım: ${parts.join(", ")}.`;
  }

  function renderSelectedSettingHtml(summary, thresholdMin, budgetUnits) {
    const settings = summary.stability.by_setting;
    const match = settings.find(
      s => Number(s.threshold_min) === Number(thresholdMin) && Number(s.budget_units) === Number(budgetUnits)
    );
    if (!match) {
      return `<div class="b6-setting-box b6-uncomputed">
        <div class="b6-subhead"><span class="badge scenario">SCENARIO</span> Seçili ayar (${esc(thresholdMin)} dk · bütçe ${esc(budgetUnits)})</div>
        <p class="small"><strong>Bu kombinasyon hesaplanmadı:</strong> <code>multidate_summary.json</code> içinde ${esc(thresholdMin)} dk ve bütçe ${esc(budgetUnits)} için çok tarihli kararlılık kaydı bulunmuyor.</p>
      </div>`;
    }

    const pj = match.pairwise_jaccard || {};
    const vc = match.vs_composite || {};
    const cs = match.composite_vs_single_20250815 || {};
    const disp = (match.access_gain_dispersion || {}).gain_pop_est || {};
    const refId = summary.preserved_single_date_reference?.scene_id || "tek sahne referansı";
    const sceneCount = match.scene_count;
    const exactRatio = isNum(vc.exact_match_count) && isNum(sceneCount) && sceneCount > 0
      ? `${fmtInt(vc.exact_match_count)}/${fmtInt(sceneCount)} sahne (${fmtPct(vc.exact_match_count / sceneCount, 1)})`
      : "—";

    const overlapCount = Array.isArray(cs.common_ids) ? cs.common_ids.length : null;
    const compLen = Array.isArray(cs.composite_chosen_ids) ? cs.composite_chosen_ids.length : null;
    const onlyComp = Array.isArray(cs.only_in_composite) ? cs.only_in_composite.length : 0;
    const onlyRef = Array.isArray(cs.only_in_single_20250815) ? cs.only_in_single_20250815.length : 0;
    const overlapDetail = isNum(overlapCount) && isNum(compLen)
      ? `${fmtInt(overlapCount)}/${fmtInt(compLen)} ortak aday${(onlyComp || onlyRef) ? ` (kompozitte +${onlyComp}, referansta +${onlyRef})` : " (birebir aynı küme)"}`
      : "—";

    const popRange = isNum(disp.min) && isNum(disp.max)
      ? (Math.abs(disp.max - disp.min) < 1e-6
        ? `${fmtDec(disp.composite_value, 1)} kişi (sabit)`
        : `${fmtDec(disp.min, 1)}–${fmtDec(disp.max, 1)} kişi (kompozit: ${fmtDec(disp.composite_value, 1)})`)
      : "—";

    const cands = Array.isArray(match.candidate_stability) ? match.candidate_stability : [];
    const candList = cands.length
      ? `<p class="small muted b6-cand-list">Aday seçilme sıklığı: ${cands.map(
        c => `${esc(c.name || c.facility_id)} (${fmtInt(c.selection_count)}/${fmtInt(c.total_scenes)})`
      ).join(" · ")}</p>`
      : "";

    return `<div class="b6-setting-box">
      <div class="b6-subhead"><span class="badge scenario">SCENARIO</span> Seçili ayar kararlılığı (${esc(thresholdMin)} dk · bütçe ${esc(budgetUnits)})</div>
      <div class="b6-metrics-grid">
        <div class="b6-metric">
          <span class="b6-label">Günler arası Jaccard (ort. / aralık)</span>
          <strong class="b6-val">${fmtDec(pj.mean, 3)} <span class="small muted">(${fmtDec(pj.min, 2)}–${fmtDec(pj.max, 2)})</span></strong>
        </div>
        <div class="b6-metric">
          <span class="b6-label">Kompozitle birebir eşleşme</span>
          <strong class="b6-val">${exactRatio}</strong>
        </div>
        <div class="b6-metric">
          <span class="b6-label">Tek sahne (${esc(refId)}) örtüşmesi</span>
          <strong class="b6-val">Jaccard ${fmtDec(cs.jaccard, 3)} · <span class="small">${overlapDetail}</span></strong>
        </div>
        <div class="b6-metric">
          <span class="b6-label">Günler arası ek erişim aralığı</span>
          <strong class="b6-val">${popRange}</strong>
        </div>
      </div>
      ${candList}
    </div>`;
  }

  function renderSensitivityNotesHtml(summary) {
    const settings = summary.stability.by_setting;
    const variable = settings.filter(s =>
      (isNum(s.unique_candidate_sets_count) && s.unique_candidate_sets_count > 1)
      || (isNum(s.pairwise_jaccard?.mean) && s.pairwise_jaccard.mean < 0.9999)
    );
    if (!variable.length) {
      return `<p class="small muted">Hesaplanan tüm ayarlarda (${fmtInt(settings.length)} kombinasyon) günler arası aday seçimi değişmedi (tüm çiftlerde Jaccard = 1,000).</p>`;
    }
    const items = variable.map(s => {
      const pj = s.pairwise_jaccard || {};
      const vc = s.vs_composite || {};
      const cands = Array.isArray(s.candidate_stability) ? s.candidate_stability : [];
      const shifting = cands.filter(c => isNum(c.selection_rate) && c.selection_rate > 0 && c.selection_rate < 1);
      const shiftText = shifting.length
        ? ` · değişen adaylar: ${shifting.map(c => `${esc(c.name || c.facility_id)} (${fmtInt(c.selection_count)}/${fmtInt(c.total_scenes)})`).join(", ")}`
        : "";
      return `<li><strong>${esc(s.threshold_min)} dk · bütçe ${esc(s.budget_units)}:</strong> ${fmtInt(s.unique_candidate_sets_count)} farklı aday kümesi · ort. Jaccard ${fmtDec(pj.mean, 3)} (min ${fmtDec(pj.min, 2)}) · kompozitle eşleşme ${fmtInt(vc.exact_match_count)}/${fmtInt(s.scene_count)}${shiftText}</li>`;
    }).join("");
    return `<div class="b6-sensitivity">
      <div class="b6-subhead"><span class="badge scenario">SCENARIO</span> Sahneye duyarlı ayarlar (düşük bütçe / değişken seçimler)</div>
      <ul class="b6-list">${items}</ul>
    </div>`;
  }

  function renderMultidateStabilityCard(summary, opts = {}) {
    if (!isValidSummary(summary)) return "";
    const ss = summary.scene_summary;
    const cs = summary.composite_summary;
    const lstStats = cs.lst_median_c_stats || {};
    const stdStats = cs.lst_std_c_stats || {};
    const iqrStats = cs.lst_iqr_c_stats || {};

    const validCellRatio = isNum(cs.valid_both_cells) && isNum(cs.total_cells) && cs.total_cells > 0
      ? cs.valid_both_cells / cs.total_cells
      : null;
    const persistentRatio = isNum(cs.persistent_heat_island_cells) && isNum(cs.valid_both_cells) && cs.valid_both_cells > 0
      ? cs.persistent_heat_island_cells / cs.valid_both_cells
      : null;

    const dateRange = Array.isArray(ss.eligible_date_range) && ss.eligible_date_range.length >= 2
      ? `${shortDate(ss.eligible_date_range[0])} – ${shortDate(ss.eligible_date_range[1])}`
      : (summary.datetime_range || "—");

    const statusLabel = esc(summary.status || "DEGRADED");
    const defText = formatPersistenceDefinition(summary.persistence_definition);
    const limitations = Array.isArray(summary.limitations) ? summary.limitations : [];

    const selectedHtml = renderSelectedSettingHtml(summary, opts.thresholdMin, opts.budgetUnits);
    const sensitivityHtml = renderSensitivityNotesHtml(summary);

    return `<section class="b6-multidate-card" aria-label="2025 Yaz Uydu Kararlılığı">
      <div class="b6-header">
        <div>
          <h3>2025 Yaz Uydu Kararlılığı (Çok Tarihli Landsat 8/9)</h3>
          <p class="small muted">Tarih aralığı: <strong>${esc(dateRange)}</strong> · Uydu gözlemleri <span class="badge observed">OBSERVED</span>, kalıcı ısı adası ve kararlılık <span class="badge scenario">SCENARIO</span>.</p>
        </div>
        <div class="b6-badges">
          <span class="badge degraded">${statusLabel}</span>
          <span class="badge observed">OBSERVED</span>
          <span class="badge scenario">SCENARIO</span>
        </div>
      </div>

      <div class="b6-metrics-grid">
        <div class="b6-metric">
          <span class="b6-label">İşlenen uygun sahne <span class="badge observed">OBSERVED</span></span>
          <strong class="b6-val">${fmtInt(ss.eligible_scene_count)} / ${fmtInt(ss.total_stac_items)}</strong>
          <span class="small muted">bulut elenen: ${fmtInt((ss.excluded_scene_cloud_count || 0) + (ss.excluded_local_cloud_count || 0))}</span>
        </div>
        <div class="b6-metric">
          <span class="b6-label">Çok tarihli LST medyanı <span class="badge observed">OBSERVED</span></span>
          <strong class="b6-val">${fmtDec(lstStats.median, 1)} °C</strong>
          <span class="small muted">aralık ${fmtDec(lstStats.min, 1)}–${fmtDec(lstStats.max, 1)} °C · std med. ${fmtDec(stdStats.median, 1)} °C · IQR ${fmtDec(iqrStats.median, 1)} °C</span>
        </div>
        <div class="b6-metric">
          <span class="b6-label">Geçerli 100 m hücre oranı <span class="badge observed">OBSERVED</span></span>
          <strong class="b6-val">${fmtPct(validCellRatio, 1)}</strong>
          <span class="small muted">${fmtInt(cs.valid_both_cells)} / ${fmtInt(cs.total_cells)} hücre</span>
        </div>
        <div class="b6-metric">
          <span class="b6-label">Kalıcı ısı adası hücresi <span class="badge scenario">SCENARIO</span></span>
          <strong class="b6-val">${fmtInt(cs.persistent_heat_island_cells)} hücre (${fmtPct(persistentRatio, 1)})</strong>
          <span class="small muted" title="${esc(defText)}">${esc(defText)}</span>
        </div>
      </div>

      ${selectedHtml}
      ${sensitivityHtml}

      <p class="b6-honesty-note small"><strong>Bilimsel sınır notu:</strong> Kararlılık, aday seçiminin uydu sahnesine duyarsızlığını gösterir; doğruluk, kesin ısı riski veya “doğru yerler” kanıtı değildir.</p>
      ${limitations.length ? `<details class="b6-limits"><summary>Sınırlamalar (${esc(statusLabel)})</summary><ul class="b6-list">${limitations.map(l => `<li>${esc(l)}</li>`).join("")}</ul></details>` : ""}
    </section>`;
  }

  function stylePersistentHeatFeature(feature) {
    const p = feature && feature.properties ? feature.properties : {};
    if (p.persistent_heat_island === true) {
      return { color: "#7f1d1d", weight: 0.9, fillColor: "#b91c1c", fillOpacity: 0.78 };
    }
    if (p.persistent_heat_island === false) {
      const r = isNum(p.high_priority_persistence_ratio) ? p.high_priority_persistence_ratio : 0;
      const fill = r >= 0.4 ? "#fb923c" : "#fde68a";
      return { color: "#475569", weight: 0.4, fillColor: fill, fillOpacity: 0.52 };
    }
    return { color: "#94a3b8", weight: 0.5, fillColor: "#cbd5e1", fillOpacity: 0.45 };
  }

  function describePersistentHeatFeature(p) {
    if (!p || typeof p !== "object") return "";
    const statusText = p.persistent_heat_island === true
      ? "Evet (kalıcı ısı adası)"
      : p.persistent_heat_island === false
        ? "Hayır"
        : "Bilinmiyor (yetersiz gözlem)";
    const persistRatio = isNum(p.high_priority_persistence_ratio)
      ? `${fmtPct(p.high_priority_persistence_ratio, 1)} (${fmtInt(p.high_priority_scene_count)}/${fmtInt(p.valid_scene_count)} sahne)`
      : "—";
    const obsText = isNum(p.valid_scene_count) && isNum(p.total_scene_count)
      ? `${fmtInt(p.valid_scene_count)} / ${fmtInt(p.total_scene_count)} sahne`
      : (isNum(p.valid_scene_count) ? `${fmtInt(p.valid_scene_count)} sahne` : "—");
    const lines = [
      `<strong>Hücre ${esc(p.cell_id || "—")}</strong>`,
      `Kalıcı ısı adası (SCENARIO): <strong>${esc(statusText)}</strong>`,
      `Yüksek öncelik sürekliliği (SCENARIO): ${persistRatio}`,
      `Çok tarihli LST medyanı (OBSERVED): ${isNum(p.lst_median_c) ? `${fmtDec(p.lst_median_c, 2)} °C` : "—"}`,
      `LST değişkenliği (OBSERVED): std ${isNum(p.lst_std_c) ? `${fmtDec(p.lst_std_c, 2)} °C` : "—"} · IQR ${isNum(p.lst_iqr_c) ? `${fmtDec(p.lst_iqr_c, 2)} °C` : "—"}`,
      `NDVI medyanı (OBSERVED): ${isNum(p.ndvi_median) ? fmtDec(p.ndvi_median, 3) : "—"}`,
      `Geçerli gözlem sayısı (OBSERVED): ${obsText}`,
    ];
    return lines.join("<br>");
  }

  return {
    isValidSummary,
    formatPersistenceDefinition,
    renderMultidateStabilityCard,
    stylePersistentHeatFeature,
    describePersistentHeatFeature,
  };
});

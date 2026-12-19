/* N-1 Single-Point-of-Failure (Critical Bottleneck) Stress Test card.
 * Strictly data-driven: all numbers, percentages, delays, and bridge/road names
 * are read dynamically from <city_id>/bottleneck_n1.json.
 * Only rendered for cities that explicitly export `bottleneck_n1` (Istanbul & Manisa).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.BottleneckN1 = api;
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

  function isValidBottleneckDoc(doc) {
    return Boolean(
      doc && typeof doc === "object"
      && Array.isArray(doc.top_bottlenecks)
      && doc.top_bottlenecks.length > 0
    );
  }

  function buildBottleneckGeoJSON(doc) {
    if (!isValidBottleneckDoc(doc)) return null;
    const features = [];
    for (const item of doc.top_bottlenecks) {
      const geom = item.geometry && item.geometry.type
        ? item.geometry
        : (isNum(item.lon) && isNum(item.lat)
          ? { type: "Point", coordinates: [item.lon, item.lat] }
          : null);
      if (!geom) continue;
      features.push({
        type: "Feature",
        properties: {
          intervention_id: item.segment_id,
          physical_segment_id: item.segment_id,
          name: item.name,
          highway: item.highway,
          status: "closed",
          layer: "bottleneck_n1",
          rank: item.rank,
        },
        geometry: geom,
      });
    }
    return { type: "FeatureCollection", features };
  }

  function _delayCell(item) {
    if (isNum(item.mean_detour_delay_s) && item.mean_detour_delay_s > 0) {
      const pmin = isNum(item.total_delay_person_min) ? ` <span class="small muted">(${fmtInt(item.total_delay_person_min)} kişi-dk)</span>` : "";
      return `+${fmtDec(item.mean_detour_delay_s, 1)} sn${pmin}`;
    }
    if (isNum(item.unreachable_pop_est) && item.unreachable_pop_est > 0) {
      return `<span class="small muted">Alternatif rota yok (${fmtInt(item.unreachable_pop_est)} kişi)</span>`;
    }
    return "—";
  }

  function renderBottleneckCard(doc) {
    if (!isValidBottleneckDoc(doc)) return "";
    const kindLabel = esc(doc.kind || "SCENARIO");
    const thr = isNum(doc.threshold_min) ? `${fmtInt(doc.threshold_min)} dk` : "—";
    const evalCount = isNum(doc.evaluated_segment_count) ? fmtInt(doc.evaluated_segment_count) : "—";

    const rowsHtml = doc.top_bottlenecks.map(item => {
      const locParts = [item.district, item.neighborhood].filter(Boolean).map(esc);
      const metaLine = [
        item.is_bridge ? '<span class="badge scenario">Köprü</span>' : "",
        esc(item.highway || ""),
        locParts.join(" · "),
      ].filter(Boolean).join(" · ");
      const lostCell = `${fmtInt(item.lost_access_pop_est)} <span class="small muted">(%${fmtDec(item.lost_access_pct, 2)})</span>`;
      return `<tr>
        <td class="num"><strong>#${fmtInt(item.rank)}</strong></td>
        <td>
          <button type="button" class="n1-focus-btn" data-n1-key="${esc(item.segment_id)}" data-n1-label="${esc(item.name || item.segment_id)}">${esc(item.name || item.segment_id)}</button>
          ${metaLine ? `<div class="small muted">${metaLine}</div>` : ""}
        </td>
        <td class="num">${lostCell}</td>
        <td class="num">${fmtInt(item.affected_node_count)}</td>
        <td class="num">${_delayCell(item)}</td>
      </tr>`;
    }).join("");

    const limitations = Array.isArray(doc.limitations) ? doc.limitations : [];

    return `<section class="n1-bottleneck-card" aria-label="En Kritik 5 Darboğaz (N-1 Stres Testi)">
      <div class="b6-header">
        <div>
          <h3>En Kritik 5 Darboğaz (N-1 Stres Testi)</h3>
          <p class="small muted">Hastane erişimi (${thr} sürüş · ana arter ve köprü ağı) · ${evalCount} aktif bağlantı tek tek devre dışı bırakılarak ölçüldü; tali mahalle sokakları dahil değildir. Haritada odaklamak için bağlantıya tıklayın.</p>
        </div>
        <div class="b6-badges">
          <span class="badge scenario">${kindLabel}</span>
        </div>
      </div>

      ${doc.disclaimer ? `<p class="warn small">${esc(doc.disclaimer)}</p>` : ""}

      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th class="num">Sıra</th>
              <th>Kritik bağlantı / köprü</th>
              <th class="num">Kaybedilen erişim (kişi / %)</th>
              <th class="num">Etkilenen düğüm</th>
              <th class="num">Alternatif rota gecikmesi</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>

      ${limitations.length ? `<details class="b6-limits"><summary>Sınırlamalar (${kindLabel})</summary><ul class="b6-list">${limitations.map(l => `<li>${esc(l)}</li>`).join("")}</ul></details>` : ""}
    </section>`;
  }

  return {
    isValidBottleneckDoc,
    buildBottleneckGeoJSON,
    renderBottleneckCard,
  };
});

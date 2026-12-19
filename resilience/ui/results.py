"""PlanResult v2 dashboard data and optional Streamlit rendering for Kişi 2."""

from resilience.evaluate import GAIN_LABEL, stage_comparison, validate_plan_result


_METHOD_LABELS = {"greedy": "Greedy", "random": "Random", "cheapest": "Cheapest", "exhaustive": "Exhaustive"}
_STATUS_LABELS = {"complete": "Tamamlandı", "timeout": "Süre sınırı", "skipped": "Atlandı"}
_STOP_LABELS = {
    "no_affordable_candidates": "Bütçeye uygun aday kalmadı",
    "no_positive_marginal_gain": "Pozitif ek kapsam kalmadı",
    "time_budget_exceeded": "Arama süresi aşıldı",
    "candidate_limit_exceeded": "Exhaustive aday sınırı aşıldı",
}
_WARNING_LABELS = {
    "Some facilities are treated as available by assumption.": "Bazı tesislerin kullanılabilirliği varsayılmıştır.",
    "Facilities with unknown availability are excluded.": "Durumu bilinmeyen tesisler kapsam dışında tutulmuştur.",
    "Facilities without a valid network node are excluded.": "Geçerli ağ bağlantısı olmayan tesisler kapsam dışında tutulmuştur.",
    "No active mapped facilities for the selected service.": "Seçili hizmet için aktif ve eşlenmiş tesis bulunamadı.",
    "Input provenance is unknown.": "Girdi kaynak türü bilinmiyor.",
    "Uncapacitated scenario: facility capacities and operational suitability are not modeled.":
        "Kapasitesiz (uncapacitated) senaryo. Tesis kapasitesi ve operasyonel uygunluk modellenmemiştir.",
    "Weighted population measures priority units; unweighted estimates report population separately.":
        "Ağırlıklı değerler öncelik birimidir. Tahmini kişi sayısı ayrıca gösterilir.",
    "Selected cooling candidates are hypothetically available in the optimized scenario.":
        "Seçilen serinleme merkezi adaylarının kullanılabilirliği senaryoda varsayılmıştır.",
    "Heat before/disrupted both represent existing-only access under the same walk network and priority weights.":
        "Isı senaryosunun ilk iki aşaması aynı yaya ağı ve ağırlıklarla mevcut merkezlere erişimi gösterir.",
    "Missing demand weights are unknown and excluded from weighted totals; unweighted population remains included.":
        "Ağırlığı bilinmeyen hücreler ağırlıklı toplamın dışında, kişi tahmininin içinde tutulmuştur.",
    "Greedy stopped at zero marginal gain; combined restorations can still improve access.":
        "Greedy sıfır ek kazanımda durdu. Birlikte restorasyon erişimi artırabilir.",
    "Greedy achieved less access than exhaustive search on the shared shortlist.":
        "Ortak aday listesinde Greedy, Exhaustive yönteminden daha az erişim sağladı.",
    "Greedy achieved less weighted coverage than exhaustive search on the shared shortlist.":
        "Ortak aday listesinde Greedy, Exhaustive yönteminden daha az ağırlıklı kapsam sağladı.",
    "A shared candidate shortlist was applied; excluded segments were not optimized.":
        "Tüm yöntemlerde ortak kısa aday listesi kullanıldı. Dışarıda kalan segmentler değerlendirilmedi.",
    "A shared shortlist by initial marginal weighted gain per cost was applied.":
        "Tüm yöntemlerde başlangıçtaki maliyet başına ağırlıklı kazanıma göre ortak kısa liste kullanıldı.",
    "Exhaustive search skipped because the shortlist exceeds 12 candidates.":
        "Kısa liste 12 adayı aştığı için Exhaustive atlandı.",
    "Candidates with missing walking snaps or unknown costs are excluded from every method.":
        "Yaya ağı bağlantısı veya maliyeti bilinmeyen adaylar bütün yöntemlerde kapsam dışında tutuldu.",
    "Heat forecast provenance is unknown.": "Isı girdisinin tahmin kaynağı bilinmiyor.",
    "Search time budget exceeded; timed-out results are incomplete and have no optimality guarantee.":
        "Arama süresi aşıldı. Süre sınırındaki sonuçlar kısmi çözümlerdir.",
    "Search time budget exceeded; timed-out results are incomplete.":
        "Arama süresi aşıldı. Süre sınırındaki sonuçlar eksiktir.",
    "Greedy achieved less access than the random baseline.": "Greedy, Random ortalamasından daha az erişim sağladı.",
    "Greedy achieved less access than the cheapest baseline.": "Greedy, Cheapest yönteminden daha az erişim sağladı.",
}


def _number(value, digits=0):
    if value is None or value == "N/A":
        return "—"
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def _percent(fraction):
    return None if fraction is None else fraction * 100


def _minutes(seconds):
    return None if seconds is None else seconds / 60


def _difference(after, before):
    return None if after is None or before is None else after - before


def _random_complete(row):
    if row is None or row.get("status") != "complete":
        return False
    completed = row.get("completed_runs")
    seeds = row.get("seeds")
    return isinstance(completed, int) and completed >= 10 and (seeds is None or completed == len(seeds))


def _random_mean(row, name):
    if not _random_complete(row):
        return None
    value = row.get(f"mean_{name}")
    return row.get(name) if value is None and row.get("aggregation") == "mean_of_10_seeds" else value


def _source_label(result):
    kinds = result["source_kinds"]
    description = "Sentetik gösterim" if "SYNTHETIC" in kinds else "Senaryo altında tahmin"
    source = ", ".join(kinds) if kinds else "Kaynak türü bilinmiyor"
    return f"{description} ({result['kind']}) · {source}"


def _is_heat(result):
    return result["service_type"] in {"cooling", "cooling_existing"}


def _card(result, key, label, value, unit, digits=0, *, note=None, display=None):
    if display is None:
        formatted = _number(value, digits)
        display = formatted if formatted == "—" else f"{formatted} {unit}"
    return {"key": key, "label": label, "value": value, "unit": unit, "display": display,
            "kind": result["kind"], "source_kinds": list(result["source_kinds"]),
            "context": _source_label(result), "note": note}


def build_kpi_cards(result):
    """Return Turkish KPI labels, raw values, formatted values and provenance."""
    before, disrupted, after = (result[name] for name in ("before", "disrupted", "after"))
    gain = after["accessible_pop_est"] - disrupted["accessible_pop_est"]
    heat = _is_heat(result)
    budget = result["budget_units"]
    spent = result["spent_units"]
    cards = [
        _card(result, "accessible_pop_est", "Erişebilen tahmini nüfus", after["accessible_pop_est"], "kişi"),
        _card(result, "access_loss", "Erişim kaybı", before["accessible_pop_est"] - disrupted["accessible_pop_est"], "kişi",
              note="Isı senaryosunda ilk iki aşama aynı mevcut merkez erişimini gösterir." if heat else None),
        _card(result, "gain_accessible_pop_est", GAIN_LABEL, gain, "kişi"),
        _card(result, "coverage_all_core", "Core AOI erişim oranı", _percent(after["coverage_all_core"]), "%", 1,
              note="Payda toplam core nüfusu, eşlenmemiş nüfus dahil."),
        _card(result, "spent_units", "Kullanılan bütçe", spent, "senaryo birimi",
              display=f"{_number(spent, 2)} / {_number(budget, 2)} birim"),
        _card(result, "unmapped_pop", "Eşlenmemiş tahmini nüfus", after["unmapped_pop"], "kişi"),
    ]

    random_row = next((row for row in result["comparisons"] if row["method"] == "random"), None)
    if heat:
        weighted_gain = _difference(after.get("weighted_accessible_pop_est"), disrupted.get("weighted_accessible_pop_est"))
        random_gain = _random_mean(random_row, "weighted_gain_accessible_pop_est")
        cards.extend([
            _card(result, "weighted_accessible_pop_est", "Erişebilen öncelik ağırlıklı nüfus", after.get("weighted_accessible_pop_est"), "öncelik birimi", 1),
            _card(result, "weighted_gain_accessible_pop_est", "Ek ağırlıklı erişim kazanımı", weighted_gain, "öncelik birimi", 1),
            _card(result, "weighted_coverage", "Ağırlıklı erişim oranı", _percent(after.get("weighted_coverage")), "%", 1,
                  note="Payda ağırlığı bilinen core nüfusun öncelik birimleridir."),
            _card(result, "random_gain_difference", "Random ortalamasına göre ağırlıklı kazanım farkı",
                  _difference(weighted_gain, random_gain), "öncelik birimi", 1),
        ])
    else:
        random_gain = _random_mean(random_row, "gain_accessible_pop_est")
        cards.append(_card(result, "random_gain_difference", "Random ortalamasına göre erişim kazanımı farkı",
                           _difference(gain, random_gain), "kişi", 1))
    return cards


def build_results_table(result):
    """Raw stage rows, with presentation labels and conversions for chart axes."""
    # Stage provenance may be inherited from the result-level tags.
    normalized = {**result, **{
        name: {**result[name], "source_kinds": result[name].get("source_kinds", result["source_kinds"])}
        for name in ("before", "disrupted", "after")
    }}
    labels = ("Mevcut merkezler", "Isı senaryosu (mevcut merkezler)", "Önerilen yerleşim") if _is_heat(result) else (
        "Afet öncesi", "Sel senaryosu", "Restorasyon sonrası")
    rows = []
    for row, name, label in zip(stage_comparison(normalized), ("before", "disrupted", "after"), labels):
        metrics = result[name]
        rows.append({**row, "stage_label": label, "coverage_pct": _percent(row["coverage_all_core"]),
                     "mapped_coverage_pct": _percent(row["coverage_mapped_only"]),
                     "weighted_accessible_pop_est": metrics.get("weighted_accessible_pop_est"),
                     "weighted_coverage_pct": _percent(row["weighted_coverage"]),
                     "mean_travel_time_min": _minutes(row["travel_time_reachable_s"]),
                     "median_travel_time_min": _minutes(row["median_travel_time_reachable_s"])})
    return rows


def build_baseline_comparison(result):
    """Keep every comparison row, including incomplete/skipped results."""
    rows = []
    for row in result["comparisons"]:
        method, status = row["method"], row["status"]
        random_seeds = row.get("seeds")
        completed = row.get("completed_runs")
        # For random, a partial set of trials is not a full-seed mean.
        show_metrics = status != "skipped" and (method != "random" or _random_complete(row))
        metric = row.get if show_metrics else lambda _: None
        status_label = "Eksik seed verisi" if method == "random" and status == "complete" and not show_metrics else _STATUS_LABELS.get(status, status)
        rows.append({
            "method": method, "method_label": _METHOD_LABELS.get(method, method),
            "status": status, "status_label": status_label,
            "stop_reason": row.get("stop_reason"), "kind": result["kind"], "source_kinds": list(result["source_kinds"]),
            "budget_units": result["budget_units"], "spent_units": metric("spent_units"),
            "accessible_pop_est": metric("accessible_pop_est"), "gain_accessible_pop_est": metric("gain_accessible_pop_est"),
            "min_gain_accessible_pop_est": metric("min_gain_accessible_pop_est"),
            "max_gain_accessible_pop_est": metric("max_gain_accessible_pop_est"),
            "weighted_accessible_pop_est": metric("weighted_accessible_pop_est"),
            "weighted_gain_accessible_pop_est": metric("weighted_gain_accessible_pop_est"),
            "min_weighted_gain_accessible_pop_est": metric("min_weighted_gain_accessible_pop_est"),
            "max_weighted_gain_accessible_pop_est": metric("max_weighted_gain_accessible_pop_est"),
            "coverage_gain_pp": metric("coverage_gain_pp"), "relative_gain_pct": metric("relative_gain_pct"),
            "runtime_s": row["runtime_s"], "chosen_ids": row.get("chosen_ids"),
            "completed_runs": completed, "requested_runs": len(random_seeds) if random_seeds is not None else None,
        })
    return rows


def build_results_view(result):
    """Validate the v2 result once and return a framework-independent view."""
    validate_plan_result(result)
    stages = build_results_table(result)
    return {
        "city_id": result["city_id"], "scenario_id": result["scenario_id"],
        "context": _source_label(result), "status": result.get("status"), "threshold_min": _minutes(result["threshold_s"]),
        "kind": result["kind"], "source_kinds": list(result["source_kinds"]), "capacity_model": result.get("capacity_model"),
        "real_data_status": result.get("real_data_status"), "chosen_ids": list(result["chosen_ids"]),
        "candidate_count": result.get("candidate_count"), "total_candidate_count": result.get("total_candidate_count"),
        "runtime_s": result["runtime_s"],
        "warnings": list(result["warnings"]), "kpi_cards": build_kpi_cards(result), "stages": stages,
        "comparisons": build_baseline_comparison(result), "is_heat": _is_heat(result),
        "coverage_chart": [{"Aşama": row["stage_label"], "Erişim (%)": row["coverage_pct"]}
                           for row in stages if row["coverage_pct"] is not None],
        "travel_time_chart": [{"Aşama": row["stage_label"], "Ortalama süre (dk)": row["mean_travel_time_min"]}
                              for row in stages if row["mean_travel_time_min"] is not None],
    }


def _stage_display(rows, heat):
    display = []
    for row in rows:
        record = {"Aşama": row["stage_label"], "Kaynak türleri": ", ".join(row["source_kinds"]) or "—",
                  "Toplam (kişi)": _number(row["total_pop"]),
                  "Erişebilen (kişi)": _number(row["accessible_pop_est"]),
                  "Erişemeyen eşlenmiş (kişi)": _number(row["inaccessible_mapped_pop_est"]),
                  "Eşlenmemiş (kişi)": _number(row["unmapped_pop"]),
                  "Core erişim (%)": _number(row["coverage_pct"], 1),
                  "Eşlenmiş erişim (%)": _number(row["mapped_coverage_pct"], 1),
                  "Ort. süre (dk)": _number(row["mean_travel_time_min"], 1),
                  "Medyan süre (dk)": _number(row["median_travel_time_min"], 1),
                  "Kullanılan bütçe": _number(row["spent_units"], 2)}
        if heat:
            record.update({"Ağırlıklı erişim (öncelik birimi)": _number(row["weighted_accessible_pop_est"], 1),
                           "Ağırlıklı erişim (%)": _number(row["weighted_coverage_pct"], 1)})
        display.append(record)
    return display


def _range(low, high):
    return "—" if low is None or high is None else f"{_number(low, 1)}–{_number(high, 1)}"


def _comparison_display(rows, heat):
    display = []
    for row in rows:
        trials = "—" if row["requested_runs"] is None else (
            f"{row['completed_runs'] if row['completed_runs'] is not None else '—'} / {row['requested_runs']}")
        record = {"Yöntem": row["method_label"], "Durum": row["status_label"], "Seed çalışması": trials,
                  "Durma nedeni": _STOP_LABELS.get(row["stop_reason"], row["stop_reason"] or "—"),
                  "Müdahaleler": "—" if row["chosen_ids"] is None else (", ".join(row["chosen_ids"]) or "Yok"),
                  "Bütçe sınırı": _number(row["budget_units"], 2), "Kullanılan bütçe": _number(row["spent_units"], 2),
                  "Ek erişim (tahmini kişi)": _number(row["gain_accessible_pop_est"], 1),
                  "Random kazanç aralığı (kişi)": _range(row["min_gain_accessible_pop_est"], row["max_gain_accessible_pop_est"]),
                  "Erişim artışı (yüzde puan)": _number(row["coverage_gain_pp"], 1),
                  "Göreli artış (%)": _number(row["relative_gain_pct"], 1), "Süre (sn)": _number(row["runtime_s"], 3)}
        if heat:
            record.update({"Ek ağırlıklı erişim (öncelik birimi)": _number(row["weighted_gain_accessible_pop_est"], 1),
                           "Random ağırlıklı kazanç aralığı": _range(row["min_weighted_gain_accessible_pop_est"],
                                                                    row["max_weighted_gain_accessible_pop_est"])})
        display.append(record)
    return display


def render_results(result, st=None):
    """Render into Streamlit or a compatible container and return view data.

    The optional st argument allows Person 2 to pass the app/container directly.
    Pure data helpers work without importing Streamlit.
    """
    if st is None:
        import streamlit as st
    try:
        view = build_results_view(result)
    except ValueError as exc:
        st.warning(f"Sonuç verisi eksik veya geçersiz. {exc}")
        return None

    st.caption(f"{view['city_id']} · {view['scenario_id']} · {view['context']} · Eşik {_number(view['threshold_min'], 1)} dk")
    if view["real_data_status"] == "NOT MET":
        st.warning("Gerçek şehir verisi kabul kriteri karşılanmadı.")
    if view["status"] == "timeout":
        st.warning("Arama süre sınırına ulaştı. Seçilen plan kısmi bir sonuçtur.")
    if view["capacity_model"] == "uncapacitated":
        st.caption("Kapasite kısıtsız (uncapacitated) model · Ağırlıklı değerler öncelik birimidir.")

    cards = view["kpi_cards"]
    for start in range(0, len(cards), 3):
        group = cards[start:start + 3]
        for column, card in zip(st.columns(len(group)), group):
            column.metric(card["label"], card["display"])
            column.caption(card["context"])
            if card["note"]:
                column.caption(card["note"])

    st.subheader("Aşama karşılaştırması")
    st.dataframe(_stage_display(view["stages"], view["is_heat"]), hide_index=True)
    if view["coverage_chart"]:
        st.bar_chart(view["coverage_chart"], x="Aşama", y="Erişim (%)", color="#2563EB", sort=False)
    if view["travel_time_chart"]:
        st.bar_chart(view["travel_time_chart"], x="Aşama", y="Ortalama süre (dk)", color="#0F766E", sort=False)

    st.subheader("Eşit bütçeli yöntem karşılaştırması")
    if view["candidate_count"] is not None and view["total_candidate_count"] is not None:
        st.caption(f"Ortak aday listesi · {view['candidate_count']} / {view['total_candidate_count']} aday")
    if view["comparisons"]:
        st.caption("Random satırı tamamlanan seed kümesinin ortalamasıdır. Eksik seed kümesinde ortalama gösterilmez.")
        st.dataframe(_comparison_display(view["comparisons"], view["is_heat"]), hide_index=True)
    else:
        st.caption("Yöntem kıyas verisi bulunmuyor.")
    st.caption("Seçilen müdahaleler · " + (", ".join(view["chosen_ids"]) if view["chosen_ids"] else "Yok"))
    st.caption(f"Toplam plan süresi · {_number(view['runtime_s'], 3)} sn")
    st.caption("— bilinmiyor veya hesaplanamadı.")
    for warning in view["warnings"]:
        st.warning(_WARNING_LABELS.get(warning, warning))
    return view

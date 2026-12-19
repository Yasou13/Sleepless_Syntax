"""Forecast-driven phased drought action trigger engine (Cape Town Big-6).

Maps observed reservoir fill levels (OBSERVED) and 12-month forecast trajectories
(MODEL_ESTIMATE: point forecast + q10 downside band) onto phased municipal water
distribution preparedness triggers (SCENARIO).

Disclaimer: This is a scenario-based decision-support trigger model; it does NOT
replace official municipal water restriction declarations.
"""

from __future__ import annotations

import math
from typing import Any

from resilience.schema import SCHEMA_VERSION

DEFAULT_TRIGGER_TIERS: tuple[dict[str, Any], ...] = (
    {
        "tier_id": "normal",
        "level": 0,
        "label": "Normal · Rutin İzleme",
        "min_fill_pct": 60.0,
        "max_fill_pct": 100.0,
        "rule_text": "Doluluk ≥ %60",
        "kind": "SCENARIO",
        "action_package": [
            "Haftalık baraj doluluk ve yağış gözlemi güncellemesi",
            "Su dağıtım noktası envanter ve vana bakım kontrolü",
        ],
    },
    {
        "tier_id": "watch",
        "level": 1,
        "label": "Seviye 1 · İzleme",
        "min_fill_pct": 45.0,
        "max_fill_pct": 60.0,
        "rule_text": "%45 ≤ Doluluk < %60",
        "kind": "SCENARIO",
        "action_package": [
            "Kamuoyu su tasarrufu bilgilendirmesi ve şebeke kayıp-kaçak taraması",
            "Mobil tanker ve geçici su dağıtım noktası hazırlık listesinin güncellenmesi",
        ],
    },
    {
        "tier_id": "early_warning",
        "level": 2,
        "label": "Seviye 2 · Erken Uyarı",
        "min_fill_pct": 30.0,
        "max_fill_pct": 45.0,
        "rule_text": "%30 ≤ Doluluk < %45",
        "kind": "SCENARIO",
        "action_package": [
            "Kademeli su talep yönetimi ve belediye park/peyzaj sulama kısıtı hazırlığı",
            "Yüksek kırılganlıklı mahallelerde geçici su dağıtım noktalarının ön kurulumu",
            "Basınç yönetimi ve alternatif kaynak (yeraltı/desalinasyon) devreye alma planı",
        ],
    },
    {
        "tier_id": "critical_restriction",
        "level": 3,
        "label": "Seviye 3 · Kritik Kısıtlama",
        "min_fill_pct": 0.0,
        "max_fill_pct": 30.0,
        "rule_text": "Doluluk < %30",
        "kind": "SCENARIO",
        "action_package": [
            "Acil su kısıtlama senaryo paketinin devreye alınması (belediye kararı gerektirir)",
            "Hastane, bakımevi ve kritik tesisler için öncelikli su tahsisi",
            "Planlanan tüm geçici su dağıtım noktalarının tam kapasite açılması",
        ],
    },
)

TRIGGER_DISCLAIMER = (
    "SCENARIO: Gerçek belediye resmî kısıtlama kararı yerine geçmez; baraj doluluk gözlemleri "
    "(OBSERVED) ve öngörü eğrisi (MODEL_ESTIMATE) tanımlı eşiklerle eşleştirilerek kademeli "
    "ön hazırlık tetikleyicileri üretilmiştir."
)


def classify_fill_tier(fill_pct: float, tiers: tuple[dict[str, Any], ...] | list[dict[str, Any]] = DEFAULT_TRIGGER_TIERS) -> dict[str, Any]:
    """Classify a reservoir fill percentage into a phased trigger tier."""
    if isinstance(fill_pct, bool) or not isinstance(fill_pct, (int, float)) or not math.isfinite(fill_pct):
        raise ValueError(f"fill_pct must be a finite number, got {fill_pct!r}")
    val = float(fill_pct)
    # Ordered from highest level (most severe) to lowest, or check interval boundaries cleanly
    ordered = sorted(tiers, key=lambda t: int(t["level"]), reverse=True)
    for tier in ordered:
        hi = float(tier["max_fill_pct"])
        lo = float(tier["min_fill_pct"])
        if int(tier["level"]) == 0:
            if val >= lo:
                return tier
        else:
            if val < hi and val >= lo:
                return tier
    # Fallback for val < 0 -> most severe; val > 100 -> normal
    return ordered[0] if val < 0 else ordered[-1]


def evaluate_drought_triggers(
    series_doc: dict[str, Any],
    *,
    tiers: tuple[dict[str, Any], ...] | list[dict[str, Any]] = DEFAULT_TRIGGER_TIERS,
    timesfm_ran: bool | None = None,
) -> dict[str, Any]:
    """Evaluate observed status, 12-month forecast trigger timeline, and historical stress summary."""
    obs_series = list(series_doc.get("series") or [])
    if not obs_series:
        raise ValueError("series_doc must contain non-empty 'series'")

    fc = series_doc.get("forecast_12m") or {}
    dates = list(fc.get("dates") or [])
    point = [float(v) for v in (fc.get("point") or [])]
    lo_10 = [float(v) for v in (fc.get("lo_10") or [])]
    hi_90 = [float(v) for v in (fc.get("hi_90") or [])]
    if not dates or len(dates) != len(point):
        raise ValueError("forecast_12m dates and point lengths must match and be non-empty")
    if lo_10 and len(lo_10) != len(dates):
        raise ValueError("forecast_12m lo_10 length mismatch")

    latest_month = str(series_doc.get("latest_month") or obs_series[-1]["month"])
    latest_fill = float(series_doc.get("latest_fill_pct", obs_series[-1]["fill_pct"]))
    current_tier = classify_fill_tier(latest_fill, tiers)

    # Monthly 12-month forecast evaluation
    monthly_timeline: list[dict[str, Any]] = []
    first_point_by_tier: dict[str, str | None] = {t["tier_id"]: None for t in tiers}
    first_q10_by_tier: dict[str, str | None] = {t["tier_id"]: None for t in tiers}
    point_month_counts: dict[str, int] = {t["tier_id"]: 0 for t in tiers}
    q10_month_counts: dict[str, int] = {t["tier_id"]: 0 for t in tiers}

    for i, month in enumerate(dates):
        pt_val = point[i]
        q10_val = lo_10[i] if lo_10 else None
        q90_val = hi_90[i] if hi_90 else None
        pt_tier = classify_fill_tier(pt_val, tiers)
        q10_tier = classify_fill_tier(q10_val, tiers) if q10_val is not None else pt_tier

        # Record first month at which each tier level (or worse) is reached
        for t in tiers:
            tid = t["tier_id"]
            if int(pt_tier["level"]) >= int(t["level"]) and int(t["level"]) > 0:
                if first_point_by_tier[tid] is None:
                    first_point_by_tier[tid] = str(month)
            if int(q10_tier["level"]) >= int(t["level"]) and int(t["level"]) > 0:
                if first_q10_by_tier[tid] is None:
                    first_q10_by_tier[tid] = str(month)

        point_month_counts[pt_tier["tier_id"]] += 1
        q10_month_counts[q10_tier["tier_id"]] += 1

        monthly_timeline.append(
            {
                "month": str(month),
                "point_fill_pct": round(pt_val, 2),
                "lo_10_fill_pct": round(q10_val, 2) if q10_val is not None else None,
                "hi_90_fill_pct": round(q90_val, 2) if q90_val is not None else None,
                "forecast_kind": "MODEL_ESTIMATE",
                "point_tier_id": pt_tier["tier_id"],
                "point_tier_label": pt_tier["label"],
                "point_level": int(pt_tier["level"]),
                "q10_tier_id": q10_tier["tier_id"],
                "q10_tier_label": q10_tier["label"],
                "q10_level": int(q10_tier["level"]),
                "trigger_kind": "SCENARIO",
            }
        )

    # Peak severity across the 12-month horizon
    peak_pt_row = max(monthly_timeline, key=lambda r: (r["point_level"], -r["point_fill_pct"]))
    peak_q10_row = max(
        monthly_timeline,
        key=lambda r: (r["q10_level"], -(r["lo_10_fill_pct"] if r["lo_10_fill_pct"] is not None else r["point_fill_pct"])),
    )

    # Historical observed stress validation across the full 316-month record
    hist_min_row = min(obs_series, key=lambda r: float(r["fill_pct"]))
    hist_below_30 = sum(1 for r in obs_series if float(r["fill_pct"]) < 30.0)
    hist_below_45 = sum(1 for r in obs_series if float(r["fill_pct"]) < 45.0)

    tier_summary: list[dict[str, Any]] = []
    for t in sorted(tiers, key=lambda x: int(x["level"])):
        tid = t["tier_id"]
        tier_summary.append(
            {
                "tier_id": tid,
                "level": int(t["level"]),
                "label": t["label"],
                "min_fill_pct": float(t["min_fill_pct"]),
                "max_fill_pct": float(t["max_fill_pct"]),
                "rule_text": t["rule_text"],
                "kind": "SCENARIO",
                "point_first_trigger_month": first_point_by_tier[tid],
                "q10_first_trigger_month": first_q10_by_tier[tid],
                "point_months_in_tier": int(point_month_counts[tid]),
                "q10_months_in_tier": int(q10_month_counts[tid]),
                "action_package": list(t["action_package"]),
            }
        )

    fc_model = str(fc.get("model") or "unknown")
    return {
        "schema_version": SCHEMA_VERSION,
        "city_id": str(series_doc.get("city_id") or "cape_town"),
        "city_name": str(series_doc.get("name") or "Cape Town"),
        "kind": "SCENARIO",
        "source_kinds": ["MODEL_ESTIMATE", "OBSERVED", "SCENARIO"],
        "disclaimer": TRIGGER_DISCLAIMER,
        "observed_status": {
            "kind": "OBSERVED",
            "month_count": int(series_doc.get("month_count") or len(obs_series)),
            "period": str(series_doc.get("period") or f"{obs_series[0]['month']} – {obs_series[-1]['month']}"),
            "latest_month": latest_month,
            "latest_fill_pct": round(latest_fill, 2),
            "active_capacity_hm3": series_doc.get("active_capacity_hm3"),
            "current_tier_id": current_tier["tier_id"],
            "current_tier_label": current_tier["label"],
            "current_level": int(current_tier["level"]),
            "historical_min_month": str(hist_min_row["month"]),
            "historical_min_fill_pct": round(float(hist_min_row["fill_pct"]), 2),
            "historical_months_below_45_pct": int(hist_below_45),
            "historical_months_below_30_pct": int(hist_below_30),
        },
        "forecast_summary": {
            "kind": "MODEL_ESTIMATE",
            "model": fc_model,
            "timesfm_ran": timesfm_ran,
            "horizon_months": len(dates),
            "horizon_start": str(dates[0]),
            "horizon_end": str(dates[-1]),
            "point_min_fill_pct": round(min(point), 2),
            "point_min_month": str(dates[point.index(min(point))]),
            "q10_min_fill_pct": round(min(lo_10), 2) if lo_10 else None,
            "q10_min_month": str(dates[lo_10.index(min(lo_10))]) if lo_10 else None,
            "peak_point_tier_id": peak_pt_row["point_tier_id"],
            "peak_point_tier_label": peak_pt_row["point_tier_label"],
            "peak_point_month": peak_pt_row["month"],
            "peak_q10_tier_id": peak_q10_row["q10_tier_id"],
            "peak_q10_tier_label": peak_q10_row["q10_tier_label"],
            "peak_q10_month": peak_q10_row["month"],
            "backtest": series_doc.get("backtest"),
        },
        "trigger_tiers": tier_summary,
        "monthly_timeline": monthly_timeline,
    }

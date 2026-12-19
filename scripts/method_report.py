"""Build in-model method performance report (D3): reports/YONTEM_BASARI.md and web/public/data/method_report.json.

Reads every exported web/public/data/*/scenarios/*/*/plans.json (budget > 0) and
forecast backtests (Cape Town, València, Manisa, İstanbul, Atlasova) and computes
transparent in-model comparison metrics.

Mandatory disclaimer:
"Model içi kıyas: aynı varsayımlar altında yöntemler arası fark. Gerçek olayla dış doğrulama değildir."
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean, median
from typing import Any

from jsonschema import Draft202012Validator

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.schema import dumps_strict, read_json

ROOT = Path(__file__).resolve().parents[1]
WEB_DATA = ROOT / "web" / "public" / "data"
SCHEMA_PATH = ROOT / "web" / "schema" / "method_report.schema.json"
JSON_OUT = WEB_DATA / "method_report.json"
MD_OUT = ROOT / "reports" / "YONTEM_BASARI.md"

DISCLAIMER = "Model içi kıyas: aynı varsayımlar altında yöntemler arası fark. Gerçek olayla dış doğrulama değildir."
HAZARD_TR = {
    "flood": "Sel",
    "earthquake": "Deprem",
    "heat": "Sıcak hava",
    "drought": "Kuraklık / su",
    "greening": "Ağaçlandırma / gölgelik",
}


def _tr1(v: float | None, suffix: str = "") -> str:
    if v is None:
        return "—"
    return f"{v:.1f}".replace(".", ",") + suffix


def _tr2(v: float | None, suffix: str = "") -> str:
    if v is None:
        return "—"
    return f"{v:.2f}".replace(".", ",") + suffix


def _tr_pct(v: float | None) -> str:
    if v is None:
        return "—"
    return "%" + f"{v * 100:.1f}".replace(".", ",")


def build_optimization_rows() -> list[dict[str, Any]]:
    idx = read_json(WEB_DATA / "index.json")
    city_meta = {c["city_id"]: c for c in idx.get("cities", [])}
    grouped: dict[tuple[str, str], list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)

    for p in sorted(WEB_DATA.glob("*/scenarios/*/*/plans.json")):
        doc = read_json(p)
        cid = doc["city_id"]
        haz = doc["hazard"]
        for pl in doc.get("plans", []):
            if pl.get("budget_units", 0) <= 0:
                continue
            grouped[(cid, haz)].append((doc, pl))

    rows: list[dict[str, Any]] = []
    for (cid, haz), items in sorted(grouped.items()):
        cinfo = city_meta.get(cid, {"name": cid, "kind": "SCENARIO"})
        ge_rand = ge_cheap = beats_both = ex_count = timeouts = 0
        ratios: list[float] = []
        rec_pcts: list[float] = []
        gaps: list[float] = []
        uses_weighted = False

        for doc, pl in items:
            comps = {c["method"]: c for c in pl.get("comparisons", [])}
            if any(c.get("status") == "timeout" for c in comps.values()):
                timeouts += 1
            gc = comps.get("greedy") or {}
            rc = comps.get("random") or {}
            cc = comps.get("cheapest") or {}
            ec = comps.get("exhaustive") or {}

            use_w = (haz in {"heat", "drought", "greening"}
                     and gc.get("weighted_gain_accessible_pop_est") is not None
                     and pl.get("weighting") != "uniform")
            if use_w:
                uses_weighted = True
            key = "weighted_gain_accessible_pop_est" if use_w else "gain_accessible_pop_est"

            gv = gc.get(key)
            rv = rc.get(key)
            cv = cc.get(key)
            if gv is not None and rv is not None and gv >= rv - 1e-6:
                ge_rand += 1
            if gv is not None and cv is not None and gv >= cv - 1e-6:
                ge_cheap += 1
            if gv is not None and rv is not None and cv is not None and gv > rv + 1e-6 and gv > cv + 1e-6:
                beats_both += 1
            if gv is not None and rv is not None and rv > 1e-9:
                ratios.append(gv / rv)

            if haz in {"flood", "earthquake"}:
                loss = float(pl["before"]["accessible_pop_est"]) - float(pl["disrupted"]["accessible_pop_est"])
                pop_gain = gc.get("gain_accessible_pop_est")
                if loss > 1e-6 and pop_gain is not None:
                    rec_pcts.append(100.0 * pop_gain / loss)

            if ec.get("status") == "complete":
                ev = ec.get(key)
                if ev is not None and gv is not None:
                    ex_count += 1
                    gap = 0.0 if ev <= 1e-9 else max(0.0, (ev - gv) / ev * 100.0)
                    gaps.append(gap)

        rows.append({
            "city_id": cid,
            "city_name": cinfo["name"],
            "city_kind": cinfo["kind"],
            "hazard": haz,
            "hazard_label": HAZARD_TR.get(haz, haz),
            "rows": len(items),
            "objective": "weighted_priority_units" if uses_weighted else "accessible_pop_est",
            "greedy_ge_random": ge_rand,
            "greedy_ge_cheapest": ge_cheap,
            "greedy_beats_both": beats_both,
            "median_vs_random_x": round(median(ratios), 2) if ratios else None,
            "median_loss_recovered_pct": round(median(rec_pcts), 1) if rec_pcts else None,
            "exhaustive_rows": ex_count,
            "mean_exhaustive_gap_pct": round(fmean(gaps), 2) if gaps else None,
            "max_exhaustive_gap_pct": round(max(gaps), 2) if gaps else None,
            "timeout_rows": timeouts,
        })
    return rows


def _pick_best_backtest_row(bt_rows: list[dict[str, Any]], *, include_timesfm: bool) -> dict[str, Any] | None:
    filtered = [r for r in bt_rows if include_timesfm or r.get("model") != "timesfm"]
    if not filtered:
        return None
    return min(filtered, key=lambda r: float(r["mae"]))


def build_forecast_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    # 1. Cape Town standalone series backtests (36m & 108m drought holdout)
    ct_configs = [
        ("cape_town", "Cape Town · Big-6 baraj (36 ay)", ROOT / "reports" / "cape_town" / "series_forecast.json"),
        ("cape_town", "Cape Town · Big-6 baraj (108 ay · 2017–2018 krizi)", ROOT / "reports" / "cape_town" / "series_forecast_drought_holdout.json"),
    ]
    for cid, label, path in ct_configs:
        if not path.exists():
            continue
        doc = read_json(path)
        tfm_ran = bool(doc.get("timesfm_ran") is True)
        bt_rows = (doc.get("backtest") or {}).get("rows", [])
        best = _pick_best_backtest_row(bt_rows, include_timesfm=tfm_ran)
        if best:
            rows.append({
                "city_id": cid, "city_name": "Cape Town", "series": label, "kind": "OBSERVED",
                "best_model": best["model"], "mae": round(float(best["mae"]), 2),
                "smape_pct": round(float(best["smape_pct"]), 1),
                "hit_rate": best.get("hit_rate"), "false_alarm_ratio": best.get("false_alarm_ratio"),
                "origins": int(best["origins"]), "timesfm_ran": tfm_ran,
            })

    # 2. Exported cities drought backtests (València, Manisa, İstanbul, Atlasova)
    for cid, cname, kind in (
        ("valencia_south", "València güneyi", "MODEL_ESTIMATE"),
        ("manisa_center", "Manisa Merkez", "MODEL_ESTIMATE"),
        ("istanbul_kadikoy_uskudar", "İstanbul · Kadıköy–Üsküdar", "MODEL_ESTIMATE"),
        ("atlasova", "Atlasova prototipi · sentetik", "SYNTHETIC"),
    ):
        bt_path = WEB_DATA / cid / "scenarios" / "drought" / "drought_water" / "backtest.json"
        fc_path = WEB_DATA / cid / "scenarios" / "drought" / "drought_water" / "forecast.json"
        if not bt_path.exists():
            continue
        bt = read_json(bt_path)
        fc = read_json(fc_path) if fc_path.exists() else {}
        for ser_key, ser_label, fc_key in (
            ("reservoir", "Baraj doluluğu (%)", "fill_forecast"),
            ("rainfall", "Aylık yağış (mm)", "rainfall_forecast"),
        ):
            sub = bt.get(ser_key)
            if not sub or not sub.get("rows"):
                continue
            tfm_ran = bool((fc.get(fc_key) or {}).get("timesfm_ran") is True)
            best = _pick_best_backtest_row(sub["rows"], include_timesfm=tfm_ran)
            if best:
                rows.append({
                    "city_id": cid, "city_name": cname, "series": ser_label, "kind": kind,
                    "best_model": best["model"], "mae": round(float(best["mae"]), 2),
                    "smape_pct": round(float(best["smape_pct"]), 1),
                    "hit_rate": best.get("hit_rate"), "false_alarm_ratio": best.get("false_alarm_ratio"),
                    "origins": int(best["origins"]), "timesfm_ran": tfm_ran,
                })
    return rows


def totals_by_kind(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """B06: real-city scenario rows and synthetic rows are reported separately, and
    rows where greedy strictly beats both baselines are kept apart from ties."""
    out: dict[str, dict[str, int]] = {}
    for key, pick in (("real", lambda r: r["city_kind"] != "SYNTHETIC"), ("synthetic", lambda r: r["city_kind"] == "SYNTHETIC")):
        sel = [r for r in rows if pick(r)]
        n = sum(r["rows"] for r in sel)
        beats = sum(r["greedy_beats_both"] for r in sel)
        out[key] = {
            "rows": n,
            "greedy_ge_random": sum(r["greedy_ge_random"] for r in sel),
            "greedy_ge_cheapest": sum(r["greedy_ge_cheapest"] for r in sel),
            "greedy_strictly_beats_both": beats,
            "rows_with_a_tie_or_loss": n - beats,
            "timeout_rows": sum(r["timeout_rows"] for r in sel),
        }
    return out


def render_markdown(doc: dict[str, Any]) -> str:
    lines = [
        "# Yöntem Başarısı Raporu (Model İçi Kıyas)",
        "",
        f"> **Önemli not:** {doc['disclaimer']}",
        f"> Üretim zamanı: `{doc['generated_at']}` · Kaynak: `web/public/data/*/scenarios/*/*/plans.json` ve tahmin sınamaları.",
        "",
        "## 1. Optimizasyon Yöntemleri (Şehir × Tehlike, Bütçe > 0)",
        "",
        (f"Gerçek şehir senaryosu: **{doc['totals_by_kind']['real']['rows']}** satır; greedy iki alternatifi kesin geçiyor "
         f"**{doc['totals_by_kind']['real']['greedy_strictly_beats_both']}** satırda, kalan "
         f"{doc['totals_by_kind']['real']['rows_with_a_tie_or_loss']} satırda en az bir eşitlik var. "
         f"Sentetik: **{doc['totals_by_kind']['synthetic']['rows']}** satır; kesin üstünlük "
         f"**{doc['totals_by_kind']['synthetic']['greedy_strictly_beats_both']}**. İki grup toplanmaz."),
        "",
        "| Şehir | Tür | Tehlike | Satır | Amaç | Greedy ≥ Rastgele | Greedy ≥ En ucuz | İkisinden de iyi | Rastgeleye medyan kat | Kayıp geri kazanımı (medyan) | Tam arama (satır · maks fark) | Zaman aşımı |",
        "|---|---|---|---:|---|---:|---:|---:|---:|---:|---|---:|",
    ]
    for r in doc["optimization_rows"]:
        obj = "Ağırlıklı öncelik" if r["objective"] == "weighted_priority_units" else "Erişen nüfus"
        ex_txt = (
            f"{r['exhaustive_rows']} · %{_tr1(r['max_exhaustive_gap_pct'])}"
            if r["exhaustive_rows"] > 0 else "—"
        )
        lines.append(
            f"| {r['city_name']} | `{r['city_kind']}` | {r['hazard_label']} | {r['rows']} | {obj} | "
            f"{r['greedy_ge_random']}/{r['rows']} | {r['greedy_ge_cheapest']}/{r['rows']} | "
            f"{r['greedy_beats_both']}/{r['rows']} | {_tr2(r['median_vs_random_x'], '×')} | "
            f"{'—' if r['median_loss_recovered_pct'] is None else '%' + _tr1(r['median_loss_recovered_pct'])} | "
            f"{ex_txt} | {r['timeout_rows']} |"
        )
    lines += [
        "",
        "## 2. Tahmin Sınaması (Kayan Başlangıç · Geçmişte Tahmin)",
        "",
        "TimesFM satırı yalnızca gerçek koşu yapılmışsa (`timesfm_ran: true`) yer alır; bu raporda TimesFM çalıştırılmadığı için yalnız baseline modelleri listelenir.",
        "",
        "| Şehir | Seri | Tür | En iyi baseline | MAE | sMAPE | Alarm yakalama | Yanlış alarm | Başlangıç sayısı |",
        "|---|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for f in doc["forecast_rows"]:
        lines.append(
            f"| {f['city_name']} | {f['series']} | `{f['kind']}` | `{f['best_model']}` | "
            f"{_tr2(f['mae'])} | %{_tr1(f['smape_pct'])} | {_tr_pct(f['hit_rate'])} | "
            f"{_tr_pct(f['false_alarm_ratio'])} | {f['origins']} |"
        )
    lines += [
        "",
        "## 3. Yorum ve Sınırlar",
        "",
        f"- {doc['disclaimer']}",
        "- Ad-nötr eşitlik bozma (`sha256(id)`) ile aday kimliği isimlendirmesi `en ucuz önce` ve `greedy` sıralamasına sızmaz.",
        "- Ağırlıklı kapsama modüllerinde (`heat`, `drought`, `greening`) yöntemler optimize ettikleri ağırlıklı öncelik birimi (`weighted_gain_accessible_pop_est`) üzerinden kıyaslanır; ham nüfus sayısı ayrıca raporlanır.",
        "- Greedy optimum garantisi vermez; tam arama yalnız kısa liste ≤ 12 aday olduğunda çalışır.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    gen = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    opt_rows = build_optimization_rows()
    fc_rows = build_forecast_rows()
    source_kinds = sorted({r["city_kind"] for r in opt_rows} | {f["kind"] for f in fc_rows} | {"SCENARIO", "FORECAST"})
    doc = {
        "schema_version": "1",
        "generated_at": gen,
        "kind": "SCENARIO",
        "source_kinds": source_kinds,
        "provenance": {"generator": "scripts/method_report.py"},
        "disclaimer": DISCLAIMER,
        "optimization_rows": opt_rows,
        "totals_by_kind": totals_by_kind(opt_rows),
        "forecast_rows": fc_rows,
    }
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(doc)
    JSON_OUT.write_text(dumps_strict(doc, indent=None, separators=(",", ":"), sort_keys=True) + "\n",
                        encoding="utf-8", newline="\n")
    MD_OUT.write_text(render_markdown(doc), encoding="utf-8", newline="\n")
    print(f"[method_report] {len(opt_rows)} opt rows, {len(fc_rows)} forecast rows -> {JSON_OUT} & {MD_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""G02: forecast against what happened, month by month, with the past coverage of the 80% band.

Rolling origins over the last 36 months of each local series. For lead 1 and 3 months the best model
of the G01 table is run on data up to the origin only; its point value and 10-90% band are stored next
to the observed value of the target month. Coverage is the share of months whose observed value fell
inside the band. Writes web/public/data/forecast_vs_actual.json and reports/final/TAHMIN_GERCEKLESEN.md.

    python scripts/forecast_vs_actual.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from resilience.forecast import _clean_series, available_forecasters, lead_comparison  # noqa: E402
from resilience.schema import dumps_strict  # noqa: E402
from scripts.forecast_leads_report import SERIES, load  # noqa: E402

LEADS = (1, 3)
HOLDOUT = 36
NOMINAL = 0.8


def run(title: str, rows: list) -> dict:
    # Fill is a percentage (0-100) and rainfall cannot be negative; the published forecasts clip the same way.
    top = 100.0 if "%" in title else None
    clip = lambda x: max(0.0, x if top is None else min(top, x))  # noqa: E731
    models = {f.name: f for f in available_forecasters(False)}
    best = lead_comparison(rows, list(models.values()), leads=LEADS, holdout=HOLDOUT)["best_by_lead"]
    dates, values = _clean_series(rows)
    n = len(values)
    out = {"title": title, "leads": []}
    for lead in LEADS:
        model = models[best[str(lead)]]
        pts = []
        for origin in range(n - HOLDOUT, n - lead + 1):
            point, qs = model.predict(values[:origin], lead, "M", (0.1, 0.5, 0.9))
            t = origin + lead - 1
            lo, hi = clip(qs[0.1][-1]), clip(qs[0.9][-1])
            pts.append({"month": dates[t].isoformat()[:7], "actual": round(values[t], 2), "point": round(clip(point[-1]), 2),
                        "q10": round(lo, 2), "q90": round(hi, 2), "inside": lo <= values[t] <= hi})
        inside = sum(p["inside"] for p in pts)
        out["leads"].append({"lead_months": lead, "model": model.name, "n": len(pts), "inside": inside,
                             "coverage": round(inside / len(pts), 4) if pts else None, "points": pts})
    return out


def main() -> int:
    series = []
    for title, path, dcol, vcol in SERIES:
        if path.is_file():
            series.append(run(title, load(path, dcol, vcol)))
        else:
            series.append({"title": title, "leads": [], "missing": True})
    doc = {"schema_version": "forecast_vs_actual/v1", "kind": "MODEL_ESTIMATE", "holdout_months": HOLDOUT,
           "band": "10-90% (nominal 80%)", "nominal_coverage": NOMINAL,
           "note": "Model içi geçmiş sınaması: her ay için model yalnız o tarihe kadarki veriyi görür. Değerler yayınlanan tahminler gibi 0 (ve doluluk için 100) ile sınırlanır. Operasyonel uyarı doğrulaması değildir.",
           "series": series}
    (ROOT / "web/public/data/forecast_vs_actual.json").write_text(
        dumps_strict(doc, indent=None, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    lines = ["# Tahmin ve gerçekleşen (G02)", "", doc["note"], "",
             f"Kayan başlangıç, son {HOLDOUT} ay. Bant 10–90% (beklenen kapsama %80). Model her ufukta G01 tablosunun en iyisi.", "",
             "| Seri | Ufuk | Model | Ay sayısı | Bant içinde | Kapsama |", "|---|---:|---|---:|---:|---:|"]
    for s in series:
        if s.get("missing"):
            lines.append(f"| {s['title']} | — | — | — | — | seri yok |")
        for ld in s["leads"]:
            lines.append(f"| {s['title']} | {ld['lead_months']} ay | `{ld['model']}` | {ld['n']} | {ld['inside']} | "
                         f"%{100 * ld['coverage']:.1f} |".replace(".", ","))
    lines += ["", "Kapsama %80'in çok altındaysa bant dar (fazla güvenli), çok üstündeyse geniştir. "
              "Aylık tarih bazlı değerler `web/public/data/forecast_vs_actual.json` içinde; Öngörü sayfasında çizilir.", ""]
    (ROOT / "reports/final/TAHMIN_GERCEKLESEN.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[6:6 + 2 + 2 * len(series)]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

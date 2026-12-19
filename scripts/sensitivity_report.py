"""E09: low / central / high impact sensitivity from exported plans -> reports/final/DUYARLILIK.md.

Each variant changes road closures, speeds and facility availability as its scenario defines.
Reports how often each candidate is chosen across variants, the spread of results and the worst
remaining gap. No recomputation; values are read from plans.json.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "public" / "data"
OUT = ROOT / "reports" / "final" / "DUYARLILIK.md"
SETS = [
    ("València sel (CEMS düşük / merkez / yüksek)", "valencia_south/scenarios/flood",
     ["cems_emsr773_aoi03_gra_v2_low", "cems_emsr773_aoi03_gra_v2_medium", "cems_emsr773_aoi03_gra_v2_high"], 30.0, 10.0),
    ("Atlasova sel (çok iyi / orta / çok kötü · SENTETİK)", "atlasova/scenarios/flood",
     ["atlasova_a1_sel_cok_iyi", "atlasova_a1_sel_orta", "atlasova_a1_sel_cok_kotu"], 10.0, 4.0),
]


def sensitivity(base: str, variants: list[str], threshold: float, budget: float) -> dict:
    rows, freq = [], Counter()
    for v in variants:
        doc = json.loads((DATA / base / v / "plans.json").read_text(encoding="utf-8"))
        p = next(p for p in doc["plans"] if p["threshold_min"] == threshold and p["budget_units"] == budget)
        loss = p["before"]["accessible_pop_est"] - p["disrupted"]["accessible_pop_est"]
        gain = p["after"]["accessible_pop_est"] - p["disrupted"]["accessible_pop_est"]
        gap = p["before"]["accessible_pop_est"] - p["after"]["accessible_pop_est"]
        freq.update(p["chosen_ids"])
        rows.append({"variant": v, "loss": loss, "gain": gain, "remaining_gap_vs_normal": gap, "chosen": p["chosen_ids"]})
    return {"rows": rows, "selection_frequency": dict(freq.most_common()),
            "worst_remaining_gap": max(r["remaining_gap_vs_normal"] for r in rows),
            "gain_range": (min(r["gain"] for r in rows), max(r["gain"] for r in rows))}


def tr(v):
    return f"{v:,.0f}".replace(",", ".")


def main() -> int:
    lines = ["# Düşük / merkez / yüksek etki duyarlılığı (E09)", "",
             "Her varyant yol kapanması, hız düşüşü ve tesis çalışırlığını kendi senaryosuyla değiştirir. "
             "Aynı eşik ve bütçe. Senaryo tahminidir.", ""]
    for title, base, variants, thr, budget in SETS:
        res = sensitivity(base, variants, thr, budget)
        lines += [f"## {title} · {tr(thr)} dk · bütçe {tr(budget)}", "",
                  "| Varyant | Kayıp (kişi) | Ek erişim (kişi) | Normale göre kalan açık | Seçilen aday |", "|---|---:|---:|---:|---:|"]
        for r in res["rows"]:
            lines.append(f"| `{r['variant']}` | {tr(r['loss'])} | {tr(r['gain'])} | {tr(r['remaining_gap_vs_normal'])} | {len(r['chosen'])} |")
        top = ", ".join(f"`{k}` {v}/{len(variants)}" for k, v in list(res["selection_frequency"].items())[:5]) or "—"
        lines += ["", f"Seçilme sıklığı (ilk beş): {top}. Ek erişim aralığı {tr(res['gain_range'][0])}–{tr(res['gain_range'][1])} kişi; "
                  f"en kötü kalan açık {tr(res['worst_remaining_gap'])} kişi.", ""]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[sensitivity] -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

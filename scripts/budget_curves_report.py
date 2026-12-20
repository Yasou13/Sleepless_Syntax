"""E05/E06: write reports/final/BUTCE_EGRILERI.md from exported plans (no recomputation)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.action_plan import budget_benefit_curve, min_budget_for_target

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "public" / "data"
OUT = ROOT / "reports" / "final" / "BUTCE_EGRILERI.md"
CASES = [
    ("Barcelona · resmî kayıt · nüfus", "barcelona_ciutat_vella/scenarios/heat/registry/results.json", 5.0,
     {"weighting": "uniform", "basis": "official_registry"}, 1900.0),
    ("València · CEMS yüksek etki", "valencia_south/scenarios/flood/cems_emsr773_aoi03_gra_v2_high/plans.json", 30.0, {}, 300.0),
    ("Manisa · M6,5 Manisa Fayı", "manisa_center/scenarios/earthquake/manisa_m65_manisa_fayi/plans.json", 30.0, {}, 600.0),
]


def tr(v, nd=0):
    if v is None:
        return "—"
    return f"{v:,.{nd}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def main() -> int:
    lines = ["# Bütçe–fayda eğrileri (E05) ve hedefe ulaşan en düşük denenmiş bütçe (E06)", "",
             "Kaynak: dışa aktarılmış `plans.json` / `results.json`; yeniden hesap yok. Senaryo tahminidir, "
             "birim para değildir. Yalnız denenmiş bütçeler (ızgara) karşılaştırılır. Bütçeler arasında planlar iç içe olmayabilir; \"Eklenen\" önceki bütçede olmayan adayları sayar.", ""]
    for name, rel, thr, kw, target in CASES:
        plans = json.loads((DATA / rel).read_text(encoding="utf-8"))["plans"]
        curve = budget_benefit_curve(plans, thr, **kw)
        lines += [f"## {name} · {tr(thr)} dk", "", "| Bütçe | Harcanan | Kullanılmayan | Ek erişim (kişi) | Bu adımın katkısı | Eklenen |",
                  "|---:|---:|---:|---:|---:|---|"]
        for r in curve:
            lines.append(f"| {tr(r['budget_units'])} | {tr(r['spent_units'], 1)} | {tr(r['unspent_units'], 1)} | "
                         f"{tr(r['gain_pop_est'])} | {tr(r['marginal_gain_pop_est'])} | {len(r['added_ids'])} aday"
                         + (f" (birlikte: {', '.join(r['joint_step_groups'])})" if r['joint_step_groups'] else "") + " |")
        reach = min_budget_for_target(plans, thr, target, **kw)
        mb = reach["min_tried_budget"]
        lines += ["", f"Hedef +{tr(target)} kişi için en düşük denenmiş bütçe: öneri {tr(mb['greedy'])}, "
                  f"rastgele {tr(mb['random'])}, en ucuz önce {tr(mb['cheapest'])}. "
                  + ("Ulaşılamayan yöntem için tasarruf yüzdesi verilmez." if None in mb.values() else ""), ""]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[budget_curves] -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""E09: low / central / high effect sweep on road speed, closures and facility operability.

Atlasova flood, budget 4, threshold 10 min, live engine (plan_live_response). Three factors at three
levels each (27 runs):
  road speed  - stress multiplier on slowed roads: 1.0 / 1.5 / 2.0 (2.0 can turn a slow road into a closure)
  closures    - flood case: A1 çok iyi / orta / çok kötü
  facilities  - hospitals out of service: none / the case's own list / case list + the river-plain clinic
Reports how often each candidate is chosen, the distribution of the result and the worst remaining gap.
Other cities need their network package (docs/GERCEK_VERI_KOSUSU.md); then add them to CITIES.

    python scripts/parameter_sweep.py
"""
from __future__ import annotations

import itertools
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from resilience.server import plan_live_response  # noqa: E402

OUT = ROOT / "reports" / "final" / "PARAMETRE_TARAMASI.md"
BUDGET, THRESHOLD = 4, 10
SPEED = (("düşük", 1.0), ("merkezi", 1.5), ("yüksek", 2.0))
CLOSURE = (("düşük", "atlasova_a1_sel_cok_iyi"), ("merkezi", "atlasova_a1_sel_orta"), ("yüksek", "atlasova_a1_sel_cok_kotu"))
FACILITY = ("düşük", "merkezi", "yüksek")
EXTRA_OUT = "ATL-H003"


def case_disabled(case_id: str) -> list[str]:
    plans = json.loads((ROOT / f"web/public/data/atlasova/scenarios/flood/{case_id}/plans.json").read_text(encoding="utf-8"))
    return list(plans["plans"][0].get("disabled_facility_ids") or [])


def run() -> list[dict]:
    rows = []
    for (sl, mult), (cl, case), fl in itertools.product(SPEED, CLOSURE, FACILITY):
        own = case_disabled(case)
        disabled = [] if fl == "düşük" else own if fl == "merkezi" else sorted(set(own) | {EXTRA_OUT})
        body = {"city_id": "atlasova", "hazard": "flood", "scenario_id": case, "budget": BUDGET,
                "threshold_min": THRESHOLD, "stress_multiplier": mult, "disabled_facility_ids": disabled}
        resp = plan_live_response(body)
        if resp.status_code != 200:
            raise SystemExit(f"{body}: {resp.body!r}")
        r = json.loads(resp.body)
        rows.append({"speed": sl, "closure": cl, "facility": fl, "steps": [s["intervention_id"] for s in r["steps"]],
                     "gain": r["gain_pop_est"], "before": r["before_accessible_pop_est"],
                     "after": r["after_accessible_pop_est"], "gap": r["before_accessible_pop_est"] - r["after_accessible_pop_est"]})
    return rows


def fmt(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")


def main() -> int:
    rows = run()
    n = len(rows)
    freq = Counter(i for r in rows for i in r["steps"])
    gains = sorted(r["gain"] for r in rows)
    worst = max(rows, key=lambda r: r["gap"])
    lines = ["# Parametre taraması (E09)", "",
             f"Atlasova sel, bütçe {BUDGET} birim, eşik {THRESHOLD} dk, canlı motor. Üç etken × üç düzey = {n} koşu. "
             "Sentetik eğitim şehri; sayılar senaryoda erişen tahmini nüfustur, kurtarılan kişi değildir.", "",
             "| Etken | Düşük | Merkezi | Yüksek |", "|---|---|---|---|",
             "| Yol hızı (yavaş yol stres çarpanı) | 1,0× | 1,5× | 2,0× |",
             "| Kapanma (sel vakası) | A1 çok iyi | A1 orta | A1 çok kötü |",
             f"| Tesis çalışırlığı (kapalı hastane) | hiçbiri | vakanın kendi listesi | vaka listesi + {EXTRA_OUT} |", "",
             "## Aday seçilme sıklığı", "", "| Aday | Seçildiği koşu | Oran |", "|---|---:|---:|"]
    lines += [f"| `{k}` | {v}/{n} | %{100 * v / n:.0f} |" for k, v in freq.most_common()]
    lines += ["", f"Hiç onarım seçilmeyen koşu: {sum(1 for r in rows if not r['steps'])}/{n}.", "",
              "## Sonuç dağılımı (ek erişim, kişi)", "",
              f"En düşük {fmt(gains[0])} · medyan {fmt(statistics.median(gains))} · en yüksek {fmt(gains[-1])}.", "",
              "## Okuma", "",
              f"Onarım seçilen her koşuda aynı küme seçildi: {', '.join(sorted({tuple(r['steps']) for r in rows if r['steps']}.pop())) if len({tuple(r['steps']) for r in rows if r['steps']}) == 1 else 'farklı kümeler seçildi'}. "
              f"Kalan açığı olan koşuların tamamında en az bir hastane kapalı: "
              f"{'evet' if all(r['facility'] != 'düşük' for r in rows if r['gap'] > 0) else 'hayır'}.", "",
              "## En kötü kalan açık", "",
              f"{fmt(worst['gap'])} kişi plan sonrası da eşik dışında (başlangıç {fmt(worst['before'])}, plan sonrası {fmt(worst['after'])}). "
              f"Koşul: yol hızı {worst['speed']}, kapanma {worst['closure']}, tesis {worst['facility']}; "
              f"seçilen adımlar {', '.join(worst['steps']) or 'yok'}.", "",
              "## Bütün koşular", "", "| Yol hızı | Kapanma | Tesis | Seçilen | Ek erişim | Kalan açık |", "|---|---|---|---|---:|---:|"]
    lines += [f"| {r['speed']} | {r['closure']} | {r['facility']} | {', '.join(r['steps']) or '—'} | {fmt(r['gain'])} | {fmt(r['gap'])} |" for r in rows]
    lines += ["", "Gerçek şehirler (València, İstanbul, Manisa) ağ paketi gerektirir; paket kurulunca aynı betik o şehirlerle koşturulmalı.", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:30]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

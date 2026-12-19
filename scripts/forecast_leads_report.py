"""G01: per-lead (1, 3, 6, 12 months) backtest table -> reports/final/ONGORU_UFUKLARI.md.

Uses local series only. TimesFM is tried and listed as unavailable when it cannot run here;
no TimesFM number is invented.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.forecast import available_forecasters, lead_comparison

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "final" / "ONGORU_UFUKLARI.md"
SERIES = [
    ("Cape Town · Big-6 baraj doluluğu (%) · OBSERVED", ROOT / "data/inputs/cape_town/reservoir_levels.csv", "date", "fill_pct"),
    ("València · aylık yağış (mm) · ERA5 MODEL_ESTIMATE", ROOT / "data/inputs/valencia_south/rainfall_monthly.csv", "month", "precip_mm"),
    ("Manisa · aylık yağış (mm) · ERA5 MODEL_ESTIMATE", ROOT / "data/inputs/manisa_center/rainfall_monthly.csv", "month", "precip_mm"),
]
LEADS = (1, 3, 6, 12)


def load(path: Path, dcol: str, vcol: str):
    with path.open(encoding="utf-8") as fh:
        rows = [(r[dcol] if len(r[dcol]) > 7 else r[dcol] + "-01", float(r[vcol])) for r in csv.DictReader(fh) if r.get(vcol)]
    return rows


def main() -> int:
    lines = ["# Öngörü ufukları (G01)", "",
             "Kayan başlangıç, son 36 ay. Her ufuk ayrı puanlanır (1..h ortalaması değil); örnek sayısı ufukla azalır. "
             "Model içi geçmiş sınamasıdır, operasyonel uyarı doğrulaması değildir.", ""]
    for title, path, dcol, vcol in SERIES:
        if not path.is_file():
            lines += [f"## {title}", "", "Seri yok (MISSING).", ""]
            continue
        cmp = lead_comparison(load(path, dcol, vcol), available_forecasters(True), leads=LEADS, holdout=36)
        lines += [f"## {title}", "", "| Model | " + " | ".join(f"{h} ay MAE (n)" for h in LEADS) + " |",
                  "|---|" + "---:|" * len(LEADS)]
        for t in cmp["tables"]:
            cells = [f"{r['mae']:.2f} ({r['n']})".replace(".", ",") if r["mae"] is not None else "—" for r in t["rows"]]
            lines.append(f"| `{t['model']}` | " + " | ".join(cells) + " |")
        lines.append("")
        lines.append("En iyi yöntem: " + ", ".join(f"{k} ay `{v}`" for k, v in cmp["best_by_lead"].items()) + ".")
        for u in cmp["unavailable"]:
            lines.append(f"`{u['model']}` bu ortamda çalıştırılamadı: {u['reason'][:160]}")
        lines.append("")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[forecast_leads] -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

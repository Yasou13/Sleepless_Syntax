"""Create a new city config + input folder from templates (MVP §5.3).

    python scripts/new_city.py --city-id izmir_karsiyaka --name "İzmir Karşıyaka" \\
        --bbox 27.07 38.44 27.16 38.50 --country TUR --metric-crs EPSG:32635

Writes configs/<city_id>.yaml and data/inputs/<city_id>/ (README + empty templates are NOT copied;
copy only the files you can fill, see docs/VERI_GIRISI.md). The WorldPop URL is built from the
R2025A naming pattern and must be checked before fetch_data.py.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_CONFIG = ROOT / "configs" / "manisa_center.yaml"
WORLDPOP = ("https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/{ISO}/v1/100m/constrained/"
            "{iso}_pop_2025_CN_100m_R2025A_v1.tif")


def build_config(city_id: str, name: str, bbox: list[float] | None, country: str, metric_crs: str,
                 timezone: str) -> dict:
    cfg = yaml.safe_load(TEMPLATE_CONFIG.read_text(encoding="utf-8"))
    iso = country.upper()
    cfg.update({"city_id": city_id, "name": name, "country": iso, "core_bbox": bbox, "metric_crs": metric_crs,
                "timezone": timezone})
    cfg["paths"] = {"raw_dir": f"data/raw/{city_id}", "cache_dir": "data/cache",
                    "processed_dir": f"data/processed/{city_id}", "inputs_dir": f"data/inputs/{city_id}",
                    "reports_dir": f"reports/{city_id}"}
    pop = cfg["sources"]["population"]
    pop.update({"id": f"worldpop_{iso.lower()}_2025_100m_constrained",
                "url": WORLDPOP.format(ISO=iso, iso=iso.lower()), "version": "R2025A v1, year 2025 (doğrulanmalı)"})
    osm = cfg["sources"]["osm"]
    osm.pop("geofabrik_url", None)
    osm.pop("geofabrik_page", None)
    return cfg


def main(argv=None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--city-id", required=True)
    parser.add_argument("--name", required=True)
    aoi = parser.add_mutually_exclusive_group(required=True)
    aoi.add_argument("--bbox", nargs=4, type=float, metavar=("W", "S", "E", "N"))
    aoi.add_argument("--missing-aoi", action="store_true", help="Onaylanmış AOI yok; çekirdek sınırı null bırak.")
    parser.add_argument("--country", required=True, help="ISO3, ör. TUR, ESP")
    parser.add_argument("--metric-crs", required=True, help="yerel metrik CRS, ör. EPSG:32635")
    parser.add_argument("--timezone", default="Europe/Istanbul")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,40}", args.city_id):
        parser.error("--city-id: küçük harf, rakam ve _ (ör. izmir_karsiyaka)")
    if args.bbox is not None:
        w, s, e, n = args.bbox
        if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
            parser.error("--bbox geçersiz: W < E ve S < N olmalı (EPSG:4326)")
    if not re.fullmatch(r"[A-Za-z]{3}", args.country):
        parser.error("--country: ISO3 kodu (ör. TUR)")
    out = root / "configs" / f"{args.city_id}.yaml"
    if out.exists() and not args.force:
        parser.error(f"{out} zaten var (--force ile üzerine yaz)")
    cfg = build_config(args.city_id, args.name, args.bbox, args.country, args.metric_crs, args.timezone)
    header = (f"# {args.name} — scripts/new_city.py ile üretildi. AOI ve WorldPop URL'sini doğrulayın.\n"
              "# Sel kaynağı yok: data/inputs/<city>/hazard_flood.geojson verilirse sel DEGRADED, yoksa MISSING.\n")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(header + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    inputs = root / "data" / "inputs" / args.city_id
    inputs.mkdir(parents=True, exist_ok=True)
    (inputs / "README.md").write_text(
        f"# {args.name} girdileri\n\nŞablonlar: `data/inputs/_templates/`. Doldurabildiğiniz dosyaları buraya kopyalayın;\n"
        "alanlar ve kaynaklar için `docs/VERI_GIRISI.md`. Sonra:\n\n"
        f"```bash\npython scripts/fetch_data.py --city configs/{args.city_id}.yaml\n"
        f"python scripts/build_city.py --city configs/{args.city_id}.yaml\n"
        f"python scripts/city_readiness.py --city configs/{args.city_id}.yaml\n"
        f"python scripts/run_scenarios.py --city configs/{args.city_id}.yaml\n"
        f"python scripts/export_web.py --city configs/{args.city_id}.yaml --out web/public/data\n```\n",
        encoding="utf-8")
    print(out)
    print(inputs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

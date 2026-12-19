"""Build a local U-1 inspection grid from prepared LST °C and NDVI rasters."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resilience.geo.preprocess import core_polygon
from resilience.readiness import inputs_dir
from resilience.schema import SCHEMA_VERSION, write_json
from resilience.sources.city import load_config
from resilience.sources.manifest import utc_now
from resilience.sources.urban_heat_grid import build_urban_heat_grid, read_raster, validate_urban_heat_grid


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", required=True)
    args = parser.parse_args(argv)
    cfg = load_config(args.city)
    options = cfg.get("urban_heat_grid", {})
    raw = Path(cfg["paths"]["raw_dir"])
    reports = Path(cfg["paths"]["reports_dir"])
    output = inputs_dir(cfg) / "urban_heat_grid.geojson"
    paths = {"lst": raw / options.get("lst_file", "lst_c.tif"),
             "ndvi": raw / options.get("ndvi_file", "ndvi.tif")}
    if options.get("population_file"):
        paths["population"] = raw / options["population_file"]
    root = Path(cfg["_root"])
    def relative(path):
        return (path.relative_to(root) if path.is_relative_to(root) else path).as_posix()
    report = {"schema_version": SCHEMA_VERSION, "generated_at": utc_now(), "city_id": cfg["city_id"],
              "kind": "SCENARIO", "source_kinds": [], "status": "MISSING",
              "expected_paths": {key: relative(path) for key, path in paths.items()},
              "expected_output": relative(output), "warnings": []}
    missing = [relative(paths[name]) for name in ("lst", "ndvi") if not paths[name].is_file()]
    if missing:
        report["reason"] = "Yerel raster girdisi eksik: " + ", ".join(missing)
    else:
        try:
            bands = {name: read_raster(path) for name, path in paths.items() if path.is_file()}
            grid = build_urban_heat_grid(bands["lst"], bands["ndvi"], core_polygon(cfg),
                                         population=bands.get("population"), metric_crs=cfg["metric_crs"],
                                         cell_size_m=options.get("cell_size_m", 100),
                                         min_valid_fraction=options.get("min_valid_fraction", 0.7),
                                         weights=options.get("weights"), weights_assumed=options.get("weights_assumed", True),
                                         metadata=options.get("metadata", {}), synthetic=cfg.get("kind") == "SYNTHETIC")
            report.update(validate_urban_heat_grid(grid, core_aoi=core_polygon(cfg)))
            if "population" in paths and "population" not in bands:
                report["warnings"].append(f"Opsiyonel nüfus rasterı eksik: {relative(paths['population'])}")
            output.parent.mkdir(parents=True, exist_ok=True)
            write_json(grid, output)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            report["reason"] = str(exc)
    reports.mkdir(parents=True, exist_ok=True)
    write_json(report, reports / "urban_heat_grid_status.json")
    print(f"Isı ızgarası: {report['status']} — {report['reason'] or relative(output)}")
    return int(report["status"] != "READY")


if __name__ == "__main__":
    raise SystemExit(main())

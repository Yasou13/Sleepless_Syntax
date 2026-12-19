"""Faz 8: new_city flow, templates, local flood polygon fallback, intervention costs."""
from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest
import yaml

from resilience.pipeline import load_intervention_costs, run_scenarios
from resilience.readiness import city_readiness
from resilience.sources.city import load_config

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "data" / "inputs" / "_templates"


def _load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_new_city_writes_config_and_inputs(tmp_path):
    new_city = _load_script("new_city")
    assert new_city.main(["--city-id", "test_town", "--name", "Test Town", "--bbox", "27.0", "38.4", "27.1", "38.5",
                          "--country", "tur", "--metric-crs", "EPSG:32635"], root=tmp_path) == 0
    cfg = load_config(tmp_path / "configs" / "test_town.yaml")
    assert cfg["city_id"] == "test_town" and cfg["core_bbox"] == [27.0, 38.4, 27.1, 38.5]
    assert "/TUR/" in cfg["sources"]["population"]["url"] and "flood" not in cfg["sources"]
    assert (tmp_path / "data" / "inputs" / "test_town" / "README.md").exists()
    with pytest.raises(SystemExit):
        new_city.main(["--city-id", "Bad Id", "--name", "x", "--bbox", "1", "1", "0", "0", "--country", "TUR",
                       "--metric-crs", "EPSG:32635"], root=tmp_path)


def test_templates_exist_and_parse():
    names = {"reservoirs.csv", "reservoir_levels.csv", "rainfall_monthly.csv", "water_points.geojson",
             "hazard_flood.geojson", "earthquake_scenarios.yaml", "intervention_costs.csv",
             "official_facilities.geojson"}
    assert names <= {p.name for p in TEMPLATES.iterdir()}
    for name in names:
        text = (TEMPLATES / name).read_text(encoding="utf-8")
        if name.endswith(".geojson"):
            assert json.loads(text)["type"] == "FeatureCollection"
        elif name.endswith(".yaml"):
            assert yaml.safe_load(text)["scenarios"] == []
        else:
            assert text.count("\n") == 1  # header only


def test_local_flood_polygon_degraded_path_and_costs(tmp_path):
    grid = ROOT / "data" / "fixtures" / "grid_city"
    city_dir = tmp_path / "city"
    shutil.copytree(grid, city_dir, ignore=shutil.ignore_patterns("hazards"))
    (city_dir / "inputs" / "intervention_costs.csv").write_text(
        "intervention_type,unit,cost_units\nbridge,adet,4\nroad_segment,segment,2\n", encoding="utf-8")
    cfg = yaml.safe_load((ROOT / "configs" / "grid_city.yaml").read_text(encoding="utf-8"))
    cfg["paths"] = {"processed_dir": str(city_dir), "inputs_dir": str(city_dir / "inputs")}
    cfg["plan_grid"] = {"budgets": [0, 4], "thresholds_min": [5]}
    (city_dir / "inputs" / "earthquake_scenarios.yaml").write_text(
        (grid / "inputs" / "earthquake_scenarios.yaml").read_text(encoding="utf-8").replace("synthetic_m60_west", "w"),
        encoding="utf-8")
    cfg["earthquake"] = {"realizations": 3}
    config = tmp_path / "city.yaml"
    config.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    assert city_readiness(config)["modules"]["flood"]["status"] == "DEGRADED"
    assert load_intervention_costs(city_dir / "inputs" / "intervention_costs.csv") == {"bridge": 4.0, "road_segment": 2.0}
    summary = run_scenarios(config, tmp_path / "out", use_timesfm=False, log=lambda *_: None)
    assert summary["modules"]["flood"]["scenarios"] == ["local_hazard_flood"]
    plans = json.loads((tmp_path / "out" / "synthetic_grid" / "earthquake" / "w" / "plans.json").read_text())
    assert set(plans[0]["candidate_costs"].values()) <= {4.0, 2.0}

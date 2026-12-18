"""Config, AOI geometrisi ve paket yokken net hata (kişi 1)."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from resilience.geo.preprocess import buffered_polygons, check_lonlat_bbox, core_polygon, to_metric
from resilience.schema import ContractError
from resilience.sources.city import load_city, load_config

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "configs" / "valencia_south.yaml"


def test_config_fixed_pilot_parameters():
    cfg = load_config(CFG)
    assert cfg["city_id"] == "valencia_south"
    assert cfg["core_bbox"] == [-0.46, 39.39, -0.34, 39.48]
    assert cfg["buffer_m"] == 3000
    assert cfg["metric_crs"] == "EPSG:25830" and cfg["export_crs"] == "EPSG:4326"
    assert cfg["timezone"] == "Europe/Madrid"
    # göreli yollar repo köküne göre mutlak
    assert Path(cfg["paths"]["processed_dir"]) == ROOT / "data" / "processed" / "valencia_south"
    for sev in ("low", "medium", "high"):
        assert sev in cfg["flood"]["thresholds"]


def test_buffer_is_metric_and_contains_core():
    cfg = load_config(CFG)
    buf_m, buf_ll = buffered_polygons(cfg)
    core_m = to_metric(core_polygon(cfg))
    assert buf_ll.contains(core_polygon(cfg))
    # buffer metrik CRS'te: core sınırı ile buffer sınırı arası her yerde 3000 m
    assert buf_m.boundary.distance(core_m) == pytest.approx(3000, rel=1e-6)


def test_bbox_in_metric_units_is_rejected():
    with pytest.raises(ContractError, match="derece"):
        check_lonlat_bbox([720000, 4360000, 730000, 4370000])


def test_load_city_from_config_without_package_gives_clear_error(tmp_path):
    cfg = yaml.safe_load(CFG.read_text(encoding="utf-8"))
    cfg["paths"]["processed_dir"] = str(tmp_path / "yok")
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    with pytest.raises(ContractError, match="build_city"):
        load_city(p)


def test_config_without_city_id_rejected(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("paths: {}\n", encoding="utf-8")
    with pytest.raises(ContractError, match="city_id"):
        load_config(p)

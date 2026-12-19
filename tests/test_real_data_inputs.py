"""Real open-data input verification tests across all collected cities.

Verifies every real dataset committed under data/inputs/ works cleanly with
the production parsers and hazard adapters (zero synthetic substitution).
"""
from __future__ import annotations

import csv
from pathlib import Path

from resilience.hazards.drought import drought_status
from resilience.hazards.earthquake import load_scenarios, load_shakemap, shakemap_pga
from resilience.sources.rainfall import load_rainfall_csv, load_reservoir_levels, load_reservoirs

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "data" / "inputs"


def test_valencia_and_manisa_real_era5_rainfall_csvs():
    for cid in ("valencia_south", "manisa_center"):
        rain = load_rainfall_csv(INPUTS / cid / "rainfall_monthly.csv")
        assert rain["kind"] == "MODEL_ESTIMATE"
        assert len(rain["rows"]) >= 400
        assert rain["period"][0] == "1991-01"
        st = drought_status(rain, None, use_timesfm=False)
        assert st["readiness"] == "DEGRADED"
        assert st["spi"]["spi_3"] is not None
        assert st["alarm_status"]["status"] == "missing_evidence"


def test_cape_town_real_reservoirs_and_era5_full_drought_ready():
    rain = load_rainfall_csv(INPUTS / "cape_town" / "rainfall_monthly.csv")
    res = load_reservoirs(INPUTS / "cape_town" / "reservoirs.csv")
    levels = load_reservoir_levels(INPUTS / "cape_town" / "reservoir_levels.csv", res)
    assert rain["kind"] == "MODEL_ESTIMATE" and len(rain["rows"]) >= 400
    assert levels["kind"] == "OBSERVED" and len(levels["rows"]) >= 300
    st = drought_status(rain, levels, use_timesfm=False)
    assert st["readiness"] == "READY"
    assert st["spi"]["spi_3"] is not None
    assert st["current_fill_pct"] is not None
    assert st["alarm_status"]["status"] in {"not_crossed_in_horizon", "date_computed", "already_exceeded"}
    assert st["fill_backtest"]["best_by_mae"] is not None


def test_noto_real_usgs_shakemap_contours_load_and_query():
    sm = load_shakemap(INPUTS / "noto" / "usgs_us6000m0xl_cont_pga.geojson")
    assert len(sm["polygons"]) >= 15
    assert shakemap_pga(sm, 136.90, 37.39) == 1.0   # Wajima (100 %g)
    assert shakemap_pga(sm, 137.27, 37.49) == 0.5   # Suzu / epicenter area (50 %g)
    assert shakemap_pga(sm, 136.65, 36.56) == 0.2   # Kanazawa (20 %g)
    assert shakemap_pga(sm, 139.70, 35.68) < 0.05   # Tokyo (far field)


def test_barcelona_el_raval_2025_real_summer_csv():
    with (INPUTS / "barcelona" / "el_raval_2025_summer.csv").open(encoding="utf-8", newline="") as f:
        rows = {r["date"]: r for r in csv.DictReader(f)}
    assert len(rows) == 153
    assert float(rows["2025-08-15"]["tmax_c"]) == 31.4
    assert float(rows["2025-08-14"]["tmax_c"]) == 35.5
    assert float(rows["2025-08-16"]["tmax_c"]) == 37.3


def test_istanbul_kadikoy_2021_real_building_csvs():
    with (INPUTS / "istanbul" / "kadikoy_2021_bina_yas.csv").open(encoding="utf-8-sig", newline="") as f:
        age = [r for r in csv.DictReader(f, delimiter=";") if r["Mahalleler"].strip().upper() != "TOPLAM"]
    with (INPUTS / "istanbul" / "kadikoy_2021_bina_kat.csv").open(encoding="utf-8-sig", newline="") as f:
        floors = [r for r in csv.DictReader(f, delimiter=";") if r["Mahalle"].strip().upper() != "TOPLAM"]
    assert len(age) == 21 and len(floors) == 21
    assert "1-3_Kat" in floors[0] and "15_Ve_Uzeri" in floors[0]


def test_buffalo_noaa_dec2022_real_blizzard_csv():
    with (INPUTS / "buffalo" / "noaa_usw00014733_2022_12.csv").open(encoding="utf-8", newline="") as f:
        rows = {r["date"]: r for r in csv.DictReader(f)}
    assert len(rows) == 31
    assert float(rows["2022-12-23"]["snow_mm"]) == 566.0
    assert float(rows["2022-12-25"]["snwd_mm"]) == 690.0


def test_manisa_real_earthquake_scenarios_yaml():
    scs = load_scenarios(INPUTS / "manisa_center" / "earthquake_scenarios.yaml")
    assert [s["id"] for s in scs] == [
        "manisa_m54_akhisar2020_tekrar",
        "manisa_m65_manisa_fayi",
        "manisa_m68_gediz_dogu",
    ]

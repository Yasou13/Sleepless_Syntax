from scripts import fetch_climate_bundles
from scripts.fetch_climate_bundles import parse_chj_bulletin_text


def test_parse_chj_weekly_bulletin_rows_and_spanish_numbers():
    text = """Parte Estado Embalses
14-12-2026
Sistema JUCAR-TURIA
3,21
AMADORIO
15,8
23,35%
0,05
823,15
ALARCON
1.118,0
73,63%
11,49
"""
    rows = parse_chj_bulletin_text(text, "2026-12-14")
    assert rows == [
        {"reservoir": "AMADORIO", "date": "2026-12-14", "volume_hm3": 3.21,
         "capacity_hm3": 15.8, "fill_pct": 23.35, "weekly_change_hm3": 0.05},
        {"reservoir": "ALARCON", "date": "2026-12-14", "volume_hm3": 823.15,
         "capacity_hm3": 1118.0, "fill_pct": 73.63, "weekly_change_hm3": 11.49},
    ]


def test_chj_parser_rejects_unknown_layout():
    try:
        parse_chj_bulletin_text("weekly report\nno table", "2026-12-14")
    except ValueError as exc:
        assert "no reservoir rows" in str(exc)
    else:
        raise AssertionError("unrecognized PDF layout should not silently produce empty data")


def test_openmeteo_monthly_covariates_are_aggregated_and_labelled(monkeypatch):
    monkeypatch.setattr(fetch_climate_bundles, "get_json", lambda _url: {
        "latitude": 38.6, "longitude": 27.4, "daily_units": {"precipitation_sum": "mm"},
        "daily": {"time": ["2026-01-01", "2026-01-02"],
                  "precipitation_sum": [2.0, 3.0], "et0_fao_evapotranspiration": [1.0, 2.0],
                  "soil_moisture_0_to_7cm_mean": [0.2, 0.4]},
    })
    result = fetch_climate_bundles.openmeteo({"lat": 38.6, "lon": 27.4}, "2026-01-01", "2026-01-02")
    assert result["kind"] == "MODEL_ESTIMATE"
    assert result["monthly_covariates"] == [{"month": "2026-01", "days": 2,
                                              "precipitation_mm": 5.0, "et0_fao_mm": 3.0,
                                              "soil_moisture_0_to_7cm_mean_m3m3": 0.3}]


def test_xema_keeps_only_representative_observed_records(monkeypatch):
    monkeypatch.setattr(fetch_climate_bundles, "get_json", lambda _url: [
        {"data_lectura": "2026-07-01T00:00:00", "valor": "35.1", "unitat": "°C", "estat": "Representatiu"},
        {"data_lectura": "2026-07-02T00:00:00", "valor": "99.0", "unitat": "°C", "estat": "No representatiu"},
    ])
    result = fetch_climate_bundles.xema("2026-07-01", "2026-07-02")
    assert result["kind"] == "OBSERVED"
    assert result["rows"] == [{"date": "2026-07-01", "tmax_c": 35.1,
                               "unit": "°C", "quality": "Representatiu"}]

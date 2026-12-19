# QC raporu — manisa_center

- Durum: **ok**
- Başlangıç: 2026-12-19T07:33:54Z  Bitiş: 2026-12-19T07:34:02Z
- Toplam süre: 7.7 s, en yüksek RSS: 552.7 MB
- Uyarı: Sel modülü MISSING: config'te sel kaynağı yok.
- Uyarı: Su: MISSING — Beklenen dosya bulunamadı: /home/yasin/Desktop/Sleepless_Syntax/data/raw/manisa_center/su_kaynaklari.csv; Beklenen dosya bulunamadı: /home/yasin/Desktop/Sleepless_Syntax/data/raw/manisa_center/baraj_doluluk.csv

## Adımlar

- **earthquake**: seconds=0.02, max_rss_mb=91.2, kind=OBSERVED, status=READY, real_data_status=UNVERIFIED, reason=None, layer_file=hazards/earthquake/catalog.geojson
- **water**: seconds=0.0, max_rss_mb=91.2, kind=OBSERVED, status=MISSING, real_data_status=NOT MET, reason=Beklenen dosya bulunamadı: /home/yasin/Desktop/Sleepless_Syntax/data/raw/manisa_center/su_kaynaklari.csv; Beklenen dosya bulunamadı: /home/yasin/Desktop/Sleepless_Syntax/data/raw/manisa_center/baraj_doluluk.csv, city_summary=None, data_file=water_resources.json
- **population**: seconds=0.06, max_rss_mb=119.9, file=/home/yasin/Desktop/Sleepless_Syntax/data/raw/manisa_center/tur_pop_2025_CN_100m_R2025A_v1.tif, aggregate_factor=1, window_sum=384487.53394504136, aggregated_sum=384487.53394504136, cells_sum=384487.53394504136, cells=17851, core_cells=11911, mass_conserved=True
- **graph_drive**: seconds=1.16, max_rss_mb=318.7, source=/home/yasin/Desktop/Sleepless_Syntax/data/raw/manisa_center/osm_drive_raw.graphml, nodes=7538, edges=20209, physical_segments=11511, weak_components=13, largest_component_nodes=7499, total_length_km=2191.257, speed_assumption=drive: maxspeed etiketi > highway tablosu {'motorway': 100.0, 'motorway_link': 60.0, 'trunk': 80.0, 'trunk_link': 50.0, 'primary': 50.0, 'primary_link': 40.0, 'secondary': 40.0, 'secondary_link': 30.0, 'tertiary': 30.0, 'tertiary_link': 30.0, 'unclassified': 30.0, 'residential': 25.0, 'living_street': 10.0, 'service': 15.0, 'road': 30.0} > fallback 30.0 km/h (OSMnx add_edge_speeds/add_edge_travel_times)
- **graph_walk**: seconds=1.44, max_rss_mb=418.6, source=/home/yasin/Desktop/Sleepless_Syntax/data/raw/manisa_center/osm_walk_raw.graphml, nodes=11127, edges=32570, physical_segments=16285, weak_components=17, largest_component_nodes=11014, total_length_km=3602.572, speed_assumption=walk: sabit 4.5 km/h
- **facilities_and_snap**: seconds=0.17, max_rss_mb=431.5
- **package**: seconds=4.08, max_rss_mb=527.1, out=/home/yasin/Desktop/Sleepless_Syntax/data/processed/manisa_center

## Core nüfus (kişi, MODEL_ESTIMATE)

| ağ | toplam | snapped | too_far | unmapped |
|---|---|---|---|---|
| drive | 353823.0 | 351292.2 | 2530.9 | 0.0 |
| walk | 353823.0 | 350951.3 | 2871.8 | 0.0 |

## Sayılar

- hospitals: 10
- cooling_candidates: 9
- demand_cells: 17851
- core_cells: 11911

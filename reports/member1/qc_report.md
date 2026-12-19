# QC raporu — valencia_south

- Durum: **ok**
- Başlangıç: 2026-12-19T10:30:39Z  Bitiş: 2026-12-19T10:33:08Z
- Toplam süre: 149.0 s, en yüksek RSS: 2079.4 MB

## Adımlar

- **population**: seconds=0.09, max_rss_mb=114.6, file=C:\Users\gardi\OneDrive\Desktop\HACKATHON\data\raw\valencia_south\esp_pop_2025_CN_100m_R2025A_v1.tif, aggregate_factor=1, window_sum=1276598.8365408322, aggregated_sum=1276598.8365408322, cells_sum=1276598.8365408322, cells=31121, core_cells=14079, mass_conserved=True
- **graph_drive**: seconds=2.64, max_rss_mb=443.7, source=C:\Users\gardi\OneDrive\Desktop\HACKATHON\data\raw\valencia_south\osm_drive_raw.graphml, nodes=19059, edges=36360, physical_segments=29099, weak_components=18, largest_component_nodes=19012, total_length_km=3396.208, speed_assumption=drive: maxspeed etiketi > highway tablosu {'motorway': 100.0, 'motorway_link': 60.0, 'trunk': 80.0, 'trunk_link': 50.0, 'primary': 50.0, 'primary_link': 40.0, 'secondary': 40.0, 'secondary_link': 30.0, 'tertiary': 30.0, 'tertiary_link': 30.0, 'unclassified': 30.0, 'residential': 25.0, 'living_street': 10.0, 'service': 15.0, 'road': 30.0} > fallback 30.0 km/h (OSMnx add_edge_speeds/add_edge_travel_times)
- **graph_walk**: seconds=11.2, max_rss_mb=1648.4, source=C:\Users\gardi\OneDrive\Desktop\HACKATHON\data\raw\valencia_south\osm_walk_raw.graphml, nodes=78923, edges=240916, physical_segments=120458, weak_components=249, largest_component_nodes=78080, total_length_km=10685.954, speed_assumption=walk: sabit 4.5 km/h
- **facilities_and_snap**: seconds=0.55, max_rss_mb=1648.4
- **package**: seconds=20.55, max_rss_mb=2040.4, out=C:\Users\gardi\OneDrive\Desktop\HACKATHON\data\processed\valencia_south
- **flood**: seconds=110.67, max_rss_mb=2079.4, source=CEMS, zip=C:\Users\gardi\OneDrive\Desktop\HACKATHON\data\raw\valencia_south\cems\EMSR773_AOI03_GRA_PRODUCT_v2.zip, features=1528, valid_time=None

## Core nüfus (kişi, MODEL_ESTIMATE)

| ağ | toplam | snapped | too_far | unmapped |
|---|---|---|---|---|
| drive | 712273.0 | 711425.9 | 847.1 | 0.0 |
| walk | 712273.0 | 712245.4 | 27.6 | 0.0 |

## Sayılar

- hospitals: 37
- cooling_candidates: 183
- demand_cells: 31121
- core_cells: 14079

# QC raporu — valencia_south

- Durum: **ok**
- Başlangıç: 2026-12-18T23:50:23Z  Bitiş: 2026-12-18T23:52:17Z
- Toplam süre: 113.8 s, en yüksek RSS: 2474.7 MB

## Adımlar

- **population**: seconds=0.11, max_rss_mb=130.4, file=/home/yasin/Desktop/Sleepless_Syntax/data/raw/valencia_south/esp_pop_2025_CN_100m_R2025A_v1.tif, aggregate_factor=1, window_sum=1276598.8365408322, aggregated_sum=1276598.8365408322, cells_sum=1276598.8365408322, cells=31121, core_cells=14079, mass_conserved=True
- **graph_drive**: seconds=3.1, max_rss_mb=445.0, source=/home/yasin/Desktop/Sleepless_Syntax/data/raw/valencia_south/osm_drive_raw.graphml, nodes=19058, edges=36360, physical_segments=29099, weak_components=18, largest_component_nodes=19011, total_length_km=3396.22, speed_assumption=drive: maxspeed etiketi > highway tablosu {'motorway': 100.0, 'motorway_link': 60.0, 'trunk': 80.0, 'trunk_link': 50.0, 'primary': 50.0, 'primary_link': 40.0, 'secondary': 40.0, 'secondary_link': 30.0, 'tertiary': 30.0, 'tertiary_link': 30.0, 'unclassified': 30.0, 'residential': 25.0, 'living_street': 10.0, 'service': 15.0, 'road': 30.0} > fallback 30.0 km/h (OSMnx add_edge_speeds/add_edge_travel_times)
- **graph_walk**: seconds=14.32, max_rss_mb=1647.8, source=/home/yasin/Desktop/Sleepless_Syntax/data/raw/valencia_south/osm_walk_raw.graphml, nodes=78922, edges=240914, physical_segments=120457, weak_components=249, largest_component_nodes=78079, total_length_km=10685.977, speed_assumption=walk: sabit 4.5 km/h
- **facilities_and_snap**: seconds=0.7, max_rss_mb=1647.8
- **package**: seconds=23.08, max_rss_mb=2002.4, out=/home/yasin/Desktop/Sleepless_Syntax/data/processed/valencia_south
- **flood**: seconds=53.73, max_rss_mb=2111.6, source=CEMS, zip=/home/yasin/Desktop/Sleepless_Syntax/data/raw/valencia_south/cems/EMSR773_AOI03_GRA_PRODUCT_v2.zip, features=1528, valid_time=None, extent_file=hazards/flood_extent/cems_emsr773_aoi03_gra_v2.geojson

## Core nüfus (kişi, MODEL_ESTIMATE)

| ağ | toplam | snapped | too_far | unmapped |
|---|---|---|---|---|
| drive | 712273.0 | 711425.9 | 847.1 | 0.0 |
| walk | 712273.0 | 712245.4 | 27.6 | 0.0 |

## Sayılar

- hospitals: 32
- cooling_candidates: 183
- demand_cells: 31121
- core_cells: 14079

## Sel senaryoları

Kaynak: CEMS

- cems_emsr773_aoi03_gra_v2_low: {'segments_slow': 2474, 'segments_closed': 0, 'segments_bridge_or_tunnel_uncertain': 31, 'edges_listed': 3334}
- cems_emsr773_aoi03_gra_v2_medium: {'segments_slow': 429, 'segments_closed': 2357, 'segments_bridge_or_tunnel_uncertain': 57, 'edges_listed': 3766}
- cems_emsr773_aoi03_gra_v2_high: {'segments_slow': 635, 'segments_closed': 2616, 'segments_bridge_or_tunnel_uncertain': 82, 'edges_listed': 4429}

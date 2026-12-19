# QC raporu — barcelona_ciutat_vella

- Durum: **ok**
- Başlangıç: 2026-12-19T13:00:12Z  Bitiş: 2026-12-19T13:00:28Z
- Toplam süre: 16.0 s, en yüksek RSS: 672.1 MB
- Uyarı: Sel modülü MISSING: config'te sel kaynağı yok.

## Adımlar

- **urban_heat_grid**: status=READY, expected_path=data/inputs/barcelona_ciutat_vella/urban_heat_grid.geojson, format=urban_heat_grid_u1, sha256=dc3d22d364f70c488d0b3e9888dc6325bc9ca0ff7e4e791f3faa07ae4db328e3, reason=None, kind=SCENARIO, cells=547, ranked_cells=515, size_bytes=729832, cell_size_m=100.0
- **population**: seconds=0.1, max_rss_mb=97.7, file=data/raw/barcelona_ciutat_vella/esp_pop_2025_CN_100m_R2025A_v1.tif, aggregate_factor=1, window_sum=1154459.9643241991, aggregated_sum=1154459.9643241991, cells_sum=1154459.9643241991, cells=8419, core_cells=648, mass_conserved=True
- **graph_drive**: seconds=0.0, max_rss_mb=145.6, status=MISSING, nodes=0, edges=0, physical_segments=0, weak_components=0, largest_component_nodes=0, total_length_km=0.0
- **graph_walk**: seconds=5.24, max_rss_mb=548.1, source=data/raw/barcelona_ciutat_vella/osm_walk_raw.graphml, nodes=20871, edges=63684, physical_segments=31842, weak_components=180, largest_component_nodes=20440, total_length_km=2101.706, speed_assumption=walk: sabit 4.5 km/h
- **osm_proxy_facilities**: path=osm_cooling_proxy.geojson, kind=SCENARIO, status=DEGRADED, reason=OSM_proxy: park/bahçe veya yaya düğümü; resmî belediye iklim sığınağı değildir. Açıklık, gölge ve kapasite yerinde doğrulanmadı., sha256=ea055057f505a639bb57217d6aac2108ba8703fe9fe85ad435896c7c1a81d37f, policy=Mevcut yaya erişiminde eksik kalan core nüfusu hedefleyen OSM meydanları ve yoğun talep düğümleri; aday maliyeti 1 senaryo birimi., threshold_s=300, rows_read=178, valid_rows=170, existing_count=73, candidate_count=97, walk_mapped=170, walk_unmapped=0
- **facilities_and_snap**: seconds=2.0, max_rss_mb=548.1
- **package**: seconds=6.87, max_rss_mb=672.1, out=data/processed/barcelona_ciutat_vella

## Core nüfus (kişi, MODEL_ESTIMATE)

| ağ | toplam | snapped | too_far | unmapped |
|---|---|---|---|---|
| drive | 83998.4 | 0.0 | 0.0 | 83998.4 |
| walk | 83998.4 | 83998.4 | 0.0 | 0.0 |

## Sayılar

- hospitals: 0
- cooling_candidates: 97
- demand_cells: 8419
- core_cells: 648

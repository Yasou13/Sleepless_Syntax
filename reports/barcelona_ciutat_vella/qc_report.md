# QC raporu — barcelona_ciutat_vella

- Durum: **ok**
- Başlangıç: 2026-12-19T11:32:36Z  Bitiş: 2026-12-19T11:32:51Z
- Toplam süre: 15.3 s, en yüksek RSS: 671.5 MB
- Uyarı: Sel modülü MISSING: config'te sel kaynağı yok.

## Adımlar

- **population**: seconds=0.12, max_rss_mb=95.3, file=data/raw/barcelona_ciutat_vella/esp_pop_2025_CN_100m_R2025A_v1.tif, aggregate_factor=1, window_sum=1154459.9643241991, aggregated_sum=1154459.9643241991, cells_sum=1154459.9643241991, cells=8419, core_cells=648, mass_conserved=True
- **graph_drive**: seconds=0.0, max_rss_mb=143.2, status=MISSING, nodes=0, edges=0, physical_segments=0, weak_components=0, largest_component_nodes=0, total_length_km=0.0
- **graph_walk**: seconds=4.97, max_rss_mb=545.6, source=data/raw/barcelona_ciutat_vella/osm_walk_raw.graphml, nodes=20871, edges=63684, physical_segments=31842, weak_components=180, largest_component_nodes=20440, total_length_km=2101.706, speed_assumption=walk: sabit 4.5 km/h
- **osm_proxy_facilities**: path=osm_cooling_proxy.geojson, kind=SCENARIO, status=DEGRADED, reason=OSM_proxy: park/bahçe veya yaya düğümü; resmî belediye iklim sığınağı değildir. Açıklık, gölge ve kapasite yerinde doğrulanmadı., sha256=ea055057f505a639bb57217d6aac2108ba8703fe9fe85ad435896c7c1a81d37f, policy=Mevcut yaya erişiminde eksik kalan core nüfusu hedefleyen OSM meydanları ve yoğun talep düğümleri; aday maliyeti 1 senaryo birimi., threshold_s=300, rows_read=178, valid_rows=170, existing_count=73, candidate_count=97, walk_mapped=170, walk_unmapped=0
- **facilities_and_snap**: seconds=2.02, max_rss_mb=545.6
- **package**: seconds=6.56, max_rss_mb=671.5, out=data/processed/barcelona_ciutat_vella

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

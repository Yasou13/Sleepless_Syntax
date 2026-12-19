"""Atlasova SYNTHETIC reference city (URUN_PLANI §3.1-3.4).

No real place name; deterministic, offline, labelled SYNTHETIC throughout.
Single shared entity inventory across all hazards (flood A1, earthquake A3,
heat/inequality A4, drought A5, zero/missing data A7):
- Nehir Ovasi (east floodplain) with two river crossings (Kuzey Koprusu +
  serial approach road; Guney Koprusu)
- Eski Merkez (west-central narrow streets, pre-1980 building period, high
  heat vulnerability)
- Yeni Yaka (west modern grid, park belt, post-2000 buildings)
- Kuzey Sirti (north upland slope)
- Sulama Havzasi (south-east basin + 2 synthetic reservoirs)
"""
from __future__ import annotations

import math
import random
from datetime import date
from typing import Any

import networkx as nx

from resilience.schema import (
    SCHEMA_VERSION, CityBundle, DatasetRecord, DemandCell, Facility, Manifest, validate_city, validate_flood,
    FloodScenario,
)

CITY_ID = "atlasova"
SPACING_DEG = 0.0025  # ~278 m at equator
DRIVE_KMH = {"arterial": 50.0, "local": 30.0, "residential": 20.0, "living_street": 15.0}
WALK_MS = 1.3
N_DEFAULT = 20
RIVER_COL = 10
CANAL_ROW = 10  # east-bank canal between row 9 and row 10

# Stable neutral entity IDs across all Atlasova hazards (D2: no semantic leakage in IDs;
# readable names live in edge/facility `name` and step `label`).
SEG_BRIDGE_KUZEY = "ATL-S001"
SEG_OVA_YAKLASIM = "ATL-S002"
SEG_BRIDGE_GUNEY = "ATL-S003"
HOSP_MERKEZ = "ATL-H001"
HOSP_YENI = "ATL-H002"
HOSP_OVA = "ATL-H003"

# Documented synthetic intervention cost table (SYNTHETIC; D2)
COST_BRIDGE = 3.0
COST_APPROACH = 1.0
COST_STREET = 1.0
COST_HOSP_TEMP = 4.0

COST_TABLE_ROWS = [
    {"intervention_type": "bridge", "label": "Köprü onarımı / geçiş açma", "cost_units": COST_BRIDGE,
     "kind": "SYNTHETIC", "rationale": "Yapısal kontrol ve ağır ekipman gerektiren nehir geçidi (Kuzey/Güney Köprüsü)."},
    {"intervention_type": "approach_road", "label": "Ana yaklaşım / bağlantı yolu", "cost_units": COST_APPROACH,
     "kind": "SYNTHETIC", "rationale": "Köprüye bağlanan tek şeritli yaklaşım kesimi (seri darboğaz parçası)."},
    {"intervention_type": "road_segment", "label": "Mahalle / ova içi sokak", "cost_units": COST_STREET,
     "kind": "SYNTHETIC", "rationale": "Standart tahliye / enkaz temizliği gerektiren iç yol segmenti."},
    {"intervention_type": "hospital_temp_access", "label": "Hastane geçici erişim düzenlemesi", "cost_units": COST_HOSP_TEMP,
     "kind": "SYNTHETIC", "rationale": "Yalnız maliyet kataloğu referansı; bu senaryo optimizasyonunda uygulanmaz."},
    {"intervention_type": "cooling_center", "label": "Serinleme merkezi adayı", "cost_units": 1.0,
     "kind": "SYNTHETIC", "rationale": "Standart kamu binası açma 1 birim; büyük salon 2 birim."},
    {"intervention_type": "water_point", "label": "Geçici su dağıtım noktası", "cost_units": 1.0,
     "kind": "SYNTHETIC", "rationale": "Mobil tanker / çeşme noktası 1 birim; depo destekli nokta 2 birim."},
    {"intervention_type": "greening", "label": "Gölgelik / ağaçlandırma koridoru", "cost_units": 1.0,
     "kind": "SYNTHETIC", "rationale": "Gölgelik 1 birim; uzun ağaç koridoru 2 birim."},
]
COST_TABLE_NOTE = (
    "Sentetik maliyet tablosu (SYNTHETIC): köprü 3 birim, yaklaşım yolu 1 birim (seri çift 3+1=4), "
    "mahalle sokağı 1 birim, hastane geçici erişim düzenlemesi 4 birim (katalog referansı)."
)


def _xy(row: int, col: int) -> tuple[float, float]:
    return round(col * SPACING_DEG, 6), round(row * SPACING_DEG, 6)


def _length_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    dx = (a[0] - b[0]) * 111_320 * math.cos(math.radians((a[1] + b[1]) / 2))
    dy = (a[1] - b[1]) * 110_540
    return math.hypot(dx, dy)


def _add_edge(G: nx.MultiDiGraph, u: str, v: str, *, segment: str, name: str, cls: str,
              speed_ms: float, bridge: bool = False, extra: dict[str, Any] | None = None) -> None:
    a, b = (G.nodes[u]["x"], G.nodes[u]["y"]), (G.nodes[v]["x"], G.nodes[v]["y"])
    length = _length_m(a, b)
    attrs = extra or {}
    for s, t in ((u, v), (v, u)):
        G.add_edge(s, t, key="0", physical_segment_id=segment, length_m=round(length, 2),
                   travel_time_s=round(length / speed_ms, 2), name=name, osmid=f"atl-{segment}",
                   highway=cls, bridge="yes" if bridge else "", **attrs)


def _district_of(r: int, c: int) -> str:
    if c >= RIVER_COL:
        return "Sulama Havzası" if r >= 15 else "Nehir Ovası"
    if r >= 15:
        return "Kuzey Sırtı"
    if c <= 4:
        return "Yeni Yaka"
    return "Eski Merkez"


def build_atlasova(n: int = N_DEFAULT, *, seed: int = 101) -> CityBundle:
    """Build and validate the deterministic Atlasova SYNTHETIC city bundle."""
    rng = random.Random(seed)
    graphs = {}
    for network in ("drive", "walk"):
        G = nx.MultiDiGraph(city_id=CITY_ID, network_type=network, crs="EPSG:4326", kind="SYNTHETIC",
                            speed_assumption="SYNTHETIC Atlasova sabit hız varsayımı")
        for r in range(n):
            for c in range(n):
                x, y = _xy(r, c)
                G.add_node(f"n{r}_{c}", x=x, y=y)

        seg_counter = 100
        for r in range(n):
            for c in range(n):
                # Bridgehead node n5_10 is strictly a 2-neighbour serial link (n5_9 <-> n5_10 <-> n5_11)
                # so Kuzey Köprüsü + Nehir Ovası Yaklaşım Yolu forms a pure serial bottleneck for A1.
                if c + 1 < n:
                    crossing = (c + 1 == RIVER_COL)
                    if crossing:
                        if r == 5:
                            cls = "arterial"
                            speed = WALK_MS if network == "walk" else DRIVE_KMH[cls] / 3.6
                            _add_edge(G, f"n{r}_{c}", f"n{r}_{c + 1}", segment=SEG_BRIDGE_KUZEY,
                                      name="Kuzey Köprüsü", cls=cls, speed_ms=speed, bridge=True)
                        elif r == 13:
                            cls = "arterial"
                            speed = WALK_MS if network == "walk" else DRIVE_KMH[cls] / 3.6
                            _add_edge(G, f"n{r}_{c}", f"n{r}_{c + 1}", segment=SEG_BRIDGE_GUNEY,
                                      name="Güney Köprüsü", cls=cls, speed_ms=speed, bridge=True)
                    else:
                        # Isolate col RIVER_COL in northern floodplain except bridgehead row 5
                        if c == RIVER_COL and r < CANAL_ROW and r != 5:
                            continue
                        if r == 5 and c == RIVER_COL:
                            seg, name, cls = SEG_OVA_YAKLASIM, "Nehir Ovası Yaklaşım Yolu", "arterial"
                        else:
                            old_center = (5 <= c <= RIVER_COL - 2 and 3 <= r <= 14)
                            cls = "residential" if old_center else ("arterial" if r % 5 == 0 else "local")
                            seg_counter += 1
                            seg = f"ATL-S{seg_counter:04d}"
                            name = f"{_district_of(r, c)} Yatay {r}-{c}"
                        speed = WALK_MS if network == "walk" else DRIVE_KMH[cls] / 3.6
                        _add_edge(G, f"n{r}_{c}", f"n{r}_{c + 1}", segment=seg, name=name, cls=cls, speed_ms=speed)

                if r + 1 < n:
                    # East-bank canal separates Nehir Ovasi Kuzey (r<=9) from Guney (r>=10)
                    if c >= RIVER_COL and r == CANAL_ROW - 1:
                        continue
                    # Keep bridgehead n5_10 strictly degree-2 (no vertical edges touching n5_10)
                    if c == RIVER_COL and r < CANAL_ROW:
                        continue
                    old_center = (5 <= c <= RIVER_COL - 1 and 3 <= r <= 14)
                    cls = "living_street" if (old_center and c % 2 == 1) else ("arterial" if c % 5 == 0 else "local")
                    speed = WALK_MS if network == "walk" else DRIVE_KMH[cls] / 3.6
                    seg_counter += 1
                    _add_edge(G, f"n{r}_{c}", f"n{r + 1}_{c}", segment=f"ATL-S{seg_counter:04d}",
                              name=f"{_district_of(r, c)} Dikey {r}-{c}", cls=cls, speed_ms=speed)
        graphs[network] = G

    demand = []
    for r in range(n):
        for c in range(n):
            x, y = _xy(r, c)
            in_core = 0 < r < n - 1 and 0 < c < n - 1
            # Zero residential demand on the bridgehead intersection and isolated river-bank nodes
            if c == RIVER_COL and r < CANAL_ROW:
                pop = 0.0
            else:
                dist = _district_of(r, c)
                base = {"Nehir Ovası": 140, "Eski Merkez": 110, "Yeni Yaka": 95,
                        "Kuzey Sırtı": 65, "Sulama Havzası": 55}[dist]
                pop = float(rng.randint(int(base * 0.7), int(base * 1.3)))
            node = f"n{r}_{c}"
            demand.append(DemandCell(f"atl_cell_{r}_{c}", pop, x, y, in_core, node, node,
                                     {"drive": "snapped", "walk": "snapped"}, {"drive": 0.0, "walk": 0.0}))
    # A7: off-grid cell counted as unmapped, never inaccessible
    demand.append(DemandCell("atl_cell_offgrid", 30.0, -SPACING_DEG, -SPACING_DEG, True, None, None,
                             {"drive": "too_far", "walk": "too_far"}, {"drive": 900.0, "walk": 900.0}))

    def fac(fid: str, ftype: str, r: int, c: int, *, cost=None, avail="assumed", cap=None, name=None):
        x, y = _xy(r, c)
        node = f"n{r}_{c}"
        return Facility(fid, ftype, x, y, node, node, avail, cap, cost, "SYNTHETIC", name)

    facilities = [
        fac(HOSP_MERKEZ, "hospital", 8, 7, cap=4000, name="Atlasova Merkez Hastanesi"),
        fac(HOSP_YENI, "hospital", 12, 2, cap=5000, name="Yeni Yaka Bölge Hastanesi"),
        fac(HOSP_OVA, "hospital", 13, 14, cap=2500, name="Nehir Ovası Sağlık Tesisi"),
        fac("ATL-CE01", "cooling_existing", 5, 2, cap=800, name="Yeni Yaka Parkı Serinleme Merkezi"),
        fac("ATL-CE02", "cooling_existing", 16, 4, cap=600, name="Kuzey Sırtı Kültür Evi"),
        fac("ATL-WE01", "water_point_existing", 9, 6, cap=1200, name="Eski Merkez Çeşme İstasyonu"),
    ]
    # Fixed deterministic candidate coordinates across all districts (including Eski Merkez vs Yeni Yaka for A4)
    cooling_locs = [
        (6, 7, 1.0, "Eski Merkez Kütüphanesi (aday)"),
        (9, 8, 1.0, "Eski Merkez Belediye Salonu (aday)"),
        (11, 6, 2.0, "Eski Merkez Çarşı Holü (aday)"),
        (4, 13, 1.0, "Nehir Ovası Kuzey Okulu (aday)"),
        (7, 15, 2.0, "Nehir Ovası Spor Salonu (aday)"),
        (12, 13, 1.0, "Nehir Ovası Güney Merkezi (aday)"),
        (14, 16, 2.0, "Sulama Havzası Toplum Merkezi (aday)"),
        (3, 3, 1.0, "Yeni Yaka Gençlik Merkezi (aday)"),
        (10, 3, 2.0, "Yeni Yaka Kapalı Pazar (aday)"),
        (16, 8, 1.0, "Kuzey Sırtı İlkokulu (aday)"),
    ]
    for i, (r, c, cost, name) in enumerate(cooling_locs, start=1):
        facilities.append(fac(f"ATL-C{i:03d}", "cooling_candidate", r, c, cost=cost, avail="unknown", name=name))

    water_locs = [
        (5, 13, 1.0, "Nehir Ovası Kuzey Su Noktası (aday)"),
        (8, 16, 1.0, "Doğu Ova Meydanı Su Noktası (aday)"),
        (12, 12, 1.0, "Güney Köprübaşı Su Noktası (aday)"),
        (15, 15, 2.0, "Sulama Havzası Depo Noktası (aday)"),
        (7, 8, 1.0, "Eski Merkez Meydan Su Noktası (aday)"),
        (11, 7, 1.0, "Eski Merkez Cami Avlusu (aday)"),
        (4, 6, 2.0, "Güney Merkez Parkı Su Noktası (aday)"),
        (6, 2, 1.0, "Yeni Yaka İstasyon Su Noktası (aday)"),
        (13, 3, 2.0, "Yeni Yaka Spor Sahası (aday)"),
        (17, 6, 1.0, "Kuzey Sırtı Su Tankeri Noktası (aday)"),
    ]
    for i, (r, c, cost, name) in enumerate(water_locs, start=1):
        facilities.append(fac(f"ATL-W{i:03d}", "water_point_candidate", r, c, cost=cost, avail="unknown", name=name))

    w, s = _xy(1, 1)
    e, nn = _xy(n - 2, n - 2)
    core = {"type": "FeatureCollection", "features": [{
        "type": "Feature",
        "properties": {"name": "Atlasova core (SYNTHETIC)", "kind": "SYNTHETIC"},
        "geometry": {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, nn], [w, nn], [w, s]]]},
    }]}
    datasets = [DatasetRecord(
        id="atlasova_synthetic_generator", url=None, version=f"seed={seed}, n={n}, v1",
        units="persons per cell", resolution=f"{SPACING_DEG} deg grid (~278 m)", kind="SYNTHETIC",
        license="CC0 (generated)", sha256=None, status="generated",
        limitations=["SYNTHETIC: gerçek şehir adı taşımaz; sayılar gösterim ve yöntem kıyaslaması içindir."])]
    manifest = Manifest(
        SCHEMA_VERSION, CITY_ID, [w, s, e, nn], "EPSG:4326", None, datasets, kind="SYNTHETIC",
        buffer_m=300.0, metric_crs="EPSG:3857",
        notes=["Atlasova prototipi · sentetik (URUN_PLANI §3.1): tek ortak envanter üzerinde A1 sel, A3 deprem, A4 sıcak ve A5 kuraklık."],
    )
    city = CityBundle(manifest, graphs["drive"], graphs["walk"], demand, facilities, core)
    validate_city(city)
    return city


def districts_geojson(n: int = N_DEFAULT) -> dict[str, Any]:
    """Atlasova district context polygons with synthetic building period and land-use attributes."""
    def box(r0, c0, r1, c1):
        x0, y0 = _xy(r0, c0)
        x1, y1 = _xy(r1, c1)
        return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}
    return {
        "type": "FeatureCollection", "kind": "SYNTHETIC",
        "features": [
            {"type": "Feature", "properties": {"district": "Yeni Yaka", "building_period": "2000_sonrasi",
                                               "usage": "Hesaba giriyor (yol sınıfı ve ısı/yeşil örtü)"}, "geometry": box(1, 1, 14, 4)},
            {"type": "Feature", "properties": {"district": "Eski Merkez", "building_period": "1980_oncesi",
                                               "usage": "Hesaba giriyor (dar sokak, kırılganlık ve ısı adası)"}, "geometry": box(1, 5, 14, 9)},
            {"type": "Feature", "properties": {"district": "Kuzey Sırtı", "building_period": "1980_2000",
                                               "usage": "Harita bağlamı (yamaç bölgesi)"}, "geometry": box(15, 1, n - 2, 9)},
            {"type": "Feature", "properties": {"district": "Nehir Ovası", "building_period": "1980_2000",
                                               "usage": "Hesaba giriyor (taşkın ovası ve iki nehir geçidi)"}, "geometry": box(1, 10, 14, n - 2)},
            {"type": "Feature", "properties": {"district": "Sulama Havzası", "building_period": "tarim_altyapi",
                                               "usage": "Harita bağlamı (baraj havzası ve su iletimi)"}, "geometry": box(15, 10, n - 2, n - 2)},
        ],
    }


def _impacts_for_segments(city: CityBundle, seg_rules: dict[str, tuple[str, float | None, float, str]]) -> list[dict[str, Any]]:
    impacts = []
    for u, v, k, d in sorted(city.drive.edges(keys=True, data=True), key=lambda x: (x[0], x[1], x[2])):
        seg = d["physical_segment_id"]
        if seg in seg_rules:
            status, mult, cost, reason = seg_rules[seg]
            impacts.append({"u": u, "v": v, "key": k, "physical_segment_id": seg, "status": status,
                            "multiplier": mult, "reopen_cost_units": cost, "reason": reason})
    return impacts


def _seg_between(city: CityBundle, u: str, v: str) -> str | None:
    if city.drive.has_edge(u, v, "0"):
        return city.drive.edges[u, v, "0"].get("physical_segment_id")
    return None


def flood_scenarios(city: CityBundle) -> list[dict[str, Any]]:
    """A1 Flood three variants (cok_iyi, orta [serial bottleneck], cok_kotu [hospital disabled])."""
    # 1. Cok iyi: limited floodplain slowdowns only
    rules_good = {
        SEG_BRIDGE_KUZEY: ("slow", 1.8, COST_BRIDGE, "SYNTHETIC sel (çok iyi): köprü geçişi yavaş"),
        SEG_OVA_YAKLASIM: ("slow", 2.0, COST_APPROACH, "SYNTHETIC sel (çok iyi): ova yaklaşım yolu yavaş"),
        SEG_BRIDGE_GUNEY: ("slow", 1.5, COST_BRIDGE, "SYNTHETIC sel (çok iyi): güney geçidi yavaş"),
    }
    sc_good = {
        "schema_version": SCHEMA_VERSION, "city_id": city.city_id,
        "scenario_id": "atlasova_a1_sel_cok_iyi", "label": "A1 Sel · Çok iyi (elverişli)",
        "variant": "cok_iyi", "hazard_type": "flood", "kind": "SCENARIO", "network": "drive",
        "severity": "low", "valid_time": None,
        "assumptions": ["SYNTHETIC: ovada sınırlı taşkın; geçitler yavaşlıyor, kapanan yol yok, tüm hastaneler açık.",
                        COST_TABLE_NOTE],
        "source_refs": [{"id": "atlasova_synthetic_generator", "kind": "SYNTHETIC", "url": None}],
        "edge_impacts": _impacts_for_segments(city, rules_good),
        "disabled_facility_ids": [], "facility_impacts": [],
        "basis_card": {
            "variant_level": "cok_iyi",
            "decision_variable": "Taşkın yayılımı ve geçit kapanma durumu (düşük şiddet: yalnız yavaşlama)",
            "basis_type": "Sentetik elverişli referans",
            "threshold_method": "Yavaşlama çarpanı 1,5–2,0×; kapalı segment 0; erişim eşiği 5–15 dk araç",
            "cost_table": COST_TABLE_NOTE,
            "real_reference": "València EMSR773 AOI03 düşük yol etki duyarlılığı (closed_f_min=null) — https://mapping.emergency.copernicus.eu/activations/EMSR773/",
            "transfer_to_atlasova": "Kapanma oluşmayan düşük taşkın duyarlılığı Atlasova Nehir Ovası geçitlerine aktarıldı; gerçek kişi sayısı taşınmadı.",
            "model_rule": f"Etkilenen geçitlerin seyahat süresi çarpılır; tüm hastaneler ({HOSP_MERKEZ}, {HOSP_YENI}, {HOSP_OVA}) açık kalır.",
            "synthetic_notice": "SYNTHETIC: gerçek olayın ölüm, hasar veya kişi sayısı Atlasova'ya taşınmaz.",
        },
    }

    # 2. Orta (default): serial 2-segment bottleneck on Kuzey crossing (bridge 3 + approach 1 = 4) + interior streets (1)
    rules_med: dict[str, tuple[str, float | None, float, str]] = {
        SEG_BRIDGE_KUZEY: ("closed", None, COST_BRIDGE, "SYNTHETIC sel (orta): seri darboğaz 1/2 — Kuzey Köprüsü"),
        SEG_OVA_YAKLASIM: ("closed", None, COST_APPROACH, "SYNTHETIC sel (orta): seri darboğaz 2/2 — Nehir Ovası Yaklaşım Yolu"),
        SEG_BRIDGE_GUNEY: ("slow", 2.5, COST_BRIDGE, "SYNTHETIC sel (orta): Güney Köprüsü yavaş"),
    }
    for r in (2, 3, 7, 8):
        seg = _seg_between(city, f"n{r}_13", f"n{r}_14")
        if seg:
            rules_med[seg] = ("closed", None, COST_STREET, "SYNTHETIC sel (orta): Nehir Ovası iç sokak kapanması")
    sc_med = {
        "schema_version": SCHEMA_VERSION, "city_id": city.city_id,
        "scenario_id": "atlasova_a1_sel_orta", "label": "A1 Sel · Orta (referans · seri darboğaz)",
        "variant": "orta", "hazard_type": "flood", "kind": "SCENARIO", "network": "drive",
        "severity": "medium", "valid_time": None,
        "assumptions": [
            "SYNTHETIC: Nehir Ovası Kuzey bağlantısında seri 2 segmentli darboğaz (Kuzey Köprüsü 3 birim + Nehir Ovası Yaklaşım Yolu 1 birim = 4 birim).",
            "Tek başına bir segmenti açmak erişimi geri getirmez; iki segment birlikte açılınca ova kuzeyi hastaneye bağlanır.",
            "Güney Köprüsü yavaşlayarak açık kalır; Nehir Ovası Sağlık Tesisi güney yakada açık.",
            COST_TABLE_NOTE,
        ],
        "source_refs": [{"id": "atlasova_synthetic_generator", "kind": "SYNTHETIC", "url": None}],
        "edge_impacts": _impacts_for_segments(city, rules_med),
        "disabled_facility_ids": [], "facility_impacts": [],
        "basis_card": {
            "variant_level": "orta",
            "decision_variable": "Kuzey geçidi seri kapanması (köprü 3 + yaklaşım 1 = 4 birim) ve ova içi sokak kesintileri (1 birim)",
            "basis_type": "Kaynakla ilişkili sentetik referans (seri darboğaz testi A1)",
            "threshold_method": "2 ardışık kapalı segment (3+1=4 birim); bütçe 2'de erişim = 0, bütçe 4'te ikili onarım > 0",
            "cost_table": COST_TABLE_NOTE,
            "real_reference": "València 2024 DANA (AEMET raporu & CEMS EMSR773 AOI03 orta kural: closed f≥0,6) — https://www.aemet.es/es/conocermas/recursos_en_linea/publicaciones_y_estudios/estudios/detalles/episodio_dana_oct_nov24",
            "transfer_to_atlasova": "Köprü ve yaklaşım yolunun birlikte kesildiği koridor örüntüsü Atlasova'ya deterministik olarak kurgulandı.",
            "model_rule": "Kapalı kenarlar graftan çıkarılır; greedy genişletilmiş çift ileri bakışla seri darboğazı birlikte açar (step_group ile işaretli).",
            "synthetic_notice": "SYNTHETIC: gerçek olayın ölüm, hasar veya kişi sayısı Atlasova'ya taşınmaz.",
        },
    }

    # 3. Cok kotu: both crossings closed (Kuzey 3+1=4, Guney 3) + HOSP_OVA disabled (scenario assumption)!
    rules_bad = dict(rules_med)
    rules_bad[SEG_BRIDGE_GUNEY] = ("closed", None, COST_BRIDGE, "SYNTHETIC sel (çok kötü): Güney Köprüsü kapalı")
    for r in (11, 12, 14):
        seg = _seg_between(city, f"n{r}_12", f"n{r}_13")
        if seg:
            rules_bad[seg] = ("closed", None, COST_STREET, "SYNTHETIC sel (çok kötü): Güney Ova taşkın kapanması")
    sc_bad = {
        "schema_version": SCHEMA_VERSION, "city_id": city.city_id,
        "scenario_id": "atlasova_a1_sel_cok_kotu", "label": "A1 Sel · Çok kötü (stres · hastane devre dışı)",
        "variant": "cok_kotu", "hazard_type": "flood", "kind": "SCENARIO", "network": "drive",
        "severity": "high", "valid_time": None,
        "assumptions": [
            f"SYNTHETIC stres: her iki nehir geçidi kapalı (Kuzey 3+1=4 birim, Güney 3 birim) ve Nehir Ovası Sağlık Tesisi ({HOSP_OVA}) senaryo varsayımı olarak devre dışı (yapısal model çıktısı değil).",
            "Devre dışı tesise giden yol erişim sayılmaz; doğu yaka batıdaki açık hastanelere köprü onarımıyla bağlanır.",
            COST_TABLE_NOTE,
        ],
        "source_refs": [{"id": "atlasova_synthetic_generator", "kind": "SYNTHETIC", "url": None}],
        "edge_impacts": _impacts_for_segments(city, rules_bad),
        "disabled_facility_ids": [HOSP_OVA],
        "facility_impacts": [{"facility_id": HOSP_OVA, "status": "disabled", "reason": "scenario_assumption_inside_flood_extent"}],
        "basis_card": {
            "variant_level": "cok_kotu",
            "decision_variable": f"İki nehir geçidinin kapanması (Kuzey 3+1, Güney 3) + {HOSP_OVA} tesisinin senaryo varsayımıyla devre dışı kalması",
            "basis_type": "Sentetik stres testi",
            "threshold_method": f"Kuzey seri darboğaz (3+1=4) + Güney Köprüsü (3) + iç sokaklar (1) kapalı; hastane devre dışı = senaryo varsayımı (yapısal model çıktısı değil)",
            "cost_table": COST_TABLE_NOTE,
            "real_reference": "València EMSR773 yüksek etki duyarlılığı (closed f≥0,3) ve sel poligonu içi tesis kuralı",
            "transfer_to_atlasova": "Çift geçit kaybı ve taşkın alanı içi sağlık tesisi devre dışı kalması senaryosu.",
            "model_rule": f"disabled_facility_ids erişim kaynaklarından çıkarılır; doğu yakanın batıdaki {HOSP_MERKEZ} / {HOSP_YENI} hastanelerine bağlanması gerekir.",
            "synthetic_notice": "SYNTHETIC: gerçek olayın ölüm, hasar veya kişi sayısı Atlasova'ya taşınmaz.",
        },
    }

    for sc in (sc_good, sc_med, sc_bad):
        validate_flood(FloodScenario.from_dict(sc), city)
    return [sc_good, sc_med, sc_bad]


def flood_polygon(n: int = N_DEFAULT) -> dict[str, Any]:
    w, s = _xy(1, RIVER_COL - 1)
    e, nn = _xy(14, RIVER_COL + 4)
    return {"type": "FeatureCollection", "kind": "SYNTHETIC",
            "metadata": {"kind": "SYNTHETIC", "source_id": "atlasova_synthetic_generator", "valid_time": None},
            "features": [{"type": "Feature", "properties": {"kind": "SCENARIO", "zone": "Nehir Ovası taşkın alanı",
                                                            "source": "SYNTHETIC"},
                          "geometry": {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, nn], [w, nn], [w, s]]]}}]}


def earthquake_scenarios(n: int = N_DEFAULT) -> list[dict[str, Any]]:
    """A3 Earthquake three variants (cok_iyi, orta, cok_kotu [hospital disabled])."""
    x_far, y_far = _xy(n // 2, -12)
    x_mid, y_mid = _xy(8, 8)     # Eski Merkez
    x_bad, y_bad = _xy(12, 13)   # Nehir Ovasi near ATL_HOSP_OVA
    return [
        {
            "id": "atlasova_a3_deprem_cok_iyi",
            "label": "A3 Deprem · Çok iyi (elverişli · M5,2 uzak)",
            "variant": "cok_iyi",
            "magnitude": 5.2, "lon": x_far, "lat": y_far, "depth_km": 15.0,
            "source": "SYNTHETIC: uzak M5,2 'olursa' senaryosu; hastane ve ana geçitler açık.",
            "basis_card": {
                "variant_level": "cok_iyi",
                "decision_variable": "Senaryo büyüklüğü (M5,2) ve merkez üssü uzaklığı",
                "basis_type": "Sentetik elverişli referans",
                "threshold_method": "M5,2 · derinlik 15 km · uzak merkez; gösterim amaçlı GMPE",
                "real_reference": "Manisa M5,4 Akhisar 2020 tekrar senaryosu (~45 km uzak, KOERİ) — reports/MANISA_GERCEK_KOSU.md",
                "transfer_to_atlasova": "Uzak orta büyüklükte olayın şehir merkezinde düşük kapanma olasılığı üretmesi örüntüsü.",
                "model_rule": "Gösterim amaçlı GMPE + köprü/yol kırılganlığı (Monte Carlo); tüm hastaneler açık.",
                "synthetic_notice": "SYNTHETIC: deprem tahmini değildir; gerçek hasar sayısı taşınmaz.",
            },
        },
        {
            "id": "atlasova_a3_deprem_orta",
            "label": "A3 Deprem · Orta (referans · M6,3 Eski Merkez)",
            "variant": "orta",
            "magnitude": 6.3, "lon": x_mid, "lat": y_mid, "depth_km": 10.0,
            "debris": True,
            "source": "SYNTHETIC: Eski Merkez yakınında M6,3 'olursa' senaryosu; köprü ve dar sokak moloz etkisi.",
            "basis_card": {
                "variant_level": "orta",
                "decision_variable": "Eski Merkez yakınında M6,3 sarsıntı ve köprü/dar sokak moloz kapanma olasılıkları",
                "basis_type": "Kaynakla ilişkili sentetik referans",
                "threshold_method": "M6,3 · derinlik 10 km · 20 Monte Carlo tekrarı · dar sokak moloz kapanması açık",
                "cost_table": COST_TABLE_NOTE,
                "real_reference": "AFAD TDTH Manisa DD-2 PGA 0,475 g & Manisa M6,5 senaryosu — reports/MANISA_GERCEK_KOSU.md",
                "transfer_to_atlasova": "Şehir merkezine yakın orta-şiddetli senaryonun köprü ve dar sokakları etkilemesi.",
                "model_rule": "Monte Carlo gerçekleşmelerinde ortalama ek erişimi maksimize eden sağlam onarım sırası.",
                "synthetic_notice": "SYNTHETIC: deprem tahmini değildir; kalibre yıkım modeli içermez.",
            },
        },
        {
            "id": "atlasova_a3_deprem_cok_kotu",
            "label": "A3 Deprem · Çok kötü (stres · M6,9 + dar sokak molozu + hastane varsayımı)",
            "variant": "cok_kotu",
            "magnitude": 6.9, "lon": x_mid, "lat": y_mid, "depth_km": 7.0,
            "debris": True,
            "disabled_facility_ids": [HOSP_OVA],
            "source": f"SYNTHETIC stres: Eski Merkez–Ova sığ M6,9 + dar sokak moloz kapanması + {HOSP_OVA} devre dışı (senaryo varsayımı, yapısal model çıktısı değil).",
            "basis_card": {
                "variant_level": "cok_kotu",
                "decision_variable": f"Sığ M6,9 sarsıntı + Eski Merkez dar sokak moloz kapanması + {HOSP_OVA} devre dışı (senaryo varsayımı, yapısal model çıktısı değil)",
                "basis_type": "Sentetik stres testi",
                "threshold_method": f"M6,9 · derinlik 7 km · dar sokak moloz kapanması (debris=true) · hastane devre dışı = senaryo varsayımı (yapısal model çıktısı değil)",
                "cost_table": COST_TABLE_NOTE,
                "real_reference": "AFAD/İBB-Kandilli büyük senaryo ve hastane işlevselliği sınırı (URUN_PLANI §4.2)",
                "transfer_to_atlasova": "Depremde dar sokak moloz kapanması hem Eski Merkez'i hem doğu yakayı etkiler; devre dışı hastaneye giden yol erişim sayılmaz.",
                "model_rule": f"{HOSP_OVA} senaryo varsayımıyla tüm tekrarlarda kaynak dışıdır (yapısal hasar modeli değildir); onarım yalnız açık hastanelere ({HOSP_MERKEZ}, {HOSP_YENI}) erişim kazandırır.",
                "synthetic_notice": "SYNTHETIC: deprem tahmini değildir; gerçek bina yıkımı veya can kaybı hesaplanmaz.",
            },
        },
    ]


def monthly_rainfall(start_year: int = 2000, years: int = 26, *, seed: int = 21) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    rows = []
    total = years * 12
    for i in range(total):
        y, m = start_year + i // 12, i % 12 + 1
        seasonal = 48 + 38 * math.cos(2 * math.pi * (m - 1) / 12)
        dry = 0.5 if i >= total - 18 else 1.0
        value = max(0.0, seasonal * dry * rng.lognormvariate(0, 0.30))
        rows.append({"month": f"{y:04d}-{m:02d}", "precip_mm": round(value, 1), "source": "SYNTHETIC"})
    return rows


def reservoirs(n: int = N_DEFAULT) -> list[dict[str, Any]]:
    x1, y1 = _xy(n - 2, n + 2)
    x2, y2 = _xy(n + 1, n - 3)
    return [
        {"reservoir_id": "ATL_BARAJ_1", "name": "Atlasova Ana Barajı", "lon": x1, "lat": y1,
         "capacity_hm3": 140.0, "serves_city": True, "source": "SYNTHETIC"},
        {"reservoir_id": "ATL_BARAJ_2", "name": "Kuzey Göleti", "lon": x2, "lat": y2,
         "capacity_hm3": 45.0, "serves_city": True, "source": "SYNTHETIC"},
    ]


def _sim_levels(rain: list[dict[str, Any]], *, mode: str, seed: int) -> list[dict[str, Any]]:
    """Generate deterministic reservoir fill % series for three A5 regimes:
    - cok_iyi: stays 65-85% (not_crossed_in_horizon)
    - orta: ends ~34% on a declining trend so forecast drops below 30% (date_computed)
    - cok_kotu: ends ~21% already below 30% alarm threshold (already_exceeded)
    """
    rng = random.Random(seed)
    rows = []
    total = len(rain)
    for rid, base_offset in (("ATL_BARAJ_1", 0.0), ("ATL_BARAJ_2", -4.0)):
        for i, row in enumerate(rain):
            y, mo = map(int, row["month"].split("-"))
            season = 8.0 * math.sin(2 * math.pi * (mo - 2) / 12)
            noise = rng.gauss(0, 0.9)
            tail = max(0, i - (total - 30))  # last 30 months
            if mode == "cok_iyi":
                val = 74.0 + season + base_offset + noise
            elif mode == "orta":
                # Steady historical ~68%, then gradual drawdown over last 30 months ending at ~35%
                val = 68.0 - 1.12 * tail + 0.7 * season + base_offset + noise
            else:  # cok_kotu
                # Multi-season drought ending at ~21% (already below 30% alarm!)
                val = 66.0 - 1.52 * tail + 0.6 * season + base_offset + noise
            val = min(98.0, max(6.0, val))
            rows.append({"date": date(y, mo, 1).isoformat(), "reservoir_id": rid, "fill_pct": round(val, 2),
                         "volume_hm3": None, "source": "SYNTHETIC"})
    return rows


def drought_variant_series(rain: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {
        "cok_iyi": _sim_levels(rain, mode="cok_iyi", seed=31),
        "orta": _sim_levels(rain, mode="orta", seed=32),
        "cok_kotu": _sim_levels(rain, mode="cok_kotu", seed=33),
    }


def drought_variants_spec() -> dict[str, Any]:
    return {
        "variants": [
            {
                "variant_id": "atlasova_a5_kuraklik_cok_iyi", "variant": "cok_iyi",
                "label": "A5 Kuraklık · Çok iyi (elverişli · eşik altı yok)",
                "levels_file": "reservoir_levels_cok_iyi.csv",
                "basis_card": {
                    "variant_level": "cok_iyi",
                    "decision_variable": "Aylık kapasite ağırlıklı baraj doluluk oranı (%)",
                    "basis_type": "Sentetik elverişli referans",
                    "threshold_method": "Kullanıcı alarm eşiği %30; doluluk ~%65–85 bandında kalır → ufukta eşik geçilmedi",
                    "real_reference": "Cape Town tarihsel baraj doluluğu yüksek sezon aralığı — https://capewater.co.za/storage-history.json",
                    "transfer_to_atlasova": "Islak mevsim dönüşü örüntüsü; gerçek baraj hacmi taşınmadı.",
                    "model_rule": "12 aylık tahmin ufkunda q0.1–q0.9 bandı %30 üstünde → 'not_crossed_in_horizon'.",
                    "synthetic_notice": "SYNTHETIC: baraj tahmini su kesintisi veya litre/kişi ihtiyacı değildir.",
                },
            },
            {
                "variant_id": "atlasova_a5_kuraklik_orta", "variant": "orta",
                "label": "A5 Kuraklık · Orta (referans · alarm tarihi hesaplandı)",
                "levels_file": "reservoir_levels.csv",
                "basis_card": {
                    "variant_level": "orta",
                    "decision_variable": "Azalan baraj doluluğu (~%35) ve 12 aylık tahminle %30 alarm geçiş ayı",
                    "basis_type": "Kaynakla ilişkili sentetik referans",
                    "threshold_method": "Alarm eşiği %30 (kullanıcı parametresi); kötümser q0.1 tahmini ufuk içinde eşiğe iner",
                    "real_reference": "Cape Town 2016–2017 düşüş dönemi (Water Outlook) — https://www.capetown.gov.za/media/w04oqo0q/water-outlook-september-2018.pdf",
                    "transfer_to_atlasova": "Çok mevsimli düşüşte ön hazırlık (su noktası kurulum son tarihi) planlama örüntüsü.",
                    "model_rule": "Sınamada en düşük MAE'li modelle 12 ay tahmin; q0.1'in %30 altına indiği ay son tarih olur.",
                    "synthetic_notice": "SYNTHETIC: baraj tahmini su kesintisi tarihi değildir.",
                },
            },
            {
                "variant_id": "atlasova_a5_kuraklik_cok_kotu", "variant": "cok_kotu",
                "label": "A5 Kuraklık · Çok kötü (stres · eşik zaten aşıldı)",
                "levels_file": "reservoir_levels_cok_kotu.csv",
                "basis_card": {
                    "variant_level": "cok_kotu",
                    "decision_variable": "Güncel baraj doluluğunun (%21) %30 alarm eşiğinin altında olması",
                    "basis_type": "Sentetik stres testi",
                    "threshold_method": "Güncel doluluk < %30 → 'already_exceeded' durumu",
                    "real_reference": "Cape Town 2018 krizi (~%20 doluluk aralığı) — https://capewater.co.za/storage-history.json",
                    "transfer_to_atlasova": "Eşiğin şimdiden aşıldığı durumun arayüzde ayrı etiketlenmesi testi.",
                    "model_rule": "Güncel doluluk < %30 ise tahmin beklenmeden 'Eşik zaten aşıldı' döndürülür.",
                    "synthetic_notice": "SYNTHETIC: su şebekesi arızası veya kesinti tarihi hesaplanmaz.",
                },
            },
            {
                "variant_id": "atlasova_a5_kuraklik_seri_eksik", "variant": "seri_eksik",
                "label": "A5/A7 Kuraklık · Baraj serisi eksik (yalnız yağış)",
                "levels_file": None,
                "basis_card": {
                    "variant_level": "seri_eksik",
                    "decision_variable": "Baraj doluluk serisinin olmaması (DEGRADED · yalnız SPI)",
                    "basis_type": "Eksik veri kabul testi (A5 / A7)",
                    "threshold_method": "Baraj serisi yok → 'missing_evidence' ('Alarm zamanı hesaplanamadı')",
                    "real_reference": "València ve Manisa mevcut koşuları (ERA5 yağış var, baraj serisi yok)",
                    "transfer_to_atlasova": "Boş doluluk serisinin asla güven verici 'ufukta yok' metnine dönüşmediğini kanıtlar.",
                    "model_rule": "Yalnız SPI-3/6 hesaplanır; alarm zamanı 'hesaplanamadı' olarak işaretlenir.",
                    "synthetic_notice": "SYNTHETIC: eksik veri sahte sayıyla doldurulmaz.",
                },
            },
        ],
    }


def urban_heat_grid(city: CityBundle, n: int = N_DEFAULT, *, seed: int = 41) -> dict[str, Any]:
    """A4 Heat + inequality grid: Eski Merkez has highest LST, lowest NDVI and highest elderly ratio,
    while Yeni Yaka has green park shade — so priority weighting shifts candidate ranking vs raw pop."""
    rng = random.Random(seed)
    half = SPACING_DEG / 2
    feats = []
    for c in sorted(city.core_demand(), key=lambda x: x.cell_id):
        if c.drive_node_id is None:
            continue
        r, col = map(int, c.cell_id[9:].split("_"))
        dist = _district_of(r, col)
        if dist == "Eski Merkez":
            lst = 40.5 + rng.gauss(0, 0.5)
            ndvi = max(0.02, 0.12 + rng.gauss(0, 0.03))
            elderly = round(0.28 + rng.uniform(0, 0.05), 3)
            imp = 88.0
        elif dist == "Nehir Ovası":
            lst = 36.5 + rng.gauss(0, 0.6)
            ndvi = max(0.08, 0.28 + rng.gauss(0, 0.04))
            elderly = round(0.16 + rng.uniform(0, 0.04), 3)
            imp = 65.0
        elif dist == "Yeni Yaka":
            lst = 31.0 + rng.gauss(0, 0.5)
            ndvi = min(0.82, 0.65 + rng.gauss(0, 0.04))
            elderly = round(0.08 + rng.uniform(0, 0.02), 3)
            imp = 35.0
        else:
            lst = 33.5 + rng.gauss(0, 0.5)
            ndvi = 0.45 + rng.gauss(0, 0.04)
            elderly = round(0.13 + rng.uniform(0, 0.03), 3)
            imp = 45.0
        x0, y0 = c.lon - half, c.lat - half
        feats.append({"type": "Feature", "properties": {
            "cell_id": c.cell_id, "district": dist, "lst_c": round(lst, 2), "ndvi": round(ndvi, 3),
            "elderly_pct": elderly, "impervious_pct": imp, "source": "SYNTHETIC"},
            "geometry": {"type": "Polygon", "coordinates": [[[round(x0, 6), round(y0, 6)],
                                                             [round(x0 + SPACING_DEG, 6), round(y0, 6)],
                                                             [round(x0 + SPACING_DEG, 6), round(y0 + SPACING_DEG, 6)],
                                                             [round(x0, 6), round(y0 + SPACING_DEG, 6)],
                                                             [round(x0, 6), round(y0, 6)]]]}})
    return {"type": "FeatureCollection", "kind": "SYNTHETIC",
            "description": "SYNTHETIC Atlasova ısı önceliği ızgarası (A4: Eski Merkez sıcak+kırılgan, Yeni Yaka yeşil).",
            "features": feats}


def greening_candidates(n: int = N_DEFAULT) -> dict[str, Any]:
    locs = [
        (6, 7, "tree_corridor", 2400, 1.0, "Eski Merkez Ana Cadde Ağaç Koridoru"),
        (9, 8, "shade_structure", 900, 1.0, "Eski Merkez Meydan Gölgeliği"),
        (11, 6, "tree_corridor", 1800, 2.0, "Eski Merkez Batı Sokak Gölgelendirme"),
        (5, 13, "shade_structure", 1200, 1.0, "Nehir Ovası Kuzey Gölgelik"),
        (12, 13, "tree_corridor", 2600, 2.0, "Nehir Ovası Güney Ağaç Koridoru"),
        (8, 15, "shade_structure", 1000, 1.0, "Doğu Ova Durak Gölgeliği"),
        (15, 7, "tree_corridor", 2000, 2.0, "Kuzey Sırtı Yürüyüş Koridoru"),
        (4, 3, "shade_structure", 800, 1.0, "Yeni Yaka Park Eki"),
    ]
    return {"type": "FeatureCollection", "kind": "SYNTHETIC", "features": [
        {"type": "Feature", "properties": {
            "candidate_id": f"ATL-G{i:03d}", "name": name, "intervention_type": kind,
            "area_m2": area, "cost_units": cost, "source": "SYNTHETIC"},
         "geometry": {"type": "Point", "coordinates": list(_xy(r, c))}}
        for i, (r, c, kind, area, cost, name) in enumerate(locs, start=1)
    ]}


def build_atlasova_whatif(
    city: CityBundle,
    rainfall: dict[str, Any] | None = None,
    levels: dict[str, Any] | None = None,
    *,
    threshold_s: float = 600.0,
    budget_units: float = 4.0,
) -> dict[str, Any]:
    """Precompute Atlasova A2 interactive mitigation & stress matrix (1x vs 2x flood, 0.5x-2x rain)."""
    from resilience.whatif import drought_whatif, flood_whatif

    sc_by_id = {sc["scenario_id"]: sc for sc in flood_scenarios(city)}
    sc_1x = sc_by_id["atlasova_a1_sel_orta"]
    sc_2x = sc_by_id["atlasova_a1_sel_cok_kotu"]

    intensities = [
        {"id": "1x", "label": "1× Beklenen taşkın (A1 Orta)", "scenario_id": sc_1x["scenario_id"],
         "note": "Kuzey geçidi seri darboğaz (2 segment kapalı); Güney Köprüsü ve Nehir Ovası Sağlık Tesisi açık."},
        {"id": "2x", "label": "2× Beklenenden 2 kat şiddetli taşkın (A1 Çok kötü)", "scenario_id": sc_2x["scenario_id"],
         "note": "Her iki nehir geçidi kapalı ve Nehir Ovası Sağlık Tesisi taşkın altında devre dışı."},
    ]
    mitigations = [
        {"id": "none", "label": "Önlem yok (mevcut durum)", "cost_note": "0 birim",
         "protected_segments": [], "protect_hospitals": False},
        {"id": "kuzey_kopru", "label": "Kuzey geçidi yükseltildi", "cost_note": "4 birim ön yatırım (köprü 3 + yaklaşım 1)",
         "protected_segments": [SEG_BRIDGE_KUZEY, SEG_OVA_YAKLASIM], "protect_hospitals": False},
        {"id": "hastane_koruma", "label": "Hastane taşkın bariyeri", "cost_note": "tesis koruması",
         "protected_segments": [], "protect_hospitals": True},
        {"id": "ikisi_birlikte", "label": "Kuzey geçidi + hastane bariyeri", "cost_note": "birleşik önlem",
         "protected_segments": [SEG_BRIDGE_KUZEY, SEG_OVA_YAKLASIM], "protect_hospitals": True},
    ]

    matrix = []
    for inten, sc in (("1x", sc_1x), ("2x", sc_2x)):
        for m in mitigations:
            res = flood_whatif(
                city, sc_1x,
                protected_segments=m["protected_segments"],
                protect_hospitals=m["protect_hospitals"],
                stress_multiplier=1.0 if inten == "1x" else 2.0,
                stress_scenario=sc,
                threshold_s=threshold_s,
                budget_units=budget_units,
                grouping="segment",
            )
            matrix.append({"intensity_id": inten, "mitigation_id": m["id"], **res})

    drought_items = []
    if rainfall is not None:
        rain_specs = [
            ("0.5x", 0.5, "0,5× Yarı yağış (şiddetli kuraklık)"),
            ("1x", 1.0, "1× Referans yağış"),
            ("1.5x", 1.5, "1,5× Yağışlı dönem"),
            ("2x", 2.0, "2× Beklenenden 2 kat yağış"),
        ]
        for rid, mult, label in rain_specs:
            dr = drought_whatif(rainfall, levels, rain_multiplier=mult, tail_months=24, use_timesfm=False)
            drought_items.append({
                "id": rid, "multiplier": mult, "label": label,
                "baseline": dr["baseline"], "stressed": dr["stressed"],
                "tail_months": dr["tail_months"],
            })

    return {
        "city_id": city.city_id,
        "flood_whatif": {
            "title": "A2 · Belediye Önlemi ve 2× Taşkın Stres Testi (SYNTHETIC)",
            "threshold_min": round(threshold_s / 60.0, 2),
            "budget_units": budget_units,
            "intensities": intensities,
            "mitigations": mitigations,
            "matrix": matrix,
            "disclaimer": (
                "Hidrolik taşkın yayılım modeli değildir; 1× ve 2× sentetik dış taşkın senaryoları aynı "
                "belediye önlemleri altında kıyaslanır. Sayılar 'senaryoda ek erişim korunan/kazanan "
                "tahmini nüfus'tur; kurtarılan kişi değildir."
            ),
        },
        "drought_whatif": {
            "title": "Yağış Stresi Duyarlılık Testi (0,5× – 2× · SYNTHETIC)",
            "tail_months": 24,
            "multipliers": drought_items,
            "disclaimer": (
                "Hidrolojik havza veya su şebekesi modeli değildir; son 24 aylık yağış ve doluluk eğilimi "
                "duyarlılık amaçlı ölçeklenir. Baraj tahmini su kesintisi tarihi değildir."
            ),
        },
    }

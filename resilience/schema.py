"""Ortak veri sözleşmesi v2 (sahibi: kişi 1).

Bu modül üç rolün paylaştığı nesneleri ve doğrulama kurallarını tanımlar:
CityBundle (manifest, drive/walk MultiDiGraph, demand, facilities, core) ve
FloodScenario. Kurallar AGENTS dosyalarındaki "Ortak dosya ve veri API'si"
tablosundan gelir; sözleşmeyi tek taraflı değiştirmeyin.

Temel kurallar:
- Düğüm ID'leri ve edge key'leri string. Graflar yönlü MultiDiGraph.
- travel_time_s ve length_m sonlu ve >= 0. Her edge'de physical_segment_id var.
- JSON'da NaN/Infinity yok (bkz. dumps_strict / loads_strict).
- Bilinmeyen optional alanlar None (JSON'da null).
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import networkx as nx

SCHEMA_VERSION = "2"
CRS_EXPORT = "EPSG:4326"
NETWORKS = ("drive", "walk")

SOURCE_KINDS = frozenset({"OBSERVED", "MODEL_ESTIMATE", "FORECAST", "SCENARIO", "SYNTHETIC"})
# water_point_*: opsiyonel genişleme (Faz 4, kuraklık/su dağıtım noktası). Mevcut türler değişmedi.
# greening_*: opsiyonel genişleme (ağaçlandırma/gölgelendirme adayları).
FACILITY_TYPES = frozenset({"hospital", "cooling_candidate", "cooling_existing",
                            "water_point_candidate", "water_point_existing",
                            "greening_candidate", "greening_existing"})
AVAILABILITY = frozenset({"observed", "assumed", "unknown"})
EDGE_STATUS = frozenset({"open", "slow", "closed"})
# snapped: node_id dolu. too_far: en yakın düğüm snap limitinin dışında.
# unmapped: ağa bağlanamadı / konum yok.
SNAP_STATUS = frozenset({"snapped", "too_far", "unmapped"})


class ContractError(ValueError):
    """Veri sözleşmesi ihlali. Mesaj hangi nesne ve alanın bozuk olduğunu söyler."""


# --------------------------------------------------------------------------- #
# JSON yardımcıları
# --------------------------------------------------------------------------- #
def _reject_constant(name: str) -> Any:
    raise ContractError(f"JSON içinde izin verilmeyen sayı: {name} (NaN/Infinity yasak)")


def loads_strict(text: str) -> Any:
    """NaN/Infinity içeren JSON'u reddeden json.loads."""
    return json.loads(text, parse_constant=_reject_constant)


def dumps_strict(obj: Any, **kwargs: Any) -> str:
    """NaN/Infinity yazmayı reddeden json.dumps (ValueError fırlatır)."""
    kwargs.setdefault("indent", 2)
    kwargs.setdefault("ensure_ascii", False)
    return json.dumps(obj, allow_nan=False, **kwargs)


def read_json(path: str | Path) -> Any:
    return loads_strict(Path(path).read_text(encoding="utf-8"))


def write_json(obj: Any, path: str | Path) -> None:
    Path(path).write_text(dumps_strict(obj) + "\n", encoding="utf-8", newline="\n")


def _is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _opt_str(x: Any) -> str | None:
    return None if x is None else str(x)


# --------------------------------------------------------------------------- #
# Nesneler
# --------------------------------------------------------------------------- #
@dataclass
class DatasetRecord:
    """Manifest içindeki tek veri kaynağı kaydı (provenance)."""

    id: str
    url: str | None
    version: str | None  # sürüm veya tarih
    units: str | None
    resolution: str | None
    kind: str  # SOURCE_KINDS
    license: str | None
    sha256: str | None
    status: str  # ör. downloaded / derived / generated / failed / missing
    limitations: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "DatasetRecord":
        lim = d.get("limitations") or []
        if isinstance(lim, str):
            lim = [lim]
        return cls(
            id=str(d["id"]),
            url=d.get("url"),
            version=_opt_str(d.get("version")),
            units=d.get("units"),
            resolution=_opt_str(d.get("resolution")),
            kind=str(d["kind"]),
            license=d.get("license"),
            sha256=d.get("sha256"),
            status=str(d["status"]),
            limitations=list(lim),
        )


@dataclass
class Manifest:
    schema_version: str
    city_id: str
    core_bbox: list[float]  # [west, south, east, north], EPSG:4326
    crs: str
    population_year: int | None
    datasets: list[DatasetRecord]
    kind: str = "SCENARIO"  # paketin genel türü; fixture için SYNTHETIC
    buffer_m: float | None = None
    metric_crs: str | None = None
    notes: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Manifest":
        missing = [k for k in ("schema_version", "city_id", "core_bbox", "crs", "datasets") if k not in d]
        if missing:
            raise ContractError(f"manifest.json eksik alan(lar): {missing}")
        return cls(
            schema_version=str(d["schema_version"]),
            city_id=str(d["city_id"]),
            core_bbox=[float(v) for v in d["core_bbox"]],
            crs=str(d["crs"]),
            population_year=d.get("population_year"),
            datasets=[DatasetRecord.from_dict(x) for x in d["datasets"]],
            kind=str(d.get("kind", "SCENARIO")),
            buffer_m=d.get("buffer_m"),
            metric_crs=d.get("metric_crs"),
            notes=list(d.get("notes") or []),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DemandCell:
    """Bir nüfus hücresi. pop_est = kişi/hücre model tahmini, anlık kişi sayısı değil."""

    cell_id: str
    pop_est: float
    lon: float
    lat: float
    in_core: bool
    drive_node_id: str | None
    walk_node_id: str | None
    snap_status: dict[str, str]  # {"drive": ..., "walk": ...}
    snap_distance_m: dict[str, float | None] = field(default_factory=dict)

    def node_id(self, network: str) -> str | None:
        return self.drive_node_id if network == "drive" else self.walk_node_id


@dataclass
class Facility:
    facility_id: str
    type: str  # FACILITY_TYPES
    lon: float
    lat: float
    drive_node_id: str | None
    walk_node_id: str | None
    availability: str  # AVAILABILITY
    capacity: float | None
    cost_units: float | None
    source: str
    name: str | None = None

    def node_id(self, network: str) -> str | None:
        return self.drive_node_id if network == "drive" else self.walk_node_id


@dataclass
class EdgeImpact:
    u: str
    v: str
    key: str
    physical_segment_id: str
    status: str  # EDGE_STATUS
    multiplier: float | None  # >= 1; closed için None olabilir
    reopen_cost_units: float  # > 0, fiziksel segment başına (her yönde aynı değer tekrarlanır)
    reason: str

    @property
    def edge(self) -> tuple[str, str, str]:
        return (self.u, self.v, self.key)


@dataclass
class FloodScenario:
    schema_version: str
    city_id: str
    scenario_id: str
    hazard_type: str
    kind: str
    valid_time: str | None
    assumptions: list[str]
    source_refs: list[dict[str, Any]]
    edge_impacts: list[EdgeImpact]
    network: str = "drive"  # etkilerin uygulandığı graf
    severity: str | None = None
    # Opsiyonel genişleme: senaryo boyunca devre dışı tesisler (ör. sel alanındaki hastaneler).
    disabled_facility_ids: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "FloodScenario":
        need = ("schema_version", "city_id", "scenario_id", "hazard_type", "kind",
                "assumptions", "source_refs", "edge_impacts")
        missing = [k for k in need if k not in d]
        if missing:
            raise ContractError(f"flood scenario eksik alan(lar): {missing}")
        impacts = []
        for i, e in enumerate(d["edge_impacts"]):
            try:
                impacts.append(EdgeImpact(
                    u=str(e["u"]), v=str(e["v"]), key=str(e["key"]),
                    physical_segment_id=str(e["physical_segment_id"]),
                    status=str(e["status"]),
                    multiplier=e.get("multiplier"),
                    reopen_cost_units=e["reopen_cost_units"],
                    reason=str(e.get("reason", "")),
                ))
            except KeyError as exc:
                raise ContractError(f"edge_impacts[{i}] eksik alan: {exc}") from None
        return cls(
            schema_version=str(d["schema_version"]),
            city_id=str(d["city_id"]),
            scenario_id=str(d["scenario_id"]),
            hazard_type=str(d["hazard_type"]),
            kind=str(d["kind"]),
            valid_time=d.get("valid_time"),
            assumptions=list(d["assumptions"]),
            source_refs=list(d["source_refs"]),
            edge_impacts=impacts,
            network=str(d.get("network", "drive")),
            severity=d.get("severity"),
            disabled_facility_ids=[str(x) for x in d.get("disabled_facility_ids") or []],
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def segment_costs(self) -> dict[str, float]:
        """physical_segment_id -> tek seferlik yeniden açma maliyeti (closed/slow segmentler)."""
        return {e.physical_segment_id: e.reopen_cost_units
                for e in self.edge_impacts if e.status != "open"}


@dataclass
class CityBundle:
    manifest: Manifest
    drive: nx.MultiDiGraph
    walk: nx.MultiDiGraph
    demand: list[DemandCell]
    facilities: list[Facility]
    core: dict[str, Any]  # GeoJSON FeatureCollection, EPSG:4326
    root: Path | None = None

    @property
    def city_id(self) -> str:
        return self.manifest.city_id

    def graph(self, network: str) -> nx.MultiDiGraph:
        if network not in NETWORKS:
            raise ContractError(f"bilinmeyen network: {network!r} (drive/walk)")
        return self.drive if network == "drive" else self.walk

    def core_demand(self) -> list[DemandCell]:
        return [c for c in self.demand if c.in_core]

    def facilities_of(self, *types: str) -> list[Facility]:
        return [f for f in self.facilities if f.type in types]

    def population_summary(self, network: str = "drive") -> dict[str, float]:
        """Core nüfusun ağa bağlı (mapped) / bağlanamayan (unmapped) dağılımı, kişi."""
        cells = self.core_demand()
        total = float(sum(c.pop_est for c in cells))
        mapped = float(sum(c.pop_est for c in cells if c.node_id(network) is not None))
        return {"total_pop": total, "mapped_pop": mapped, "unmapped_pop": total - mapped}

    def snap_summary(self, network: str = "drive") -> dict[str, float]:
        """Core nüfusun snap durumuna göre dağılımı, kişi: snapped + too_far + unmapped = total.

        population_summary'deki unmapped_pop = too_far + unmapped (ikisi birlikte).
        """
        cells = self.core_demand()
        out = {"total_pop": float(sum(c.pop_est for c in cells))}
        for s in sorted(SNAP_STATUS):
            out[f"{s}_pop"] = float(sum(c.pop_est for c in cells if c.snap_status.get(network) == s))
        return out


# --------------------------------------------------------------------------- #
# Doğrulama
# --------------------------------------------------------------------------- #
def validate_graph(G: nx.MultiDiGraph, network: str) -> None:
    where = f"{network}.graphml"
    if not isinstance(G, nx.MultiDiGraph):
        raise ContractError(f"{where}: MultiDiGraph bekleniyor, {type(G).__name__} geldi")
    for n, data in G.nodes(data=True):
        if not isinstance(n, str):
            raise ContractError(f"{where}: düğüm ID string değil: {n!r}")
        for coord in ("x", "y"):
            if not _is_number(data.get(coord)):
                raise ContractError(f"{where}: düğüm {n} için {coord} sonlu sayı değil: {data.get(coord)!r}")
    for u, v, k, data in G.edges(keys=True, data=True):
        if not isinstance(k, str):
            raise ContractError(f"{where}: edge ({u},{v},{k!r}) key string değil")
        for attr in ("length_m", "travel_time_s"):
            val = data.get(attr)
            if not _is_number(val) or val < 0:
                raise ContractError(f"{where}: edge ({u},{v},{k}) {attr} sonlu ve >= 0 olmalı: {val!r}")
        seg = data.get("physical_segment_id")
        if not isinstance(seg, str) or not seg:
            raise ContractError(f"{where}: edge ({u},{v},{k}) physical_segment_id eksik")


def _check_node_ref(obj: str, network: str, node: str | None, G: nx.MultiDiGraph) -> None:
    if node is not None and node not in G:
        raise ContractError(f"{obj}: {network}_node_id={node!r} {network} grafında yok")


def validate_demand(cells: list[DemandCell], drive: nx.MultiDiGraph, walk: nx.MultiDiGraph) -> None:
    seen: set[str] = set()
    for c in cells:
        obj = f"demand cell {c.cell_id!r}"
        if c.cell_id in seen:
            raise ContractError(f"{obj}: cell_id tekrar ediyor")
        seen.add(c.cell_id)
        if not _is_number(c.pop_est) or c.pop_est < 0:
            raise ContractError(f"{obj}: pop_est sonlu ve >= 0 olmalı: {c.pop_est!r}")
        if not (_is_number(c.lon) and _is_number(c.lat)):
            raise ContractError(f"{obj}: koordinat geçersiz")
        if not isinstance(c.in_core, bool):
            raise ContractError(f"{obj}: in_core bool olmalı")
        for net, G in (("drive", drive), ("walk", walk)):
            node = c.node_id(net)
            _check_node_ref(obj, net, node, G)
            status = c.snap_status.get(net)
            if status not in SNAP_STATUS:
                raise ContractError(f"{obj}: snap_status[{net}] geçersiz: {status!r}")
            if (node is not None) != (status == "snapped"):
                raise ContractError(f"{obj}: {net}_node_id ile snap_status[{net}]={status!r} tutarsız")


def validate_facilities(facs: list[Facility], drive: nx.MultiDiGraph, walk: nx.MultiDiGraph) -> None:
    seen: set[str] = set()
    for f in facs:
        obj = f"facility {f.facility_id!r}"
        if f.facility_id in seen:
            raise ContractError(f"{obj}: facility_id tekrar ediyor")
        seen.add(f.facility_id)
        if f.type not in FACILITY_TYPES:
            raise ContractError(f"{obj}: type geçersiz: {f.type!r} ({sorted(FACILITY_TYPES)})")
        if f.availability not in AVAILABILITY:
            raise ContractError(f"{obj}: availability geçersiz: {f.availability!r}")
        if f.capacity is not None and (not _is_number(f.capacity) or f.capacity < 0):
            raise ContractError(f"{obj}: capacity None veya >= 0 olmalı")
        if f.cost_units is not None and (not _is_number(f.cost_units) or f.cost_units <= 0):
            raise ContractError(f"{obj}: cost_units None veya > 0 olmalı")
        if not (_is_number(f.lon) and _is_number(f.lat)):
            raise ContractError(f"{obj}: koordinat geçersiz")
        _check_node_ref(obj, "drive", f.drive_node_id, drive)
        _check_node_ref(obj, "walk", f.walk_node_id, walk)


def validate_flood(sc: FloodScenario, city: CityBundle | None = None) -> None:
    obj = f"flood scenario {sc.scenario_id!r}"
    if sc.schema_version != SCHEMA_VERSION:
        raise ContractError(f"{obj}: schema_version {sc.schema_version!r} != {SCHEMA_VERSION!r}")
    # "earthquake": opsiyonel genişleme (Faz 5); aynı ağ bozulması formatını kullanır.
    if sc.hazard_type not in ("flood", "earthquake"):
        raise ContractError(f"{obj}: hazard_type 'flood' veya 'earthquake' olmalı")
    if sc.kind != "SCENARIO":
        raise ContractError(f"{obj}: kind 'SCENARIO' olmalı (gözlenen alan kaynağı source_refs'te ayrı)")
    G = None
    if city is not None:
        if sc.city_id != city.city_id:
            raise ContractError(f"{obj}: city_id {sc.city_id!r} != {city.city_id!r}")
        G = city.graph(sc.network)
    if city is not None:
        known = {f.facility_id for f in city.facilities}
        unknown = [f for f in sc.disabled_facility_ids if f not in known]
        if unknown:
            raise ContractError(f"{obj}: disabled_facility_ids bilinmeyen tesis(ler): {unknown}")
    seen: set[tuple[str, str, str]] = set()
    seg_cost: dict[str, float] = {}
    for e in sc.edge_impacts:
        eo = f"{obj}: edge ({e.u},{e.v},{e.key})"
        if e.edge in seen:
            raise ContractError(f"{eo} iki kez listelenmiş")
        seen.add(e.edge)
        if e.status not in EDGE_STATUS:
            raise ContractError(f"{eo} status geçersiz: {e.status!r}")
        if e.multiplier is None:
            if e.status != "closed":
                raise ContractError(f"{eo} multiplier yalnız closed için null olabilir")
        elif not _is_number(e.multiplier) or e.multiplier < 1:
            raise ContractError(f"{eo} multiplier >= 1 olmalı: {e.multiplier!r}")
        if not _is_number(e.reopen_cost_units) or e.reopen_cost_units <= 0:
            raise ContractError(f"{eo} reopen_cost_units > 0 olmalı")
        prev = seg_cost.setdefault(e.physical_segment_id, e.reopen_cost_units)
        if prev != e.reopen_cost_units:
            raise ContractError(f"{eo} aynı physical_segment_id={e.physical_segment_id!r} için farklı maliyet")
        if G is not None:
            if not G.has_edge(e.u, e.v, e.key):
                raise ContractError(f"{eo} {sc.network} grafında yok")
            gseg = G.edges[e.u, e.v, e.key].get("physical_segment_id")
            if gseg != e.physical_segment_id:
                raise ContractError(f"{eo} physical_segment_id grafta {gseg!r}, senaryoda {e.physical_segment_id!r}")


def validate_city(city: CityBundle) -> None:
    m = city.manifest
    if m.schema_version != SCHEMA_VERSION:
        raise ContractError(f"manifest schema_version {m.schema_version!r} != {SCHEMA_VERSION!r}")
    if m.crs != CRS_EXPORT:
        raise ContractError(f"manifest crs {m.crs!r} != {CRS_EXPORT!r}")
    w, s, e, n = m.core_bbox
    if not (w < e and s < n):
        raise ContractError(f"manifest core_bbox geçersiz: {m.core_bbox}")
    for d in m.datasets:
        if d.kind not in SOURCE_KINDS:
            raise ContractError(f"dataset {d.id!r}: kind geçersiz: {d.kind!r} ({sorted(SOURCE_KINDS)})")
    validate_graph(city.drive, "drive")
    validate_graph(city.walk, "walk")
    validate_demand(city.demand, city.drive, city.walk)
    validate_facilities(city.facilities, city.drive, city.walk)

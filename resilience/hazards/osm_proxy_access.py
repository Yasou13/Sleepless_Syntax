"""Uniform cooling/shade access scenario on documented OSM proxies."""

from resilience.optimize import plan
from resilience.schema import SCHEMA_VERSION


def build_proxy_access_scenario(city):
    """No forecast, heat-island or health weights are inferred from proxy data."""
    source_refs = ([{"kind": "SYNTHETIC", "source": "SYNTHETIC test girdisi"}]
                   if city.manifest.kind == "SYNTHETIC" else
                   [{"kind": "OBSERVED", "source": "OSM_proxy"}, {"kind": "MODEL_ESTIMATE", "source": "WorldPop"}])
    return {"schema_version": SCHEMA_VERSION, "city_id": city.city_id,
            "scenario_id": "heat", "hazard_type": "heat", "kind": "SCENARIO",
            "access_basis": "osm_proxy", "weighting": "uniform",
            "source_refs": source_refs,
            "assumptions": ["Mevcut OSM park/bahçeleri varsayılan açık serinleme proxy'sidir.",
                            "Adaylar OSM meydanları ve yaya düğümlerinde varsayımsal gölge/ağaçlandırma noktalarıdır.",
                            "Üniform ağırlık; sıcaklık, kapasite, gölge alanı veya sağlık sonucu modellenmedi."],
            "demand_weights": [{"cell_id": c.cell_id, "weight": 1.0} for c in city.core_demand()],
            "candidate_facility_ids": [f.facility_id for f in city.facilities_of("cooling_candidate")]}


def run_proxy_access(city, budgets, thresholds, *, time_budget_s=30):
    """Run the existing optimizer and keep per-cell access status for web maps."""
    scenario = build_proxy_access_scenario(city)
    rows, maps = [], {}
    for threshold in thresholds:
        for budget in budgets:
            result = plan(city, scenario, budget, threshold * 60, max_candidates=60,
                          time_budget_s=time_budget_s, seed=42)
            rows.append(result)
            before, after = result["before"]["cell_access"], result["after"]["cell_access"]
            maps[f"{float(threshold):g}|{float(budget):g}"] = {
                cid: "unmapped" if cell["unmapped"] else "existing" if before[cid]["accessible"] else
                "gained" if cell["accessible"] else "inaccessible"
                for cid, cell in after.items()}
    return scenario, rows, maps

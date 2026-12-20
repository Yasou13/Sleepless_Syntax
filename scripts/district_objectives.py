"""E07 + E08 on Atlasova: district totals and three planning objectives.

E07: every core population cell is matched to a district polygon (districts_geojson). For normal,
after-flood and after-plan states the district sums plus the population outside any district equal the
city totals of calculate_access. E08: with the same candidates, costs, budget and threshold, three
objectives are solved by exhaustive search and compared district by district:
  population      - most people with hospital access in the main case
  least_served    - the best coverage share in the worst-served district (main case)
  robust          - the best worst-case access over all flood cases of the city
Writes web/public/data/atlasova/district_objectives.json and reports/final/MAHALLE_HEDEFLERI.md.
Real cities need neighbourhood boundaries (E07 is open for them).

    python scripts/district_objectives.py
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from resilience.access import calculate_access  # noqa: E402
from resilience.atlasova import districts_geojson  # noqa: E402
from resilience.flood_opt import _without_facilities, apply_flood  # noqa: E402
from resilience.schema import dumps_strict  # noqa: E402
from resilience.server import _get_city, _load_base_scenario  # noqa: E402

CASES = ("atlasova_a1_sel_cok_iyi", "atlasova_a1_sel_orta", "atlasova_a1_sel_cok_kotu")
MAIN_CASE = "atlasova_a1_sel_cok_kotu"
BUDGET, THRESHOLD_S = 6.0, 600.0
OUTSIDE = "Mahalle dışı"


def district_of_cell(districts: dict) -> callable:
    boxes = []
    for f in districts["features"]:
        ring = f["geometry"]["coordinates"][0]
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        boxes.append((f["properties"]["district"], min(xs), max(xs), min(ys), max(ys)))

    def find(lon: float, lat: float) -> str:
        for name, x0, x1, y0, y1 in boxes:
            if x0 <= lon <= x1 and y0 <= lat <= y1:
                return name
        return OUTSIDE
    return find


def by_district(access: dict, cell_district: dict[str, str]) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for cid, c in access["cell_access"].items():
        d = out.setdefault(cell_district[cid], {"pop": 0.0, "accessible": 0.0, "unmapped": 0.0})
        d["pop"] += c["pop_est"]
        if c["unmapped"]:
            d["unmapped"] += c["pop_est"]
        elif c["accessible"]:
            d["accessible"] += c["pop_est"]
    return out


def scenario_access(city, sc: dict, repaired: frozenset) -> dict:
    impacts = [i for i in sc["edge_impacts"] if i["physical_segment_id"] not in repaired]
    disabled = sc.get("disabled_facility_ids") or []
    view = _without_facilities(city, disabled) if disabled else city
    return calculate_access(view, apply_flood(city.drive, impacts), "hospital", THRESHOLD_S)


def solve() -> dict:
    city = _get_city("atlasova")
    find = district_of_cell(districts_geojson())
    cell_district = {c.cell_id: find(c.lon, c.lat) for c in city.demand if c.in_core}
    scs = {c: _load_base_scenario(city, "atlasova", "flood", c) for c in CASES}
    costs = {}
    for sc in scs.values():
        for i in sc["edge_impacts"]:
            if i["status"] == "closed":
                costs[i["physical_segment_id"]] = float(i.get("reopen_cost_units") or 0.0)
    cands = sorted(costs)
    subsets = [frozenset(s) for k in range(len(cands) + 1) for s in itertools.combinations(cands, k)
               if sum(costs[x] for x in s) <= BUDGET + 1e-9]
    cache: dict = {}

    def acc(case: str, s: frozenset) -> dict:
        key = (case, s & frozenset(i["physical_segment_id"] for i in scs[case]["edge_impacts"]))
        if key not in cache:
            cache[key] = scenario_access(city, scs[case], key[1])
        return cache[key]

    def least_share(s: frozenset) -> float:
        dd = by_district(acc(MAIN_CASE, s), cell_district)
        return min(v["accessible"] / v["pop"] for k, v in dd.items() if k != OUTSIDE and v["pop"] > 0)

    total = lambda s: acc(MAIN_CASE, s)["accessible_pop_est"]  # noqa: E731
    worst = lambda s: min(acc(c, s)["accessible_pop_est"] for c in CASES)  # noqa: E731
    cost = lambda s: sum(costs[x] for x in s)  # noqa: E731
    # Ties: more people, then lower cost, then candidate ids, so the result is reproducible.
    picks = {
        "population": max(subsets, key=lambda s: (total(s), -cost(s), sorted(s))),
        "least_served": max(subsets, key=lambda s: (round(least_share(s), 6), total(s), -cost(s), sorted(s))),
        "robust": max(subsets, key=lambda s: (worst(s), total(s), -cost(s), sorted(s))),
    }
    before = calculate_access(city, city.drive, "hospital", THRESHOLD_S)
    disrupted = acc(MAIN_CASE, frozenset())
    states = {"normal": before, "disrupted": disrupted}
    states.update({f"after_{k}": acc(MAIN_CASE, s) for k, s in picks.items()})
    districts = {k: by_district(v, cell_district) for k, v in states.items()}
    totals = {k: {"accessible": v["accessible_pop_est"], "inaccessible_mapped": v["inaccessible_mapped_pop_est"],
                  "unmapped": v["unmapped_pop"], "total": v["total_pop"]} for k, v in states.items()}
    objectives = {k: {"chosen": sorted(s), "spent_units": cost(s), "main_case_accessible": total(s),
                      "worst_case_accessible": worst(s), "least_served_share": round(least_share(s), 4),
                      "by_case_accessible": {c: acc(c, s)["accessible_pop_est"] for c in CASES}}
                  for k, s in picks.items()}
    return {"schema_version": "district_objectives/v1", "city_id": "atlasova", "kind": "SCENARIO",
            "source_kinds": ["SCENARIO", "SYNTHETIC"], "main_case": MAIN_CASE, "cases": list(CASES),
            "budget_units": BUDGET, "threshold_min": THRESHOLD_S / 60, "candidates": costs,
            "subsets_searched": len(subsets), "outside_label": OUTSIDE,
            "totals": totals, "districts": districts, "objectives": objectives,
            "note": "Sentetik eğitim şehri. Tam arama; aynı aday, maliyet, bütçe ve eşik. Erişen tahmini nüfus, kurtarılan kişi değildir."}


def fmt(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")


def main() -> int:
    doc = solve()
    (ROOT / "web/public/data/atlasova/district_objectives.json").write_text(
        dumps_strict(doc, indent=None, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    names = sorted({d for st in doc["districts"].values() for d in st})
    label = {"population": "Nüfus", "least_served": "En az hizmet alan mahalle", "robust": "Çoklu senaryo dayanıklılığı"}
    L = ["# Mahalle eşleştirmesi ve hedef kıyası (E07, E08)", "", doc["note"], "",
         f"Ana vaka `{doc['main_case']}`, bütçe {fmt(doc['budget_units'])} birim, eşik {fmt(doc['threshold_min'])} dk, "
         f"{doc['subsets_searched']} aday kümesi tarandı.", "",
         "## E07 · Mahalle toplamları (erişen / nüfus)", "",
         "| Mahalle | Normal | Sel sonrası | " + " | ".join(f"Plan: {label[k]}" for k in doc["objectives"]) + " |",
         "|---|" + "---:|" * (2 + len(doc["objectives"]))]
    for n in names:
        row = [n] + [f"{fmt(doc['districts'][st].get(n, {}).get('accessible', 0))} / {fmt(doc['districts'][st].get(n, {}).get('pop', 0))}"
                     for st in doc["districts"]]
        L.append("| " + " | ".join(row) + " |")
    L += ["", "Her durumda mahalle toplamları ve mahalle dışı nüfus şehir toplamına eşittir (test: `test_e07_district_sums_match_city_totals`). "
          "Ağa eşlenmeyen nüfus: " + ", ".join(f"{k} {fmt(v['unmapped'])}" for k, v in doc["totals"].items()) + ".", "",
          "## E08 · Hedefler", "", "| Hedef | Seçilen | Harcanan | Ana vakada erişen | En kötü vakada erişen | En zayıf mahalle payı |",
          "|---|---|---:|---:|---:|---:|"]
    for k, o in doc["objectives"].items():
        share = f"{100 * o['least_served_share']:.1f}".replace(".", ",")
        L.append(f"| {label[k]} | {', '.join(o['chosen']) or '—'} | {fmt(o['spent_units'])} | {fmt(o['main_case_accessible'])} | "
                 f"{fmt(o['worst_case_accessible'])} | %{share} |")
    base = doc["districts"]["after_population"]
    L += ["", "## Hedef değişince kazanan ve kaybeden mahalleler (nüfus hedefine göre, ana vaka)", ""]
    for k in ("least_served", "robust"):
        other = doc["districts"][f"after_{k}"]
        diffs = [(n, other.get(n, {}).get("accessible", 0) - base.get(n, {}).get("accessible", 0)) for n in names]
        win = [f"{n} +{fmt(d)}" for n, d in diffs if d > 0.5]
        lose = [f"{n} −{fmt(-d)}" for n, d in diffs if d < -0.5]
        L.append(f"- **{label[k]}:** kazanan {', '.join(win) or 'yok'}; kaybeden {', '.join(lose) or 'yok'}.")
    L += ["", "Gerçek şehirlerde mahalle sınırı verisi (E07) ve aynı hesap gerekir; bu rapor yalnız Atlasova içindir.", ""]
    (ROOT / "reports/final/MAHALLE_HEDEFLERI.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

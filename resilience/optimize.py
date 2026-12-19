"""Budget-constrained restoration and coverage planning (contract v2).

Compatibility module: the code lives in resilience.search (shared searches),
resilience.flood_opt (flood/earthquake network restoration), resilience.coverage_opt
(heat/drought/greening coverage) and resilience.plan (public plan()). Existing
imports such as ``from resilience.optimize import plan`` keep working."""

from resilience.search import (  # noqa: F401
    _SearchTimeout, _Selection, _BudgetSearch, _percentage, _gain_metrics, _comparison, _random_trials,
    _random_comparison, _run_searches,
)
from resilience.flood_opt import (  # noqa: F401
    FloodState, _scenario_copy, _apply_impacts, apply_flood, _without_facilities, prepare_flood, restore,
    _apply_edges_temporarily, _undo_edges, _core_node_population, _FloodSearch, _shortest_path_tree, _carried,
    _impact_scores, _impact_ranking, _road_key, _group_segments, _intervention_label, _flood_steps, _plan_network,
)
from resilience.coverage_opt import (  # noqa: F401
    _heat_weights, _HeatDemand, _HeatSearch, _heat_gain_metrics, _heat_comparison, _heat_random_comparison,
    _COVERAGE_TYPES, _heat_candidates, _heat_source_kinds, _active_view, _heat_after, _coverage_steps, _plan_heat,
)
from resilience.plan import (  # noqa: F401
    COVERAGE_HAZARDS, NETWORK_HAZARDS, plan,
)

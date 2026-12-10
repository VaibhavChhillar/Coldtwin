"""Disruption scenario definitions, state modifiers, and seeded sampling."""

from __future__ import annotations

import random

from coldtwin.models import DistrictNetwork, Scenario

HEATWAVE_AREAS: dict[str, set[str]] = {
    "area_west": {"DEPOT_01", "HUB_01", "PHC_01", "PHC_02"},
    "area_east": {"HUB_02", "PHC_02", "PHC_03", "PHC_04", "PHC_05"},
}


def resolve_heatwave_nodes(target: str, network: DistrictNetwork) -> set[str]:
    """Resolve a heatwave target ('all', area name, or node ID) to affected node IDs."""
    all_ids = {n.id for n in network.nodes}
    if target == "all":
        return all_ids
    if target in HEATWAVE_AREAS:
        return HEATWAVE_AREAS[target] & all_ids
    if target in all_ids:
        affected = {target}
        for r in network.routes:
            if r.from_node == target:
                affected.add(r.to_node)
        return affected
    return set()


def resolve_washout_routes(target: str, network: DistrictNetwork) -> list[str]:
    """Resolve a road washout target (route code like 'R07', route id, or 'A->B') to route IDs."""
    matched: list[str] = []
    for r in network.routes:
        if (
            r.id == target
            or r.id.startswith(f"{target}_")
            or f"{r.from_node}->{r.to_node}" == target
        ):
            matched.append(r.id)
    return matched


def apply_active_scenarios_to_network(
    network: DistrictNetwork,
    scenarios: list[Scenario],
    sim_time_min: float,
    base_ambient_by_node: dict[str, float],
) -> None:
    """Reset scenario-modulated fields to baseline and apply all scenarios active at sim_time_min."""
    for route in network.routes:
        route.blocked = False
        route.delay_multiplier = 1.0

    for node in network.nodes:
        node.ambient_temp_c = base_ambient_by_node.get(node.id, node.ambient_temp_c)
        if node.has_cold_store:
            node.cold_store_active = True

    active = [
        s for s in scenarios if s.start_time <= sim_time_min < (s.start_time + s.duration)
    ]

    routes_by_id = {r.id: r for r in network.routes}
    nodes_by_id = {n.id: n for n in network.nodes}

    for scen in active:
        if scen.type == "road_washout":
            for rid in resolve_washout_routes(scen.target, network):
                r = routes_by_id[rid]
                if scen.severity >= 0.85:
                    r.blocked = True
                else:
                    mult = 1.0 + 4.0 * scen.severity
                    r.delay_multiplier = max(r.delay_multiplier, mult)

        elif scen.type == "heatwave":
            # Add +6 C to +16 C depending on severity.
            delta_c = 6.0 + 10.0 * scen.severity
            for nid in resolve_heatwave_nodes(scen.target, network):
                nodes_by_id[nid].ambient_temp_c = round(
                    nodes_by_id[nid].ambient_temp_c + delta_c, 3
                )

        elif scen.type == "hub_power_failure":
            node = nodes_by_id.get(scen.target)
            if node is not None and node.has_cold_store:
                node.cold_store_active = False


def sample_random_scenarios(
    seed: int,
    network: DistrictNetwork,
    num_scenarios: int | None = None,
) -> list[Scenario]:
    """Generate seeded random scenarios within plausible operational bounds."""
    rng = random.Random(seed)
    count = num_scenarios if num_scenarios is not None else rng.choice([1, 2, 2, 3])

    road_codes = sorted({r.id.rsplit("_", 1)[0] for r in network.routes})
    # Focus washouts on key trunk and ridge roads so disruptions stress real deliveries.
    hub_ids = [n.id for n in network.nodes if n.type == "hub"]
    heat_targets = ["all", "area_west", "area_east"] + hub_ids

    scenarios: list[Scenario] = []
    for idx in range(1, count + 1):
        scen_type = rng.choices(
            ["road_washout", "heatwave", "hub_power_failure"],
            weights=[0.45, 0.35, 0.20],
            k=1,
        )[0]
        start_time = round(rng.uniform(5.0, 80.0), 1)
        duration = round(rng.uniform(80.0, 220.0), 1)
        severity = round(rng.uniform(0.45, 0.95), 2)

        if scen_type == "road_washout":
            target = rng.choice(road_codes)
        elif scen_type == "heatwave":
            target = rng.choice(heat_targets)
        else:
            target = rng.choice(hub_ids)

        scenarios.append(
            Scenario(
                id=f"SCEN_{seed}_{idx}",
                type=scen_type,
                start_time=start_time,
                duration=duration,
                severity=severity,
                target=target,
            )
        )
    return scenarios

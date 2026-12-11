"""Seeded district cold-chain network for Below Eight (ColdTwin).

NOTE: All coordinates and facility names represent a fictional rural hilly
district in northern India ("Nandpur District") for prototype demonstration.
"""

from __future__ import annotations

import heapq
import random

from coldtwin.config import ColdTwinParams, get_params
from coldtwin.models import (
    ColdBox,
    Consignment,
    DistrictNetwork,
    Node,
    Route,
    Vehicle,
)

COORDINATES_NOTE = (
    "ILLUSTRATIVE COORDINATES ONLY: Fictional hilly rural district in North India "
    "(Nandpur District). Not real facility locations."
)

# Undirected road segments: (route_code, node_a, node_b, distance_km, road_quality, base_speed_kmh)
_BASE_ROADS: list[tuple[str, str, str, float, float, float]] = [
    ("R01", "DEPOT_01", "HUB_01", 24.0, 0.88, 45.0),
    ("R02", "DEPOT_01", "HUB_02", 38.0, 0.78, 42.0),
    ("R03", "HUB_01", "HUB_02", 22.0, 0.75, 40.0),
    ("R04", "HUB_01", "PHC_01", 19.0, 0.68, 36.0),
    ("R05", "HUB_01", "PHC_02", 26.0, 0.62, 34.0),
    ("R06", "HUB_02", "PHC_02", 21.0, 0.65, 35.0),
    ("R07", "HUB_02", "PHC_03", 24.0, 0.58, 32.0),
    ("R08", "HUB_02", "PHC_04", 18.0, 0.66, 36.0),
    ("R09", "PHC_01", "PHC_02", 17.5, 0.52, 30.0),
    ("R10", "PHC_03", "PHC_05", 20.0, 0.48, 28.0),
    ("R11", "PHC_04", "PHC_05", 23.0, 0.50, 30.0),
    ("R12", "PHC_02", "PHC_03", 21.0, 0.56, 33.0),
]


def _build_nodes(ambient_base_c: float) -> list[Node]:
    return [
        Node(
            id="DEPOT_01",
            name="Nandpur District Vaccine Depot",
            type="depot",
            lat=30.145,
            lng=78.605,
            has_cold_store=True,
            cold_store_active=True,
            ambient_temp_c=ambient_base_c,
        ),
        Node(
            id="HUB_01",
            name="Kirtinagar Block Hub",
            type="hub",
            lat=30.235,
            lng=78.735,
            has_cold_store=True,
            cold_store_active=True,
            ambient_temp_c=ambient_base_c,
        ),
        Node(
            id="HUB_02",
            name="Chandrabadni Ridge Hub",
            type="hub",
            lat=30.290,
            lng=78.905,
            has_cold_store=True,
            cold_store_active=True,
            ambient_temp_c=ambient_base_c - 0.5,
        ),
        Node(
            id="PHC_01",
            name="Jakholi Health Centre",
            type="health_centre",
            lat=30.340,
            lng=78.685,
            has_cold_store=False,
            cold_store_active=False,
            ambient_temp_c=ambient_base_c - 0.5,
        ),
        Node(
            id="PHC_02",
            name="Bhatwari Mountain PHC",
            type="health_centre",
            lat=30.380,
            lng=78.820,
            has_cold_store=False,
            cold_store_active=False,
            ambient_temp_c=ambient_base_c - 1.0,
        ),
        Node(
            id="PHC_03",
            name="Ghansali Valley PHC",
            type="health_centre",
            lat=30.425,
            lng=78.965,
            has_cold_store=False,
            cold_store_active=False,
            ambient_temp_c=ambient_base_c,
        ),
        Node(
            id="PHC_04",
            name="Pokhari Ridge PHC",
            type="health_centre",
            lat=30.315,
            lng=79.045,
            has_cold_store=False,
            cold_store_active=False,
            ambient_temp_c=ambient_base_c - 0.5,
        ),
        Node(
            id="PHC_05",
            name="Ukhimath High-Pass PHC",
            type="health_centre",
            lat=30.455,
            lng=79.090,
            has_cold_store=False,
            cold_store_active=False,
            ambient_temp_c=ambient_base_c - 1.5,
        ),
    ]


def _build_routes() -> list[Route]:
    routes: list[Route] = []
    for code, a, b, dist, qual, speed in _BASE_ROADS:
        routes.append(
            Route(
                id=f"{code}_FWD",
                from_node=a,
                to_node=b,
                distance_km=dist,
                road_quality=qual,
                base_speed_kmh=speed,
            )
        )
        routes.append(
            Route(
                id=f"{code}_REV",
                from_node=b,
                to_node=a,
                distance_km=dist,
                road_quality=qual,
                base_speed_kmh=speed,
            )
        )
    return routes


def shortest_route_plan(
    routes: list[Route],
    start_node: str,
    goal_node: str,
    blocked_nodes: set[str] | None = None,
) -> tuple[list[str], float] | None:
    """Find minimum travel-time node path and ETA (minutes) via Dijkstra.

    Returns None if no unblocked path exists.
    """
    if start_node == goal_node:
        return [start_node], 0.0

    blocked_nodes = blocked_nodes or set()
    adj: dict[str, list[tuple[str, float]]] = {}
    for r in routes:
        if r.blocked or r.to_node in blocked_nodes:
            continue
        speed = r.effective_speed_kmh()
        if speed <= 0:
            continue
        travel_min = (r.distance_km / speed) * 60.0
        adj.setdefault(r.from_node, []).append((r.to_node, travel_min))

    heap: list[tuple[float, str, list[str]]] = [(0.0, start_node, [start_node])]
    best: dict[str, float] = {start_node: 0.0}

    while heap:
        cost, node, path = heapq.heappop(heap)
        if node == goal_node:
            return path, round(cost, 2)
        if cost > best.get(node, float("inf")):
            continue
        for nxt, edge_cost in adj.get(node, []):
            new_cost = cost + edge_cost
            if new_cost < best.get(nxt, float("inf")):
                best[nxt] = new_cost
                heapq.heappush(heap, (new_cost, nxt, path + [nxt]))
    return None


def build_seeded_network(
    seed: int | None = None,
    params: ColdTwinParams | None = None,
) -> DistrictNetwork:
    """Create a deterministic seeded district network with 1 depot, 2 hubs, 5 PHCs."""
    cfg = params or get_params()
    used_seed = cfg.simulation.seed if seed is None else seed
    rng = random.Random(used_seed)

    nodes = _build_nodes(cfg.simulation.ambient_base_c)
    routes = _build_routes()

    phc_nodes = [n for n in nodes if n.type == "health_centre"]
    cold_boxes: list[ColdBox] = []
    vehicles: list[Vehicle] = []
    consignments: list[Consignment] = []

    for idx, phc in enumerate(phc_nodes, start=1):
        box_id = f"BOX_{idx:02d}"
        veh_id = f"VEH_{idx:02d}"
        cons_id = f"CON_{idx:02d}"

        insulation = round(
            cfg.thermal.default_insulation_factor * rng.uniform(0.75, 1.28), 3
        )
        coolant_cap = round(
            cfg.thermal.default_coolant_capacity * rng.uniform(0.70, 1.20), 2
        )
        initial_temp = round(3.3 + rng.uniform(0.0, 1.6), 2)

        cold_boxes.append(
            ColdBox(
                id=box_id,
                insulation_factor=insulation,
                coolant_capacity=coolant_cap,
                coolant_remaining=coolant_cap,
                internal_temp=initial_temp,
                lid_open_events=0,
            )
        )

        shortest = shortest_route_plan(routes, "DEPOT_01", phc.id)
        assert shortest is not None, f"Depot must reach {phc.id}"
        route_plan, eta_min = shortest

        vehicles.append(
            Vehicle(
                id=veh_id,
                route_plan=route_plan,
                cold_box_id=box_id,
                current_node_id="DEPOT_01",
                route_index=0,
                progress_on_leg_km=0.0,
                status="en_route",
            )
        )

        doses = rng.choice([120, 160, 200, 240, 300])
        consignments.append(
            Consignment(
                id=cons_id,
                destination=phc.id,
                doses=doses,
                cold_box_id=box_id,
                vehicle_id=veh_id,
                planned_eta_min=eta_min,
                status="in_transit",
            )
        )

    return DistrictNetwork(
        district_name="Nandpur District (North India Hill Prototype)",
        coordinates_note=COORDINATES_NOTE,
        seed=used_seed,
        nodes=nodes,
        routes=routes,
        cold_boxes=cold_boxes,
        vehicles=vehicles,
        consignments=consignments,
    )

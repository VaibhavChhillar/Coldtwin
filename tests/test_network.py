"""Tests for seeded district network topology and routing."""

from coldtwin.network import build_seeded_network, shortest_route_plan


def test_network_counts_and_illustrative_note() -> None:
    net = build_seeded_network(seed=42)
    depots = [n for n in net.nodes if n.type == "depot"]
    hubs = [n for n in net.nodes if n.type == "hub"]
    phcs = [n for n in net.nodes if n.type == "health_centre"]

    assert len(depots) == 1
    assert len(hubs) == 2
    assert len(phcs) == 5
    assert len(net.consignments) == 5
    assert len(net.vehicles) == 5
    assert len(net.cold_boxes) == 5
    assert "ILLUSTRATIVE" in net.coordinates_note


def test_network_deterministic_per_seed() -> None:
    net1 = build_seeded_network(seed=123)
    net2 = build_seeded_network(seed=123)
    assert net1.model_dump() == net2.model_dump()

    net3 = build_seeded_network(seed=999)
    assert [b.coolant_capacity for b in net1.cold_boxes] != [
        b.coolant_capacity for b in net3.cold_boxes
    ]


def test_all_phcs_reachable_and_reroutable() -> None:
    net = build_seeded_network(seed=42)
    for phc in [n for n in net.nodes if n.type == "health_centre"]:
        res = shortest_route_plan(net.routes, "DEPOT_01", phc.id)
        assert res is not None
        path, eta = res
        assert path[0] == "DEPOT_01"
        assert path[-1] == phc.id
        assert eta > 0

    # Verify reroute works if HUB_01 is avoided when reaching PHC_02
    alt = shortest_route_plan(net.routes, "DEPOT_01", "PHC_02", blocked_nodes={"HUB_01"})
    assert alt is not None
    assert "HUB_01" not in alt[0]
    assert "HUB_02" in alt[0]

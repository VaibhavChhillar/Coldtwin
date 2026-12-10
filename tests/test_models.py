"""Tests for Pydantic domain models."""

import pytest
from pydantic import ValidationError

from coldtwin.models import ColdBox, Consignment, Node, Route, Scenario, Vehicle


def test_route_effective_speed() -> None:
    route = Route(
        id="R1",
        from_node="DEPOT_01",
        to_node="HUB_01",
        distance_km=20.0,
        road_quality=0.8,
        base_speed_kmh=40.0,
    )
    assert route.effective_speed_kmh() == pytest.approx(32.0)

    route.delay_multiplier = 2.0
    assert route.effective_speed_kmh() == pytest.approx(16.0)

    route.blocked = True
    assert route.effective_speed_kmh() == 0.0


def test_cold_box_caps_coolant_remaining() -> None:
    box = ColdBox(
        id="BOX_01",
        insulation_factor=1.5,
        coolant_capacity=50.0,
        coolant_remaining=75.0,
        internal_temp=4.0,
    )
    assert box.coolant_remaining == 50.0


def test_invalid_road_quality_rejected() -> None:
    with pytest.raises(ValidationError):
        Route(
            id="BAD",
            from_node="A",
            to_node="B",
            distance_km=10.0,
            road_quality=1.5,
            base_speed_kmh=30.0,
        )


def test_scenario_and_consignment_models() -> None:
    scen = Scenario(
        id="SCEN_1",
        type="road_washout",
        start_time=10.0,
        duration=60.0,
        severity=0.8,
        target="R01_FWD",
    )
    assert scen.type == "road_washout"

    node = Node(id="N1", name="Test", type="depot", lat=30.1, lng=78.6)
    veh = Vehicle(
        id="V1",
        route_plan=["N1", "N2"],
        cold_box_id="B1",
        current_node_id="N1",
    )
    cons = Consignment(
        id="C1",
        destination="N2",
        doses=200,
        cold_box_id="B1",
        vehicle_id="V1",
        planned_eta_min=45.0,
    )
    assert node.type == "depot"
    assert veh.route_index == 0
    assert cons.status == "in_transit"

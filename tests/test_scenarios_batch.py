"""Unit tests for disruption scenarios, baseline policy, and batch runner."""

from coldtwin.batch import run_batch
from coldtwin.models import Scenario
from coldtwin.network import build_seeded_network
from coldtwin.policies import BaselinePolicy
from coldtwin.scenarios import sample_random_scenarios
from coldtwin.simulation import ColdTwinSimulation


def test_road_washout_delays_then_restores() -> None:
    scen = Scenario(
        id="W1",
        type="road_washout",
        start_time=10.0,
        duration=40.0,
        severity=0.9,
        target="R01",
    )
    sim = ColdTwinSimulation(seed=42, scenarios=[scen], lid_open_prob_per_hour=0.0)
    r01 = sim._routes_by_pair[("DEPOT_01", "HUB_01")]
    assert not r01.blocked

    sim.run(until_min=20.0)
    assert r01.blocked

    sim.run(until_min=60.0)
    assert not r01.blocked
    assert r01.delay_multiplier == 1.0


def test_heatwave_raises_ambient_then_restores() -> None:
    scen = Scenario(
        id="H1",
        type="heatwave",
        start_time=10.0,
        duration=50.0,
        severity=0.8,
        target="area_east",
    )
    sim_base = ColdTwinSimulation(seed=42, lid_open_prob_per_hour=0.0)
    sim_heat = ColdTwinSimulation(seed=42, scenarios=[scen], lid_open_prob_per_hour=0.0)

    sim_base.run(until_min=30.0)
    sim_heat.run(until_min=30.0)

    hub2_base = sim_base._nodes_by_id["HUB_02"].ambient_temp_c
    hub2_heat = sim_heat._nodes_by_id["HUB_02"].ambient_temp_c
    assert hub2_heat - hub2_base > 10.0

    # Depot is in area_west, so should remain unaffected.
    depot_base = sim_base._nodes_by_id["DEPOT_01"].ambient_temp_c
    depot_heat = sim_heat._nodes_by_id["DEPOT_01"].ambient_temp_c
    assert depot_heat == depot_base

    sim_base.run(until_min=70.0)
    sim_heat.run(until_min=70.0)
    assert sim_heat._nodes_by_id["HUB_02"].ambient_temp_c == sim_base._nodes_by_id["HUB_02"].ambient_temp_c


def test_hub_power_failure_disables_cold_store() -> None:
    scen = Scenario(
        id="P1",
        type="hub_power_failure",
        start_time=15.0,
        duration=30.0,
        severity=1.0,
        target="HUB_01",
    )
    sim = ColdTwinSimulation(seed=42, scenarios=[scen], lid_open_prob_per_hour=0.0)
    assert sim._nodes_by_id["HUB_01"].cold_store_active is True

    sim.run(until_min=25.0)
    assert sim._nodes_by_id["HUB_01"].cold_store_active is False
    assert sim._nodes_by_id["HUB_02"].cold_store_active is True

    sim.run(until_min=55.0)
    assert sim._nodes_by_id["HUB_01"].cold_store_active is True


def test_combined_washout_and_heatwave_causes_baseline_spoilage() -> None:
    scenarios = [
        Scenario(
            id="W_BLOCK",
            type="road_washout",
            start_time=10.0,
            duration=240.0,
            severity=0.92,
            target="R07",
        ),
        Scenario(
            id="H_ALL",
            type="heatwave",
            start_time=5.0,
            duration=300.0,
            severity=0.95,
            target="all",
        ),
    ]
    sim = ColdTwinSimulation(seed=42, scenarios=scenarios, lid_open_prob_per_hour=0.0)
    sim.run(until_min=480.0)
    metrics = sim.get_metrics()
    assert metrics["spoilage_events"] >= 1
    assert metrics["spoiled_doses"] > 0


def test_sample_random_scenarios_and_batch_runner() -> None:
    net = build_seeded_network(seed=10)
    s1 = sample_random_scenarios(seed=55, network=net)
    s2 = sample_random_scenarios(seed=55, network=net)
    assert [x.model_dump() for x in s1] == [x.model_dump() for x in s2]

    batch1 = run_batch(num_runs=5, base_seed=2000, policy=BaselinePolicy(), collect_trajectory=True)
    batch2 = run_batch(num_runs=5, base_seed=2000, policy=BaselinePolicy(), collect_trajectory=True)
    assert batch1["summary"] == batch2["summary"]
    assert len(batch1["runs"]) == 5
    assert len(batch1["trajectory"]) > 0
    first_row = batch1["trajectory"][0]
    for key in (
        "ambient_temp_c",
        "elapsed_min",
        "expected_delay_min",
        "coolant_remaining",
        "box_temp_c",
        "lid_open_count",
        "road_quality_ahead",
        "load_doses",
        "target_tte_min",
    ):
        assert key in first_row

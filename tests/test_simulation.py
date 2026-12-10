"""Unit tests for SimPy ColdTwinSimulation."""

from coldtwin.simulation import ColdTwinSimulation


def test_normal_shift_delivers_all_consignments_without_spoilage() -> None:
    sim = ColdTwinSimulation(seed=42, lid_open_prob_per_hour=0.0)
    pos_start = sim.get_vehicle_position("VEH_01")

    sim.run(until_min=30.0)
    pos_mid = sim.get_vehicle_position("VEH_01")
    assert pos_mid != pos_start

    sim.run(until_min=300.0)
    assert sim.all_finished()
    metrics = sim.get_metrics()
    assert metrics["spoilage_events"] == 0
    assert metrics["delivered_doses"] == sum(c.doses for c in sim.network.consignments)
    assert metrics["total_co2_kg"] > 0.0


def test_simulation_deterministic_for_same_seed() -> None:
    sim1 = ColdTwinSimulation(seed=77)
    sim2 = ColdTwinSimulation(seed=77)

    sim1.run(until_min=200.0)
    sim2.run(until_min=200.0)

    assert sim1.network.model_dump() == sim2.network.model_dump()
    assert sim1.get_metrics() == sim2.get_metrics()
    assert sim1.get_hold_times() == sim2.get_hold_times()

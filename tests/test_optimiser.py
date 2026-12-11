"""Unit tests for candidate generation, CO2/delay/dose ranking, and causal policies."""

import pytest

from coldtwin.batch import run_batch
from coldtwin.config import get_params
from coldtwin.models import Scenario
from coldtwin.optimiser import compute_weighted_score, recommend_actions
from coldtwin.policies import (
    BaselinePolicy,
    ReactiveDispatchPolicy,
    TwinOptimiserPolicy,
)
from coldtwin.simulation import ColdTwinSimulation
from coldtwin.snapshot import take_snapshot


def test_optimiser_ranks_doses_first_hides_zero_and_includes_combined_plan() -> None:
    scenarios = [
        Scenario(
            id="WASH_R07",
            type="road_washout",
            start_time=10.0,
            duration=280.0,
            severity=0.92,
            target="R07",
        ),
        Scenario(
            id="WASH_R11",
            type="road_washout",
            start_time=10.0,
            duration=280.0,
            severity=0.82,
            target="R11",
        ),
        Scenario(
            id="HEAT_EAST",
            type="heatwave",
            start_time=10.0,
            duration=300.0,
            severity=0.9,
            target="area_east",
        ),
    ]
    sim = ColdTwinSimulation(seed=42, lid_open_prob_per_hour=0.0, scenarios=scenarios)
    sim.run(until_min=20.0)
    snap = take_snapshot(sim)

    out = recommend_actions(snap, include_trajectories=True)
    recs = out["recommendations"]
    assert len(recs) >= 2
    assert recs[0].rank == 1
    assert any(r.action.action_type == "combined_plan" for r in recs)
    assert "baseline_trajectories" in out
    assert "CON_05" in recs[0].trajectories

    cfg = get_params()
    for i, rec in enumerate(recs):
        # Actions with zero doses saved must be hidden.
        assert rec.doses_saved > 0
        expected_score = compute_weighted_score(
            rec.doses_saved, rec.delay_added_min, rec.co2_change_kg, cfg
        )
        assert rec.weighted_score == pytest.approx(expected_score, abs=1e-3)
        if i > 0:
            prev_key = (
                recs[i - 1].doses_saved,
                -recs[i - 1].delay_added_min,
                -recs[i - 1].co2_change_kg,
            )
            curr_key = (rec.doses_saved, -rec.delay_added_min, -rec.co2_change_kg)
            assert prev_key >= curr_key


def test_causal_snapshot_excludes_future_scenarios() -> None:
    future_scen = Scenario(
        id="FUTURE_HEAT",
        type="heatwave",
        start_time=90.0,
        duration=180.0,
        severity=0.95,
        target="all",
    )
    sim = ColdTwinSimulation(seed=42, lid_open_prob_per_hour=0.0, scenarios=[future_scen])
    sim.run(until_min=20.0)

    causal_snap = take_snapshot(sim, include_future_scenarios=False)
    assert len(causal_snap.scenarios) == 0

    full_snap = take_snapshot(sim, include_future_scenarios=True)
    assert len(full_snap.scenarios) == 1


def test_optimiser_avoids_hub_with_power_failure() -> None:
    scenarios = [
        Scenario(
            id="WASH_R07",
            type="road_washout",
            start_time=10.0,
            duration=280.0,
            severity=0.92,
            target="R07",
        ),
        Scenario(
            id="PWR_HUB2",
            type="hub_power_failure",
            start_time=10.0,
            duration=320.0,
            severity=1.0,
            target="HUB_02",
        ),
    ]
    sim = ColdTwinSimulation(seed=42, lid_open_prob_per_hour=0.0, scenarios=scenarios)
    sim.run(until_min=30.0)
    out = recommend_actions(take_snapshot(sim))

    for rec in out["recommendations"]:
        if rec.action.action_type in ("transfer_to_hub", "resequence"):
            assert rec.action.hub_id != "HUB_02"


def test_twin_and_reactive_policies_vs_baseline() -> None:
    base = run_batch(num_runs=8, base_seed=4000, policy=BaselinePolicy())
    react = run_batch(num_runs=8, base_seed=4000, policy=ReactiveDispatchPolicy())
    twin = run_batch(num_runs=8, base_seed=4000, policy=TwinOptimiserPolicy())

    assert "std_spoilage_events" in base["summary"]
    assert "std_delay_min" in twin["summary"]
    assert (
        twin["summary"]["total_spoilage_events"]
        <= base["summary"]["total_spoilage_events"]
    )
    assert (
        react["summary"]["total_spoilage_events"]
        <= base["summary"]["total_spoilage_events"]
    )

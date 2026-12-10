"""Unit tests for candidate generation, CO2/delay/dose scoring, and ranking optimiser."""

import pytest

from coldtwin.batch import run_batch
from coldtwin.config import get_params
from coldtwin.models import Scenario
from coldtwin.optimiser import compute_weighted_score, recommend_actions
from coldtwin.policies import BaselinePolicy, TwinOptimiserPolicy
from coldtwin.simulation import ColdTwinSimulation
from coldtwin.snapshot import take_snapshot


def test_optimiser_ranks_dose_saving_actions_and_matches_weights() -> None:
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
            id="HEAT_EAST",
            type="heatwave",
            start_time=10.0,
            duration=300.0,
            severity=0.9,
            target="area_east",
        ),
    ]
    sim = ColdTwinSimulation(seed=42, lid_open_prob_per_hour=0.0, scenarios=scenarios)
    sim.run(until_min=30.0)
    snap = take_snapshot(sim)

    out = recommend_actions(snap)
    recs = out["recommendations"]
    assert len(recs) >= 1
    assert recs[0].rank == 1
    assert recs[0].doses_saved > 0
    assert recs[0].weighted_score > 0

    cfg = get_params()
    for i, rec in enumerate(recs):
        expected_score = compute_weighted_score(
            rec.doses_saved, rec.delay_added_min, rec.co2_change_kg, cfg
        )
        assert rec.weighted_score == pytest.approx(expected_score, abs=1e-3)
        if i > 0:
            assert recs[i - 1].weighted_score >= rec.weighted_score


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


def test_twin_optimiser_policy_reduces_spoilage_vs_baseline() -> None:
    base = run_batch(num_runs=10, base_seed=4000, policy=BaselinePolicy())
    twin = run_batch(num_runs=10, base_seed=4000, policy=TwinOptimiserPolicy())

    assert (
        twin["summary"]["total_spoilage_events"]
        <= base["summary"]["total_spoilage_events"]
    )
    assert (
        twin["summary"]["total_delivered_doses"]
        >= base["summary"]["total_delivered_doses"]
        or twin["summary"]["total_spoilage_events"]
        < base["summary"]["total_spoilage_events"]
    )

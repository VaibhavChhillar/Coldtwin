"""Tests for config/params.yaml loading and validation."""

from coldtwin.config import get_params, load_params


def test_load_params_defaults() -> None:
    params = load_params()
    assert params.simulation.seed == 42
    assert params.thermal.safe_min_c == 2.0
    assert params.thermal.safe_max_c == 8.0
    assert params.prediction.max_horizon_minutes == 240.0
    assert params.optimiser.w_doses_saved > 0
    assert params.co2.diesel_van_kg_per_km > 0


def test_get_params_cached() -> None:
    assert get_params() is get_params()

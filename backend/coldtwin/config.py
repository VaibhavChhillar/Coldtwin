"""Configuration loader for Below Eight (ColdTwin)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PARAMS_PATH = PROJECT_ROOT / "config" / "params.yaml"


class SimulationParams(BaseModel):
    seed: int = 42
    dt_minutes: float = Field(1.0, gt=0)
    max_sim_minutes: float = Field(480.0, gt=0)
    ambient_base_c: float = 29.0
    ambient_diurnal_amp_c: float = Field(4.0, ge=0)
    transfer_overhead_min: float = Field(15.0, ge=0)
    backup_speed_kmh: float = Field(35.0, gt=0)


class ThermalParams(BaseModel):
    safe_min_c: float = 2.0
    safe_max_c: float = 8.0
    coolant_hold_temp_c: float = 4.0
    initial_box_temp_c: float = 4.0
    heat_leak_coeff: float = Field(0.045, gt=0)
    coolant_absorption_rate: float = Field(1.0, gt=0)
    coolant_pull_rate: float = Field(0.25, gt=0)
    post_coolant_base_rate: float = Field(0.035, gt=0)
    lid_open_heat_pulse_c: float = Field(1.2, ge=0)
    lid_open_coolant_loss: float = Field(2.5, ge=0)
    default_insulation_factor: float = Field(1.5, gt=0)
    default_coolant_capacity: float = Field(60.0, ge=0)


class CO2Params(BaseModel):
    diesel_van_kg_per_km: float = Field(0.24, ge=0)
    hub_cold_store_kg_per_hour: float = Field(0.65, ge=0)
    backup_dispatch_penalty_kg: float = Field(3.5, ge=0)


class PredictionParams(BaseModel):
    max_horizon_minutes: float = Field(240.0, gt=0)
    excursion_warning_minutes: float = Field(45.0, gt=0)
    excursion_critical_minutes: float = Field(20.0, gt=0)


class OptimiserParams(BaseModel):
    w_doses_saved: float = Field(1.0, ge=0)
    w_delay_min: float = Field(1.5, ge=0)
    w_co2_kg: float = Field(2.0, ge=0)


class ColdTwinParams(BaseModel):
    simulation: SimulationParams
    thermal: ThermalParams
    co2: CO2Params
    prediction: PredictionParams
    optimiser: OptimiserParams


def load_params(path: Path | str | None = None) -> ColdTwinParams:
    """Load and validate parameters from config/params.yaml."""
    resolved = Path(path) if path is not None else DEFAULT_PARAMS_PATH
    with resolved.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return ColdTwinParams.model_validate(raw)


@lru_cache(maxsize=1)
def get_params() -> ColdTwinParams:
    """Return cached default ColdTwinParams."""
    return load_params()

"""Lumped first-order cold-box thermal model for Below Eight (ColdTwin)."""

from __future__ import annotations

import math

from coldtwin.config import ColdTwinParams, get_params
from coldtwin.models import ColdBox


def is_excursion(box: ColdBox, params: ColdTwinParams | None = None) -> bool:
    """Return True if internal temperature exceeds the safe 8 C upper limit."""
    cfg = params or get_params()
    return box.internal_temp > cfg.thermal.safe_max_c


def _advance_scalars(
    internal_temp: float,
    coolant_remaining: float,
    insulation_factor: float,
    ambient_temp_c: float,
    dt_min: float,
    cfg: ColdTwinParams,
) -> tuple[float, float]:
    """Advance internal temperature and coolant buffer over dt_min without lid events."""
    if dt_min <= 0.0:
        return internal_temp, coolant_remaining

    temp = internal_temp
    coolant = max(0.0, coolant_remaining)
    temp_diff = max(0.0, ambient_temp_c - temp)
    heat_leak = cfg.thermal.heat_leak_coeff * (temp_diff / insulation_factor) * dt_min
    coolant_needed = heat_leak * cfg.thermal.coolant_absorption_rate

    if coolant > 0.0:
        if coolant >= coolant_needed:
            coolant -= coolant_needed
            alpha = 1.0 - math.exp(-cfg.thermal.coolant_pull_rate * dt_min)
            temp += alpha * (cfg.thermal.coolant_hold_temp_c - temp)
            return temp, coolant

        # Coolant exhausts midway through this step; split remaining dt into Stage 2.
        frac = coolant / coolant_needed if coolant_needed > 0.0 else 1.0
        coolant = 0.0
        dt_stage1 = dt_min * frac
        if dt_stage1 > 0.0:
            alpha1 = 1.0 - math.exp(-cfg.thermal.coolant_pull_rate * dt_stage1)
            temp += alpha1 * (cfg.thermal.coolant_hold_temp_c - temp)
        dt_stage2 = dt_min * (1.0 - frac)
        if dt_stage2 > 0.0:
            rate2 = cfg.thermal.post_coolant_base_rate / insulation_factor
            alpha2 = 1.0 - math.exp(-rate2 * dt_stage2)
            temp += alpha2 * (ambient_temp_c - temp)
        return temp, 0.0

    # Stage 2: coolant exhausted; warm toward ambient with insulation time constant.
    rate = cfg.thermal.post_coolant_base_rate / insulation_factor
    alpha = 1.0 - math.exp(-rate * dt_min)
    temp += alpha * (ambient_temp_c - temp)
    return temp, 0.0


def step_thermal(
    box: ColdBox,
    ambient_temp_c: float,
    dt_min: float,
    params: ColdTwinParams | None = None,
    lid_opened: bool = False,
) -> ColdBox:
    """Update a ColdBox's temperature and coolant over dt_min (in-place and returned)."""
    cfg = params or get_params()

    if lid_opened:
        box.lid_open_events += 1
        box.internal_temp += cfg.thermal.lid_open_heat_pulse_c
        box.coolant_remaining = max(
            0.0, box.coolant_remaining - cfg.thermal.lid_open_coolant_loss
        )

    new_temp, new_coolant = _advance_scalars(
        internal_temp=box.internal_temp,
        coolant_remaining=box.coolant_remaining,
        insulation_factor=box.insulation_factor,
        ambient_temp_c=ambient_temp_c,
        dt_min=dt_min,
        cfg=cfg,
    )
    box.internal_temp = round(new_temp, 4)
    box.coolant_remaining = round(new_coolant, 4)
    return box


def estimate_remaining_hold_time(
    box: ColdBox,
    ambient_temp_c: float,
    params: ColdTwinParams | None = None,
    max_horizon_min: float | None = None,
) -> float:
    """Estimate minutes until internal_temp > safe_max_c if current conditions hold.

    Capped at max_horizon_min (from config by default).
    """
    cfg = params or get_params()
    horizon = (
        cfg.prediction.max_horizon_minutes
        if max_horizon_min is None
        else max_horizon_min
    )
    if box.internal_temp > cfg.thermal.safe_max_c:
        return 0.0

    temp = box.internal_temp
    coolant = box.coolant_remaining
    elapsed = 0.0
    step = 1.0

    while elapsed < horizon:
        dt = min(step, horizon - elapsed)
        next_temp, next_coolant = _advance_scalars(
            internal_temp=temp,
            coolant_remaining=coolant,
            insulation_factor=box.insulation_factor,
            ambient_temp_c=ambient_temp_c,
            dt_min=dt,
            cfg=cfg,
        )
        if next_temp > cfg.thermal.safe_max_c:
            # Linear interpolation within the crossing step for smooth gradients.
            denom = next_temp - temp
            frac = (
                (cfg.thermal.safe_max_c - temp) / denom if denom > 1e-9 else 0.0
            )
            return round(elapsed + max(0.0, min(1.0, frac)) * dt, 2)
        temp = next_temp
        coolant = next_coolant
        elapsed += dt

    return round(horizon, 2)

"""Unit tests for the lumped cold-box thermal model."""

from coldtwin.models import ColdBox
from coldtwin.thermal import estimate_remaining_hold_time, is_excursion, step_thermal


def _make_box(insulation: float = 1.5, coolant: float = 60.0, temp: float = 4.0) -> ColdBox:
    return ColdBox(
        id="BOX_TEST",
        insulation_factor=insulation,
        coolant_capacity=coolant,
        coolant_remaining=coolant,
        internal_temp=temp,
    )


def test_coolant_holds_temperature_near_four_celsius() -> None:
    box = _make_box(coolant=60.0, temp=4.0)
    for _ in range(30):
        step_thermal(box, ambient_temp_c=30.0, dt_min=1.0)
    assert box.coolant_remaining > 0.0
    assert 3.8 <= box.internal_temp <= 4.5
    assert not is_excursion(box)


def test_coolant_exhaustion_causes_excursion() -> None:
    box = _make_box(coolant=2.0, temp=4.0)
    for _ in range(90):
        step_thermal(box, ambient_temp_c=38.0, dt_min=1.0)
    assert box.coolant_remaining == 0.0
    assert is_excursion(box)
    assert box.internal_temp > 8.0


def test_lid_open_event_adds_heat_pulse_and_reduces_hold_time() -> None:
    box_clean = _make_box(coolant=30.0, temp=4.0)
    box_opened = _make_box(coolant=30.0, temp=4.0)

    hold_before = estimate_remaining_hold_time(box_clean, ambient_temp_c=35.0)
    step_thermal(box_clean, ambient_temp_c=35.0, dt_min=1.0, lid_opened=False)
    step_thermal(box_opened, ambient_temp_c=35.0, dt_min=1.0, lid_opened=True)

    assert box_opened.lid_open_events == 1
    assert box_opened.internal_temp > box_clean.internal_temp
    assert box_opened.coolant_remaining < box_clean.coolant_remaining
    assert estimate_remaining_hold_time(box_opened, ambient_temp_c=35.0) < hold_before


def test_insulation_improves_hold_time_and_matches_simulation() -> None:
    low_ins = _make_box(insulation=1.0, coolant=20.0, temp=4.0)
    high_ins = _make_box(insulation=2.0, coolant=20.0, temp=4.0)

    t_low = estimate_remaining_hold_time(low_ins, ambient_temp_c=36.0, max_horizon_min=300.0)
    t_high = estimate_remaining_hold_time(high_ins, ambient_temp_c=36.0, max_horizon_min=300.0)
    assert t_high > t_low

    # Verify predicted time-to-excursion closely matches stepping step_thermal minute-by-minute.
    sim_box = _make_box(insulation=1.0, coolant=20.0, temp=4.0)
    minutes = 0
    while not is_excursion(sim_box) and minutes < 300:
        step_thermal(sim_box, ambient_temp_c=36.0, dt_min=1.0)
        minutes += 1
    assert abs(minutes - t_low) <= 1.0


def test_already_excursion_returns_zero_hold_time() -> None:
    box = _make_box(coolant=0.0, temp=8.5)
    assert is_excursion(box)
    assert estimate_remaining_hold_time(box, ambient_temp_c=30.0) == 0.0

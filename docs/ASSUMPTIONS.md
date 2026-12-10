# Modeling Assumptions & Calibration Notes

> **Important:** This prototype uses **simulated sensor data** and **placeholder physical/emission parameters**. No real cold-chain hardware, patient records, or field telemetry are connected.

## 1. Thermal Model Assumptions (`config/params.yaml`)
The cold-box thermal model is a **lumped 1st-order two-stage model** chosen for speed and interpretability during fast-forward simulation inside the optimiser:

| Parameter | Current Value | Meaning | Calibration Target |
|---|---:|---|---|
| `safe_min_c` / `safe_max_c` | `2.0` / `8.0` °C | Acceptable vaccine storage range; excursion defined as `internal_temp > 8.0 °C` | WHO EPI cold-chain guidelines |
| `coolant_hold_temp_c` | `4.0` °C | Effective plateau temperature while ice-packs / PCM remain active | WHO PQS E004 cold-box specs |
| `heat_leak_coeff` | `0.012` | Lumped heat ingress proportional to `(ambient - internal) / insulation_factor` | Lab chamber test / PQS cold life curves |
| `coolant_pull_rate` | `0.25` /min | Relaxation rate pulling internal air back toward `4.0 °C` after a lid opening while coolant remains | Cold-box thermal recovery curve |
| `post_coolant_base_rate` | `0.025` /min | First-order warming rate toward `ambient` once `coolant_remaining == 0` | Empirical warm-up curve |
| `lid_open_heat_pulse_c` | `1.2` °C | Instantaneous temperature spike per lid-open event | Field logger lid-event measurements |
| `lid_open_coolant_loss` | `2.5` units | Coolant buffer penalty per lid-open event | Field logger lid-event measurements |
| `default_insulation_factor` | `1.5` | Dimensionless insulation multiplier | Specific carrier/cold-box model |
| `default_coolant_capacity` | `60.0` units | Initial thermal buffer of conditioned coolant packs | Ice-pack mass & latent heat |

## 2. Network & Geographic Coordinates
- The district (**Nandpur District**, fictional hilly north India setting) has **1 depot, 2 hubs, and 5 remote health centres**.
- **All latitude/longitude coordinates are illustrative** and represent plausible mountain road topology rather than real facility locations.
- Effective vehicle speed along a road segment is computed from `base_speed_kmh * road_quality` (further modified by active `road_washout` scenarios).

## 3. CO₂ Emission Factors (Placeholders — Citation Needed)
The following CO₂ factors in `config/params.yaml` are **uncalibrated placeholders** and must be replaced with cited sources (e.g., India GHG Program road transport emission factors, CEA grid emission factor, or DEFRA):
- `diesel_van_kg_per_km = 0.24`
- `hub_cold_store_kg_per_hour = 0.65`
- `backup_dispatch_penalty_kg = 3.5`

## 4. Optimiser Scoring Weights
- `score = w_doses_saved * doses_saved - w_delay_min * delay_added_min - w_co2_kg * co2_change_kg`
- Current weights (`1.0`, `1.5`, `2.0`) reflect a policy assumption prioritizing dose preservation while penalizing severe delays and extra emissions.

# Below Eight (ColdTwin)

**Last-mile vaccine cold-chain digital twin prototype** for a fictional rural hilly district in northern India (**Nandpur District** — 1 depot, 2 cold-store hubs, 5 remote health centres; 2–8 °C vaccine safe range). Built for the **NLDSL DigiTwin Grand Challenge (Sector 5)**.

> **Simulated Data Notice:** This prototype uses **simulated sensor data** (`SyntheticProvider`). No physical BLE/LoRaWAN temperature loggers, ULIP feeds, real authentication, or patient/personal data are connected. All geographic coordinates are illustrative, and all thermal/CO₂ parameters in `config/params.yaml` are modeling assumptions documented in [`docs/ASSUMPTIONS.md`](docs/ASSUMPTIONS.md).

---

## Capabilities

1. **Monitor**: Live schematic district map (`react-leaflet`) with depot, cold-store hubs, remote health centres, hover-only vehicle telemetry, coolant `%` and `2–8 °C` hold-time gauges, plus a capped `240`-point live history chart (`Recharts`) streamed via incremental WebSocket deltas (`1 update/sec`).
2. **Predict**: `HistGradientBoostingRegressor` (`scikit-learn`) predicting time-to-excursion (`> 8 °C`, capped at `240 min`) from ambient temp, elapsed time, expected delay, coolant remaining, box temp, lid-open count, road quality ahead, and load — trained and evaluated on strictly held-out simulation runs (`scripts/train_predictor.py`).
3. **Simulate**: Three disruption scenarios — `road_washout`, `heatwave`, and `hub_power_failure` — plus non-mutating What-If comparisons with counterfactual `Recharts` temperature projections (`No action` dashed vs `With recommended action` solid, `2–8 °C` shaded safe band).
4. **Optimise**: Causal snapshot (`take_snapshot`) → fast-forward (`fast_forward`) evaluation of candidate actions (`reroute`, `transfer_to_hub`, `resequence`, `dispatch_backup`, and joint `combined_plan`) ranked by `doses_saved` first, then `delay_added_min` and `co2_change_kg`.
5. **Explain & Draft**: Anthropic Claude (`CLAUDE_MODEL`, default `claude-sonnet-5-5`) narrates twin state in plain district-manager prose (numbers rounded to 1 decimal place) and drafts a copyable field-team message using **only** twin numbers, with a deterministic template fallback when `ANTHROPIC_API_KEY` is unset.

---

## Dashboard Screenshots (Simulated Data)

### Operations Control Tower (`1366×768`)
![Operations Control Tower](docs/screenshots/operations_1366x768.png)

### Benchmark Evaluation & Event Audit (`Results` Tab)
![Benchmark Evaluation](docs/screenshots/results_evaluation.png)

---

## Setup

### 1. Python Backend (`>= 3.11`)
```bash
pip install -r requirements.txt
```

### 2. React Frontend (`Node >= 18`)
```bash
cd frontend
npm install
cd ..
```

### 3. Environment Variables (Optional for Live LLM Narration)
Copy `.env.example` to `.env`:
```env
ANTHROPIC_API_KEY=
CLAUDE_MODEL=claude-sonnet-5-5
```
If `ANTHROPIC_API_KEY` is omitted, `POST /agent/explain` automatically uses the deterministic template fallback without blocking the UI.

---

## Run (One Command)

```bash
python run.py
```
*(Or on Windows: `.\run.ps1` or `run.bat`)*

- **Frontend UI**: `http://127.0.0.1:5173`
- **Backend API & Docs**: `http://127.0.0.1:8000/docs`
- **Live Stream**: `ws://127.0.0.1:8000/ws`

---

## Train Predictor, Evaluate & Test

```bash
# 1. Train & evaluate time-to-excursion model on held-out simulation runs
python scripts/train_predictor.py --runs 150

# 2. Run paired Baseline vs Reactive vs Twin evaluation across 200 seeded scenarios
python scripts/evaluate.py --runs 200

# 3. Run full pytest unit & API smoke suite
python -m pytest -v
```

Latest generated benchmark outputs (mean and SD spread across runs) are saved in [`results/results.md`](results/results.md) and [`results/results.csv`](results/results.csv), and rendered dynamically with `Recharts` error-bar charts in the **Results** tab via `results/results.json`.

---

## Architecture Overview

- `backend/coldtwin/models.py` & `network.py`: Domain models and seeded district topology (`1` depot, `2` hubs, `5` remote PHCs, `24` directed road segments including mountain bypass `R12`).
- `backend/coldtwin/thermal.py`: Lumped two-stage cold-box thermal model (`4 °C` coolant plateau → first-order post-coolant warm-up + lid-open heat pulses).
- `backend/coldtwin/simulation.py`: `SimPy` discrete-event simulation sharing `step_simulation_tick` with `snapshot.py`.
- `backend/coldtwin/scenarios.py` & `batch.py`: Disruption modifiers (`road_washout`, `heatwave`, `hub_power_failure`) and stochastic-reality batch runner.
- `backend/coldtwin/snapshot.py` & `optimiser.py`: Causal `take_snapshot` + `fast_forward` rollout engine (without cloning SimPy environments) and dose-first multi-objective action ranker (`combined_plan` + individual actions).
- `backend/coldtwin/predictor.py`: Held-out run ML time-to-excursion regressor vs naive linear extrapolation baseline.
- `backend/coldtwin/data_provider.py`: `DataProvider` interface, `SyntheticProvider`, and `ULIPProvider` stub (`NotImplementedError`).
- `backend/coldtwin/api.py`, `runtime.py`, `agent.py`: FastAPI + WebSocket delta server, deterministic demo orchestrator, and grounded LLM explainer/fallback.
- `frontend/`: React + Vite + `react-leaflet` + `Recharts` control tower with **Presentation Mode**, **Operations / Results** tabs, and Manager / Field (read-only) demo role switch.

---

## 3-Minute Demo Script

See [`docs/DEMO_CHECKLIST.md`](docs/DEMO_CHECKLIST.md) for the step-by-step live demo walkthrough (`Start Demo` → all green → washout + heatwave turns `CON_03` & `CON_05` red → `What-If` reroute vs hub transfer → `Approve` recommendation → AI field message + role switch → evaluation headline).

---

## Assumptions & Limitations

- **Simulated Telemetry**: `SyntheticProvider` generates all box temperatures, ambient curves, and lid events. Real logger ingestion (`ULIPProvider`) is intentionally stubbed (`NotImplementedError`).
- **Uncalibrated Parameters**: Thermal coefficients and CO₂ emission factors in `config/params.yaml` are prototype assumptions/placeholders requiring calibration against WHO PQS specs and cited Indian transport emission factors (see [`docs/ASSUMPTIONS.md`](docs/ASSUMPTIONS.md)).
- **No Real Authentication**: The Manager/Field toggle is a UI demo role switch only.
- **Lumped Physics**: Assumes well-mixed cold-box air temperature and deterministic `fast_forward` rollouts (no stochastic lid events during lookahead).

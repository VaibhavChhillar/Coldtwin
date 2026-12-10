# 3-Minute Live Demo Rehearsal Checklist

## Pre-Demo Checks (2 minutes before stage)
1. Confirm trained ML predictor artifact exists: `data/tte_model.joblib` and `data/tte_metrics.json` (if missing, run `python scripts/train_predictor.py`).
2. Confirm benchmark artifacts exist: `results/results.json`, `results/results.md`, `results/results.csv` (if missing, run `python scripts/evaluate.py`).
3. Optional: set `ANTHROPIC_API_KEY` in `.env` if demonstrating live Claude Sonnet 5.5 (`CLAUDE_MODEL=claude-sonnet-5-5`) narration; otherwise the deterministic template fallback works offline without blocking.
4. Launch the full stack with one command:
   ```bash
   python run.py
   ```
5. Open `http://127.0.0.1:5173` in full-screen browser on the projector; confirm `LIVE WS 1Hz · SIMULATED DATA` badge is active and footer reads `"Prototype uses simulated sensor data."`.

---

## Live 3-Minute Demo Script (Deterministic Seed `42`)
1. **0:00 – 0:30 · Normal Operations (All Green)**
   - Ensure role switch is on **Manager (Demo)**.
   - Click **Start Demo**.
   - Point out the 1 Depot, 2 Hubs, 5 Remote Health Centres (illustrative north India hill coordinates), moving vehicles at `1 Hz` over WebSockets, and all 5 hold-time gauges **GREEN** (`2–8 °C`).
2. **0:30 – 1:05 · Disruption Injection (Washout + Heatwave)**
   - Either let demo clock reach `25 min` or click **Trigger Disruption**.
   - Highlight the blocked/washed-out ridge roads (`R07`, `R11`) and `area_east` heatwave on the map.
   - Show **two consignments (`CON_03`, `CON_05`) turn RED**, with predicted time-to-excursion (`Pred. TTE`) and expected delay displayed on their gauges.
3. **1:05 – 1:45 · Non-Mutating What-If Comparison**
   - Click **Compare Reroute vs Hub Transfer** in the Disruptions & What-If panel.
   - Point out that the live simulation clock does not advance or mutate while comparing `Doses Saved | Delay (min) | CO₂ (kg)` side-by-side.
4. **1:45 – 2:30 · Optimiser Recommendation, Approval & AI Agent**
   - Review the **Optimiser Recommendations** ranked table (`Doses Saved | Delay | CO₂ | Score`).
   - Click **Approve** on the top-ranked action (`#1`) — watch the consignment rescue (`HUB_02` cold store / reroute) update on the map and gauges.
   - Review the **AI Situation Explainer & Field Message** box (plain-language 3–4 sentence summary grounded strictly in twin numbers + drafted SMS/WhatsApp message).
   - Toggle the Demo Role Switch to **Field (Read-Only)** to show the clean read-only driver/hub brief without approve/scenario controls.
5. **2:30 – 3:00 · Evaluation Benchmark Headline & Disclaimers**
   - Point to the **Evaluation Benchmark Headline** card (generated live from `results/results.json` via `scripts/evaluate.py`).
   - Explicitly note: sensor data is simulated (`SyntheticProvider`, with `ULIPProvider` stubbed), thermal/CO₂ parameters live in `config/params.yaml` (`docs/ASSUMPTIONS.md`), and the LLM never invents numbers.

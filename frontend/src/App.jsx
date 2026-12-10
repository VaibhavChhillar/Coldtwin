import React, { useCallback, useEffect, useState } from "react";
import {
  approveAction,
  askAgentExplain,
  controlSim,
  getNetwork,
  getRecommendations,
  getWebSocketUrl,
  injectScenario,
  resetDemo,
  runWhatIf,
  startDemo,
  triggerDemoDisruption,
} from "./api";
import AgentPanel from "./components/AgentPanel";
import ConsignmentGauges from "./components/ConsignmentGauges";
import DistrictMap from "./components/DistrictMap";
import RecommendationsPanel from "./components/RecommendationsPanel";
import ScenarioWhatIfPanel from "./components/ScenarioWhatIfPanel";

export default function App() {
  const [state, setState] = useState(null);
  const [role, setRole] = useState("manager"); // Demo role switch (no real auth)
  const [recommendations, setRecommendations] = useState([]);
  const [whatIfResult, setWhatIfResult] = useState(null);
  const [agentOutput, setAgentOutput] = useState(null);
  const [agentLoading, setAgentLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [wsConnected, setWsConnected] = useState(false);

  const refreshRecommendations = useCallback(async () => {
    try {
      const rec = await getRecommendations();
      setRecommendations(rec.recommendations || []);
    } catch (err) {
      setErrorMsg(String(err.message || err));
    }
  }, []);

  useEffect(() => {
    getNetwork()
      .then((data) => setState(data))
      .catch((err) => setErrorMsg(String(err.message || err)));

    let ws;
    let closed = false;
    const connect = () => {
      ws = new WebSocket(getWebSocketUrl());
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => {
        setWsConnected(false);
        if (!closed) {
          setTimeout(connect, 2000);
        }
      };
      ws.onmessage = (ev) => {
        try {
          const payload = JSON.parse(ev.data);
          setState(payload);
        } catch {
          // ignore malformed tick
        }
      };
    };
    connect();

    return () => {
      closed = true;
      if (ws) ws.close();
    };
  }, []);

  // Automatically refresh ranked recommendations when active disruptions appear.
  const activeScenKey = (state?.active_scenarios || [])
    .map((s) => s.id)
    .join(",");
  useEffect(() => {
    if (state && state.active_scenarios && state.active_scenarios.length > 0) {
      refreshRecommendations();
    }
  }, [activeScenKey, refreshRecommendations]);

  const wrapAction = async (fn) => {
    setBusy(true);
    setErrorMsg("");
    try {
      await fn();
    } catch (err) {
      setErrorMsg(String(err.message || err));
    } finally {
      setBusy(false);
    }
  };

  const handleTogglePlay = () =>
    wrapAction(async () => {
      await controlSim({ running: !state?.running });
      setState(await getNetwork());
    });

  const handleSpeedChange = (e) =>
    wrapAction(async () => {
      await controlSim({ speed_multiplier: Number(e.target.value) });
      setState(await getNetwork());
    });

  const handleStartDemo = () =>
    wrapAction(async () => {
      setWhatIfResult(null);
      setAgentOutput(null);
      setRecommendations([]);
      setState(await startDemo());
    });

  const handleDemoDisrupt = () =>
    wrapAction(async () => {
      const next = await triggerDemoDisruption();
      setState(next);
      await refreshRecommendations();
    });

  const handleReset = () =>
    wrapAction(async () => {
      setWhatIfResult(null);
      setAgentOutput(null);
      setRecommendations([]);
      setState(await resetDemo());
    });

  const handleInjectScenario = (payload) =>
    wrapAction(async () => {
      const next = await injectScenario(payload);
      setState(next);
      await refreshRecommendations();
    });

  const handleRunWhatIf = (payload) =>
    wrapAction(async () => {
      const res = await runWhatIf(payload);
      setWhatIfResult(res);
    });

  const handleApprove = (action) =>
    wrapAction(async () => {
      const res = await approveAction(action);
      setState(res.network);
      await refreshRecommendations();
      handleExplain();
    });

  const handleExplain = () => {
    setAgentLoading(true);
    askAgentExplain()
      .then((res) => setAgentOutput(res))
      .catch((err) => setErrorMsg(String(err.message || err)))
      .finally(() => setAgentLoading(false));
  };

  if (!state) {
    return (
      <div style={{ padding: 32, fontWeight: 700 }}>
        Connecting to Below Eight (ColdTwin) backend... {errorMsg}
      </div>
    );
  }

  const m = state.metrics || {};
  const evalHead = state.evaluation_headline || {};

  return (
    <div className="app-shell">
      <header className="top-bar">
        <div className="brand-group">
          <span className="brand-title">Below Eight (ColdTwin)</span>
          <span className="pill pill-sim">
            {wsConnected ? "LIVE WS 1Hz" : "POLLING"} · SIMULATED DATA
          </span>
        </div>

        <div className="controls-row">
          <div className="clock-box">
            Sim Clock: {Number(state.sim_time_min || 0).toFixed(0)} min
          </div>

          <button className="btn-primary" disabled={busy} onClick={handleTogglePlay}>
            {state.running ? "Pause" : "Play"}
          </button>

          <select
            aria-label="Simulation speed"
            value={state.speed_multiplier || 2}
            onChange={handleSpeedChange}
            className="btn-dark"
          >
            <option value={1}>1x</option>
            <option value={2}>2x</option>
            <option value={5}>5x</option>
            <option value={10}>10x</option>
          </select>

          <button className="btn-success" disabled={busy} onClick={handleStartDemo}>
            Start Demo
          </button>
          <button className="btn-amber" disabled={busy} onClick={handleDemoDisrupt}>
            Trigger Disruption
          </button>
          <button className="btn-neutral" disabled={busy} onClick={handleReset}>
            Reset
          </button>

          <div
            className="role-switch"
            title="Demo Role Switch (no real authentication)"
          >
            <button
              className={`role-btn ${role === "manager" ? "active" : ""}`}
              onClick={() => setRole("manager")}
            >
              Manager (Demo)
            </button>
            <button
              className={`role-btn ${role === "field" ? "active" : ""}`}
              onClick={() => setRole("field")}
            >
              Field (Read-Only)
            </button>
          </div>
        </div>
      </header>

      {errorMsg && (
        <div
          style={{
            background: "#fee2e2",
            color: "#991b1b",
            padding: "8px 20px",
            fontWeight: 700,
          }}
        >
          Error: {errorMsg}
        </div>
      )}

      <main className="main-grid">
        <div className="col-stack">
          <div className="kpi-strip">
            <div className="kpi-box">
              <div className="kpi-label">Delivered / Preserved</div>
              <div className="kpi-value">
                {m.delivered_doses ?? 0} / {m.preserved_doses ?? 0}
              </div>
            </div>
            <div className="kpi-box">
              <div className="kpi-label">Spoilage Events</div>
              <div
                className="kpi-value"
                style={{
                  color: (m.spoilage_events || 0) > 0 ? "#dc2626" : "#15803d",
                }}
              >
                {m.spoilage_events ?? 0} ({m.spoiled_doses ?? 0} doses)
              </div>
            </div>
            <div className="kpi-box">
              <div className="kpi-label">Total Delay</div>
              <div className="kpi-value">{m.total_delay_min ?? 0} min</div>
            </div>
            <div className="kpi-box">
              <div className="kpi-label">Fleet CO₂</div>
              <div className="kpi-value">{m.total_co2_kg ?? 0} kg</div>
            </div>
          </div>

          <DistrictMap state={state} />
          <ConsignmentGauges consignments={state.consignments} />
        </div>

        <div className="col-stack">
          <ScenarioWhatIfPanel
            role={role}
            activeScenarios={state.active_scenarios || []}
            onInjectScenario={handleInjectScenario}
            onRunWhatIf={handleRunWhatIf}
            whatIfResult={whatIfResult}
            busy={busy}
          />

          <RecommendationsPanel
            role={role}
            recommendations={recommendations}
            onRefresh={refreshRecommendations}
            onApprove={handleApprove}
            busy={busy}
          />

          <AgentPanel
            role={role}
            agentOutput={agentOutput}
            loading={agentLoading}
            onExplain={handleExplain}
          />

          <div className="card">
            <div className="card-header">
              <h2 className="card-title">Evaluation Benchmark Headline</h2>
              <span style={{ fontSize: 12, color: "#475569", fontWeight: 600 }}>
                scripts/evaluate.py
              </span>
            </div>
            {evalHead.available ? (
              <div style={{ fontSize: 13 }}>
                <div>
                  <strong>Runs evaluated:</strong> {evalHead.num_runs} seeded scenarios
                </div>
                <div>
                  <strong>Spoilage events:</strong> Baseline{" "}
                  {evalHead.baseline?.total_spoilage_events} → Twin{" "}
                  {evalHead.twin?.total_spoilage_events} (
                  {evalHead.spoilage_reduction_pct}% reduction)
                </div>
                <div>
                  <strong>Prediction MAE:</strong>{" "}
                  {evalHead.prediction_mae_min ?? "N/A"} min (Naive:{" "}
                  {evalHead.naive_baseline_mae_min ?? "N/A"} min)
                </div>
              </div>
            ) : (
              <div style={{ fontSize: 13, color: "#475569" }}>
                {evalHead.note ||
                  "Run scripts/evaluate.py to generate benchmark results."}
              </div>
            )}
          </div>
        </div>
      </main>

      <footer className="footer">
        <span>Prototype uses simulated sensor data.</span>
        <span>
          Demo Role Switch (no real authentication) · Illustrative District Coordinates
        </span>
      </footer>
    </div>
  );
}

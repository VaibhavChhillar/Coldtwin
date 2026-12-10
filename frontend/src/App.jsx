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

function formatShiftClock(simMinutes) {
  const totalMin = Math.round(8 * 60 + (simMinutes || 0));
  const hh = String(Math.floor(totalMin / 60) % 24).padStart(2, "0");
  const mm = String(totalMin % 60).padStart(2, "0");
  return `${hh}:${mm} (T+${Math.round(simMinutes || 0)}m)`;
}

function formatEventLine(ev) {
  if (ev.type === "scenario_injected") {
    return `${ev.scenario_type} injected on ${ev.target} (sev=${ev.severity})`;
  }
  if (ev.type === "action_applied") {
    return `Approved ${ev.action_type} for ${ev.target_consignment_id}${
      ev.hub_id ? ` via ${ev.hub_id}` : ""
    }`;
  }
  if (ev.type === "transferred_to_hub") {
    return `${ev.consignment_id} banked safely at ${ev.hub_id} cold store`;
  }
  if (ev.type === "delivered") {
    return `${ev.consignment_id} delivered to ${ev.destination}`;
  }
  if (ev.type === "excursion") {
    return `EXCURSION: ${ev.consignment_id} exceeded 8 C (${ev.temp_c} C)`;
  }
  if (ev.type === "lid_open") {
    return `Lid-open event on ${ev.consignment_id} (${ev.box_id})`;
  }
  return ev.type;
}

export default function App() {
  const [state, setState] = useState(null);
  const [role, setRole] = useState("manager"); // Demo role switch (no real auth)
  const [selectedConsId, setSelectedConsId] = useState(null);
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
        if (!closed) setTimeout(connect, 2000);
      };
      ws.onmessage = (ev) => {
        try {
          setState(JSON.parse(ev.data));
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

  const handleExplain = useCallback(
    (consId = null) => {
      setAgentLoading(true);
      askAgentExplain(consId)
        .then((res) => setAgentOutput(res))
        .catch((err) => setErrorMsg(String(err.message || err)))
        .finally(() => setAgentLoading(false));
    },
    []
  );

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
      setSelectedConsId(null);
      setState(await startDemo());
    });

  const handleDemoDisrupt = () =>
    wrapAction(async () => {
      const next = await triggerDemoDisruption();
      setState(next);
      setSelectedConsId("CON_05");
      await refreshRecommendations();
    });

  const handleReset = () =>
    wrapAction(async () => {
      setWhatIfResult(null);
      setAgentOutput(null);
      setRecommendations([]);
      setSelectedConsId(null);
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
      handleExplain(action.target_consignment_id || null);
    });

  if (!state) {
    return (
      <div style={{ padding: 32, fontWeight: 700 }}>
        Initializing Below Eight (ColdTwin) Control Tower... {errorMsg}
      </div>
    );
  }

  const m = state.metrics || {};
  const evalHead = state.evaluation_headline || {};
  const redCons = (state.consignments || []).filter((c) => c.gauge_status === "red");
  const amberCons = (state.consignments || []).filter((c) => c.gauge_status === "amber");
  const activeScens = state.active_scenarios || [];
  const hasAlert = redCons.length > 0 || activeScens.length > 0;
  const recentEvents = [...(state.event_log || [])].reverse().slice(0, 8);

  return (
    <div className="app-shell">
      <header className="top-bar">
        <div className="brand-group">
          <div className="brand-mark">2–8°</div>
          <div>
            <div className="brand-title">Below Eight · ColdTwin</div>
            <div className="brand-sub">
              District Vaccine Cold-Chain Control Tower
            </div>
          </div>
          <span className={`status-pill ${hasAlert ? "pill-alert" : "pill-nominal"}`}>
            {redCons.length > 0
              ? `ALERT · ${redCons.length} RED`
              : amberCons.length > 0
              ? `CAUTION · ${amberCons.length} AMBER`
              : "NOMINAL · ALL GREEN"}
          </span>
          <span className="status-pill pill-ws">
            {wsConnected ? "WS 1Hz" : "POLL"} · SIMULATED
          </span>
        </div>

        <div className="controls-row">
          <div className="clock-box">{formatShiftClock(state.sim_time_min)}</div>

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

          <span className="control-divider" />

          <button className="btn-success" disabled={busy} onClick={handleStartDemo}>
            Start Demo
          </button>
          <button className="btn-amber" disabled={busy} onClick={handleDemoDisrupt}>
            Trigger Disruption
          </button>
          <button className="btn-neutral" disabled={busy} onClick={handleReset}>
            Reset
          </button>

          <span className="control-divider" />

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

      {hasAlert && (
        <div className="incident-banner">
          <div>
            <span className="incident-tag">ACTIVE DISRUPTION</span>
            {activeScens.length > 0
              ? activeScens
                  .map((s) => `${s.type.replaceAll("_", " ").toUpperCase()} (${s.target})`)
                  .join("  ·  ")
              : "Thermal hold risk detected"}
          </div>
          <div className="mono">
            {redCons.length > 0
              ? `CRITICAL CONSIGNMENTS: ${redCons.map((c) => c.id).join(", ")}`
              : "ALL AT-RISK CONSIGNMENTS STABILIZED"}
          </div>
        </div>
      )}

      {errorMsg && (
        <div
          style={{
            background: "#fee2e2",
            color: "#991b1b",
            padding: "7px 18px",
            fontWeight: 700,
          }}
        >
          Error: {errorMsg}
        </div>
      )}

      <main className="main-grid">
        <div className="col-stack">
          <div className="kpi-strip">
            <div className="kpi-cell">
              <div className="kpi-label">Delivered / Preserved</div>
              <div className="kpi-value">
                {m.delivered_doses ?? 0} / {m.preserved_doses ?? 0}
              </div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-label">Spoilage Events</div>
              <div
                className="kpi-value"
                style={{
                  color: (m.spoilage_events || 0) > 0 ? "#dc2626" : "#15803d",
                }}
              >
                {m.spoilage_events ?? 0}{" "}
                <span style={{ fontSize: 12, fontWeight: 700 }}>
                  ({m.spoiled_doses ?? 0} doses)
                </span>
              </div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-label">Total Delay</div>
              <div className="kpi-value">{m.total_delay_min ?? 0} min</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-label">Fleet CO₂</div>
              <div className="kpi-value">{m.total_co2_kg ?? 0} kg</div>
            </div>
          </div>

          <DistrictMap
            state={state}
            selectedConsId={selectedConsId}
            onSelectConsignment={setSelectedConsId}
          />

          <ConsignmentGauges
            consignments={state.consignments}
            vehicles={state.vehicles}
            simTimeMin={state.sim_time_min}
            selectedConsId={selectedConsId}
            onSelectConsignment={setSelectedConsId}
          />

          <div className="panel">
            <div className="panel-head">
              <h2 className="panel-title">Dispatch Event Log</h2>
              <span className="panel-meta">{recentEvents.length} RECENT</span>
            </div>
            <div className="panel-body event-ticker">
              {recentEvents.length === 0 ? (
                <div style={{ color: "#64748b" }}>
                  No dispatch events logged yet for this shift.
                </div>
              ) : (
                recentEvents.map((ev, i) => (
                  <div key={`${ev.time_min}-${ev.type}-${i}`} className="event-row">
                    <span style={{ color: "#0284c7", fontWeight: 700, minWidth: 56 }}>
                      T+{Number(ev.time_min).toFixed(0)}m
                    </span>
                    <span>{formatEventLine(ev)}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        <div className="col-stack">
          {role === "field" && (
            <AgentPanel
              role={role}
              agentOutput={agentOutput}
              loading={agentLoading}
              onExplain={() => handleExplain(selectedConsId)}
            />
          )}

          <RecommendationsPanel
            role={role}
            recommendations={recommendations}
            onRefresh={refreshRecommendations}
            onApprove={handleApprove}
            busy={busy}
          />

          <ScenarioWhatIfPanel
            role={role}
            activeScenarios={activeScens}
            selectedConsId={selectedConsId}
            onInjectScenario={handleInjectScenario}
            onRunWhatIf={handleRunWhatIf}
            whatIfResult={whatIfResult}
            busy={busy}
          />

          {role !== "field" && (
            <AgentPanel
              role={role}
              agentOutput={agentOutput}
              loading={agentLoading}
              onExplain={() => handleExplain(selectedConsId)}
            />
          )}

          <div className="panel">
            <div className="panel-head">
              <h2 className="panel-title">Verified Evaluation Benchmark</h2>
              <span className="panel-meta">scripts/evaluate.py</span>
            </div>
            <div className="panel-body">
              {evalHead.available ? (
                <div className="mono" style={{ fontSize: 12, display: "grid", gap: 4 }}>
                  <div>
                    <strong>{evalHead.num_runs}</strong> seeded runs · Spoilage:{" "}
                    <strong>{evalHead.baseline?.total_spoilage_events}</strong> →{" "}
                    <strong style={{ color: "#15803d" }}>
                      {evalHead.twin?.total_spoilage_events}
                    </strong>{" "}
                    (<strong>{evalHead.spoilage_reduction_pct}%</strong> cut)
                  </div>
                  <div>
                    Doses Preserved Gain:{" "}
                    <strong style={{ color: "#15803d" }}>
                      +{evalHead.doses_preserved_gain}
                    </strong>{" "}
                    · TTE MAE: <strong>{evalHead.prediction_mae_min ?? "N/A"}m</strong>{" "}
                    (Naive: {evalHead.naive_baseline_mae_min ?? "N/A"}m)
                  </div>
                </div>
              ) : (
                <div style={{ fontSize: 12.5, color: "#475569" }}>
                  {evalHead.note ||
                    "Run scripts/evaluate.py to generate benchmark results."}
                </div>
              )}
            </div>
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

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
  switchRegion,
  triggerDemoDisruption,
} from "./api";
import AgentPanel from "./components/AgentPanel";
import AuthModal from "./components/AuthModal";
import BrandLogo from "./components/BrandLogo";
import ConsignmentGauges from "./components/ConsignmentGauges";
import DecisionCard from "./components/DecisionCard";
import DistrictMap from "./components/DistrictMap";
import EvaluationChart from "./components/EvaluationChart";
import LiveHistoryChart from "./components/LiveHistoryChart";

function formatShiftClock(simMinutes) {
  const totalMin = Math.round(8 * 60 + (simMinutes || 0));
  const hh = String(Math.floor(totalMin / 60) % 24).padStart(2, "0");
  const mm = String(totalMin % 60).padStart(2, "0");
  return `${hh}:${mm} (+${Math.round(simMinutes || 0)}m)`;
}

function formatEventLine(ev) {
  if (ev.type === "scenario_injected") {
    return `${ev.scenario_type} injected on ${ev.target} (severity ${Number(ev.severity).toFixed(1)})`;
  }
  if (ev.type === "action_applied") {
    return ev.description || `Approved ${ev.action_type} for ${ev.target_consignment_id}`;
  }
  if (ev.type === "transferred_to_hub") {
    return `${ev.consignment_id} stored safely at ${ev.hub_id} cold store`;
  }
  if (ev.type === "delivered") {
    return `${ev.consignment_id} delivered to ${ev.destination}`;
  }
  if (ev.type === "excursion") {
    return `Excursion: ${ev.consignment_id} exceeded 8.0 C (${Number(ev.temp_c).toFixed(1)} C)`;
  }
  if (ev.type === "lid_open") {
    return `Lid opened on ${ev.consignment_id} (${ev.box_id})`;
  }
  return ev.type;
}

function mergeHistory(prevHistory, payload) {
  if (Array.isArray(payload.history)) {
    return payload.history.slice(-240);
  }
  if (Array.isArray(payload.history_delta) && payload.history_delta.length > 0) {
    const map = new Map((prevHistory || []).map((pt) => [pt.time_min, pt]));
    for (const pt of payload.history_delta) {
      map.set(pt.time_min, pt);
    }
    return [...map.values()]
      .sort((a, b) => a.time_min - b.time_min)
      .slice(-240);
  }
  return prevHistory || [];
}

const NAV_ITEMS = [
  { id: "overview", label: "Overview", icon: "◈" },
  { id: "map", label: "Corridor Map", icon: "⌖" },
  { id: "decision", label: "Decision & Optimiser", icon: "⚡" },
  { id: "results", label: "Results & Audit", icon: "▤" },
];

export default function App() {
  const [state, setState] = useState(null);
  const [history, setHistory] = useState([]);
  const [role, setRole] = useState("manager"); // Demo role switch (no real auth)
  const [authUser, setAuthUser] = useState(() => {
    try {
      const saved = localStorage.getItem("coldtwin_demo_user");
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [authOpen, setAuthOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [activeNav, setActiveNav] = useState("overview"); // overview | map | decision | results
  const [presentation, setPresentation] = useState(false);
  const [selectedConsId, setSelectedConsId] = useState(null);

  useEffect(() => {
    if (!mobileNavOpen) return undefined;
    const onKeyDown = (e) => {
      if (e.key === "Escape") setMobileNavOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileNavOpen]);

  const [recommendations, setRecommendations] = useState([]);
  const [baselineTrajectories, setBaselineTrajectories] = useState({});
  const [unrecoverableNotice, setUnrecoverableNotice] = useState(null);
  const [selectedRecIndex, setSelectedRecIndex] = useState(0);

  const [whatIfResult, setWhatIfResult] = useState(null);
  const [agentOutput, setAgentOutput] = useState(null);
  const [agentLoading, setAgentLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [wsConnected, setWsConnected] = useState(false);

  const applyServerState = useCallback((payload) => {
    setState(payload);
    setHistory((prev) => mergeHistory(prev, payload));
  }, []);

  const refreshRecommendations = useCallback(async () => {
    try {
      const rec = await getRecommendations();
      setRecommendations(rec.recommendations || []);
      setBaselineTrajectories(rec.baseline_trajectories || {});
      setUnrecoverableNotice(rec.unrecoverable_notice || null);
      setSelectedRecIndex(0);
    } catch (err) {
      setErrorMsg(String(err.message || err));
    }
  }, []);

  useEffect(() => {
    getNetwork()
      .then((data) => applyServerState(data))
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
          applyServerState(JSON.parse(ev.data));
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
  }, [applyServerState]);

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

  const handleExplain = useCallback((consId = null) => {
    setAgentLoading(true);
    askAgentExplain(consId)
      .then((res) => setAgentOutput(res))
      .catch((err) => setErrorMsg(String(err.message || err)))
      .finally(() => setAgentLoading(false));
  }, []);

  const handleTogglePlay = () =>
    wrapAction(async () => {
      await controlSim({ running: !state?.running });
      applyServerState(await getNetwork());
    });

  const handleSpeedChange = (e) =>
    wrapAction(async () => {
      await controlSim({ speed_multiplier: Number(e.target.value) });
      applyServerState(await getNetwork());
    });

  const handleStartDemo = () =>
    wrapAction(async () => {
      setWhatIfResult(null);
      setAgentOutput(null);
      setRecommendations([]);
      setBaselineTrajectories({});
      setUnrecoverableNotice(null);
      setSelectedConsId(null);
      setActiveNav("overview");
      applyServerState(await startDemo());
    });

  const handleDemoDisrupt = () =>
    wrapAction(async () => {
      const next = await triggerDemoDisruption();
      applyServerState(next);
      setSelectedConsId("CON_05");
      await refreshRecommendations();
    });

  const handleReset = () =>
    wrapAction(async () => {
      setWhatIfResult(null);
      setAgentOutput(null);
      setRecommendations([]);
      setBaselineTrajectories({});
      setUnrecoverableNotice(null);
      setSelectedConsId(null);
      applyServerState(await resetDemo());
    });

  const handleSwitchRegion = (regionId) =>
    wrapAction(async () => {
      setWhatIfResult(null);
      setAgentOutput(null);
      setRecommendations([]);
      setBaselineTrajectories({});
      setUnrecoverableNotice(null);
      setSelectedConsId(null);
      applyServerState(await switchRegion(regionId));
    });

  const handleAuthenticate = (user) => {
    setAuthUser(user);
    setRole(user.role || "manager");
    try {
      localStorage.setItem("coldtwin_demo_user", JSON.stringify(user));
    } catch {
      // ignore storage errors
    }
  };

  const handleSignOut = () => {
    setAuthUser(null);
    try {
      localStorage.removeItem("coldtwin_demo_user");
    } catch {
      // ignore
    }
  };

  const handleInjectScenario = (payload) =>
    wrapAction(async () => {
      const next = await injectScenario(payload);
      applyServerState(next);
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
      applyServerState(res.network);
      await refreshRecommendations();
      handleExplain(action.target_consignment_id || null);
    });

  if (!state) {
    return (
      <div style={{ padding: 32, fontWeight: 600, fontSize: 15, color: "#f1f5f9" }}>
        Connecting to Below Eight (ColdTwin) Control Tower... {errorMsg}
      </div>
    );
  }

  const m = state.metrics || {};
  const totalDoses =
    state.total_doses ||
    (state.consignments || []).reduce((acc, c) => acc + (c.doses || 0), 0);
  const evalHead = state.evaluation_headline || {};
  const redCons = (state.consignments || []).filter((c) => c.gauge_status === "red");
  const spoiledCons = (state.consignments || []).filter((c) => c.spoiled || c.status === "spoiled");
  const amberCons = (state.consignments || []).filter((c) => c.gauge_status === "amber");
  const activeScens = state.active_scenarios || [];
  const recentEvents = [...(state.event_log || [])].reverse().slice(0, 20);

  const chartCons =
    (state.consignments || []).find((c) => c.id === selectedConsId) ||
    redCons[0] ||
    amberCons[0] ||
    (state.consignments || [])[0] ||
    null;

  const decisionNode = (
    <DecisionCard
      role={role}
      state={state}
      selectedConsId={selectedConsId}
      onSelectConsignment={setSelectedConsId}
      recommendations={recommendations}
      baselineTrajectories={baselineTrajectories}
      unrecoverableNotice={unrecoverableNotice}
      selectedRecIndex={selectedRecIndex}
      onSelectRecIndex={setSelectedRecIndex}
      onRefreshRecommendations={refreshRecommendations}
      onApprove={handleApprove}
      onInjectScenario={handleInjectScenario}
      onRunWhatIf={handleRunWhatIf}
      whatIfResult={whatIfResult}
      presentation={presentation}
      busy={busy}
    />
  );

  const agentNode = (
    <AgentPanel
      role={role}
      agentOutput={agentOutput}
      loading={agentLoading}
      onExplain={() => handleExplain(selectedConsId)}
    />
  );

  return (
    <div className={`app-shell ${presentation ? "presentation-mode" : ""}`}>
      {mobileNavOpen && (
        <div
          className="drawer-backdrop"
          onClick={() => setMobileNavOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Left Navigation Sidebar / Slide-over Drawer on Mobile */}
      <aside className={`sidebar ${mobileNavOpen ? "open" : ""}`}>
        <div>
          <div className="sidebar-brand">
            <div className="sidebar-brand-main">
              <BrandLogo size={36} />
              <div>
                <div className="brand-title">Below Eight</div>
                <div className="brand-sub">ColdTwin Control</div>
              </div>
            </div>
            <button
              type="button"
              className="mobile-drawer-close"
              onClick={() => setMobileNavOpen(false)}
              aria-label="Close navigation menu"
            >
              ✕
            </button>
          </div>

          <div className="sidebar-section-label">Navigation</div>
          <nav className="nav-list">
            {NAV_ITEMS.map((item) => (
              <button
                key={item.id}
                className={`nav-item ${activeNav === item.id ? "active" : ""}`}
                onClick={() => {
                  setActiveNav(item.id);
                  setMobileNavOpen(false);
                }}
              >
                <span>{item.icon}</span>
                <span>{item.label}</span>
              </button>
            ))}
          </nav>

          <div className="sidebar-section-label">Demo Role Switch</div>
          <div
            className="role-switch"
            style={{ width: "100%" }}
            title="Demo Role Switch (no real authentication)"
          >
            <button
              className={`role-btn ${role === "manager" ? "active" : ""}`}
              style={{ flex: 1 }}
              onClick={() => setRole("manager")}
            >
              Manager
            </button>
            <button
              className={`role-btn ${role === "field" ? "active" : ""}`}
              style={{ flex: 1 }}
              onClick={() => setRole("field")}
            >
              Field
            </button>
          </div>
        </div>

        <div className="sidebar-footer">
          <button
            className={`btn-neutral ${presentation ? "btn-primary" : ""}`}
            onClick={() => setPresentation((p) => !p)}
            title="Scale typography for projector presentation"
          >
            {presentation ? "Projector text: On" : "Projector text: Off"}
          </button>
          <div className="sim-badge">
            Simulated sensor data · No real auth
          </div>
        </div>
      </aside>

      {/* Main Operations Workspace */}
      <div className="workspace-col">
        <header className="top-bar">
          <div className="header-title-group">
            <div className="mobile-header-left">
              <button
                type="button"
                className="mobile-menu-btn"
                onClick={() => setMobileNavOpen((open) => !open)}
                aria-label="Open navigation menu"
                aria-expanded={mobileNavOpen}
              >
                <span className="hamburger-lines" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </span>
              </button>
              <div className="mobile-brand-pill">
                <BrandLogo size={26} />
                <span>Below Eight</span>
              </div>
            </div>
            <span className="header-title">Vaccine Cold-Chain Operations</span>
            <span
              className={`alert-chip ${
                spoiledCons.length > 0 || redCons.length > 0
                  ? "chip-danger"
                  : amberCons.length > 0 || activeScens.length > 0
                  ? "chip-warn"
                  : "chip-ok"
              }`}
              title={
                activeScens.length > 0
                  ? activeScens.map((s) => `${s.type} (${s.target})`).join(", ")
                  : "No active disruptions"
              }
            >
              {spoiledCons.length > 0
                ? `Spoiled: ${spoiledCons.map((c) => c.id).join(", ")}`
                : redCons.length > 0
                ? `Alert: ${redCons.length} red (${redCons.map((c) => c.id).join(", ")})`
                : activeScens.length > 0
                ? `Disruption active (${activeScens.length})`
                : "All corridors nominal"}
            </span>
            <span className="ws-chip">
              {wsConnected ? "Live 1 Hz" : "Polling"} · Simulated
            </span>
          </div>

          <div className="controls-row">
            <div className="clock-box num">{formatShiftClock(state.sim_time_min)}</div>
            <button className="btn-primary" disabled={busy} onClick={handleTogglePlay}>
              {state.running ? "Pause" : "Play"}
            </button>
            <select
              aria-label="Simulation speed"
              value={state.speed_multiplier || 2}
              onChange={handleSpeedChange}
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
            {authUser ? (
              <button
                className="user-pill"
                onClick={handleSignOut}
                title="Click to sign out of demo session"
              >
                <span className="user-avatar">
                  {authUser.name.slice(0, 1).toUpperCase()}
                </span>
                <span>{authUser.name} · Sign out</span>
              </button>
            ) : (
              <button
                className="btn-neutral"
                onClick={() => setAuthOpen(true)}
                title="Demo Login / Sign Up (no real auth)"
              >
                Login / Sign up
              </button>
            )}
          </div>
        </header>

        {errorMsg && <div className="error-strip">Error: {errorMsg}</div>}

        {/* Top KPI Icon Cards (Orbit Logistics style) */}
        <section className="kpi-strip">
          <div className="kpi-card">
            <div className="kpi-icon icon-green">✓</div>
            <div className="kpi-meta">
              <div className="kpi-label">Delivery progress (live)</div>
              <div className="kpi-value num">
                {Number(m.delivered_doses ?? 0).toLocaleString()} of{" "}
                {Number(totalDoses).toLocaleString()} doses delivered
              </div>
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-icon icon-blue">❄</div>
            <div className="kpi-meta">
              <div className="kpi-label">Preserved (delivered + hub)</div>
              <div className="kpi-value num">
                {Number(m.preserved_doses ?? 0).toLocaleString()} doses
              </div>
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-icon icon-amber">⏱</div>
            <div className="kpi-meta">
              <div className="kpi-label">Shift delay · Fleet CO₂</div>
              <div className="kpi-value num">
                {Number(m.total_delay_min ?? 0).toFixed(1)}m ·{" "}
                {Number(m.total_co2_kg ?? 0).toFixed(1)} kg
              </div>
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-icon icon-red">!</div>
            <div className="kpi-meta">
              <div className="kpi-label">Spoilage events</div>
              <div
                className="kpi-value num"
                style={{
                  color: (m.spoilage_events || 0) > 0 ? "#f87171" : "#4ade80",
                }}
              >
                {m.spoilage_events ?? 0} ({Number(m.spoiled_doses ?? 0).toLocaleString()} doses)
              </div>
            </div>
          </div>
        </section>

        {activeNav === "overview" && (
          <main className="main-grid">
            <div className="col-stack">
              <DistrictMap
                state={state}
                selectedConsId={selectedConsId}
                onSelectConsignment={setSelectedConsId}
                onSwitchRegion={handleSwitchRegion}
              />

              <ConsignmentGauges
                consignments={state.consignments}
                vehicles={state.vehicles}
                simTimeMin={state.sim_time_min}
                selectedConsId={selectedConsId}
                onSelectConsignment={setSelectedConsId}
              />

              <LiveHistoryChart
                consignment={chartCons}
                history={history}
                disruptionMarkers={state.disruption_markers}
                presentation={presentation}
              />
            </div>

            <div className="col-stack">
              {role === "field" ? (
                <>
                  {agentNode}
                  {decisionNode}
                </>
              ) : (
                <>
                  {decisionNode}
                  {agentNode}
                </>
              )}
            </div>
          </main>
        )}

        {activeNav === "map" && (
          <main className="single-col-view">
            <DistrictMap
              state={state}
              selectedConsId={selectedConsId}
              onSelectConsignment={setSelectedConsId}
              onSwitchRegion={handleSwitchRegion}
            />
            <ConsignmentGauges
              consignments={state.consignments}
              vehicles={state.vehicles}
              simTimeMin={state.sim_time_min}
              selectedConsId={selectedConsId}
              onSelectConsignment={setSelectedConsId}
            />
          </main>
        )}

        {activeNav === "decision" && (
          <main className="single-col-view">
            {decisionNode}
            {agentNode}
          </main>
        )}

        {activeNav === "results" && (
          <main className="single-col-view">
            <div className="panel">
              <div className="panel-head">
                <h2 className="panel-title">
                  Benchmark Evaluation (Baseline vs Reactive vs Twin)
                </h2>
                <span className="panel-meta">Source: results/results.json</span>
              </div>
              <div className="panel-body">
                <EvaluationChart
                  evaluationHeadline={evalHead}
                  presentation={presentation}
                />
              </div>
            </div>

            <div className="panel">
              <div className="panel-head">
                <h2 className="panel-title">Dispatch Event Log</h2>
                <span className="panel-meta">{recentEvents.length} recent events</span>
              </div>
              <div className="panel-body event-ticker">
                {recentEvents.length === 0 ? (
                  <div style={{ color: "#94a3b8" }}>
                    No dispatch events logged yet for this shift.
                  </div>
                ) : (
                  recentEvents.map((ev, i) => (
                    <div key={`${ev.time_min}-${ev.type}-${i}`} className="event-row">
                      <span className="event-time">T+{Number(ev.time_min).toFixed(0)}m</span>
                      <span>{formatEventLine(ev)}</span>
                    </div>
                  ))
                )}
              </div>
            </div>
          </main>
        )}

        <footer className="footer">
          <span>Prototype uses simulated sensor data.</span>
          <span>
            Demo Role Switch (no real authentication) · Schematic corridors &amp; illustrative coordinates
          </span>
        </footer>
      </div>

      <AuthModal
        isOpen={authOpen}
        onClose={() => setAuthOpen(false)}
        onAuthenticate={handleAuthenticate}
      />
    </div>
  );
}

import React, { useState } from "react";

export default function ScenarioWhatIfPanel({
  role,
  activeScenarios,
  selectedConsId,
  onInjectScenario,
  onRunWhatIf,
  whatIfResult,
  busy,
}) {
  const [scenType, setScenType] = useState("road_washout");
  const [target, setTarget] = useState("R07");
  const [severity, setSeverity] = useState(0.9);
  const [tab, setTab] = useState("whatif");

  const isManager = role === "manager";
  const targetCons = selectedConsId || "CON_05";

  const handleTypeChange = (nextType) => {
    setScenType(nextType);
    if (nextType === "road_washout") setTarget("R07");
    if (nextType === "heatwave") setTarget("area_east");
    if (nextType === "hub_power_failure") setTarget("HUB_02");
  };

  return (
    <div className="panel">
      <div className="panel-head">
        <h2 className="panel-title">Disruptions &amp; What-If Workbench</h2>
        <div className="tab-bar">
          <button
            className={`tab-btn ${tab === "whatif" ? "active" : ""}`}
            onClick={() => setTab("whatif")}
          >
            What-If ({targetCons})
          </button>
          <button
            className={`tab-btn ${tab === "inject" ? "active" : ""}`}
            onClick={() => setTab("inject")}
          >
            Inject ({activeScenarios.length})
          </button>
        </div>
      </div>

      <div className="panel-body">
        {!isManager ? (
          <div style={{ fontSize: 12.5, color: "#475569", fontWeight: 600 }}>
            Field View (read-only). Switch to <strong>Manager (Demo)</strong> in the command bar to inject scenarios or run What-If rollouts.
          </div>
        ) : tab === "inject" ? (
          <>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 10 }}>
              <button
                className="btn-danger"
                disabled={busy}
                onClick={() =>
                  onInjectScenario({
                    type: "road_washout",
                    target: "R07",
                    severity: 0.92,
                    duration: 240,
                  })
                }
              >
                + Washout R07
              </button>
              <button
                className="btn-amber"
                disabled={busy}
                onClick={() =>
                  onInjectScenario({
                    type: "heatwave",
                    target: "area_east",
                    severity: 0.9,
                    duration: 240,
                  })
                }
              >
                + Heatwave (East)
              </button>
              <button
                className="btn-dark"
                disabled={busy}
                onClick={() =>
                  onInjectScenario({
                    type: "hub_power_failure",
                    target: "HUB_02",
                    severity: 1.0,
                    duration: 180,
                  })
                }
              >
                + HUB_02 Power Out
              </button>
            </div>

            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: 6,
                alignItems: "center",
                paddingTop: 8,
                borderTop: "1px solid #e2e8f0",
              }}
            >
              <select
                value={scenType}
                onChange={(e) => handleTypeChange(e.target.value)}
              >
                <option value="road_washout">Road Washout</option>
                <option value="heatwave">Heatwave</option>
                <option value="hub_power_failure">Hub Power Failure</option>
              </select>
              <input
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                style={{
                  width: 92,
                  padding: "5px 8px",
                  borderRadius: 4,
                  border: "1px solid #94a3b8",
                  fontWeight: 700,
                }}
                className="mono"
                aria-label="Scenario target"
              />
              <input
                type="number"
                min="0.1"
                max="1.0"
                step="0.1"
                value={severity}
                onChange={(e) => setSeverity(Number(e.target.value))}
                style={{
                  width: 62,
                  padding: "5px 7px",
                  borderRadius: 4,
                  border: "1px solid #94a3b8",
                }}
                className="mono"
                aria-label="Scenario severity"
              />
              <button
                className="btn-neutral"
                disabled={busy}
                onClick={() =>
                  onInjectScenario({
                    type: scenType,
                    target,
                    severity,
                    duration: 200,
                  })
                }
              >
                Inject Custom
              </button>
            </div>
          </>
        ) : (
          <>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 8,
              }}
            >
              <span style={{ fontSize: 12, color: "#334155", fontWeight: 600 }}>
                Non-mutating fast-forward from current snapshot
              </span>
              <button
                className="btn-primary"
                disabled={busy}
                onClick={() =>
                  onRunWhatIf({
                    scenario: null,
                    actions: [
                      {
                        action_type: "reroute",
                        target_consignment_id: targetCons,
                        description: `Reroute ${targetCons} (alternate ridge)`,
                      },
                      {
                        action_type: "transfer_to_hub",
                        target_consignment_id: selectedConsId || "CON_03",
                        hub_id: "HUB_02",
                        description: `Transfer ${selectedConsId || "CON_03"} → HUB_02 cold store`,
                      },
                    ],
                  })
                }
              >
                Compare Reroute vs Hub Transfer
              </button>
            </div>

            {whatIfResult ? (
              <div style={{ marginTop: 9 }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Counterfactual Option</th>
                      <th>Doses Saved</th>
                      <th>Delay</th>
                      <th>CO₂</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(whatIfResult.comparisons || []).map((row, idx) => (
                      <tr key={idx}>
                        <td>{row.action.description || row.action.action_type}</td>
                        <td
                          className="mono"
                          style={{
                            fontWeight: 800,
                            color: row.doses_saved > 0 ? "#15803d" : "#334155",
                          }}
                        >
                          {row.doses_saved >= 0
                            ? `+${row.doses_saved}`
                            : row.doses_saved}
                        </td>
                        <td className="mono">
                          {row.delay_added_min >= 0
                            ? `+${row.delay_added_min}`
                            : row.delay_added_min}
                          m
                        </td>
                        <td className="mono">
                          {row.co2_change_kg >= 0
                            ? `+${row.co2_change_kg}`
                            : row.co2_change_kg}
                          kg
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div style={{ marginTop: 8, fontSize: 12, color: "#64748b" }}>
                Click <strong>Compare Reroute vs Hub Transfer</strong> to simulate outcomes without altering the live twin.
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}

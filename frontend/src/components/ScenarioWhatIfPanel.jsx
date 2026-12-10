import React, { useState } from "react";

export default function ScenarioWhatIfPanel({
  role,
  activeScenarios,
  onInjectScenario,
  onRunWhatIf,
  whatIfResult,
  busy,
}) {
  const [scenType, setScenType] = useState("road_washout");
  const [target, setTarget] = useState("R07");
  const [severity, setSeverity] = useState(0.9);

  const isManager = role === "manager";

  const handleTypeChange = (nextType) => {
    setScenType(nextType);
    if (nextType === "road_washout") setTarget("R07");
    if (nextType === "heatwave") setTarget("area_east");
    if (nextType === "hub_power_failure") setTarget("HUB_02");
  };

  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">Disruptions &amp; What-If Simulator</h2>
        <span style={{ fontSize: 12, color: "#475569", fontWeight: 600 }}>
          {activeScenarios.length} active
        </span>
      </div>

      {isManager ? (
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
              + Road Washout (R07)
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
              + Hub Power Fail (HUB_02)
            </button>
          </div>

          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: 6,
              alignItems: "center",
              padding: "8px 0",
              borderTop: "1px solid #e2e8f0",
              borderBottom: "1px solid #e2e8f0",
              marginBottom: 10,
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
                width: 95,
                padding: "6px 8px",
                borderRadius: 6,
                border: "1px solid #cbd5e1",
                fontWeight: 600,
              }}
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
                width: 66,
                padding: "6px 8px",
                borderRadius: 6,
                border: "1px solid #cbd5e1",
              }}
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

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: 13, fontWeight: 700 }}>
              What-If Check (Non-Mutating)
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
                      target_consignment_id: "CON_05",
                      description: "Reroute CON_05 via alternate ridge",
                    },
                    {
                      action_type: "transfer_to_hub",
                      target_consignment_id: "CON_03",
                      hub_id: "HUB_02",
                      description: "Transfer CON_03 to HUB_02 cold store",
                    },
                  ],
                })
              }
            >
              Compare Reroute vs Hub Transfer
            </button>
          </div>
        </>
      ) : (
        <div style={{ fontSize: 13, color: "#475569", fontWeight: 600 }}>
          Field View is read-only. Switch to Manager View to inject scenarios or run What-If comparisons.
        </div>
      )}

      {activeScenarios.length > 0 && (
        <div style={{ marginTop: 8, fontSize: 12 }}>
          <strong>Active Scenarios:</strong>{" "}
          {activeScenarios
            .map((s) => `${s.type}(${s.target}, sev=${s.severity})`)
            .join(" · ")}
        </div>
      )}

      {whatIfResult && (
        <div style={{ marginTop: 10 }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>What-If Option</th>
                <th>Doses Saved</th>
                <th>Delay (min)</th>
                <th>CO₂ (kg)</th>
              </tr>
            </thead>
            <tbody>
              {(whatIfResult.comparisons || []).map((row, idx) => (
                <tr key={idx}>
                  <td>{row.action.description || row.action.action_type}</td>
                  <td style={{ fontWeight: 700, color: row.doses_saved > 0 ? "#15803d" : "#334155" }}>
                    {row.doses_saved >= 0 ? `+${row.doses_saved}` : row.doses_saved}
                  </td>
                  <td>
                    {row.delay_added_min >= 0
                      ? `+${row.delay_added_min}`
                      : row.delay_added_min}
                  </td>
                  <td>
                    {row.co2_change_kg >= 0
                      ? `+${row.co2_change_kg}`
                      : row.co2_change_kg}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

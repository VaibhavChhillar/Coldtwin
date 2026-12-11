import React, { useState } from "react";
import ProjectionChart from "./ProjectionChart";

export default function DecisionCard({
  role,
  state,
  selectedConsId,
  onSelectConsignment,
  recommendations,
  baselineTrajectories,
  unrecoverableNotice,
  selectedRecIndex,
  onSelectRecIndex,
  onRefreshRecommendations,
  onApprove,
  onInjectScenario,
  onRunWhatIf,
  whatIfResult,
  presentation,
  busy,
}) {
  const [subTab, setSubTab] = useState("actions"); // actions | whatif | inject
  const [scenType, setScenType] = useState("road_washout");
  const [target, setTarget] = useState("R07");
  const [severity, setSeverity] = useState(0.9);

  const isManager = role === "manager";
  const consignments = state?.consignments || [];
  const spoiledCons = consignments.filter((c) => c.spoiled || c.status === "spoiled");
  const redCons = consignments.filter((c) => c.gauge_status === "red");
  const amberCons = consignments.filter((c) => c.gauge_status === "amber");

  // Default displayed consignment: selected -> first red/spoiled -> first amber -> first consignment.
  const activeCons =
    consignments.find((c) => c.id === selectedConsId) ||
    redCons[0] ||
    amberCons[0] ||
    consignments[0] ||
    null;

  const activeRec =
    recommendations && recommendations.length > 0
      ? recommendations[Math.min(selectedRecIndex, recommendations.length - 1)]
      : null;

  const handleTypeChange = (nextType) => {
    setScenType(nextType);
    if (nextType === "road_washout") setTarget("R07");
    if (nextType === "heatwave") setTarget("area_east");
    if (nextType === "hub_power_failure") setTarget("HUB_02");
  };

  // Pick trajectories for ProjectionChart based on active tab (What-If vs Recommendations).
  const projBaseTraj =
    subTab === "whatif" && whatIfResult?.baseline_trajectories
      ? whatIfResult.baseline_trajectories
      : baselineTrajectories;

  const whatIfBest = whatIfResult?.comparisons?.[0] || null;
  const projActionTraj =
    subTab === "whatif" && whatIfBest
      ? whatIfBest.trajectories
      : activeRec?.trajectories || null;
  const projActionLabel =
    subTab === "whatif" && whatIfBest
      ? whatIfBest.action.description || "What-If action (solid)"
      : activeRec
      ? `#${activeRec.rank}: ${activeRec.action.action_type.replaceAll("_", " ")} (solid)`
      : null;

  return (
    <div className="panel decision-panel">
      <div className="panel-head">
        <div>
          <h2 className="panel-title">Decision &amp; Intervention Workbench</h2>
        </div>
        <div className="tab-bar">
          <button
            className={`tab-btn ${subTab === "actions" ? "active" : ""}`}
            onClick={() => setSubTab("actions")}
          >
            Ranked actions ({recommendations.length})
          </button>
          {isManager && (
            <>
              <button
                className={`tab-btn ${subTab === "whatif" ? "active" : ""}`}
                onClick={() => setSubTab("whatif")}
              >
                What-If
              </button>
              <button
                className={`tab-btn ${subTab === "inject" ? "active" : ""}`}
                onClick={() => setSubTab("inject")}
              >
                Disruptions
              </button>
            </>
          )}
        </div>
      </div>

      <div className="panel-body">
        {/* Honest operational status summary — never claim "all safe" if any are red or spoiled */}
        <div
          className={`decision-status-box ${
            redCons.length > 0 || spoiledCons.length > 0
              ? "box-alert"
              : amberCons.length > 0
              ? "box-warn"
              : "box-ok"
          }`}
        >
          {spoiledCons.length > 0 && recommendations.length === 0 ? (
            <div>
              <strong>No recovery action available:</strong>{" "}
              {unrecoverableNotice ||
                `${spoiledCons.map((c) => c.id).join(", ")} already exceeded 8.0 °C and cannot be recovered. Protect remaining intact cold boxes.`}
            </div>
          ) : redCons.length > 0 ? (
            <div>
              <strong>At-risk consignments:</strong>{" "}
              {redCons
                .map(
                  (c) =>
                    `${c.id} (${c.destination}, ${c.doses} doses, TTE ${c.predicted_tte_min.toFixed(1)}m)`
                )
                .join(" · ")}
            </div>
          ) : amberCons.length > 0 ? (
            <div>
              <strong>Caution consignments:</strong>{" "}
              {amberCons.map((c) => `${c.id} (${c.destination})`).join(" · ")}
            </div>
          ) : (
            <div>
              All active consignments are within 2–8 °C hold margins.
            </div>
          )}

          <div className="cons-selector-row">
            <label htmlFor="decision-cons-select">Inspect shipment:</label>
            <select
              id="decision-cons-select"
              value={activeCons?.id || ""}
              onChange={(e) => onSelectConsignment(e.target.value || null)}
            >
              {consignments.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.id} → {c.destination} ({c.internal_temp.toFixed(1)} °C)
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Chart 1: Counterfactual Temperature Projection */}
        <ProjectionChart
          consignment={activeCons}
          simTimeMin={state?.sim_time_min}
          baselineTrajectories={projBaseTraj}
          actionTrajectories={projActionTraj}
          actionLabel={projActionLabel}
          presentation={presentation}
        />

        {subTab === "actions" && (
          <div style={{ marginTop: 10 }}>
            <div className="subpanel-toolbar">
              <span style={{ fontWeight: 700 }}>
                Ranked dose-saving actions (click row to preview curve)
              </span>
              <button
                className="btn-neutral"
                disabled={busy}
                onClick={onRefreshRecommendations}
              >
                Recompute
              </button>
            </div>

            {!recommendations || recommendations.length === 0 ? (
              <div className="muted-note">
                {spoiledCons.length > 0 || redCons.length > 0
                  ? "No candidate action saves additional doses from the current state."
                  : "No route or cold-store intervention is needed while shipments remain on track."}
              </div>
            ) : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Rank</th>
                      <th>Action</th>
                      <th>Doses saved</th>
                      <th>Delay</th>
                      <th>CO₂</th>
                      {isManager && <th>Decision</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {recommendations.map((rec, idx) => {
                      const isRowSelected = idx === selectedRecIndex;
                      return (
                        <tr
                          key={`${rec.rank}-${rec.action.action_type}-${rec.action.target_consignment_id || "all"}-${rec.action.hub_id || ""}`}
                          onClick={() => {
                            onSelectRecIndex(idx);
                            if (rec.action.target_consignment_id) {
                              onSelectConsignment(rec.action.target_consignment_id);
                            }
                          }}
                          className={`clickable-row ${
                            isRowSelected ? "selected-rec-row" : ""
                          }`}
                        >
                          <td className="num">
                            <strong>#{rec.rank}</strong>
                          </td>
                          <td>{rec.action.description || rec.action.action_type}</td>
                          <td className="num" style={{ fontWeight: 700, color: "#15803d" }}>
                            +{rec.doses_saved}
                          </td>
                          <td className="num">
                            {rec.delay_added_min >= 0
                              ? `+${rec.delay_added_min.toFixed(1)}`
                              : rec.delay_added_min.toFixed(1)}
                            m
                          </td>
                          <td className="num">
                            {rec.co2_change_kg >= 0
                              ? `+${rec.co2_change_kg.toFixed(1)}`
                              : rec.co2_change_kg.toFixed(1)}{" "}
                            kg
                          </td>
                          {isManager && (
                            <td>
                              <button
                                className="btn-success"
                                disabled={busy}
                                onClick={(e) => {
                                  e.stopPropagation();
                                  onApprove(rec.action);
                                }}
                              >
                                Approve
                              </button>
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {subTab === "whatif" && isManager && (
          <div style={{ marginTop: 10 }}>
            <div className="subpanel-toolbar">
              <span style={{ fontWeight: 700 }}>
                Non-mutating What-If check ({activeCons?.id || "CON_05"})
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
                        target_consignment_id: activeCons?.id || "CON_05",
                        description: `Reroute ${activeCons?.id || "CON_05"} via alternate road`,
                      },
                      {
                        action_type: "transfer_to_hub",
                        target_consignment_id: activeCons?.id || "CON_03",
                        hub_id: "HUB_02",
                        description: `Transfer ${activeCons?.id || "CON_03"} to HUB_02 cold store`,
                      },
                    ],
                  })
                }
              >
                Compare reroute vs hub transfer
              </button>
            </div>

            {whatIfResult ? (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Counterfactual option</th>
                      <th>Doses saved</th>
                      <th>Delay</th>
                      <th>CO₂</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(whatIfResult.comparisons || []).map((row, idx) => (
                      <tr key={idx}>
                        <td>{row.action.description || row.action.action_type}</td>
                        <td className="num" style={{ fontWeight: 700 }}>
                          {row.doses_saved >= 0 ? `+${row.doses_saved}` : row.doses_saved}
                        </td>
                        <td className="num">
                          {row.delay_added_min >= 0
                            ? `+${row.delay_added_min.toFixed(1)}`
                            : row.delay_added_min.toFixed(1)}
                          m
                        </td>
                        <td className="num">
                          {row.co2_change_kg >= 0
                            ? `+${row.co2_change_kg.toFixed(1)}`
                            : row.co2_change_kg.toFixed(1)}{" "}
                          kg
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="muted-note">
                Run a counterfactual comparison to preview doses saved, delay, and CO₂ without changing the live simulation.
              </div>
            )}
          </div>
        )}

        {subTab === "inject" && isManager && (
          <div style={{ marginTop: 10 }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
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
                + Road washout (R07)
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
                + Hub power failure (HUB_02)
              </button>
            </div>

            <div className="custom-scen-row">
              <select
                value={scenType}
                onChange={(e) => handleTypeChange(e.target.value)}
              >
                <option value="road_washout">Road washout</option>
                <option value="heatwave">Heatwave</option>
                <option value="hub_power_failure">Hub power failure</option>
              </select>
              <input
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                className="num"
                style={{ width: 96 }}
                aria-label="Scenario target"
              />
              <input
                type="number"
                min="0.1"
                max="1.0"
                step="0.1"
                value={severity}
                onChange={(e) => setSeverity(Number(e.target.value))}
                className="num"
                style={{ width: 66 }}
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
                Inject custom
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

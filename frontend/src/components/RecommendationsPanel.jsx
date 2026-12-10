import React from "react";

export default function RecommendationsPanel({
  role,
  recommendations,
  onRefresh,
  onApprove,
  busy,
}) {
  const isManager = role === "manager";

  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">Optimiser Recommendations</h2>
        <button className="btn-neutral" disabled={busy} onClick={onRefresh}>
          Refresh Ranking
        </button>
      </div>

      {!recommendations || recommendations.length === 0 ? (
        <div style={{ fontSize: 13, color: "#475569" }}>
          No beneficial interventions queued yet (or all shipments are operating normally). Click <strong>Refresh Ranking</strong> after a disruption.
        </div>
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Action</th>
              <th>Doses Saved</th>
              <th>Delay</th>
              <th>CO₂</th>
              <th>Score</th>
              {isManager && <th>Decision</th>}
            </tr>
          </thead>
          <tbody>
            {recommendations.map((rec) => (
              <tr key={`${rec.rank}-${rec.action.target_consignment_id}-${rec.action.action_type}-${rec.action.hub_id || ""}`}>
                <td>
                  <strong>#{rec.rank}</strong>
                </td>
                <td>{rec.action.description || rec.action.action_type}</td>
                <td
                  style={{
                    fontWeight: 800,
                    color: rec.doses_saved > 0 ? "#15803d" : "#334155",
                  }}
                >
                  {rec.doses_saved >= 0 ? `+${rec.doses_saved}` : rec.doses_saved}
                </td>
                <td>
                  {rec.delay_added_min >= 0
                    ? `+${rec.delay_added_min}`
                    : rec.delay_added_min}{" "}
                  m
                </td>
                <td>
                  {rec.co2_change_kg >= 0
                    ? `+${rec.co2_change_kg}`
                    : rec.co2_change_kg}{" "}
                  kg
                </td>
                <td style={{ fontWeight: 700 }}>{rec.weighted_score}</td>
                {isManager && (
                  <td>
                    <button
                      className="btn-success"
                      disabled={busy}
                      onClick={() => onApprove(rec.action)}
                    >
                      Approve
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

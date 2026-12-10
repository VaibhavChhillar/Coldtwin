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
    <div className="panel">
      <div className="panel-head">
        <h2 className="panel-title">Intervention Decision Queue</h2>
        <button className="btn-neutral" disabled={busy} onClick={onRefresh}>
          Recompute
        </button>
      </div>

      <div className="panel-body">
        {!recommendations || recommendations.length === 0 ? (
          <div style={{ fontSize: 12.5, color: "#475569" }}>
            All active corridors are operating within safe thermal margins. Trigger a disruption or click <strong>Recompute</strong> to evaluate candidate interventions.
          </div>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Rank</th>
                <th>Action</th>
                <th>Doses</th>
                <th>Delay</th>
                <th>CO₂</th>
                <th>Score</th>
                {isManager && <th>Dispatch</th>}
              </tr>
            </thead>
            <tbody>
              {recommendations.map((rec) => (
                <tr
                  key={`${rec.rank}-${rec.action.target_consignment_id}-${rec.action.action_type}-${rec.action.hub_id || ""}`}
                  className={rec.rank === 1 && rec.doses_saved > 0 ? "top-rec-row" : ""}
                >
                  <td className="mono">
                    <strong>#{rec.rank}</strong>
                  </td>
                  <td style={{ fontWeight: rec.rank === 1 ? 700 : 500 }}>
                    {rec.action.description || rec.action.action_type}
                  </td>
                  <td
                    className="mono"
                    style={{
                      fontWeight: 800,
                      color: rec.doses_saved > 0 ? "#15803d" : "#334155",
                    }}
                  >
                    {rec.doses_saved >= 0 ? `+${rec.doses_saved}` : rec.doses_saved}
                  </td>
                  <td className="mono">
                    {rec.delay_added_min >= 0
                      ? `+${rec.delay_added_min}`
                      : rec.delay_added_min}
                    m
                  </td>
                  <td className="mono">
                    {rec.co2_change_kg >= 0
                      ? `+${rec.co2_change_kg}`
                      : rec.co2_change_kg}
                    kg
                  </td>
                  <td className="mono" style={{ fontWeight: 700 }}>
                    {rec.weighted_score}
                  </td>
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
    </div>
  );
}

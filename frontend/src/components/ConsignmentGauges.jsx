import React from "react";

const FILL_COLOR = {
  green: "#16a34a",
  amber: "#d97706",
  red: "#dc2626",
};

export default function ConsignmentGauges({ consignments }) {
  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">Consignment Hold-Time Gauges (2–8 °C)</h2>
        <span style={{ fontSize: 12, color: "#475569", fontWeight: 600 }}>
          Excursion &gt; 8.0 °C
        </span>
      </div>

      <div className="gauge-grid">
        {(consignments || []).map((c) => {
          const pct = Math.max(
            0,
            Math.min(100, (c.remaining_hold_min / 240.0) * 100)
          );
          const statusLabel =
            c.status === "delivered"
              ? "DELIVERED"
              : c.status === "at_hub_cold_store"
              ? "HUB STORE"
              : c.spoiled
              ? "SPOILED"
              : c.gauge_status.toUpperCase();

          return (
            <div
              key={c.id}
              className={`gauge-card status-${c.gauge_status}`}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                }}
              >
                <strong>
                  {c.id} → {c.destination}
                </strong>
                <span className={`status-badge badge-${c.gauge_status}`}>
                  {statusLabel}
                </span>
              </div>

              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  fontSize: 13,
                  marginTop: 6,
                  fontWeight: 600,
                }}
              >
                <span>Temp: {c.internal_temp.toFixed(1)} °C</span>
                <span>{c.doses} doses</span>
              </div>

              <div className="progress-track" title="Remaining Cold-Box Hold Time">
                <div
                  className="progress-fill"
                  style={{
                    width: `${pct}%`,
                    background: FILL_COLOR[c.gauge_status] || "#2563eb",
                  }}
                />
              </div>

              <div style={{ fontSize: 12, color: "#334155" }}>
                <div>
                  Pred. TTE: <strong>{c.predicted_tte_min.toFixed(0)} min</strong>{" "}
                  · Hold: {c.remaining_hold_min.toFixed(0)} min
                </div>
                <div>
                  Plan ETA: {c.planned_eta_min.toFixed(0)} min · Delay: +
                  {c.expected_delay_min.toFixed(0)} min · Lids: {c.lid_open_events}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

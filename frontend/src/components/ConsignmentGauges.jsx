import React from "react";

const FILL_COLOR = {
  green: "#16a34a",
  amber: "#d97706",
  red: "#dc2626",
};

export default function ConsignmentGauges({
  consignments,
  vehicles,
  simTimeMin,
  selectedConsId,
  onSelectConsignment,
}) {
  const vehById = {};
  for (const v of vehicles || []) {
    vehById[v.id] = v;
  }

  return (
    <div className="panel">
      <div className="panel-head">
        <h2 className="panel-title">Cold-Box Telemetry &amp; Hold Margins (2–8 °C)</h2>
        <span className="panel-meta">EXCURSION &gt; 8.0 °C · CLICK CARD TO TRACE</span>
      </div>

      <div className="panel-body">
        <div className="gauge-grid">
          {(consignments || []).map((c) => {
            const veh = vehById[c.vehicle_id];
            const isSelected = c.id === selectedConsId;
            const holdPct = Math.max(
              0,
              Math.min(100, (c.remaining_hold_min / 240.0) * 100)
            );
            const coolantPct =
              c.coolant_capacity > 0
                ? Math.max(0, Math.min(100, (c.coolant_remaining / c.coolant_capacity) * 100))
                : 0;
            // Position temp on a 0..10 C visual band (2..8 C is green zone).
            const tempMarkerPct = Math.max(
              3,
              Math.min(97, (c.internal_temp / 10.0) * 100)
            );

            const remEta = Math.max(
              0,
              c.planned_eta_min + c.expected_delay_min - (simTimeMin || 0)
            );
            const marginMin = c.remaining_hold_min - remEta;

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
                onClick={() => onSelectConsignment(isSelected ? null : c.id)}
                className={`gauge-card status-${c.gauge_status} ${isSelected ? "selected" : ""}`}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 6,
                  }}
                >
                  <strong className="mono" style={{ fontSize: 13 }}>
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
                    fontSize: 12.5,
                    marginTop: 5,
                    fontWeight: 700,
                  }}
                >
                  <span className="mono">
                    {c.internal_temp.toFixed(1)} °C{" "}
                    <span style={{ color: "#64748b", fontWeight: 500 }}>
                      (Amb {c.ambient_temp_c.toFixed(0)}°)
                    </span>
                  </span>
                  <span className="mono">{c.doses} doses</span>
                </div>

                <div
                  className="temp-band-track"
                  title={`Internal temp ${c.internal_temp.toFixed(1)} °C (Safe band 2–8 °C)`}
                >
                  <div
                    className="temp-band-marker"
                    style={{ left: `${tempMarkerPct}%` }}
                  />
                </div>

                <div className="hold-track" title="Remaining Hold Horizon (240m scale)">
                  <div
                    className="hold-fill"
                    style={{
                      width: `${holdPct}%`,
                      background: FILL_COLOR[c.gauge_status] || "#0284c7",
                    }}
                  />
                </div>

                <div
                  className="mono"
                  style={{ fontSize: 11, color: "#334155", display: "grid", gap: 2 }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <span>TTE: <strong>{c.predicted_tte_min.toFixed(0)}m</strong></span>
                    <span>Coolant: {coolantPct.toFixed(0)}%</span>
                    <span>Lids: {c.lid_open_events}</span>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <span>Rem ETA: {remEta.toFixed(0)}m</span>
                    <span
                      style={{
                        fontWeight: 800,
                        color:
                          c.status === "delivered" || c.status === "at_hub_cold_store"
                            ? "#15803d"
                            : marginMin < 0
                            ? "#dc2626"
                            : marginMin < 30
                            ? "#b45309"
                            : "#15803d",
                      }}
                    >
                      {c.status === "delivered"
                        ? "SAFE ARRIVED"
                        : c.status === "at_hub_cold_store"
                        ? "BANKED AT HUB"
                        : `Margin: ${marginMin >= 0 ? "+" : ""}${marginMin.toFixed(0)}m`}
                    </span>
                  </div>
                </div>

                {veh && (
                  <div className="route-breadcrumb" title={veh.route_plan.join(" → ")}>
                    {veh.id}: {veh.route_plan.join(" → ")}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

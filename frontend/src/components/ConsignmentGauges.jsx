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
        <h2 className="panel-title">Consignment Hold &amp; Coolant Gauges (2–8 °C)</h2>
        <span className="panel-meta">Click card to inspect &amp; project</span>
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
              c.coolant_pct != null
                ? c.coolant_pct
                : c.coolant_capacity > 0
                ? Math.max(0, Math.min(100, (c.coolant_remaining / c.coolant_capacity) * 100))
                : 0;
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
                ? "Delivered"
                : c.status === "at_hub_cold_store"
                ? "Hub store"
                : c.spoiled
                ? "Spoiled"
                : c.gauge_status === "red"
                ? "At risk"
                : c.gauge_status === "amber"
                ? "Caution"
                : "On track";

            const coolantDepleted = coolantPct <= 0.1 && c.status === "in_transit";

            return (
              <div
                key={c.id}
                onClick={() => onSelectConsignment(isSelected ? null : c.id)}
                className={`gauge-card status-${c.gauge_status} ${isSelected ? "selected" : ""}`}
              >
                <div className="gauge-card-top">
                  <strong className="num">
                    {c.id} → {c.destination}
                  </strong>
                  <span className={`status-badge badge-${c.gauge_status}`}>
                    {statusLabel}
                  </span>
                </div>

                <div className="gauge-temp-row">
                  <span className="num" style={{ fontWeight: 700, whiteSpace: "nowrap" }}>
                    {c.internal_temp.toFixed(1)} °C
                  </span>
                  <span className="muted-inline num" style={{ whiteSpace: "nowrap" }}>
                    Amb {c.ambient_temp_c.toFixed(1)}°
                  </span>
                  <span className="num" style={{ fontWeight: 600, whiteSpace: "nowrap" }}>
                    {c.doses} doses
                  </span>
                </div>

                <div
                  className="temp-band-track"
                  title={`Box ${c.internal_temp.toFixed(1)} °C (Safe range 2–8 °C)`}
                >
                  <div
                    className="temp-band-marker"
                    style={{ left: `${tempMarkerPct}%` }}
                  />
                </div>

                <div className="hold-track" title="Remaining hold horizon (240m scale)">
                  <div
                    className="hold-fill"
                    style={{
                      width: `${holdPct}%`,
                      background: FILL_COLOR[c.gauge_status] || "#0284c7",
                    }}
                  />
                </div>

                <div className="gauge-metrics">
                  <div>
                    <span>Pred. TTE: </span>
                    <strong className="num">{c.predicted_tte_min.toFixed(1)}m</strong>
                  </div>
                  <div>
                    <span>Coolant: </span>
                    <strong
                      className="num"
                      style={{ color: coolantDepleted ? "#b91c1c" : "inherit" }}
                    >
                      {coolantPct.toFixed(0)}%
                    </strong>
                  </div>
                </div>

                <div className="gauge-metrics">
                  <div>
                    <span>Lids: </span>
                    <span className="num">{c.lid_open_events}</span>
                    <span> · ETA: </span>
                    <span className="num">{remEta.toFixed(0)}m</span>
                  </div>
                  <div
                    className="num"
                    style={{
                      fontWeight: 700,
                      color:
                        c.status === "delivered" || c.status === "at_hub_cold_store"
                          ? "#15803d"
                          : c.spoiled || marginMin < 0
                          ? "#b91c1c"
                          : marginMin < 30
                          ? "#b45309"
                          : "#15803d",
                    }}
                  >
                    {c.status === "delivered"
                      ? "Arrived"
                      : c.status === "at_hub_cold_store"
                      ? "At hub"
                      : c.spoiled
                      ? ">8 °C spoiled"
                      : `Margin ${marginMin >= 0 ? "+" : ""}${marginMin.toFixed(0)}m`}
                  </div>
                </div>

                {coolantDepleted && (
                  <div className="depleted-note">
                    Coolant depleted — warming toward ambient
                  </div>
                )}

                {veh && (
                  <div className="route-breadcrumb" title={veh.route_plan.join(" → ")}>
                    {veh.route_plan.join(" → ")}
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

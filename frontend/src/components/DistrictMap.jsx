import React from "react";
import {
  CircleMarker,
  MapContainer,
  Polyline,
  TileLayer,
  Tooltip,
} from "react-leaflet";

const NODE_COLORS = {
  depot: "#1d4ed8",
  hub: "#6d28d9",
  health_centre: "#0f766e",
};

const GAUGE_COLORS = {
  green: "#16a34a",
  amber: "#d97706",
  red: "#dc2626",
};

export default function DistrictMap({ state }) {
  const nodesById = {};
  for (const n of state.nodes || []) {
    nodesById[n.id] = n;
  }

  const consByVehicle = {};
  for (const c of state.consignments || []) {
    consByVehicle[c.vehicle_id] = c;
  }

  // Deduplicate undirected visual road lines while highlighting disrupted directions.
  const roadPairs = new Map();
  for (const r of state.routes || []) {
    const key = [r.from_node, r.to_node].sort().join("--");
    const prev = roadPairs.get(key);
    const disrupted = r.blocked || r.delay_multiplier > 1.1;
    if (!prev || disrupted) {
      roadPairs.set(key, r);
    }
  }

  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">Live District Cold-Chain Map</h2>
        <span style={{ fontSize: 12, color: "#475569", fontWeight: 600 }}>
          {state.district_name} · Illustrative Coordinates
        </span>
      </div>

      <MapContainer center={[30.31, 78.84]} zoom={10} scrollWheelZoom={false}>
        <TileLayer
          attribution="&copy; OpenStreetMap contributors"
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        {[...roadPairs.values()].map((r) => {
          const a = nodesById[r.from_node];
          const b = nodesById[r.to_node];
          if (!a || !b) return null;
          const color = r.blocked
            ? "#dc2626"
            : r.delay_multiplier > 1.1
            ? "#d97706"
            : "#64748b";
          return (
            <Polyline
              key={r.id}
              positions={[
                [a.lat, a.lng],
                [b.lat, b.lng],
              ]}
              pathOptions={{
                color,
                weight: r.blocked ? 5 : 3.5,
                dashArray: r.blocked ? "8 6" : undefined,
                opacity: 0.85,
              }}
            >
              <Tooltip sticky>
                {r.id.replace(/_(FWD|REV)$/, "")}: {r.from_node} ↔ {r.to_node} ·{" "}
                {r.distance_km} km ·{" "}
                {r.blocked
                  ? "BLOCKED"
                  : r.delay_multiplier > 1.1
                  ? `DELAY ${r.delay_multiplier.toFixed(1)}x`
                  : "Clear"}
              </Tooltip>
            </Polyline>
          );
        })}

        {(state.nodes || []).map((n) => {
          const hubOutage = n.type === "hub" && !n.cold_store_active;
          return (
            <CircleMarker
              key={n.id}
              center={[n.lat, n.lng]}
              radius={n.type === "depot" ? 10 : n.type === "hub" ? 9 : 7}
              pathOptions={{
                color: hubOutage ? "#dc2626" : "#ffffff",
                weight: hubOutage ? 3 : 2,
                fillColor: NODE_COLORS[n.type] || "#334155",
                fillOpacity: 0.95,
              }}
            >
              <Tooltip direction="top" offset={[0, -6]}>
                <strong>{n.name}</strong> ({n.id})<br />
                Ambient: {n.ambient_temp_c.toFixed(1)} °C
                {n.has_cold_store &&
                  ` · Cold Store: ${n.cold_store_active ? "ACTIVE" : "POWER FAILURE"}`}
              </Tooltip>
            </CircleMarker>
          );
        })}

        {(state.vehicles || []).map((v) => {
          const cons = consByVehicle[v.id];
          const gauge = cons ? cons.gauge_status : "green";
          return (
            <CircleMarker
              key={v.id}
              center={[v.lat, v.lng]}
              radius={7}
              pathOptions={{
                color: "#0f172a",
                weight: 2.5,
                fillColor: GAUGE_COLORS[gauge] || "#2563eb",
                fillOpacity: 1,
              }}
            >
              <Tooltip permanent direction="right" offset={[6, 0]}>
                <span style={{ fontWeight: 700, fontSize: 11 }}>
                  {v.id} {cons ? `· ${cons.internal_temp.toFixed(1)}°C` : ""}
                </span>
              </Tooltip>
            </CircleMarker>
          );
        })}
      </MapContainer>

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: 14,
          marginTop: 8,
          fontSize: 12,
          fontWeight: 600,
          color: "#334155",
        }}
      >
        <span>● Depot (#1d4ed8)</span>
        <span>● Cold-Store Hub (#6d28d9)</span>
        <span>● Health Centre (#0f766e)</span>
        <span>● Vehicle (Green/Amber/Red by hold status)</span>
        <span style={{ color: "#dc2626" }}>--- Blocked Road</span>
      </div>
    </div>
  );
}

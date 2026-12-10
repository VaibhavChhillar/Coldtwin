import React, { useMemo } from "react";
import L from "leaflet";
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  TileLayer,
  Tooltip,
} from "react-leaflet";

const NODE_COLORS = {
  depot: "#1d4ed8",
  hub: "#6d28d9",
  health_centre: "#0f766e",
};

const NODE_SHORT = {
  DEPOT_01: "DEPOT",
  HUB_01: "HUB-1",
  HUB_02: "HUB-2",
  PHC_01: "PHC-1",
  PHC_02: "PHC-2",
  PHC_03: "PHC-3",
  PHC_04: "PHC-4",
  PHC_05: "PHC-5",
};

// Spread offsets (~35-55px at zoom 10) so chips never overlap at Depot or in convoy.
const CONVOY_OFFSETS = [
  [-0.026, -0.055],
  [0.026, -0.055],
  [-0.028, 0.055],
  [0.0, 0.068],
  [0.028, 0.055],
];

function createVehicleIcon(vehId, tempC, gauge, selected) {
  const chipClass = `vehicle-chip chip-${gauge} ${selected ? "chip-selected" : ""}`;
  const shortVeh = vehId.replace("VEH_0", "V").replace("VEH_", "V");
  return L.divIcon({
    className: "tower-node-badge",
    html: `<div class="${chipClass}">${shortVeh} ${tempC.toFixed(1)}°</div>`,
    iconSize: [58, 19],
    iconAnchor: [29, 9],
  });
}

function createFacilityLabelIcon(label, outage) {
  return L.divIcon({
    className: "tower-node-badge",
    html: `<div class="facility-chip ${outage ? "outage" : ""}">${label}${outage ? " !PWR" : ""}</div>`,
    iconSize: [64, 18],
    iconAnchor: [32, -8],
  });
}

export default function DistrictMap({
  state,
  selectedConsId,
  onSelectConsignment,
}) {
  const nodesById = useMemo(() => {
    const map = {};
    for (const n of state.nodes || []) map[n.id] = n;
    return map;
  }, [state.nodes]);

  const consByVehicle = useMemo(() => {
    const map = {};
    for (const c of state.consignments || []) map[c.vehicle_id] = c;
    return map;
  }, [state.consignments]);

  const selectedCons = useMemo(
    () => (state.consignments || []).find((c) => c.id === selectedConsId) || null,
    [state.consignments, selectedConsId]
  );

  const selectedVehicle = useMemo(
    () =>
      selectedCons
        ? (state.vehicles || []).find((v) => v.id === selectedCons.vehicle_id) || null
        : null,
    [state.vehicles, selectedCons]
  );

  const selectedRoutePositions = useMemo(() => {
    if (!selectedVehicle) return [];
    return (selectedVehicle.route_plan || [])
      .map((nid) => nodesById[nid])
      .filter(Boolean)
      .map((n) => [n.lat, n.lng]);
  }, [selectedVehicle, nodesById]);

  const roadPairs = useMemo(() => {
    const map = new Map();
    for (const r of state.routes || []) {
      const key = [r.from_node, r.to_node].sort().join("--");
      const prev = map.get(key);
      const disrupted = r.blocked || r.delay_multiplier > 1.1;
      if (!prev || disrupted) map.set(key, r);
    }
    return [...map.values()];
  }, [state.routes]);

  return (
    <div className="panel">
      <div className="panel-head">
        <h2 className="panel-title">Tactical District Corridor Map</h2>
        <span className="panel-meta">
          {selectedCons
            ? `TRACKING ${selectedCons.id} → ${selectedCons.destination}`
            : "CLICK VEHICLE OR CARD TO TRACE CORRIDOR"}
        </span>
      </div>

      <MapContainer center={[30.31, 78.84]} zoom={10} scrollWheelZoom={false}>
        <TileLayer
          attribution="Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ"
          url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}"
        />

        {roadPairs.map((r) => {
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
                weight: r.blocked ? 5 : r.delay_multiplier > 1.1 ? 4 : 2.5,
                dashArray: r.blocked ? "8 6" : undefined,
                opacity: r.blocked ? 0.95 : 0.72,
              }}
            >
              <Tooltip sticky>
                <strong>{r.id.replace(/_(FWD|REV)$/, "")}</strong>: {r.from_node} ↔{" "}
                {r.to_node} · {r.distance_km} km ·{" "}
                {r.blocked
                  ? "BLOCKED (WASHOUT)"
                  : r.delay_multiplier > 1.1
                  ? `DELAY ${r.delay_multiplier.toFixed(1)}x`
                  : `Quality ${(r.road_quality * 100).toFixed(0)}%`}
              </Tooltip>
            </Polyline>
          );
        })}

        {selectedRoutePositions.length >= 2 && (
          <Polyline
            positions={selectedRoutePositions}
            pathOptions={{
              color: "#0284c7",
              weight: 6,
              opacity: 0.88,
            }}
          />
        )}

        {(state.nodes || []).map((n) => {
          const hubOutage = n.type === "hub" && !n.cold_store_active;
          return (
            <React.Fragment key={n.id}>
              <CircleMarker
                center={[n.lat, n.lng]}
                radius={n.type === "depot" ? 9 : n.type === "hub" ? 8 : 6}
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
                    ` · Cold Store: ${n.cold_store_active ? "ACTIVE" : "POWER OUTAGE"}`}
                </Tooltip>
              </CircleMarker>
              <Marker
                position={[n.lat, n.lng]}
                icon={createFacilityLabelIcon(NODE_SHORT[n.id] || n.id, hubOutage)}
                interactive={false}
              />
            </React.Fragment>
          );
        })}

        {(state.vehicles || []).map((v, idx) => {
          const cons = consByVehicle[v.id];
          if (!cons) return null;
          const gauge = cons.gauge_status || "green";
          const isSelected = cons.id === selectedConsId;
          const hasNeighbor = (state.vehicles || []).some(
            (other, j) =>
              j !== idx &&
              Math.abs(other.lat - v.lat) < 0.025 &&
              Math.abs(other.lng - v.lng) < 0.045
          );
          const [dLat, dLng] = hasNeighbor
            ? CONVOY_OFFSETS[idx % CONVOY_OFFSETS.length]
            : [0, 0];

          return (
            <Marker
              key={v.id}
              position={[v.lat + dLat, v.lng + dLng]}
              icon={createVehicleIcon(v.id, cons.internal_temp, gauge, isSelected)}
              eventHandlers={{
                click: () => onSelectConsignment(isSelected ? null : cons.id),
              }}
            >
              <Tooltip direction="top" offset={[0, -10]}>
                <strong>{cons.id}</strong> ({v.id}) → {cons.destination}<br />
                Temp: {cons.internal_temp.toFixed(1)} °C · TTE:{" "}
                {cons.predicted_tte_min.toFixed(0)} min · Status: {v.status}
              </Tooltip>
            </Marker>
          );
        })}
      </MapContainer>

      <div className="map-legend">
        <span>■ Depot (#1d4ed8)</span>
        <span>■ Cold-Store Hub (#6d28d9)</span>
        <span>■ Health Centre (#0f766e)</span>
        <span style={{ color: "#0284c7" }}>━━ Active Tracked Route</span>
        <span style={{ color: "#d97706" }}>━━ Delayed Road</span>
        <span style={{ color: "#dc2626" }}>--- Blocked Washout</span>
      </div>
    </div>
  );
}

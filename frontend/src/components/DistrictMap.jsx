import React, { useMemo, useState } from "react";
import L from "leaflet";
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  TileLayer,
  Tooltip,
} from "react-leaflet";

const TILE_LAYERS = {
  topo: {
    label: "Topo",
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
    attr: "Tiles &copy; Esri",
  },
  street: {
    label: "Map",
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    attr: "Tiles &copy; Esri",
  },
  satellite: {
    label: "Satellite",
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attr: "Imagery &copy; Esri",
  },
};

const NODE_COLORS = {
  depot: "#2563eb",
  hub: "#7c3aed",
  health_centre: "#0d9488",
};

const GAUGE_COLORS = {
  green: "#22c55e",
  amber: "#f59e0b",
  red: "#ef4444",
};

const NODE_SHORT = {
  DEPOT_01: "Depot",
  HUB_01: "Hub 1",
  HUB_02: "Hub 2",
  PHC_01: "PHC 1",
  PHC_02: "PHC 2",
  PHC_03: "PHC 3",
  PHC_04: "PHC 4",
  PHC_05: "PHC 5",
};

const CONVOY_OFFSETS = [
  [-0.012, -0.018],
  [0.012, -0.018],
  [-0.012, 0.018],
  [0.0, 0.024],
  [0.012, 0.018],
];

function createFacilityLabelIcon(label, outage) {
  return L.divIcon({
    className: "tower-node-badge",
    html: `<div class="facility-chip ${outage ? "outage" : ""}">${label}${
      outage ? " (Power out)" : ""
    }</div>`,
    iconSize: [72, 18],
    iconAnchor: [36, -8],
  });
}

export default function DistrictMap({
  state,
  selectedConsId,
  onSelectConsignment,
}) {
  const [layerKey, setLayerKey] = useState("topo");
  const activeLayer = TILE_LAYERS[layerKey] || TILE_LAYERS.topo;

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
        <h2 className="panel-title">Live Shipment Tracking (Schematic, illustrative)</h2>
        <span className="panel-meta">
          {selectedCons
            ? `Tracing ${selectedCons.id} → ${selectedCons.destination}`
            : "Hover vehicle for telemetry · Click to select"}
        </span>
      </div>

      <div className="map-stage">
        {/* Cloud Logistics style Map / Topo / Satellite switcher */}
        <div className="map-layer-switch">
          {Object.entries(TILE_LAYERS).map(([key, cfg]) => (
            <button
              key={key}
              className={`layer-btn ${layerKey === key ? "active" : ""}`}
              onClick={() => setLayerKey(key)}
            >
              {cfg.label}
            </button>
          ))}
        </div>

        {/* Cloud Logistics style floating legend card */}
        <div className="map-floating-legend">
          <div style={{ fontWeight: 700, marginBottom: 2, color: "#f8fafc" }}>
            Stops &amp; State
          </div>
          <div className="legend-row">
            <span className="legend-dot" style={{ background: NODE_COLORS.depot }} />
            <span>Depot</span>
          </div>
          <div className="legend-row">
            <span className="legend-dot" style={{ background: NODE_COLORS.hub }} />
            <span>Cold-store hub</span>
          </div>
          <div className="legend-row">
            <span className="legend-dot" style={{ background: NODE_COLORS.health_centre }} />
            <span>Health centre</span>
          </div>
          <div className="legend-row">
            <span className="legend-dot" style={{ background: GAUGE_COLORS.green }} />
            <span>On track / Safe</span>
          </div>
          <div className="legend-row">
            <span className="legend-dot" style={{ background: GAUGE_COLORS.red }} />
            <span>At risk / Excursion</span>
          </div>
          <div className="legend-row">
            <span style={{ color: "#38bdf8", fontWeight: 800 }}>━━</span>
            <span>Tracked route</span>
          </div>
          <div className="legend-row">
            <span style={{ color: "#ef4444", fontWeight: 800 }}>---</span>
            <span>Blocked road</span>
          </div>
        </div>

        <MapContainer center={[30.31, 78.84]} zoom={10} scrollWheelZoom={false}>
          <TileLayer key={layerKey} attribution={activeLayer.attr} url={activeLayer.url} />

          {roadPairs.map((r) => {
            const a = nodesById[r.from_node];
            const b = nodesById[r.to_node];
            if (!a || !b) return null;
            const color = r.blocked
              ? "#dc2626"
              : r.delay_multiplier > 1.1
              ? "#d97706"
              : "#475569";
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
                  opacity: r.blocked ? 0.95 : 0.78,
                }}
              >
                <Tooltip sticky>
                  <strong>{r.id.replace(/_(FWD|REV)$/, "")} (schematic)</strong>:{" "}
                  {r.from_node} ↔ {r.to_node} · {r.distance_km} km ·{" "}
                  {r.blocked
                    ? "Blocked (washout)"
                    : r.delay_multiplier > 1.1
                    ? `Delay ${r.delay_multiplier.toFixed(1)}x`
                    : `Quality ${Math.round(r.road_quality * 100)}%`}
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
                opacity: 0.95,
              }}
            />
          )}

          {(state.nodes || []).map((n) => {
            const hubOutage = n.type === "hub" && !n.cold_store_active;
            return (
              <React.Fragment key={n.id}>
                <CircleMarker
                  center={[n.lat, n.lng]}
                  radius={n.type === "depot" ? 8 : n.type === "hub" ? 7 : 6}
                  pathOptions={{
                    color: hubOutage ? "#ef4444" : "#ffffff",
                    weight: hubOutage ? 3 : 2,
                    fillColor: NODE_COLORS[n.type] || "#334155",
                    fillOpacity: 0.95,
                  }}
                >
                  <Tooltip direction="top" offset={[0, -6]}>
                    <strong>{n.name}</strong> ({n.id})<br />
                    Ambient: {n.ambient_temp_c.toFixed(1)} °C
                    {n.has_cold_store &&
                      ` · Cold store: ${n.cold_store_active ? "Active" : "Power outage"}`}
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
                Math.abs(other.lat - v.lat) < 0.02 &&
                Math.abs(other.lng - v.lng) < 0.03
            );
            const [dLat, dLng] = hasNeighbor
              ? CONVOY_OFFSETS[idx % CONVOY_OFFSETS.length]
              : [0, 0];

            return (
              <CircleMarker
                key={v.id}
                center={[v.lat + dLat, v.lng + dLng]}
                radius={isSelected ? 9 : 7}
                pathOptions={{
                  color: isSelected ? "#38bdf8" : "#0b1220",
                  weight: isSelected ? 3.5 : 2,
                  fillColor: GAUGE_COLORS[gauge] || "#22c55e",
                  fillOpacity: 1,
                }}
                eventHandlers={{
                  click: () => onSelectConsignment(isSelected ? null : cons.id),
                }}
              >
                <Tooltip direction="top" offset={[0, -8]}>
                  <strong>{v.id}</strong> · {cons.id} → {cons.destination}<br />
                  Temp: {cons.internal_temp.toFixed(1)} °C · Coolant:{" "}
                  {cons.coolant_pct?.toFixed(0)}%<br />
                  Pred. TTE: {cons.predicted_tte_min.toFixed(1)} min · Status: {v.status}
                </Tooltip>
              </CircleMarker>
            );
          })}
        </MapContainer>
      </div>

      <div className="map-footer-bar">
        <span>Corridors are schematic &amp; coordinates are illustrative only.</span>
        <span>{state.district_name}</span>
      </div>
    </div>
  );
}

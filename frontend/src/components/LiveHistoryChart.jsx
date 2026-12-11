import React, { useMemo } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export default function LiveHistoryChart({
  consignment,
  history,
  disruptionMarkers,
  presentation,
}) {
  const consId = consignment?.id;

  const series = useMemo(() => {
    if (!consId || !history) return [];
    return history
      .map((pt) => {
        const entry = pt.consignments?.[consId];
        if (!entry) return null;
        return {
          time_min: pt.time_min,
          temp_c: entry.temp_c,
          hold_min: entry.hold_min,
        };
      })
      .filter(Boolean);
  }, [consId, history]);

  const fontSize = presentation ? 14 : 12;

  return (
    <div className="panel">
      <div className="panel-head">
        <h2 className="panel-title">
          Live shift thermal history — {consId || "Select shipment"}
        </h2>
        <span className="panel-meta">
          {series.length} samples (240 max)
        </span>
      </div>

      <div className="panel-body">
        {series.length < 2 ? (
          <div className="chart-empty">
            Start or advance the simulation to stream live temperature and hold-time history.
          </div>
        ) : (
          <div className="chart-block">
            <div style={{ width: "100%", height: presentation ? 225 : 190 }}>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={series} margin={{ top: 8, right: 12, left: 0, bottom: 2 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                  <ReferenceArea yAxisId="temp" y1={0} y2={2} fill="#38bdf8" fillOpacity={0.14} />
                  <ReferenceArea yAxisId="temp" y1={2} y2={6.5} fill="#22c55e" fillOpacity={0.16} />
                  <ReferenceArea yAxisId="temp" y1={6.5} y2={8} fill="#f59e0b" fillOpacity={0.18} />
                  <ReferenceArea yAxisId="temp" y1={8} y2={14} fill="#ef4444" fillOpacity={0.18} />
                  <XAxis
                    dataKey="time_min"
                    tick={{ fontSize, fill: "#cbd5e1" }}
                    tickFormatter={(v) => `${Math.round(v)}m`}
                  />
                  <YAxis
                    yAxisId="temp"
                    domain={[0, 12]}
                    tick={{ fontSize, fill: "#cbd5e1" }}
                    tickFormatter={(v) => `${v}°`}
                    width={36}
                  />
                  <YAxis
                    yAxisId="hold"
                    orientation="right"
                    domain={[0, 250]}
                    tick={{ fontSize, fill: "#94a3b8" }}
                    tickFormatter={(v) => `${v}m`}
                    width={44}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#101829",
                      borderColor: "#334873",
                      color: "#f8fafc",
                    }}
                    formatter={(value, name) => [
                      name.includes("Temp")
                        ? `${Number(value).toFixed(1)} °C`
                        : `${Number(value).toFixed(0)} min`,
                      name,
                    ]}
                    labelFormatter={(lbl) => `Shift time: ${lbl} min`}
                  />
                  <Legend wrapperStyle={{ fontSize }} />
                  <ReferenceLine
                    yAxisId="temp"
                    y={8}
                    stroke="#ef4444"
                    strokeWidth={2}
                    strokeDasharray="4 4"
                    label={{
                      value: "8 °C alarm",
                      position: "insideTopLeft",
                      fill: "#fca5a5",
                      fontSize,
                      fontWeight: 700,
                    }}
                  />
                  {(disruptionMarkers || []).map((m, i) => (
                    <ReferenceLine
                      key={`${m.time_min}-${i}`}
                      yAxisId="temp"
                      x={m.time_min}
                      stroke="#fbbf24"
                      strokeWidth={2}
                      strokeDasharray="3 3"
                      label={{
                        value: "Disruption",
                        position: "insideTopRight",
                        fill: "#fde68a",
                        fontSize: Math.max(11, fontSize - 1),
                        fontWeight: 700,
                      }}
                    />
                  ))}
                  <Line
                    yAxisId="temp"
                    type="monotone"
                    dataKey="temp_c"
                    name="Box Temp (°C, solid)"
                    stroke="#4ade80"
                    strokeWidth={3}
                    dot={{ r: 2.5, fill: "#4ade80" }}
                    isAnimationActive={false}
                  />
                  <Line
                    yAxisId="hold"
                    type="monotone"
                    dataKey="hold_min"
                    name="Hold Time (min, dashed)"
                    stroke="#cbd5e1"
                    strokeWidth={2.5}
                    strokeDasharray="6 4"
                    dot={false}
                    isAnimationActive={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <div className="chart-caption">
              Simulated live sensor telemetry streamed at 1 Hz via WebSocket deltas.
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

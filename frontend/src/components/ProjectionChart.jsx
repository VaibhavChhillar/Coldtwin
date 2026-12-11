import React, { useMemo } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export default function ProjectionChart({
  consignment,
  simTimeMin,
  baselineTrajectories,
  actionTrajectories,
  actionLabel,
  presentation,
}) {
  const consId = consignment?.id;

  const { chartData, excursionPoint } = useMemo(() => {
    if (!consId) return { chartData: [], excursionPoint: null };
    const basePts = (baselineTrajectories && baselineTrajectories[consId]) || [];
    const actPts = (actionTrajectories && actionTrajectories[consId]) || [];
    const byTime = new Map();

    let firstExcursion = null;
    for (const pt of basePts) {
      byTime.set(pt.time_min, { time_min: pt.time_min, noAction: pt.temp_c });
      if (!firstExcursion && pt.temp_c > 8.0) {
        firstExcursion = { time_min: pt.time_min, temp_c: pt.temp_c };
      }
    }
    for (const pt of actPts) {
      const prev = byTime.get(pt.time_min) || { time_min: pt.time_min };
      prev.withAction = pt.temp_c;
      byTime.set(pt.time_min, prev);
    }
    return {
      chartData: [...byTime.values()].sort((a, b) => a.time_min - b.time_min),
      excursionPoint: firstExcursion,
    };
  }, [consId, baselineTrajectories, actionTrajectories]);

  if (!consignment) {
    return (
      <div className="chart-empty">
        Select a consignment to inspect its temperature projection.
      </div>
    );
  }

  if (chartData.length === 0) {
    return (
      <div className="chart-empty">
        Projection curves appear when a disruption is active or a What-If / Recommendation rollout is evaluated for {consId}.
      </div>
    );
  }

  const tteMarkerTime =
    consignment.predicted_tte_min != null && consignment.predicted_tte_min < 240
      ? Math.round((simTimeMin || 0) + consignment.predicted_tte_min)
      : null;

  const fontSize = presentation ? 14 : 12;

  return (
    <div className="chart-block">
      <div className="chart-header-row">
        <span className="chart-title">
          Temperature projection for <strong>{consId}</strong> ({consignment.destination})
        </span>
        {tteMarkerTime !== null && (
          <span className="chart-badge">
            Predicted excursion: T+{tteMarkerTime} min
          </span>
        )}
      </div>

      <div style={{ width: "100%", height: presentation ? 245 : 210 }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 10, right: 16, left: 0, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
            {/* Clinical multi-zone bands inspired by medical refrigerator telemetry */}
            <ReferenceArea y1={0} y2={2} fill="#38bdf8" fillOpacity={0.14} />
            <ReferenceArea y1={2} y2={6.5} fill="#22c55e" fillOpacity={0.16} />
            <ReferenceArea y1={6.5} y2={8} fill="#f59e0b" fillOpacity={0.18} />
            <ReferenceArea y1={8} y2={14} fill="#ef4444" fillOpacity={0.18} />

            <XAxis
              dataKey="time_min"
              tick={{ fontSize, fill: "#cbd5e1" }}
              tickFormatter={(v) => `${Math.round(v)}m`}
            />
            <YAxis
              domain={[0, 12]}
              tick={{ fontSize, fill: "#cbd5e1" }}
              tickFormatter={(v) => `${v}°`}
              width={38}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "#101829",
                borderColor: "#334873",
                color: "#f8fafc",
              }}
              formatter={(value, name) => [`${Number(value).toFixed(1)} °C`, name]}
              labelFormatter={(lbl) => `Shift time: ${lbl} min`}
            />
            <Legend wrapperStyle={{ fontSize, color: "#e2e8f0" }} />
            <ReferenceLine
              y={8}
              stroke="#ef4444"
              strokeWidth={2}
              strokeDasharray="4 4"
              label={{
                value: "8 °C high alarm",
                position: "insideTopRight",
                fill: "#fca5a5",
                fontSize,
                fontWeight: 700,
              }}
            />
            <ReferenceLine
              y={2}
              stroke="#38bdf8"
              strokeWidth={1.5}
              strokeDasharray="4 4"
            />
            {tteMarkerTime !== null && (
              <ReferenceLine
                x={tteMarkerTime}
                stroke="#f59e0b"
                strokeWidth={2}
                strokeDasharray="3 3"
                label={{
                  value: "Pred. TTE",
                  position: "insideTopLeft",
                  fill: "#fde68a",
                  fontSize,
                  fontWeight: 700,
                }}
              />
            )}
            <Line
              type="monotone"
              dataKey="noAction"
              name="No action (dashed)"
              stroke="#f87171"
              strokeWidth={3}
              strokeDasharray="8 5"
              dot={false}
              connectNulls
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="withAction"
              name={actionLabel || "With recommended action (solid)"}
              stroke="#38bdf8"
              strokeWidth={3.5}
              dot={false}
              connectNulls
              isAnimationActive={false}
            />
            {excursionPoint && (
              <ReferenceDot
                x={excursionPoint.time_min}
                y={excursionPoint.temp_c}
                r={6}
                fill="#fbbf24"
                stroke="#ffffff"
                strokeWidth={2}
              />
            )}
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="chart-caption">
        Simulated cold-box thermal trajectory (blue &lt;2 °C freeze, green 2–6.5 °C safe, amber 6.5–8 °C caution, red &gt;8 °C excursion).
      </div>
    </div>
  );
}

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

export default function ProjectionChart({
  consignment,
  simTimeMin,
  baselineTrajectories,
  actionTrajectories,
  actionLabel,
  presentation,
}) {
  const consId = consignment?.id;

  const chartData = useMemo(() => {
    if (!consId) return [];
    const basePts = (baselineTrajectories && baselineTrajectories[consId]) || [];
    const actPts = (actionTrajectories && actionTrajectories[consId]) || [];
    const byTime = new Map();

    for (const pt of basePts) {
      byTime.set(pt.time_min, { time_min: pt.time_min, noAction: pt.temp_c });
    }
    for (const pt of actPts) {
      const prev = byTime.get(pt.time_min) || { time_min: pt.time_min };
      prev.withAction = pt.temp_c;
      byTime.set(pt.time_min, prev);
    }
    return [...byTime.values()].sort((a, b) => a.time_min - b.time_min);
  }, [consId, baselineTrajectories, actionTrajectories]);

  if (!consignment) {
    return (
      <div className="chart-empty">
        Select a consignment card or map marker to inspect its temperature projection.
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
            <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" />
            <ReferenceArea y1={2} y2={8} fill="#dcfce7" fillOpacity={0.55} />
            <XAxis
              dataKey="time_min"
              tick={{ fontSize, fill: "#1e293b" }}
              tickFormatter={(v) => `${Math.round(v)}m`}
            />
            <YAxis
              domain={[0, "auto"]}
              tick={{ fontSize, fill: "#1e293b" }}
              tickFormatter={(v) => `${v}°`}
              width={40}
            />
            <Tooltip
              formatter={(value, name) => [`${Number(value).toFixed(1)} °C`, name]}
              labelFormatter={(lbl) => `Shift time: ${lbl} min`}
            />
            <Legend wrapperStyle={{ fontSize }} />
            <ReferenceLine
              y={8}
              stroke="#991b1b"
              strokeWidth={2}
              strokeDasharray="4 4"
              label={{
                value: "8 °C limit",
                position: "insideTopRight",
                fill: "#991b1b",
                fontSize,
                fontWeight: 700,
              }}
            />
            {tteMarkerTime !== null && (
              <ReferenceLine
                x={tteMarkerTime}
                stroke="#b45309"
                strokeWidth={2}
                strokeDasharray="3 3"
                label={{
                  value: "Pred. TTE",
                  position: "insideTopLeft",
                  fill: "#b45309",
                  fontSize,
                  fontWeight: 700,
                }}
              />
            )}
            <Line
              type="monotone"
              dataKey="noAction"
              name="No action (dashed)"
              stroke="#b91c1c"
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
              stroke="#0369a1"
              strokeWidth={3.5}
              dot={false}
              connectNulls
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="chart-caption">
        Simulated cold-box thermal trajectory (2–8 °C safe band shaded).
      </div>
    </div>
  );
}

import React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ErrorBar,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

function MetricErrorBarChart({ title, unit, data, fill, fontSize }) {
  return (
    <div className="eval-chart-card">
      <div className="eval-chart-title">{title}</div>
      <div style={{ width: "100%", height: 195 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 12, right: 12, left: 0, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
            <XAxis dataKey="policy" tick={{ fontSize, fill: "#e2e8f0", fontWeight: 700 }} />
            <YAxis domain={[0, "auto"]} tick={{ fontSize, fill: "#cbd5e1" }} width={46} />
            <Tooltip
              contentStyle={{
                backgroundColor: "#101829",
                borderColor: "#334873",
                color: "#f8fafc",
              }}
              formatter={(value, _name, props) => {
                const sd = props?.payload?.sd;
                return [
                  sd != null ? `${value} ± ${sd} ${unit}` : `${value} ${unit}`,
                  title,
                ];
              }}
            />
            <Bar dataKey="mean" fill={fill} radius={[5, 5, 0, 0]} isAnimationActive={false}>
              <ErrorBar dataKey="spread" width={6} strokeWidth={2.5} stroke="#f8fafc" />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export default function EvaluationChart({ evaluationHeadline, presentation }) {
  if (!evaluationHeadline || !evaluationHeadline.available) {
    return (
      <div className="chart-empty">
        {evaluationHeadline?.note ||
          "Run scripts/evaluate.py to generate benchmark results."}
      </div>
    );
  }

  const base = evaluationHeadline.baseline || {};
  const react = evaluationHeadline.reactive || {};
  const twin = evaluationHeadline.twin || {};
  const fontSize = presentation ? 13.5 : 12;

  const makeEntry = (policy, meanVal, stdVal, decimals) => {
    const m = Number((meanVal ?? 0).toFixed(decimals));
    const s = Number((stdVal ?? 0).toFixed(decimals));
    return {
      policy,
      mean: m,
      sd: s,
      spread: [Number(Math.min(m, s).toFixed(decimals)), s],
    };
  };

  const spoilageData = [
    makeEntry("Baseline", base.mean_spoilage_events, base.std_spoilage_events, 2),
    makeEntry("Reactive", react.mean_spoilage_events, react.std_spoilage_events, 2),
    makeEntry("Twin", twin.mean_spoilage_events, twin.std_spoilage_events, 2),
  ];

  const delayData = [
    makeEntry("Baseline", base.mean_delay_min, base.std_delay_min, 1),
    makeEntry("Reactive", react.mean_delay_min, react.std_delay_min, 1),
    makeEntry("Twin", twin.mean_delay_min, twin.std_delay_min, 1),
  ];

  const co2GramsData = [
    makeEntry(
      "Baseline",
      (base.mean_co2_per_delivered_dose ?? 0) * 1000,
      (base.std_co2_per_delivered_dose ?? 0) * 1000,
      1
    ),
    makeEntry(
      "Reactive",
      (react.mean_co2_per_delivered_dose ?? 0) * 1000,
      (react.std_co2_per_delivered_dose ?? 0) * 1000,
      1
    ),
    makeEntry(
      "Twin",
      (twin.mean_co2_per_delivered_dose ?? 0) * 1000,
      (twin.std_co2_per_delivered_dose ?? 0) * 1000,
      1
    ),
  ];

  const maeData = [
    {
      policy: "Naive Linear",
      mean: Number((evaluationHeadline.naive_baseline_mae_min ?? 0).toFixed(1)),
      sd: 0,
      spread: [0, 0],
    },
    {
      policy: "Twin Predictor",
      mean: Number((evaluationHeadline.prediction_mae_min ?? 0).toFixed(1)),
      sd: 0,
      spread: [0, 0],
    },
  ];

  return (
    <div>
      <div className="eval-summary-strip">
        <span>
          <strong>{evaluationHeadline.num_runs}</strong> paired simulated scenarios
        </span>
        <span>
          Spoilage reduction vs Baseline:{" "}
          <strong style={{ color: "#4ade80" }}>
            {evaluationHeadline.spoilage_reduction_pct}%
          </strong>
        </span>
        <span>
          Doses preserved gain:{" "}
          <strong style={{ color: "#4ade80" }}>
            +{evaluationHeadline.doses_preserved_gain}
          </strong>
        </span>
      </div>

      <div className="eval-grid">
        <MetricErrorBarChart
          title="Spoilage events / run (mean ± SD)"
          unit="events"
          data={spoilageData}
          fill="#3b82f6"
          fontSize={fontSize}
        />
        <MetricErrorBarChart
          title="Shift delay (min, mean ± SD)"
          unit="min"
          data={delayData}
          fill="#38bdf8"
          fontSize={fontSize}
        />
        <MetricErrorBarChart
          title="CO₂ / delivered dose (g, mean ± SD)"
          unit="g"
          data={co2GramsData}
          fill="#22c55e"
          fontSize={fontSize}
        />
        <MetricErrorBarChart
          title="Held-out time-to-excursion MAE (min)"
          unit="min"
          data={maeData}
          fill="#a855f7"
          fontSize={fontSize}
        />
      </div>

      <div className="chart-caption">
        All benchmark bars and error bars are loaded dynamically from simulated runs in results/results.json.
      </div>
    </div>
  );
}

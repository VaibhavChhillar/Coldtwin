import React from "react";

export default function AgentPanel({
  role,
  agentOutput,
  loading,
  onExplain,
}) {
  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">
          {role === "field"
            ? "Field Dispatch Brief (Read-Only View)"
            : "AI Situation Explainer & Field Message"}
        </h2>
        <button
          className="btn-primary"
          disabled={loading}
          onClick={onExplain}
        >
          {loading ? "Drafting..." : "Explain & Draft Message"}
        </button>
      </div>

      <div className="agent-box">
        <div style={{ fontSize: 11, color: "#94a3b8", textTransform: "uppercase", fontWeight: 700 }}>
          Twin Summary (Grounded Strictly in Simulation Numbers)
        </div>
        <p style={{ margin: "6px 0 10px 0", fontSize: 13 }}>
          {agentOutput?.explanation ||
            "Click 'Explain & Draft Message' to generate a plain-language summary and field-team dispatch message from the current twin state."}
        </p>

        <div style={{ fontSize: 11, color: "#94a3b8", textTransform: "uppercase", fontWeight: 700 }}>
          Draft Field-Team Message
        </div>
        <div className="field-msg">
          {agentOutput?.field_message ||
            "No field message drafted yet."}
        </div>

        {agentOutput?.source && (
          <div style={{ marginTop: 8, fontSize: 11, color: "#94a3b8" }}>
            Source: {agentOutput.source}
          </div>
        )}
      </div>
    </div>
  );
}

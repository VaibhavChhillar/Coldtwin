import React, { useState } from "react";

export default function AgentPanel({
  role,
  agentOutput,
  loading,
  onExplain,
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    if (!agentOutput?.field_message) return;
    try {
      await navigator.clipboard.writeText(agentOutput.field_message);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // clipboard blocked in non-HTTPS contexts
    }
  };

  return (
    <div className="panel">
      <div className="panel-head">
        <h2 className="panel-title">
          {role === "field"
            ? "Field Dispatch Brief (Read-Only)"
            : "Operations Narrator & Field Dispatch"}
        </h2>
        <div style={{ display: "flex", gap: 6 }}>
          {agentOutput?.field_message && (
            <button className="btn-neutral" onClick={handleCopy}>
              {copied ? "Copied" : "Copy SMS"}
            </button>
          )}
          <button className="btn-primary" disabled={loading} onClick={onExplain}>
            {loading ? "Drafting..." : "Explain & Draft"}
          </button>
        </div>
      </div>

      <div className="panel-body">
        <div className="agent-box">
          <div
            className="mono"
            style={{ fontSize: 10.5, color: "#94a3b8", textTransform: "uppercase", fontWeight: 700 }}
          >
            Situation Brief (Strictly Twin-Grounded Numbers)
          </div>
          <p style={{ margin: "5px 0 10px 0", fontSize: 12.5, lineHeight: 1.5 }}>
            {agentOutput?.explanation ||
              "Click 'Explain & Draft' to generate a plain-language operational summary and field-team message from live twin numbers."}
          </p>

          <div
            className="mono"
            style={{ fontSize: 10.5, color: "#7dd3fc", textTransform: "uppercase", fontWeight: 700 }}
          >
            Field Team Dispatch Message
          </div>
          <div className="field-msg">
            {agentOutput?.field_message || "No field dispatch message drafted yet."}
          </div>

          {agentOutput?.source && (
            <div className="mono" style={{ marginTop: 7, fontSize: 10.5, color: "#94a3b8" }}>
              SOURCE: {agentOutput.source}
              {agentOutput.model ? ` (${agentOutput.model})` : ""}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

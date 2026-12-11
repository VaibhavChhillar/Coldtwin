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
      // clipboard blocked
    }
  };

  return (
    <div className="panel">
      <div className="panel-head">
        <h2 className="panel-title">
          {role === "field"
            ? "Field dispatch brief (Read-only)"
            : "District manager brief & field message"}
        </h2>
        <div style={{ display: "flex", gap: 6 }}>
          {agentOutput?.field_message && (
            <button className="btn-neutral" onClick={handleCopy}>
              {copied ? "Copied" : "Copy message"}
            </button>
          )}
          <button className="btn-primary" disabled={loading} onClick={onExplain}>
            {loading ? "Drafting..." : "Explain & draft"}
          </button>
        </div>
      </div>

      <div className="panel-body">
        <div className="agent-box">
          <div className="agent-sublabel">Plain-language situation summary</div>
          <p className="agent-explanation">
            {agentOutput?.explanation ||
              "Click 'Explain & draft' to summarize the current twin status and draft a field message using only live twin numbers."}
          </p>

          <div className="agent-sublabel" style={{ color: "#7dd3fc" }}>
            Draft field-team message
          </div>
          <div className="field-msg">
            {agentOutput?.field_message || "No field message drafted yet."}
          </div>

          {agentOutput?.source && (
            <div className="agent-source">
              Source: {agentOutput.source}
              {agentOutput.model ? ` (${agentOutput.model})` : ""}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

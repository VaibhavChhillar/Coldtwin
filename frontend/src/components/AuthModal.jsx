import React, { useState } from "react";
import BrandLogo from "./BrandLogo";

export default function AuthModal({ isOpen, onClose, onAuthenticate }) {
  const [mode, setMode] = useState("login"); // login | signup
  const [name, setName] = useState("Dr. Ananya Sharma");
  const [email, setEmail] = useState("district.ops@coldtwin.demo");
  const [password, setPassword] = useState("demo-pass");
  const [role, setRole] = useState("manager");

  if (!isOpen) return null;

  const handleSubmit = (e) => {
    e.preventDefault();
    const displayName =
      mode === "signup" && name.trim()
        ? name.trim()
        : email.split("@")[0] || "District Operator";
    onAuthenticate({
      name: displayName,
      email: email.trim() || "operator@coldtwin.demo",
      role,
    });
    onClose();
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="auth-modal" onClick={(e) => e.stopPropagation()}>
        <div className="auth-modal-head">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <BrandLogo size={34} />
            <div>
              <div style={{ fontWeight: 700, fontSize: 15 }}>
                Below Eight · ColdTwin Access
              </div>
              <div style={{ fontSize: 12, color: "#94a3b8" }}>
                Demo workspace session (no real auth or PII stored)
              </div>
            </div>
          </div>
          <button className="btn-neutral" onClick={onClose}>
            ✕
          </button>
        </div>

        <div className="tab-bar" style={{ marginBottom: 12 }}>
          <button
            className={`tab-btn ${mode === "login" ? "active" : ""}`}
            onClick={() => setMode("login")}
          >
            Login
          </button>
          <button
            className={`tab-btn ${mode === "signup" ? "active" : ""}`}
            onClick={() => setMode("signup")}
          >
            Sign up
          </button>
        </div>

        <form onSubmit={handleSubmit} className="auth-form">
          {mode === "signup" && (
            <label className="auth-field">
              <span>Full name</span>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </label>
          )}

          <label className="auth-field">
            <span>Operator email or ID</span>
            <input
              type="text"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>

          <label className="auth-field">
            <span>Demo passcode</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </label>

          <label className="auth-field">
            <span>Workspace role</span>
            <select value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="manager">District Manager (can approve actions)</option>
              <option value="field">Field Team (read-only + dispatch brief)</option>
            </select>
          </label>

          <div style={{ display: "flex", gap: 8, marginTop: 6 }}>
            <button type="submit" className="btn-primary" style={{ flex: 1 }}>
              {mode === "login" ? "Login to Control Tower" : "Create Demo Account"}
            </button>
            <button
              type="button"
              className="btn-neutral"
              onClick={() => {
                onAuthenticate({
                  name: "Demo Manager",
                  email: "demo@coldtwin.in",
                  role: "manager",
                });
                onClose();
              }}
            >
              Quick Demo
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

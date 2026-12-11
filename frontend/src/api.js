const API_BASE = import.meta.env.VITE_API_BASE || "/api";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${path} failed (${res.status}): ${text}`);
  }
  return res.json();
}

export function getNetwork() {
  return request("/network");
}

export function switchRegion(regionId) {
  return request("/region", {
    method: "POST",
    body: JSON.stringify({ region_id: regionId }),
  });
}

export function getRecommendations() {
  return request("/recommendations");
}

export function injectScenario(payload) {
  return request("/scenario", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function runWhatIf(payload) {
  return request("/whatif", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function approveAction(action) {
  return request("/approve", {
    method: "POST",
    body: JSON.stringify(action),
  });
}

export function controlSim(payload) {
  return request("/sim/control", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function startDemo() {
  return request("/demo/start", { method: "POST" });
}

export function triggerDemoDisruption() {
  return request("/demo/disrupt", { method: "POST" });
}

export function resetDemo() {
  return request("/demo/reset", { method: "POST" });
}

export function askAgentExplain(consignmentId = null) {
  return request("/agent/explain", {
    method: "POST",
    body: JSON.stringify({ consignment_id: consignmentId }),
  });
}

export function getWebSocketUrl() {
  if (import.meta.env.VITE_WS_URL) {
    return import.meta.env.VITE_WS_URL;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws`;
}

// Thin REST client for the backend API. The frontend only ever talks to /api (backend),
// never to the orchestrator or agents directly.

export class ApiError extends Error {
  constructor(message, status, details) {
    super(message);
    this.status = status;
    this.details = details;
  }
}

async function request(path, { method = "GET", body, timeoutMs = 20000 } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
  } catch (err) {
    throw new ApiError(err.name === "AbortError" ? "Request timed out" : "Backend is not reachable", 0);
  } finally {
    clearTimeout(timer);
  }
  const text = await response.text();
  const data = text ? safeJson(text) : null;
  if (!response.ok) {
    const fieldErrors = data?.errors?.map((e) => e.message).join("; ");
    throw new ApiError(fieldErrors || data?.detail || `Request failed (${response.status})`, response.status, data);
  }
  return data;
}

function safeJson(text) {
  try {
    return JSON.parse(text);
  } catch {
    return { detail: text };
  }
}

export const api = {
  health: () => request("/health"),
  stats: () => request("/stats"),
  agents: () => request("/agents", { timeoutMs: 30000 }),
  agentCard: (key) => request(`/agents/${encodeURIComponent(key)}/card`),
  workflow: () => request("/workflow"),
  samples: () => request("/samples"),
  executions: ({ limit = 20, offset = 0, status, search } = {}) => {
    const q = new URLSearchParams({ limit, offset });
    if (status) q.set("status", status);
    if (search?.trim()) q.set("q", search.trim());
    return request(`/executions?${q}`);
  },
  execution: (id) => request(`/executions/${encodeURIComponent(id)}`),
  analyze: (requirement) => request("/analyze", { method: "POST", body: { requirement } }),
};

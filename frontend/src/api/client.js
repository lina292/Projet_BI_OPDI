const API_BASE = "/api";
const TOKEN_KEY = "airanalytics_jwt_token";

let unauthorizedHandler = null;

export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = fn;
}

export function getAuthToken() {
  try {
    return localStorage.getItem(TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

export function setAuthToken(token) {
  try {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

async function request(path, options = {}) {
  const token = getAuthToken();
  const headers = {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let message = `Erreur API (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) message = data.detail;
    } catch {
      // ignore json parse error
    }
    if (res.status === 401 && unauthorizedHandler) {
      unauthorizedHandler();
    }
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }
  return res.json();
}

export const api = {
  health: () => request("/health"),
  overview: () => request("/overview"),
  about: () => request("/about"),

  // Auth
  bootstrapStatus: () => request("/auth/bootstrap-status"),
  bootstrapAdmin: (payload) =>
    request("/auth/bootstrap-admin", { method: "POST", body: JSON.stringify(payload) }),
  login: (identifier, password) =>
    request("/auth/login", { method: "POST", body: JSON.stringify({ identifier, password }) }),
  me: () => request("/auth/me"),

  // Admin
  adminUsers: () => request("/admin/users"),
  adminCreateUser: (payload) =>
    request("/admin/users", { method: "POST", body: JSON.stringify(payload) }),
  adminUpdateUser: (userId, payload) =>
    request(`/admin/users/${userId}`, { method: "PATCH", body: JSON.stringify(payload) }),
  adminScopes: () => request("/admin/scopes"),
  adminSystemStatus: () => request("/admin/system-status"),

  // BI & Power BI (Admin)
  biVueGenerale: (startDate, endDate) => {
    const q = new URLSearchParams();
    if (startDate) q.set("start_date", startDate);
    if (endDate) q.set("end_date", endDate);
    const qs = q.toString();
    return request(`/bi/vue-generale${qs ? `?${qs}` : ""}`);
  },
  biAeroports: (country, airportType) => {
    const q = new URLSearchParams();
    if (country) q.set("country", country);
    if (airportType) q.set("airport_type", airportType);
    const qs = q.toString();
    return request(`/bi/aeroports${qs ? `?${qs}` : ""}`);
  },
  biOperateursAvions: (operatorCode, typecode, country) => {
    const q = new URLSearchParams();
    if (operatorCode) q.set("operator_code", operatorCode);
    if (typecode) q.set("typecode", typecode);
    if (country) q.set("country", country);
    const qs = q.toString();
    return request(`/bi/operateurs-avions${qs ? `?${qs}` : ""}`);
  },
  biEvenements: (eventType, country) => {
    const q = new URLSearchParams();
    if (eventType) q.set("event_type", eventType);
    if (country) q.set("country", country);
    const qs = q.toString();
    return request(`/bi/evenements${qs ? `?${qs}` : ""}`);
  },
  powerbiStatus: () => request("/powerbi/status"),
  powerbiEmbedToken: () => request("/powerbi/embed-token"),

  // Role spaces
  spaceAirport: (airportCode) => {
    const qs = airportCode ? `?airport_code=${encodeURIComponent(airportCode)}` : "";
    return request(`/space/airport${qs}`);
  },
  spaceAirline: (operatorCode) => {
    const qs = operatorCode ? `?operator_code=${encodeURIComponent(operatorCode)}` : "";
    return request(`/space/airline${qs}`);
  },

  // ML & Perturbations
  mlPerturbations: () => request("/ml/perturbations"),
  mlAnomalies: ({ search = "", airport = "", operator = "", limit = 30, offset = 0 } = {}) => {
    const q = new URLSearchParams();
    if (search) q.set("search", search);
    if (airport) q.set("airport", airport);
    if (operator) q.set("operator", operator);
    q.set("limit", String(limit));
    q.set("offset", String(offset));
    return request(`/ml/anomalies?${q.toString()}`);
  },
  mlForecast: () => request("/ml/forecast"),

  // Assistant IA
  assistantStatus: () => request("/assistant/status"),
  assistantConversations: () => request("/assistant/conversations"),
  assistantConversation: (id) => request(`/assistant/conversations/${id}`),
  assistantCreateConversation: (title = "Nouvelle conversation") =>
    request("/assistant/conversations", { method: "POST", body: JSON.stringify({ title }) }),
  assistantDeleteConversation: (id) =>
    request(`/assistant/conversations/${id}`, { method: "DELETE" }),
  assistantChat: (question, conversationId = null) =>
    request("/assistant/chat", {
      method: "POST",
      body: JSON.stringify({ question, conversation_id: conversationId }),
    }),
};

export function formatNumber(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
  return new Intl.NumberFormat("fr-FR").format(Number(val));
}

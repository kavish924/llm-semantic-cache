import api from "./axios";

// The proxy always generates with its configured Gemini model; this name only
// feeds into the cache namespace, so keep it fixed for the UI.
const MODEL = "gemini";

export async function sendPrompt(prompt, systemPrompt = "") {
  const messages = [];
  if (systemPrompt.trim()) {
    messages.push({ role: "system", content: systemPrompt.trim() });
  }
  messages.push({ role: "user", content: prompt });

  const start = performance.now();
  const response = await api.post("/api/chat", { model: MODEL, stream: false, messages });

  return {
    ...response.data,
    latency: Math.round(performance.now() - start),
  };
}

export async function getHealth() {
  const response = await api.get("/health", { timeout: 5000 });
  return response.data;
}

export async function getStats() {
  const response = await api.get("/api/cache/stats", { timeout: 10000 });
  return response.data;
}

// Turns an axios error into a readable message, using the proxy's JSON error when there is one.
export function errorMessage(err) {
  const data = err.response?.data;
  if (data?.error) return data.error;
  if (typeof data?.detail === "string") return data.detail;
  if (Array.isArray(data?.detail)) return data.detail.map((d) => d.msg).join("; ");
  if (err.code === "ECONNABORTED") return "The request timed out.";
  if (!err.response) return "Could not reach the proxy. Is it running?";
  return err.message;
}

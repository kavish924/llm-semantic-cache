import api from "./axios";

export async function sendPrompt(prompt, model = "llama3.2:latest") {

  const payload = {
    model,
    stream: false,
    messages: [
      {
        role: "user",
        content: prompt,
      },
    ],
  };

  console.log("Sending payload:", payload);

  const start = performance.now();

  const response = await api.post("/api/chat", payload);

  console.log("Backend response:", response.data);

  const end = performance.now();

  return {
    ...response.data,
    latency: Math.round(end - start),
  };
}
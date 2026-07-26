import { useState } from "react";
import { sendPrompt } from "../api/chat";

import Navbar from "../components/Navbar";
import PromptBox from "../components/PromptBox";
import CacheBadge from "../components/CacheBadge";
import ResponseCard from "../components/ResponseCard";
import StatsCard from "../components/StatsCard";

function Home() {

  // ----------------------------
  // State
  // ----------------------------
  const [prompt, setPrompt] = useState("");
  const [response, setResponse] = useState("");
  const [cacheStatus, setCacheStatus] = useState("");
  const [similarity, setSimilarity] = useState(null);
  const [latency, setLatency] = useState(0);
  const [loading, setLoading] = useState(false);
  const [model, setModel] = useState("llama3.2:latest");
  const [namespace, setNamespace] = useState("default");

  // ----------------------------
  // Submit Function
  // ----------------------------
 const handleSubmit = async () => {
  if (!prompt.trim()) return;

  setLoading(true);

  try {
    const data = await sendPrompt(prompt, model);

    console.log("Complete Response:", data);

    setResponse(
      data.message?.content ??
      data.response ??
      data.content ??
      "No response received."
    );

    setCacheStatus(data.cache_status ?? "");
    setSimilarity(data.similarity_score ?? null);
    setLatency(data.latency ?? 0);

  } catch (err) {
    console.error(err);
    setResponse("Error: " + (err.detail || err.message));
  } finally {
    setLoading(false);
  }
};

  return (
    <div className="min-h-screen bg-slate-900 text-white">

      <Navbar />

      <div className="max-w-6xl mx-auto p-6 space-y-6">

        {/* We'll pass props here next */}

       <PromptBox
    prompt={prompt}
    setPrompt={setPrompt}
    onSubmit={handleSubmit}
    loading={loading}
    model={model}
    setModel={setModel}
    namespace={namespace}
    setNamespace={setNamespace}
/>


        <CacheBadge
    cacheStatus={cacheStatus}
    similarity={similarity}
    latency={latency}
    model={model}
    namespace={namespace}
/>

        <ResponseCard
  response={response}
/>

        <StatsCard />

      </div>

    </div>
  );
}

export default Home;
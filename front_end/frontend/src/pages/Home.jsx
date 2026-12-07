import { useCallback, useEffect, useState } from "react";
import { errorMessage, getHealth, getStats, sendPrompt } from "../api/chat";

import Navbar from "../components/Navbar";
import PromptBox from "../components/PromptBox";
import CacheBadge from "../components/CacheBadge";
import ResponseCard from "../components/ResponseCard";
import StatsCard from "../components/StatsCard";

const HEALTH_POLL_MS = 15000;

function Home() {
  const [prompt, setPrompt] = useState("");
  const [systemPrompt, setSystemPrompt] = useState("");
  const [result, setResult] = useState(null); // last successful response
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  // null while the first check runs, then the /health body or false if unreachable.
  const [health, setHealth] = useState(null);
  const [stats, setStats] = useState(null);

  const refresh = useCallback(async () => {
    try {
      setHealth(await getHealth());
    } catch {
      setHealth(false);
      setStats(null); // don't keep showing old numbers as if they were live
      return;
    }
    try {
      setStats(await getStats());
    } catch {
      setStats(null);
    }
  }, []);

  useEffect(() => {
    // Initial check plus polling; the state updates happen after each request resolves.
    refresh();
    const id = setInterval(refresh, HEALTH_POLL_MS);
    return () => clearInterval(id);
  }, [refresh]);

  const handleSubmit = async () => {
    if (!prompt.trim() || loading) return;

    setLoading(true);
    setError("");
    try {
      setResult(await sendPrompt(prompt, systemPrompt));
    } catch (err) {
      setResult(null);
      setError(errorMessage(err));
    } finally {
      setLoading(false);
      refresh();
    }
  };

  return (
    <div className="min-h-screen bg-slate-900 text-white">
      <Navbar health={health} />

      <div className="max-w-6xl mx-auto p-4 sm:p-6 space-y-6">
        <PromptBox
          prompt={prompt}
          setPrompt={setPrompt}
          systemPrompt={systemPrompt}
          setSystemPrompt={setSystemPrompt}
          onSubmit={handleSubmit}
          loading={loading}
        />

        <CacheBadge result={result} failed={Boolean(error)} model={health?.generation_model} />

        <ResponseCard response={result?.message?.content} error={error} loading={loading} />

        <StatsCard stats={stats} />
      </div>
    </div>
  );
}

export default Home;

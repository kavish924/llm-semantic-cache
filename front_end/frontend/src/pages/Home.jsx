import { useCallback, useEffect, useRef, useState } from "react";
import { errorMessage, getHealth, getStats, sendPrompt } from "../api/chat";

import Navbar from "../components/Navbar";
import PromptBox from "../components/PromptBox";
import CacheBadge from "../components/CacheBadge";
import ResponseCard from "../components/ResponseCard";
import StatsCard from "../components/StatsCard";
import HistoryCard from "../components/HistoryCard";

const HEALTH_POLL_MS = 15000;
const HISTORY_LIMIT = 20;

function Home() {
  const [prompt, setPrompt] = useState("");
  const [systemPrompt, setSystemPrompt] = useState("");
  const [result, setResult] = useState(null); // last successful response
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [history, setHistory] = useState([]);
  const nextId = useRef(0);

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

  const addHistory = (entry) =>
    setHistory((h) => [{ id: nextId.current++, ...entry }, ...h].slice(0, HISTORY_LIMIT));

  const handleSubmit = async () => {
    if (!prompt.trim() || loading) return;

    const sent = { prompt: prompt.trim(), systemPrompt };
    setLoading(true);
    setError("");
    try {
      const response = await sendPrompt(prompt, systemPrompt);
      setResult(response);
      addHistory({ ...sent, status: response.cache_status, latency: response.latency });
    } catch (err) {
      setResult(null);
      setError(errorMessage(err));
      addHistory({ ...sent, status: "failed", latency: null });
    } finally {
      setLoading(false);
      refresh();
    }
  };

  const reuse = (item) => {
    setPrompt(item.prompt);
    setSystemPrompt(item.systemPrompt);
  };

  return (
    <div className="min-h-screen">
      <Navbar health={health} />

      {health === false && (
        <div className="border-b border-rose-400/20 bg-rose-400/[0.06] px-4 py-2 text-center text-sm text-rose-200">
          Can't reach the proxy. Start it with <code className="font-mono text-rose-100">docker compose up -d</code>.
        </div>
      )}

      <main className="mx-auto grid max-w-7xl gap-5 px-4 py-6 sm:px-6 lg:grid-cols-[minmax(0,1fr)_22rem] lg:py-8">
        <div className="space-y-5">
          <PromptBox
            prompt={prompt}
            setPrompt={setPrompt}
            systemPrompt={systemPrompt}
            setSystemPrompt={setSystemPrompt}
            onSubmit={handleSubmit}
            loading={loading}
          />
          <ResponseCard result={result} error={error} loading={loading} />
        </div>

        <aside className="space-y-5">
          <CacheBadge result={result} failed={Boolean(error)} loading={loading} health={health} />
          <StatsCard stats={stats} />
          <HistoryCard history={history} onSelect={reuse} />
        </aside>
      </main>
    </div>
  );
}

export default Home;

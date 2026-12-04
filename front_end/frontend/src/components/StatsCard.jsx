function Stat({ label, value, className = "" }) {
  return (
    <div className="bg-slate-800 rounded-xl p-4 text-center">
      <h3 className="text-gray-400 text-sm">{label}</h3>
      <p className={`text-2xl font-bold ${className}`}>{value ?? "--"}</p>
    </div>
  );
}

function StatsCard({ stats }) {
  const hitRate = stats?.hit_rate_pct != null ? `${stats.hit_rate_pct}%` : null;

  return (
    <div>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <Stat label="Requests" value={stats?.requests} />
        <Stat label="Hits" value={stats?.hits} className="text-green-400" />
        <Stat label="Misses" value={stats?.misses} className="text-red-400" />
        <Stat label="Hit rate" value={hitRate} className="text-cyan-400" />
        <Stat label="Cached entries" value={stats?.cache_entries} />
      </div>
      <p className="text-xs text-gray-500 mt-2">
        {stats
          ? "Request counts are since the proxy last started. Hit rate excludes bypassed (creative) prompts."
          : "Stats unavailable: the proxy or Redis cannot be reached."}
      </p>
    </div>
  );
}

export default StatsCard;

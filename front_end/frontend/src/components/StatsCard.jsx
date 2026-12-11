function Stat({ label, value, className = "" }) {
  return (
    <div className="rounded-xl bg-white/[0.03] px-3 py-2.5 ring-1 ring-inset ring-white/[0.05]">
      <p className="text-[11px] text-slate-400">{label}</p>
      <p className={`font-mono text-lg font-semibold ${value == null ? "text-slate-600" : className || "text-white"}`}>
        {value ?? "--"}
      </p>
    </div>
  );
}

function StatsCard({ stats }) {
  const rate = stats?.hit_rate_pct;

  return (
    <section className="card p-5">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="card-title">Cache stats</h2>
        {stats?.redis_memory_mb != null && (
          <span className="font-mono text-[11px] text-slate-500">Redis {stats.redis_memory_mb} MB</span>
        )}
      </div>

      <div className="mb-4">
        <div className="mb-2 flex items-baseline justify-between">
          <span className="text-xs text-slate-400">Hit rate</span>
          <span className="font-mono text-2xl font-semibold text-cyan-300">{rate != null ? `${rate}%` : "--"}</span>
        </div>
        <div className="h-2 overflow-hidden rounded-full bg-white/[0.06]">
          <div
            className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-emerald-400 transition-all duration-700"
            style={{ width: `${rate ?? 0}%` }}
          />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <Stat label="Requests" value={stats?.requests} />
        <Stat label="Cached entries" value={stats?.cache_entries} />
        <Stat label="Hits" value={stats?.hits} className="text-emerald-300" />
        <Stat label="Misses" value={stats?.misses} className="text-sky-300" />
      </div>

      <p className="mt-3 text-[11px] leading-relaxed text-slate-500">
        {stats
          ? "Counts are since the proxy started. Hit rate excludes bypassed (creative) prompts."
          : "Stats unavailable: the proxy or Redis cannot be reached."}
      </p>
    </section>
  );
}

export default StatsCard;

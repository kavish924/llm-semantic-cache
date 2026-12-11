import { statusOf } from "./status";

// Similarity bar with the hit threshold marked, so it's clear why a lookup hit or missed.
function SimilarityMeter({ score, threshold }) {
  const pct = score != null ? Math.max(0, Math.min(1, score)) * 100 : 0;
  const passed = score != null && threshold != null && score >= threshold;

  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between">
        <span className="text-xs text-slate-400">Similarity</span>
        <span className={`font-mono text-lg font-semibold ${score != null ? "text-white" : "text-slate-600"}`}>
          {score != null ? score.toFixed(4) : "--"}
        </span>
      </div>
      <div className="relative h-2 rounded-full bg-white/[0.06]">
        <div
          className={`h-full rounded-full transition-all duration-500 ${passed ? "bg-emerald-400" : "bg-sky-400"}`}
          style={{ width: `${pct}%` }}
        />
        {threshold != null && (
          <div
            className="absolute -top-1 h-4 w-0.5 rounded bg-amber-300"
            style={{ left: `${threshold * 100}%` }}
            title={`Default hit threshold ${threshold}`}
          />
        )}
      </div>
      {threshold != null && (
        <p className="mt-1.5 text-right text-[11px] text-slate-500">
          default threshold <span className="font-mono text-amber-300/90">{threshold}</span>
        </p>
      )}
    </div>
  );
}

function Row({ label, children, mono = false }) {
  return (
    <div className="flex items-center justify-between gap-4 py-2">
      <dt className="shrink-0 text-xs text-slate-400">{label}</dt>
      <dd className={`min-w-0 truncate text-right text-sm text-slate-200 ${mono ? "font-mono text-xs" : ""}`}>
        {children}
      </dd>
    </div>
  );
}

function CacheBadge({ result, failed, loading, health }) {
  const key = loading ? "pending" : failed ? "failed" : result?.cache_status;
  const s = statusOf(key);

  return (
    <section className="card p-5">
      <h2 className="card-title mb-4">Last request</h2>

      <div className="mb-5 flex items-start gap-3">
        <span className={`mt-1.5 size-2.5 shrink-0 rounded-full ${s.dot}`} />
        <div>
          <p className={`text-lg font-semibold ${s.text}`}>{s.label}</p>
          <p className="text-xs text-slate-400">{s.hint}</p>
        </div>
      </div>

      <SimilarityMeter score={result?.similarity_score} threshold={health?.similarity_threshold} />

      <dl className="mt-4 divide-y divide-white/[0.06] border-t border-white/[0.06]">
        <Row label="Latency" mono>
          {result ? `${result.latency} ms` : "--"}
        </Row>
        <Row label="Model" mono>
          {result?.model || health?.generation_model || "--"}
        </Row>
        <Row label="Namespace" mono>
          <span title={result?.namespace}>{result?.namespace || "--"}</span>
        </Row>
      </dl>
    </section>
  );
}

export default CacheBadge;

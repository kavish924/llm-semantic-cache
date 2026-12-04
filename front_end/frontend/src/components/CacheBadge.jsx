const BADGES = {
  hit: { color: "bg-green-600", text: "CACHE HIT" },
  miss: { color: "bg-red-600", text: "CACHE MISS" },
  bypass: { color: "bg-yellow-600", text: "CACHE BYPASS" },
  failed: { color: "bg-red-800", text: "REQUEST FAILED" },
  none: { color: "bg-gray-600", text: "NO REQUEST YET" },
};

function Field({ label, children, className = "" }) {
  return (
    <div className="min-w-0">
      <p className="text-gray-400 text-sm">{label}</p>
      <p className={`font-medium truncate ${className}`}>{children}</p>
    </div>
  );
}

function CacheBadge({ result, failed, model }) {
  const badge = failed ? BADGES.failed : BADGES[result?.cache_status] || BADGES.none;
  const similarity = result?.similarity_score;

  return (
    <div className="bg-slate-800 rounded-xl shadow-lg p-6">
      <div className="flex flex-wrap gap-3 justify-between items-center mb-6">
        <h2 className="text-2xl font-bold">Cache Status</h2>
        <div className={`${badge.color} text-white px-4 py-2 rounded-lg font-semibold`}>{badge.text}</div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-y-4 gap-x-10">
        <Field label="Similarity score" className="text-xl text-cyan-400">
          {similarity != null ? similarity.toFixed(4) : "--"}
        </Field>
        <Field label="Request latency" className="text-xl">
          {result ? `${result.latency} ms` : "--"}
        </Field>
        <Field label="Generation model">{model || "--"}</Field>
        <Field label="Cache namespace" className="font-mono text-sm">
          {result?.namespace || "--"}
        </Field>
      </div>
    </div>
  );
}

export default CacheBadge;

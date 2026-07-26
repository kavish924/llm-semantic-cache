function CacheBadge({
  cacheStatus,
  similarity,
  latency,
  model,
  namespace,
}) {
  const status = cacheStatus || "unknown";

  const badgeStyle = {
    hit: {
      color: "bg-green-500",
      text: "CACHE HIT",
      icon: "🟢",
    },
    miss: {
      color: "bg-red-500",
      text: "CACHE MISS",
      icon: "🔴",
    },
    bypass: {
      color: "bg-yellow-500",
      text: "CACHE BYPASS",
      icon: "🟡",
    },
    unknown: {
      color: "bg-gray-500",
      text: "UNKNOWN",
      icon: "⚪",
    },
  };

  const current = badgeStyle[status] || badgeStyle.unknown;

  return (
    <div className="bg-slate-800 rounded-xl shadow-lg p-6">

      {/* Header */}

      <div className="flex justify-between items-center mb-6">

        <h2 className="text-2xl font-bold">
          Cache Status
        </h2>

        <div
          className={`${current.color} text-white px-4 py-2 rounded-lg font-semibold`}
        >
          {current.icon} {current.text}
        </div>

      </div>

      {/* Details */}

      <div className="grid grid-cols-2 gap-y-4 gap-x-10">

        <div>
          <p className="text-gray-400 text-sm">
            Similarity Score
          </p>

          <p className="text-xl font-semibold text-cyan-400">
            {similarity !== null
              ? similarity.toFixed(4)
              : "--"}
          </p>
        </div>

        <div>
          <p className="text-gray-400 text-sm">
            Request Latency
          </p>

          <p className="text-xl font-semibold">
            {latency} ms
          </p>
        </div>

        <div>
          <p className="text-gray-400 text-sm">
            Model
          </p>

          <p className="font-medium">
            {model || "--"}
          </p>
        </div>

        <div>
          <p className="text-gray-400 text-sm">
            Namespace
          </p>

          <p className="font-medium">
            {namespace || "default"}
          </p>
        </div>

      </div>

    </div>
  );
}

export default CacheBadge;
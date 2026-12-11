import { useState } from "react";
import StatusPill from "./StatusPill";

function CopyButton({ text }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard can be blocked (insecure context); nothing useful to show.
    }
  };
  return (
    <button
      type="button"
      onClick={copy}
      className="rounded-lg px-2 py-1 text-xs font-medium text-slate-400 transition hover:bg-white/5 hover:text-slate-200"
    >
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

function Skeleton() {
  return (
    <div className="space-y-3" aria-label="Waiting for the response">
      {["w-11/12", "w-full", "w-4/5", "w-2/3"].map((w) => (
        <div key={w} className={`h-3.5 animate-pulse rounded bg-white/[0.06] ${w}`} />
      ))}
    </div>
  );
}

function ResponseCard({ result, error, loading }) {
  const status = loading ? "pending" : error ? "failed" : result?.cache_status;
  const content = result?.message?.content;

  let body;
  if (loading) {
    body = <Skeleton />;
  } else if (error) {
    body = (
      <div className="rounded-xl border border-rose-400/20 bg-rose-400/[0.06] p-4 text-sm text-rose-200">
        <p className="font-medium">The request failed</p>
        <p className="mt-1 text-rose-300/80">{error}</p>
      </div>
    );
  } else if (content) {
    body = <div className="animate-fade-in whitespace-pre-wrap leading-7 text-slate-200">{content}</div>;
  } else {
    body = (
      <div className="py-8 text-center text-sm text-slate-500">
        The answer will show here. Send the same question twice to watch it come back from the cache.
      </div>
    );
  }

  return (
    <section className="card p-5 sm:p-6" aria-live="polite" aria-busy={loading}>
      <div className="mb-4 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h2 className="card-title">Response</h2>
          {status && <StatusPill status={status} />}
        </div>
        <div className="flex items-center gap-2">
          {result && !loading && !error && (
            <span className="font-mono text-xs text-slate-400">{result.latency} ms</span>
          )}
          {content && !loading && !error && <CopyButton text={content} />}
        </div>
      </div>
      {body}
    </section>
  );
}

export default ResponseCard;

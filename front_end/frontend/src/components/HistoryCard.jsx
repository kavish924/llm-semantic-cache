import { statusOf } from "./status";

function HistoryCard({ history, onSelect }) {
  return (
    <section className="card p-5">
      <h2 className="card-title mb-3">This session</h2>
      {history.length === 0 ? (
        <p className="text-xs text-slate-500">Your prompts will be listed here.</p>
      ) : (
        <ul className="-mx-2 max-h-72 space-y-0.5 overflow-y-auto">
          {history.map((item) => {
            const s = statusOf(item.status);
            return (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => onSelect(item)}
                  title="Use this prompt again"
                  className="flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left transition hover:bg-white/[0.04]"
                >
                  <span className={`size-2 shrink-0 rounded-full ${s.dot}`} aria-label={s.label} />
                  <span className="min-w-0 flex-1 truncate text-sm text-slate-300">{item.prompt}</span>
                  <span className="shrink-0 font-mono text-[11px] text-slate-500">
                    {item.latency != null ? `${item.latency} ms` : s.label}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

export default HistoryCard;

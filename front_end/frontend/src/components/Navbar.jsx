import { API_URL } from "../api/axios";

function Navbar({ health }) {
  const status =
    health === null
      ? { dot: "bg-slate-400 animate-pulse", text: "text-slate-300", label: "Connecting" }
      : health
        ? { dot: "bg-emerald-400", text: "text-emerald-300", label: "Online" }
        : { dot: "bg-rose-400", text: "text-rose-300", label: "Offline" };

  return (
    <header className="sticky top-0 z-10 border-b border-white/[0.06] bg-[#0b0f17]/80 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div
            aria-hidden="true"
            className="grid size-9 place-items-center rounded-xl bg-gradient-to-br from-cyan-400 to-indigo-500 shadow-lg shadow-cyan-500/20"
          >
            <svg viewBox="0 0 24 24" className="size-5 text-slate-950" fill="none" stroke="currentColor" strokeWidth="2.2">
              <ellipse cx="12" cy="6" rx="7" ry="3" />
              <path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6" />
            </svg>
          </div>
          <div className="leading-tight">
            <h1 className="text-base font-semibold text-white">Semantic Cache</h1>
            <p className="text-xs text-slate-400">Gemini proxy with a Redis vector cache</p>
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs">
          {health?.generation_model && (
            <span className="hidden rounded-full bg-white/5 px-2.5 py-1 font-mono text-slate-300 ring-1 ring-white/10 sm:inline">
              {health.generation_model}
            </span>
          )}
          <span
            role="status"
            title={API_URL}
            className="inline-flex items-center gap-2 rounded-full bg-white/5 px-2.5 py-1 ring-1 ring-white/10"
          >
            <span className={`size-2 rounded-full ${status.dot}`} />
            <span className={`font-medium ${status.text}`}>{status.label}</span>
          </span>
        </div>
      </div>
    </header>
  );
}

export default Navbar;

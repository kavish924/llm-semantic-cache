import { useState } from "react";

// Pairs that show off each cache path: a repeat/paraphrase hits, creative prompts bypass.
const EXAMPLES = [
  "What is Redis?",
  "Can you explain what Redis is?",
  "How does HNSW vector search work?",
  "Write a short poem about caching",
];

function PromptBox({ prompt, setPrompt, systemPrompt, setSystemPrompt, onSubmit, loading }) {
  const [showSystem, setShowSystem] = useState(Boolean(systemPrompt));

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      onSubmit();
    }
  };

  return (
    <section className="card p-5 sm:p-6">
      <div className="mb-3 flex items-center justify-between">
        <label htmlFor="prompt" className="card-title">
          Prompt
        </label>
        <button
          type="button"
          onClick={() => setShowSystem((v) => !v)}
          aria-expanded={showSystem}
          aria-controls="system-prompt-panel"
          className="rounded-lg px-2 py-1 text-xs font-medium text-cyan-300 transition hover:bg-cyan-400/10"
        >
          {showSystem ? "Hide system prompt" : systemPrompt ? "System prompt (set)" : "+ System prompt"}
        </button>
      </div>

      {showSystem && (
        <div id="system-prompt-panel" className="mb-3 animate-fade-in">
          <label htmlFor="system-prompt" className="sr-only">
            System prompt
          </label>
          <input
            id="system-prompt"
            type="text"
            value={systemPrompt}
            onChange={(e) => setSystemPrompt(e.target.value)}
            placeholder="e.g. You are a concise assistant."
            className="field text-sm"
          />
          <p className="mt-1.5 text-xs text-slate-500">
            Each system prompt gets its own cache namespace, so answers are never shared across them.
          </p>
        </div>
      )}

      <textarea
        id="prompt"
        rows="5"
        value={prompt}
        onChange={(e) => setPrompt(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Ask anything. Ask it again, or rephrase it, to see a cache hit."
        className="field resize-y leading-relaxed"
      />

      <div className="mt-3 flex flex-wrap gap-2">
        {EXAMPLES.map((example) => (
          <button
            key={example}
            type="button"
            onClick={() => setPrompt(example)}
            className="rounded-full border border-white/10 bg-white/[0.03] px-3 py-1 text-xs text-slate-300 transition hover:border-cyan-400/40 hover:bg-cyan-400/5 hover:text-cyan-200"
          >
            {example}
          </button>
        ))}
      </div>

      <div className="mt-4 flex items-center justify-between gap-3 border-t border-white/[0.06] pt-4">
        <p className="hidden text-xs text-slate-500 sm:block">
          <kbd>Ctrl</kbd> + <kbd>Enter</kbd> to send
        </p>
        <button
          type="button"
          onClick={onSubmit}
          disabled={loading || !prompt.trim()}
          className="ml-auto inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-500 px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-cyan-500/20 transition hover:brightness-110 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-cyan-400/30 disabled:cursor-not-allowed disabled:opacity-40 disabled:shadow-none"
        >
          {loading ? (
            <>
              <span className="size-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
              Sending
            </>
          ) : (
            <>
              Send
              <svg viewBox="0 0 20 20" className="size-4" fill="currentColor" aria-hidden="true">
                <path d="M3.1 2.3a.75.75 0 0 0-.95.98l2.4 5.97a1 1 0 0 0 .93.62H11a.75.75 0 0 1 0 1.5H5.48a1 1 0 0 0-.93.63l-2.4 5.96a.75.75 0 0 0 .95.98l14.5-7.25a.75.75 0 0 0 0-1.34L3.1 2.3Z" />
              </svg>
            </>
          )}
        </button>
      </div>
    </section>
  );
}

export default PromptBox;

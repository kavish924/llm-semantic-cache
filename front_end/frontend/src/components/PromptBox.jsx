function PromptBox({ prompt, setPrompt, systemPrompt, setSystemPrompt, onSubmit, loading }) {
  const handleKeyDown = (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      onSubmit();
    }
  };

  return (
    <div className="bg-slate-800 rounded-xl shadow-lg p-6 space-y-4">
      <div>
        <label htmlFor="system-prompt" className="block text-sm text-gray-400 mb-1">
          System prompt (optional)
        </label>
        <input
          id="system-prompt"
          type="text"
          value={systemPrompt}
          onChange={(e) => setSystemPrompt(e.target.value)}
          placeholder="e.g. You are a concise assistant."
          className="w-full rounded-lg p-3 bg-slate-900 border border-slate-700"
        />
        <p className="text-xs text-gray-500 mt-1">
          Each system prompt gets its own cache namespace, so answers are never shared across them.
        </p>
      </div>

      <div>
        <label htmlFor="prompt" className="block text-sm text-gray-400 mb-1">
          Question
        </label>
        <textarea
          id="prompt"
          rows="6"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask your question... (Ctrl+Enter to send)"
          className="w-full rounded-lg p-4 bg-slate-900 border border-slate-700"
        />
      </div>

      <button
        onClick={onSubmit}
        disabled={loading || !prompt.trim()}
        className="w-full bg-cyan-600 hover:bg-cyan-500 rounded-lg py-3 font-bold disabled:opacity-50 disabled:cursor-not-allowed"
      >
        {loading ? "Generating..." : "Send Prompt"}
      </button>
    </div>
  );
}

export default PromptBox;

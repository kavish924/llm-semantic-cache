function PromptBox({
  prompt,
  setPrompt,
  onSubmit,
  loading,
  model,
  setModel,
  namespace,
  setNamespace,
}) {
  return (
    <div className="bg-slate-800 rounded-xl shadow-lg p-6">

      <div className="grid grid-cols-2 gap-4 mb-4">

        <select
          value={model}
          onChange={(e) => setModel(e.target.value)}
          className="p-3 rounded bg-slate-700"
        >
          <option value="gemini-model">gemini-model</option>
        </select>

        <select
          value={namespace}
          onChange={(e) => setNamespace(e.target.value)}
          className="p-3 rounded bg-slate-700"
        >
          <option value="default">default</option>
          <option value="engineering">engineering</option>
          <option value="finance">finance</option>
          <option value="education">education</option>
        </select>

      </div>

      <textarea
        rows="6"
        value={prompt}
        onChange={(e) => setPrompt(e.target.value)}
        placeholder="Ask your question..."
        className="w-full rounded-lg p-4 bg-slate-900 border border-slate-700"
      />

      <button
        onClick={onSubmit}
        disabled={loading}
        className="mt-4 w-full bg-cyan-600 hover:bg-cyan-500 rounded-lg py-3 font-bold disabled:opacity-50"
      >
        {loading ? "Generating..." : "Send Prompt"}
      </button>

    </div>
  );
}

export default PromptBox;
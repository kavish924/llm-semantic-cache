import LoadingSpinner from "./LoadingSpinner";

function ResponseCard({ response, error, loading }) {
  let body;
  if (loading) {
    body = <LoadingSpinner />;
  } else if (error) {
    body = <p className="text-red-400 whitespace-pre-wrap">Error: {error}</p>;
  } else {
    body = <p className="text-gray-300 leading-7 whitespace-pre-wrap">{response || "No response yet."}</p>;
  }

  return (
    <div className="bg-slate-800 rounded-xl p-6 shadow" aria-live="polite">
      <h2 className="text-xl font-bold mb-4">Response</h2>
      {body}
    </div>
  );
}

export default ResponseCard;

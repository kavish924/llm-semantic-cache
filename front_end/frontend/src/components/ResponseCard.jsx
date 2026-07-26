function ResponseCard({ response }) {
  return (
    <div className="bg-slate-800 rounded-xl p-6 shadow">

      <h2 className="text-xl font-bold mb-4">
        Response
      </h2>

      <p className="text-gray-300 leading-7 whitespace-pre-wrap">
        {response || "No response yet."}
      </p>

    </div>
  );
}

export default ResponseCard;
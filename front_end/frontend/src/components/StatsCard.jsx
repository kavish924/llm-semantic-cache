function StatsCard() {
  return (
    <div className="grid grid-cols-4 gap-4">

      <div className="bg-slate-800 rounded-xl p-4 text-center">
        <h3 className="text-gray-400">Requests</h3>
        <p className="text-2xl font-bold">25</p>
      </div>

      <div className="bg-slate-800 rounded-xl p-4 text-center">
        <h3 className="text-gray-400">Hits</h3>
        <p className="text-2xl font-bold text-green-400">20</p>
      </div>

      <div className="bg-slate-800 rounded-xl p-4 text-center">
        <h3 className="text-gray-400">Misses</h3>
        <p className="text-2xl font-bold text-red-400">5</p>
      </div>

      <div className="bg-slate-800 rounded-xl p-4 text-center">
        <h3 className="text-gray-400">Hit Ratio</h3>
        <p className="text-2xl font-bold text-cyan-400">80%</p>
      </div>

    </div>
  );
}

export default StatsCard;
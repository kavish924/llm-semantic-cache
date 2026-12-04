import { API_URL } from "../api/axios";

function Navbar({ health }) {
  const status =
    health === null
      ? { dot: "bg-gray-400", text: "text-gray-300", label: "Checking backend..." }
      : health
        ? { dot: "bg-green-500", text: "text-green-400", label: "Backend connected" }
        : { dot: "bg-red-500", text: "text-red-400", label: "Backend unreachable" };

  return (
    <nav className="bg-slate-900 border-b border-slate-700 shadow-lg">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4 flex flex-wrap gap-2 justify-between items-center">
        <h1 className="text-2xl font-bold text-cyan-400">Semantic Cache Proxy</h1>

        <div className="flex items-center gap-2" title={API_URL} role="status">
          <div className={`w-3 h-3 rounded-full ${status.dot}`}></div>
          <span className={`${status.text} font-medium`}>{status.label}</span>
        </div>
      </div>
    </nav>
  );
}

export default Navbar;

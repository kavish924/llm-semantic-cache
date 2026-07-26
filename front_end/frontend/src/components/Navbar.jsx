function Navbar() {
  return (
    <nav className="bg-slate-900 border-b border-slate-700 shadow-lg">
      <div className="max-w-7xl mx-auto px-6 py-4 flex justify-between items-center">
        <h1 className="text-2xl font-bold text-cyan-400">
          Semantic Cache Proxy
        </h1>

        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-green-500"></div>

          <span className="text-green-400 font-medium">
            Backend Connected
          </span>
        </div>
      </div>
    </nav>
  );
}

export default Navbar;
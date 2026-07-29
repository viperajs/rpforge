import { Link } from 'react-router-dom';

export default function Footer() {
  return (
    <footer className="border-t border-white/[0.06] py-12 px-4 mt-10 relative z-10">
      <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-6">
        <div>
          <div className="text-xl font-black text-gradient font-display mb-1">RP Forge</div>
          <div className="text-[#3f3f50] text-xs">AI-powered tools for GTA 6 roleplay servers.</div>
        </div>
        <nav className="flex flex-wrap justify-center gap-x-6 gap-y-2 text-sm text-[#71717a]">
          <Link to="/" className="hover:text-[#f0f0f5] transition-colors">Home</Link>
          <Link to="/pricing" className="hover:text-[#f0f0f5] transition-colors">Pricing</Link>
          <Link to="/generator" className="hover:text-[#f0f0f5] transition-colors">Generator</Link>
          <Link to="/scriptforge" className="hover:text-[#f0f0f5] transition-colors">ScriptForge</Link>
          <Link to="/dashboard" className="hover:text-[#f0f0f5] transition-colors">Dashboard</Link>
        </nav>
        <div className="text-[#3f3f50] text-xs text-center">
          © 2026 RP Forge · Built with Claude AI
        </div>
      </div>
    </footer>
  );
}

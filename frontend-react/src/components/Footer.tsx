import { Link } from 'react-router-dom';

export default function Footer() {
  return (
    <footer className="border-t border-white/[0.06] py-12 px-4 mt-10 relative z-10">
      <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-6">
        <div>
          <div className="text-xl font-black text-gradient font-display mb-1">RP Forge</div>
          <div className="text-[#3f3f50] text-xs">AI that writes complete FiveM resources — QBCore, ESX, Qbox.</div>
        </div>
        <nav className="flex flex-wrap justify-center gap-x-6 gap-y-2 text-sm text-[#71717a]">
          <Link to="/" className="footer-link">Home</Link>
          <Link to="/pricing" className="footer-link">Pricing</Link>
          <Link to="/generator" className="footer-link">Generator</Link>
          <Link to="/scriptforge" className="footer-link">ScriptForge</Link>
          <Link to="/dashboard" className="footer-link">Dashboard</Link>
          <Link to="/terms" className="footer-link">Terms</Link>
          <Link to="/privacy" className="footer-link">Privacy</Link>
          <Link to="/refund-policy" className="footer-link">Refund Policy</Link>
        </nav>
        <div className="text-[#3f3f50] text-xs text-center">
          © 2026 RP Forge · Built with RPForge AI
        </div>
      </div>
    </footer>
  );
}

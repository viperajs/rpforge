import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';

const FEATURES = [
  { icon: '🏴', title: 'Gang Lore Generator', desc: 'Full faction backstory, leadership hierarchy, territory rules, rivals, and recruitment lore — all in one click.', tags: ['Origin Story', 'Leadership', 'Territory'] },
  { icon: '🎯', title: 'Mission Builder',     desc: 'Heists, contracts, deliveries — complete mission briefs with objectives, NPC names, rewards, and plot twists.', tags: ['Heist', 'Escort', 'Recon'] },
  { icon: '👤', title: 'NPC Creator',         desc: 'Unique characters with backstories, personalities, and ready-to-use dialogue lines that admins can paste directly.', tags: ['Dialogue', 'Backstory', 'Personality'] },
  { icon: '🏢', title: 'Business Lore',       desc: 'Legit businesses or criminal fronts — complete with staff names, services, backstory, and hidden operations.', tags: ['Front Ops', 'Staff', 'Menus'] },
  { icon: '📜', title: 'FiveM Script Generator', desc: 'Generate complete Lua scripts for ESX, QBCore, or Standalone with custom features from a plain-English description.', tags: ['ESX', 'QBCore', 'Standalone'] },
  { icon: '🔄', title: 'Framework Converter', desc: 'Paste any FiveM script and convert it between ESX, QBCore, and Standalone automatically — no manual rewriting.', tags: ['Auto Convert', 'Preserve Logic'] },
];

const PLANS = [
  { name: 'Starter', price: '€5',  blurb: 'Try the full toolkit on a real project.', bullets: ['10 credits — €0.50 each', 'All generators unlocked', 'Auto-validated scripts', 'Credits never expire'], popular: false, cta: 'Get 10 Credits' },
  { name: 'Builder', price: '€18', blurb: 'For servers that ship every week.',       bullets: ['50 credits — €0.36 each', 'Save 28% per credit', 'All generators unlocked', 'Credits never expire'], popular: true,  cta: 'Get 50 Credits' },
  { name: 'Studio',  price: '€48', blurb: 'For networks and RP studios.',            bullets: ['150 credits — €0.32 each', 'Save 36% per credit', 'All generators unlocked', 'Credits never expire'], popular: false, cta: 'Get 150 Credits' },
];

const fadeUp = {
  initial: { opacity: 0, y: 20 },
  whileInView: { opacity: 1, y: 0 },
  viewport: { once: true, margin: '-80px' },
  transition: { duration: 0.5 },
};

export default function Home() {
  return (
    <>
      {/* HERO */}
      <section className="hero-gradient relative pt-24 pb-20 px-4 text-center overflow-hidden">
        <div className="absolute inset-0 pointer-events-none" aria-hidden>
          <div
            className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[700px] h-[700px] rounded-full"
            style={{ background: 'radial-gradient(circle, rgba(249,115,22,0.07) 0%, transparent 65%)' }}
          />
          <div
            className="absolute top-1/3 left-1/4 w-[300px] h-[300px] rounded-full"
            style={{ background: 'radial-gradient(circle, rgba(239,68,68,0.04) 0%, transparent 60%)' }}
          />
          {[
            { x: 'top-16 right-20', s: 'w-2 h-2',     c: 'bg-orange-500', o: 50, d: 0 },
            { x: 'top-32 left-16',  s: 'w-1.5 h-1.5', c: 'bg-red-500',    o: 40, d: 0.7 },
            { x: 'bottom-24 left-32', s: 'w-1 h-1',   c: 'bg-orange-400', o: 30, d: 1.4 },
            { x: 'bottom-16 right-40', s: 'w-1.5 h-1.5', c: 'bg-orange-500', o: 35, d: 0.3 },
          ].map((d, i) => (
            <div
              key={i}
              className={`absolute ${d.x} ${d.s} rounded-full ${d.c} animate-pulse`}
              style={{ opacity: d.o / 100, animationDelay: `${d.d}s` }}
            />
          ))}
        </div>

        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
          className="relative max-w-4xl mx-auto"
        >
          <div className="inline-flex items-center gap-2 bg-orange-500/10 border border-orange-500/20 rounded-full px-4 py-1.5 text-orange-400 text-xs font-semibold mb-8 tracking-wide uppercase font-display">
            <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-pulse" />
            AI-Powered · Built for GTA 6 RP
          </div>

          <h1 className="text-[clamp(2.8rem,9vw,6rem)] font-black leading-[0.92] tracking-tighter mb-7 font-display">
            <span style={{ color: '#f0f0f5' }}>Build Your</span><br />
            <span className="text-gradient">GTA 6 RP Server</span><br />
            <span style={{ color: '#f0f0f5' }}>with AI</span>
          </h1>

          <p className="text-lg sm:text-xl text-[#71717a] max-w-2xl mx-auto mb-10 leading-relaxed">
            Generate immersive lore, cinematic missions, memorable NPCs, and FiveM scripts —
            everything your roleplay server needs, in seconds.
          </p>

          <div className="flex flex-col sm:flex-row gap-3 justify-center mb-10">
            <Link to="/generator" className="btn-primary text-base px-8 py-3.5 glow-pulse">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M13 10V3L4 14h7v7l9-11h-7z" />
              </svg>
              Start Building
            </Link>
            <a href="#demo" className="btn-outline text-base px-8 py-3.5">See It In Action ↓</a>
          </div>

          <p className="text-[#3f3f50] text-sm">No subscription · 1 credit = 1 generation · Credits never expire</p>
        </motion.div>

        <motion.div
          {...fadeUp}
          className="relative max-w-3xl mx-auto mt-16"
        >
          <div className="grid grid-cols-3 gap-px bg-white/[0.05] rounded-2xl overflow-hidden border border-white/[0.07]">
            {[
              { n: '6',   l: 'AI Generators' },
              { n: '∞',   l: 'Content Types', gradient: true },
              { n: '~10s', l: 'Per Generation' },
            ].map((s, i) => (
              <div key={i} className="bg-[#0d0d13] px-6 py-5 text-center">
                <div
                  className={`font-display font-black text-[2.25rem] leading-none mb-1 ${
                    s.gradient ? 'text-gradient' : 'text-gradient-subtle'
                  }`}
                >
                  {s.n}
                </div>
                <div className="text-[#71717a] text-xs font-semibold uppercase tracking-wider font-display">
                  {s.l}
                </div>
              </div>
            ))}
          </div>
        </motion.div>
      </section>

      {/* FEATURES */}
      <section className="py-24 px-4">
        <div className="max-w-6xl mx-auto">
          <motion.div {...fadeUp} className="text-center mb-16">
            <div className="inline-block text-[#f97316] text-xs font-bold uppercase tracking-widest mb-4 px-3 py-1 rounded-full border border-orange-500/20 bg-orange-500/[0.08] font-display">
              What We Build
            </div>
            <h2 className="text-3xl sm:text-5xl font-black mb-4 tracking-tight font-display">
              Everything Your Server Needs
            </h2>
            <p className="text-[#71717a] text-lg max-w-xl mx-auto">
              Six AI-powered tools built specifically for GTA RP admins and server developers.
            </p>
          </motion.div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {FEATURES.map((f, i) => (
              <motion.div
                key={f.title}
                initial={{ opacity: 0, y: 30 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ duration: 0.45, delay: i * 0.05 }}
                whileHover={{ y: -4 }}
                className="card card-hover group"
              >
                <div className="feature-icon mb-5">{f.icon}</div>
                <h3 className="font-bold text-lg mb-2 text-[#f0f0f5] font-display">{f.title}</h3>
                <p className="text-[#71717a] text-sm leading-relaxed mb-4">{f.desc}</p>
                <div className="flex flex-wrap gap-1.5">
                  {f.tags.map((t) => (
                    <span key={t} className="badge badge-amber">{t}</span>
                  ))}
                </div>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* HOW IT WORKS */}
      <section
        className="py-20 px-4 border-y border-white/[0.05]"
        style={{ background: 'linear-gradient(180deg, transparent, rgba(13,13,19,0.8), transparent)' }}
      >
        <div className="max-w-4xl mx-auto">
          <motion.div {...fadeUp} className="text-center mb-14">
            <div className="inline-block text-[#f97316] text-xs font-bold uppercase tracking-widest mb-4 px-3 py-1 rounded-full border border-orange-500/20 bg-orange-500/[0.08] font-display">
              Simple Process
            </div>
            <h2 className="text-3xl sm:text-4xl font-black tracking-tight font-display">
              Up and Running in Minutes
            </h2>
          </motion.div>

          <div className="grid sm:grid-cols-3 gap-8">
            {[
              { n: 1, t: 'Create Your Account', d: 'Sign up free — no credit card needed. Get 3 generations instantly to explore the tools.' },
              { n: 2, t: 'Choose a Generator', d: 'Pick from Gang Lore, Mission Builder, NPC Creator, Business Lore, Script Generator, or Converter.' },
              { n: 3, t: 'Copy & Deploy',       d: 'Export as TXT or JSON, copy to clipboard, and paste directly into your server\'s documents or scripts.' },
            ].map((s, i) => (
              <motion.div
                key={s.n}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: i * 0.1 }}
                className="text-center"
              >
                <div className="step-number mx-auto mb-5">{s.n}</div>
                <h3 className="font-bold text-lg mb-2 text-[#f0f0f5] font-display">{s.t}</h3>
                <p className="text-[#71717a] text-sm leading-relaxed">{s.d}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* DEMO */}
      <section id="demo" className="py-24 px-4">
        <div className="max-w-5xl mx-auto">
          <motion.div {...fadeUp} className="text-center mb-14">
            <div className="inline-block text-[#f97316] text-xs font-bold uppercase tracking-widest mb-4 px-3 py-1 rounded-full border border-orange-500/20 bg-orange-500/[0.08] font-display">
              Live Output
            </div>
            <h2 className="text-3xl sm:text-4xl font-black mb-4 tracking-tight font-display">
              See It In Action
            </h2>
            <p className="text-[#71717a]">Real output from the Gang Lore Generator — zero editing required.</p>
          </motion.div>

          <motion.div
            {...fadeUp}
            className="bg-[#0d0d13] border border-white/[0.07] rounded-2xl overflow-hidden shadow-2xl"
          >
            <div className="flex items-center gap-2 px-5 py-3.5 border-b border-white/[0.07] bg-[#0a0a10]">
              <div className="w-3 h-3 rounded-full bg-red-500/60" />
              <div className="w-3 h-3 rounded-full bg-yellow-500/60" />
              <div className="w-3 h-3 rounded-full bg-green-500/60" />
              <span className="ml-3 text-[#71717a] text-xs font-mono">
                Gang Lore Generator · Street · Downtown · Gritty
              </span>
              <div className="ml-auto flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-green-400 animate-pulse" />
                <span className="text-green-400 text-xs font-semibold font-display">Generated</span>
              </div>
            </div>

            <div className="p-6 grid sm:grid-cols-2 gap-4">
              {[
                { h: 'Origin', b: 'The <strong class="text-orange-400">Iron Saints</strong> were born in 2019 from the ashes of a failed police crackdown on Vespucci Beach. Three former associates — Rico "Toro" Medina, Delia Voss, and an unnamed enforcer known only as "The Clerk" — pooled what cash they had left and set up a protection racket in the Eastern Downtown alleys.' },
                { h: 'Leadership', b: '<strong class="text-orange-400">Rico "Toro" Medina</strong> (35) — Founder & shot-caller. Rarely seen, speaks through intermediaries.<br/><br/><strong class="text-orange-400">Delia Voss</strong> (29) — Operations. Runs the books and knows where every body is buried.' },
                { h: 'Territory', b: 'The Saints control a six-block stretch between <strong class="text-orange-400">Innocents Boulevard</strong> and the old meatpacking district. Trespassers receive one warning — a chalk outline drawn outside their door.' },
                { h: 'Business Operations', b: 'Front businesses include <strong class="text-orange-400">Saints Auto Detail</strong> (money laundering), a 24-hour bodega on Exceptionalist Way (watch post), and a vending-machine route that doubles as a dead-drop network.' },
              ].map((s, i) => (
                <motion.div
                  key={s.h}
                  initial={{ opacity: 0, y: 10 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true }}
                  transition={{ delay: 0.08 * i }}
                  className="output-section"
                  style={{ margin: 0 }}
                >
                  <h3>{s.h}</h3>
                  <p dangerouslySetInnerHTML={{ __html: s.b }} />
                </motion.div>
              ))}
            </div>
          </motion.div>

          <div className="text-center mt-8">
            <Link to="/generator" className="btn-primary px-8 py-3.5">Generate Your Own →</Link>
          </div>
        </div>
      </section>

      {/* PRICING PREVIEW */}
      <section className="py-24 px-4 border-t border-white/[0.05]">
        <div className="max-w-5xl mx-auto">
          <motion.div {...fadeUp} className="text-center mb-14">
            <div className="inline-block text-[#f97316] text-xs font-bold uppercase tracking-widest mb-4 px-3 py-1 rounded-full border border-orange-500/20 bg-orange-500/[0.08] font-display">
              Pricing
            </div>
            <h2 className="text-3xl sm:text-4xl font-black mb-4 tracking-tight font-display">
              Pay As You Build
            </h2>
            <p className="text-[#71717a]">No subscription — buy credits once, spend them whenever. 1 credit = 1 generation.</p>
          </motion.div>

          <div className="grid sm:grid-cols-3 gap-5">
            {PLANS.map((p, i) => (
              <motion.div
                key={p.name}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: i * 0.08 }}
                whileHover={{ y: -4 }}
                className={`card card-hover flex flex-col ${p.popular ? 'plan-popular' : ''}`}
              >
                {p.popular && (
                  <div className="absolute -top-3.5 left-1/2 -translate-x-1/2">
                    <span className="bg-gradient-to-r from-orange-500 to-red-500 text-white text-xs font-black px-4 py-1 rounded-full shadow-lg font-display">
                      MOST POPULAR
                    </span>
                  </div>
                )}
                <div className={`font-bold text-xs tracking-widest uppercase mb-3 font-display ${
                  p.popular ? 'text-orange-400' : 'text-[#71717a]'
                }`}>
                  {p.name}
                </div>
                <div className="flex items-end gap-1 mb-2">
                  <span className="text-5xl font-black text-[#f0f0f5] font-display">{p.price}</span>
                  <span className="text-[#71717a] text-sm pb-2">one-time</span>
                </div>
                <p className="text-[#71717a] text-sm mb-6">{p.blurb}</p>
                <ul className="space-y-2.5 flex-1">
                  {p.bullets.map((b) => (
                    <li key={b} className="flex items-center gap-2.5 text-sm text-[#c4c4d4]">
                      <span className="text-orange-400 text-base">✓</span> {b}
                    </li>
                  ))}
                </ul>
                <Link
                  to="/pricing"
                  className={`mt-7 text-center justify-center text-sm ${
                    p.popular ? 'btn-primary' : 'btn-outline'
                  }`}
                >
                  {p.cta}
                </Link>
              </motion.div>
            ))}
          </div>

          <p className="text-center text-[#3f3f50] text-sm mt-8">
            No subscription · Pay only for what you generate · Credits never expire
          </p>
        </div>
      </section>

      {/* CTA */}
      <section className="py-24 px-4 text-center relative overflow-hidden">
        <div
          className="absolute inset-0 pointer-events-none"
          aria-hidden
          style={{ background: 'radial-gradient(ellipse 70% 60% at 50% 100%, rgba(249,115,22,0.08) 0%, transparent 70%)' }}
        />
        <motion.div {...fadeUp} className="relative max-w-2xl mx-auto">
          <h2 className="text-4xl sm:text-6xl font-black mb-5 tracking-tight font-display">
            Ready to <span className="text-gradient">Build?</span>
          </h2>
          <p className="text-[#71717a] text-lg mb-10">
            Join GTA 6 RP admins using AI to create richer worlds — free to start.
          </p>
          <Link to="/generator" className="btn-primary text-lg px-12 py-4 glow-pulse">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M13 10V3L4 14h7v7l9-11h-7z" />
            </svg>
            Start Building Free
          </Link>
        </motion.div>
      </section>
    </>
  );
}

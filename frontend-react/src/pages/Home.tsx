import Icon from '../components/Icon';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiFetch } from '../lib/api';
import { parseCatalog, PACK_KEYS, type Catalog } from '../lib/catalog';
import { motion } from 'framer-motion';
import hljs from 'highlight.js/lib/core';
import lua from 'highlight.js/lib/languages/lua';

if (!hljs.getLanguage('lua')) hljs.registerLanguage('lua', lua);

const FEATURES = [
  { icon: <Icon name="code" />, title: 'FiveM Script Generator', desc: 'Generate complete Lua scripts for ESX, QBCore, or Standalone with custom features from a plain-English description.', tags: ['ESX', 'QBCore', 'Standalone'] },
  { icon: <Icon name="convert" />, title: 'Framework Converter', desc: 'Paste any FiveM script and convert it between ESX, QBCore, and Standalone automatically — no manual rewriting.', tags: ['Auto Convert', 'Preserve Logic'] },
];

// Prices here are only the pre-fetch fallback — the live values come from
// /credits/packs below, which is the same source the Pricing page and checkout
// use. Hardcoding them drifted once already: this table still said €17.99 and
// €47.99 after PR #17 moved the packs to backend/pricing.py, so the homepage
// advertised two prices that did not exist in checkout. Keep them in step with
// backend/pricing.py's regular_cents, and run tools/check_claims.py after any
// pricing change.
const PLANS = [
  { key: 'starter' as const, name: 'Starter', price: '€4.99',  blurb: 'Try the full toolkit on a real project.', bullets: ['10 credits — €0.50 each', 'All generators unlocked', 'Auto-validated scripts', 'Credits never expire'], popular: false, cta: 'Get 10 Credits' },
  { key: 'builder' as const, name: 'Builder', price: '€19.99', blurb: 'For servers that ship every week.',       bullets: ['50 credits — €0.40 each', 'Save 20% per credit', 'All generators unlocked', 'Credits never expire'], popular: true,  cta: 'Get 50 Credits' },
  { key: 'studio'  as const, name: 'Studio',  price: '€54.99', blurb: 'For networks and RP studios.',            bullets: ['150 credits — €0.37 each', 'Save 27% per credit', 'All generators unlocked', 'Credits never expire'], popular: false, cta: 'Get 150 Credits' },
];

const fadeUp = {
  initial: { opacity: 0, y: 20 },
  whileInView: { opacity: 1, y: 0 },
  viewport: { once: true, margin: '-80px' },
  transition: { duration: 0.5 },
};

/**
 * Real ScriptForge output — the police-alert resource from the docs, generated
 * from a one-line description. Kept as data so the demo shows actual code
 * rather than a screenshot.
 */
const SCRIPT_FILES = [
  {
    name: 'server.lua',
    content: `local QBCore = exports['qb-core']:GetCoreObject()
local cooldowns = {}

RegisterNetEvent('pdalert:send', function(description, coords, streetName)
    local src = source
    local player = QBCore.Functions.GetPlayer(src)
    if not player then return end

    local job = player.PlayerData.job
    if job.name ~= 'police' or not job.onduty then
        TriggerClientEvent('ox_lib:notify', src, {
            type = 'error',
            description = 'You must be on-duty police.',
        })
        return
    end

    if type(description) ~= 'string' then return end
    description = description:match('^%s*(.-)%s*$') or ''
    if description == '' then return end
    if #description > Config.MaxDescriptionLength then return end

    if type(coords) ~= 'vector3' and type(coords) ~= 'table' then return end
    if type(streetName) ~= 'string' then streetName = 'Unknown' end

    local cid = player.PlayerData.citizenid
    if cooldowns[cid] and (GetGameTimer() - cooldowns[cid]) < Config.Cooldown then
        TriggerClientEvent('ox_lib:notify', src, {
            type = 'error',
            description = 'You are on cooldown.',
        })
        return
    end
    cooldowns[cid] = GetGameTimer()

    local senderName = player.PlayerData.charinfo.firstname
        .. ' ' .. player.PlayerData.charinfo.lastname

    for _, ply in pairs(QBCore.Functions.GetQBPlayers()) do
        if ply.PlayerData.job.name == 'police' and ply.PlayerData.job.onduty then
            TriggerClientEvent('pdalert:receive', ply.PlayerData.source,
                senderName, description, streetName, coords)
        end
    end
end)

AddEventHandler('playerDropped', function()
    local src = source
    local player = QBCore.Functions.GetPlayer(src)
    if player then
        cooldowns[player.PlayerData.citizenid] = nil
    end
end)`,
  },
  {
    name: 'client.lua',
    content: `RegisterCommand('pdalert', function(source, args)
    local description = table.concat(args, ' ')
    if description == '' then
        lib.notify({ type = 'error', description = 'Usage: /pdalert [description]' })
        return
    end
    if #description > Config.MaxDescriptionLength then
        lib.notify({ type = 'error', description = 'Description too long' })
        return
    end

    local coords     = GetEntityCoords(PlayerPedId())
    local streetHash = GetStreetNameAtCoord(coords.x, coords.y, coords.z)
    local streetName = GetStreetNameFromHashKey(streetHash)

    TriggerServerEvent('pdalert:send', description, coords, streetName)
end, false)

RegisterNetEvent('pdalert:receive', function(senderName, description, streetName, coords)
    lib.notify({
        title       = 'Police Alert - ' .. senderName,
        description = description .. '\\nLocation: ' .. streetName,
        type        = 'inform',
        duration    = Config.NotificationDuration,
        position    = 'top',
    })

    local blip = AddBlipForCoord(coords.x, coords.y, coords.z)
    SetBlipSprite(blip, Config.BlipSprite)
    SetBlipColour(blip, Config.BlipColor)
    SetBlipDisplay(blip, 4)
    SetBlipScale(blip, Config.BlipScale)
    SetBlipAsShortRange(blip, false)
    SetBlipFlashes(blip, true)
    BeginTextCommandSetBlipName('STRING')
    AddTextComponentString('Police Alert: ' .. streetName)
    EndTextCommandSetBlipName(blip)

    SetTimeout(Config.BlipDuration, function()
        if DoesBlipExist(blip) then RemoveBlip(blip) end
    end)
end)`,
  },
  {
    name: 'fxmanifest.lua',
    content: `fx_version 'cerulean'
game 'gta5'
lua54 'yes'

author 'ScriptForge'
description 'Police Alert'
version '1.0.0'

shared_scripts { '@ox_lib/init.lua', 'config.lua' }
client_scripts { 'client.lua' }
server_scripts { 'server.lua' }

dependencies { 'ox_lib', 'qb-core' }`,
  },
];

const SCRIPT_HIGHLIGHTS = [
  'Job, duty and point checks validated server-side',
  'Cooldown keyed by citizenid, cleaned up on drop',
  'Config-driven values — no magic numbers in the logic',
];

function ScriptPreview() {
  const [index, setIndex] = useState(0);
  const codeRef = useRef<HTMLElement>(null);
  const file = SCRIPT_FILES[index];

  useEffect(() => {
    if (!codeRef.current) return;
    codeRef.current.textContent = file.content;
    codeRef.current.removeAttribute('data-highlighted');
    try { hljs.highlightElement(codeRef.current); } catch { /* ignore */ }
  }, [file]);

  return (
    <>
      <div className="flex items-center gap-1 px-3 sm:px-5 pt-3 overflow-x-auto">
        {SCRIPT_FILES.map((f, i) => (
          <button
            key={f.name}
            type="button"
            onClick={() => setIndex(i)}
            className={`rounded-t-lg px-3 py-2 text-xs font-mono whitespace-nowrap transition-colors ${
              i === index
                ? 'bg-[#111827] text-[#f0f0f5]'
                : 'text-[#71717a] hover:text-[#f0f0f5]'
            }`}
          >
            {f.name}
          </button>
        ))}
        <span className="ml-auto hidden pr-1 text-xs text-[#52525b] sm:block">
          {file.content.split('\n').length} lines
        </span>
      </div>

      <div className="max-h-[26rem] overflow-y-auto bg-[#111827]">
        <pre className="hljs-pre">
          <code ref={codeRef} className="language-lua" />
        </pre>
      </div>
    </>
  );
}

export default function Home() {
  // Live pack prices, so this page cannot quote a price checkout does not charge.
  // The static PLANS table above is the pre-fetch fallback; if the request fails
  // the page keeps rendering it rather than showing nothing.
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  useEffect(() => {
    let alive = true;
    apiFetch<unknown>('/credits/packs')
      .then((data) => { if (alive) setCatalog(parseCatalog(data)); })
      .catch(() => { /* keep the fallback */ });
    return () => { alive = false; };
  }, []);

  const plans = PLANS.map((p) => {
    const pack = catalog?.[p.key];
    if (!pack) return p;
    const eur = (cents: number) => `€${(cents / 100).toFixed(2)}`;
    const per = pack.amount_cents / 100 / pack.credits;
    const starter = catalog[PACK_KEYS[0]];
    const starterPer = starter.amount_cents / 100 / starter.credits;
    const savedPct = Math.round((1 - per / starterPer) * 100);
    return {
      ...p,
      price: eur(pack.amount_cents),
      bullets: [
        `${pack.credits} credits — €${per.toFixed(2)} each`,
        ...(savedPct > 0 ? [`Save ${savedPct}% per credit`] : []),
        ...p.bullets.slice(savedPct > 0 ? 2 : 1),
      ],
    };
  });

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
            AI-Powered · Built for FiveM
          </div>

          <h1 className="text-[clamp(2.8rem,9vw,6rem)] font-black leading-[0.92] tracking-tighter mb-7 font-display">
            <span style={{ color: '#f0f0f5' }}>Build Your</span><br />
            <span className="text-gradient">FiveM Server</span><br />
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

          <p className="text-[#3f3f50] text-sm">No subscription · Generations from 1 credit · Credits never expire</p>
        </motion.div>

        <motion.div
          {...fadeUp}
          className="relative max-w-3xl mx-auto mt-16"
        >
          <div className="grid grid-cols-3 gap-px bg-white/[0.05] rounded-2xl overflow-hidden border border-white/[0.07]">
            {[
              { n: '2',   l: 'AI Tools' },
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
              AI-powered tools built specifically for GTA RP admins and server developers.
            </p>
          </motion.div>

          <div className="grid sm:grid-cols-2 gap-4 max-w-3xl mx-auto">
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
              { n: 1, t: 'Create Your Account', d: 'Sign up and verify your email, then pick a credit pack. €4.99 gets you 10 credits — most scripts cost 1 on Standard, NUI-heavy multi-file resources are better on Advanced at 4. Credits never expire.' },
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
            <p className="text-[#71717a]">
              A complete FiveM resource generated from one sentence — statically validated, complete, and ready to test on your dev server.
            </p>
          </motion.div>

          <motion.div
            {...fadeUp}
            className="bg-[#0d0d13] border border-white/[0.07] rounded-2xl overflow-hidden shadow-2xl"
          >
            <div className="flex items-center gap-2 px-5 py-3.5 border-b border-white/[0.07] bg-[#0a0a10]">
              <div className="w-3 h-3 rounded-full bg-red-500/60" />
              <div className="w-3 h-3 rounded-full bg-yellow-500/60" />
              <div className="w-3 h-3 rounded-full bg-green-500/60" />
              <span className="ml-3 truncate text-[#71717a] text-xs font-mono">
                ScriptForge · QBCore · Police Alert
              </span>
              <div className="ml-auto flex shrink-0 items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-green-400 animate-pulse" />
                <span className="text-green-400 text-xs font-semibold font-display">Validated</span>
              </div>
            </div>

            <ScriptPreview />

            <div className="grid gap-3 border-t border-white/[0.07] px-6 py-5 sm:grid-cols-3">
              {SCRIPT_HIGHLIGHTS.map((item) => (
                <div key={item} className="flex items-start gap-2 text-xs text-[#a1a1aa]">
                  <span className="text-orange-400"><Icon name="check" /></span>
                  <span>{item}</span>
                </div>
              ))}
            </div>
          </motion.div>

          <div className="text-center mt-8">
            <Link to="/scriptforge" className="btn-primary px-8 py-3.5">Generate Your Own Script →</Link>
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
            <p className="text-[#71717a]">No subscription — buy credits once, spend them whenever. ScriptForge: Standard 1 credit, Advanced 4 credits, RPForge 2.0 6 credits per generation.</p>
          </motion.div>

          <div className="grid sm:grid-cols-3 gap-5">
            {plans.map((p, i) => (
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
                      <span className="text-orange-400 text-base"><Icon name="check" /></span> {b}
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
            Build complete FiveM resources with AI — 10 credits from €4.99, no subscription.
          </p>
          <Link to="/generator" className="btn-primary text-lg px-12 py-4 glow-pulse">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M13 10V3L4 14h7v7l9-11h-7z" />
            </svg>
            Start Building
          </Link>
        </motion.div>
      </section>
    </>
  );
}

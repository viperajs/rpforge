import Icon from '../components/Icon';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import hljs from 'highlight.js/lib/core';
import { apiFetch } from '../lib/api';
import { formatPrice as euro, parseCatalog, starterOffer, type Catalog, type PackKey } from '../lib/catalog';
import { useT } from '../lib/i18n';
import lua from 'highlight.js/lib/languages/lua';

if (!hljs.getLanguage('lua')) hljs.registerLanguage('lua', lua);

// Descriptions are i18n keys (lib/i18n.tsx).
const FEATURES = [
  { icon: <Icon name="code" />, title: 'FiveM Script Generator', desc: 'home.feature.script.desc', tags: ['ESX', 'QBCore', 'Qbox', 'Standalone'] },
  { icon: <Icon name="convert" />, title: 'Framework Converter', desc: 'home.feature.convert.desc', tags: ['Auto Convert', 'Preserve Logic'] },
];

// Prices come from GET /credits/packs (backend pricing.py) — the same source
// as the Pricing page, so the two can never show different numbers.
const PLANS: { key: PackKey; name: string; credits: number; blurb: string; bullets: string[]; featured: boolean }[] = [
  { key: 'starter', name: 'Starter', credits: 10,  blurb: 'Try the full toolkit on a real project.', bullets: ['All generators unlocked', 'Auto-validated scripts', 'Credits never expire'], featured: false },
  { key: 'builder', name: 'Builder', credits: 50,  blurb: 'For servers that ship every week.',       bullets: ['All generators unlocked', 'Credits never expire'], featured: true },
  { key: 'studio',  name: 'Studio',  credits: 150, blurb: 'For networks and RP studios.',            bullets: ['All generators unlocked', 'Credits never expire'], featured: false },
];

/**
 * Gameplay video slot for the demo section. Unset (the default) renders nothing
 * — the code window stands alone. To show a video, set VITE_DEMO_VIDEO_SRC (and
 * ideally VITE_DEMO_VIDEO_POSTER, a still shown before playback) in the
 * frontend env and rebuild.
 */
const DEMO_VIDEO_SRC: string = import.meta.env.VITE_DEMO_VIDEO_SRC || '';
const DEMO_VIDEO_POSTER: string = import.meta.env.VITE_DEMO_VIDEO_POSTER || '';

/** Price-derived bullets: per-credit cost and volume saving vs Starter at the prices that currently apply. */
function priceBullets(catalog: Catalog, key: PackKey): string[] {
  const pack = catalog[key];
  const per = (k: PackKey) => catalog[k].amount_cents / catalog[k].credits;
  const out = [`${pack.credits} credits — ${euro(per(key), pack.currency)} each`];
  const saving = Math.round((1 - per(key) / per('starter')) * 100);
  if (key !== 'starter' && saving > 0) out.push(`${saving}% cheaper per credit than Starter`);
  return out;
}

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
  const t = useT();
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  useEffect(() => {
    apiFetch<unknown>('/credits/packs').then((data) => setCatalog(parseCatalog(data))).catch(() => setCatalog(null));
  }, []);

  return (
    <>
      {/* HERO */}
      <section className="hero-gradient relative pt-8 sm:pt-10 pb-6 px-4 text-center overflow-hidden">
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
            // Below sm the hero's bottom edge is the button stack — keep these off it.
            { x: 'bottom-24 left-32 hidden sm:block', s: 'w-1 h-1',   c: 'bg-orange-400', o: 30, d: 1.4 },
            { x: 'bottom-16 right-40 hidden sm:block', s: 'w-1.5 h-1.5', c: 'bg-orange-500', o: 35, d: 0.3 },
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
          <div className="inline-flex items-center gap-2 bg-orange-500/10 border border-orange-500/20 rounded-full px-4 py-1.5 text-orange-400 text-xs font-semibold mb-5 tracking-wide uppercase font-display">
            <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-pulse" />
            AI-Powered · Built for FiveM
          </div>

          <h1 className="text-[clamp(2.8rem,min(9vw,11vh),6rem)] font-black leading-[0.92] tracking-tighter mb-5 font-display">
            <span style={{ color: '#f0f0f5' }}>Build Your</span><br />
            <span className="text-gradient">FiveM Server</span><br />
            <span style={{ color: '#f0f0f5' }}>with AI</span>
          </h1>

          <p className="text-lg sm:text-xl text-[#71717a] max-w-2xl mx-auto mb-6 leading-relaxed">
            {t('home.hero.subtitle')}
          </p>

          <div className="flex flex-col sm:flex-row gap-3 justify-center mb-4">
            <Link to="/scriptforge" className="btn-primary text-base px-8 py-3.5 glow-pulse">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M13 10V3L4 14h7v7l9-11h-7z" />
              </svg>
              Start Building
            </Link>
            <a href="#demo" className="btn-outline text-base px-8 py-3.5">See It In Action ↓</a>
          </div>

          <p className="text-[#3f3f50] text-sm">{t('home.hero.note')}</p>
        </motion.div>
      </section>

      {/* DEMO — straight under the hero buttons so the code window starts above
          the fold on a 1366×768 laptop. "See It In Action ↓" scrolls here. */}
      <section id="demo" className="scroll-mt-20 pb-24 px-4">
        <div className="max-w-5xl mx-auto">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.15 }}
            className="text-center mb-4"
          >
            <h2 className="text-xl sm:text-2xl font-black tracking-tight font-display">
              See It In Action
            </h2>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.2 }}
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

          {/* GAMEPLAY VIDEO SLOT — renders only when VITE_DEMO_VIDEO_SRC is set
              (see DEMO_VIDEO_SRC above). No placeholder: unset means no video. */}
          {DEMO_VIDEO_SRC && (
            <motion.div {...fadeUp} className="mt-8 overflow-hidden rounded-2xl border border-white/[0.07] bg-[#0d0d13] shadow-2xl">
              <video
                src={DEMO_VIDEO_SRC}
                poster={DEMO_VIDEO_POSTER || undefined}
                controls
                muted
                playsInline
                preload="none"
                className="block w-full"
              />
            </motion.div>
          )}

          <div className="text-center mt-8">
            <Link to="/scriptforge" className="btn-primary px-8 py-3.5">Generate Your Own Script →</Link>
          </div>
        </div>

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
                <p className="text-[#71717a] text-sm leading-relaxed mb-4">{t(f.desc)}</p>
                <div className="flex flex-wrap gap-1.5">
                  {f.tags.map((tag) => (
                    <span key={tag} className="badge badge-amber">{tag}</span>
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
              { n: 1, t: 'Create Your Account', d: 'Sign up and verify your email, then pick a credit pack. €5 gets you 10 full resources, and credits never expire.' },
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
            <p className="text-[#71717a]">No subscription — buy credits once, spend them whenever. ScriptForge: Standard 1 credit, Advanced 4 credits, RPForge 2.0 8 credits per generation.</p>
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
                className={`card card-hover flex flex-col ${p.featured ? 'plan-featured' : ''}`}
              >
                {p.featured && (
                  <div className="absolute -top-3.5 left-1/2 -translate-x-1/2">
                    <span className="bg-gradient-to-r from-orange-500 to-red-500 text-white text-xs font-black px-4 py-1 rounded-full shadow-lg font-display whitespace-nowrap">
                      {t('pricing.bestValue')}
                    </span>
                  </div>
                )}
                <div className={`font-bold text-xs tracking-widest uppercase mb-3 font-display ${
                  p.featured ? 'text-orange-400' : 'text-[#71717a]'
                }`}>
                  {p.name}
                </div>
                {catalog?.[p.key].discount_pct ? (
                  <span className="self-start mb-2 text-green-400 text-xs font-bold bg-green-500/10 border border-green-500/20 rounded-full px-2 py-0.5">
                    -{catalog[p.key].discount_pct}%
                  </span>
                ) : null}
                <div className="flex items-end gap-1 mb-2">
                  <span className="text-5xl font-black text-[#f0f0f5] font-display">
                    {catalog ? euro(catalog[p.key].amount_cents, catalog[p.key].currency) : '—'}
                  </span>
                  <span className="text-[#71717a] text-sm pb-2">one-time</span>
                </div>
                {catalog?.[p.key].launch_cents != null && (
                  <div className="text-[#71717a] text-sm mb-1">
                    {euro(catalog[p.key].regular_cents, catalog[p.key].currency)} after launch
                  </div>
                )}
                <p className="text-[#71717a] text-sm mb-6">{p.blurb}</p>
                <ul className="space-y-2.5 flex-1">
                  {[...(catalog ? priceBullets(catalog, p.key) : []), ...p.bullets].map((b) => (
                    <li key={b} className="flex items-center gap-2.5 text-sm text-[#c4c4d4]">
                      <span className="text-orange-400 text-base"><Icon name="check" /></span> {b}
                    </li>
                  ))}
                </ul>
                <Link
                  to="/pricing"
                  className={`mt-7 text-center justify-center text-sm ${
                    p.featured ? 'btn-primary' : 'btn-outline'
                  }`}
                >
                  {t('pricing.getCredits').replace('{n}', String(p.credits))}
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
            Join FiveM server owners using AI to build complete resources — {catalog ? starterOffer(catalog) : 'prepaid credits'}, no subscription.
          </p>
          <Link to="/scriptforge" className="btn-primary text-lg px-12 py-4 glow-pulse">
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

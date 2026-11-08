import Icon, { type IconName } from '../components/Icon';
import { useEffect, useRef, useState, useContext } from 'react';
import { Link } from 'react-router-dom';
import hljs from 'highlight.js/lib/core';
import lua from 'highlight.js/lib/languages/lua';
import { apiFetch } from '../lib/api';
import { PrerenderCatalog } from '../lib/prerenderCatalog';
import { formatPrice, generationsText, parseCatalog, PACK_KEYS, type Catalog, type PackKey } from '../lib/catalog';
import LeadCapture from '../components/LeadCapture';
import { HalloweenHero } from '../components/Halloween';
import { useT } from '../lib/i18n';
import { SCRIPT_FILES } from '../lib/demoScript';
import { creditsText, useTiers } from '../lib/scriptforge';
import { FRAMEWORKS, FrameworkMark } from '../components/FrameworkPicker';
import { LANDING_LINK_LABELS } from '../lib/landingPages';

if (!hljs.getLanguage('lua')) hljs.registerLanguage('lua', lua);

const CONVERT_LINK = '/scriptforge?mode=convert';
const FIX_LINK = '/scriptforge?mode=fix';

/** The per-framework generator pages, linked under the hero's framework cards. */
const FRAMEWORK_PAGES = ['/qbcore-script-generator', '/esx-script-generator', '/qbox-script-generator'];

const PACK_NAMES: Record<PackKey, string> = { starter: 'Starter', builder: 'Builder' };

const FRAMEWORK_NOTE: Record<(typeof FRAMEWORKS)[number], string> = {
  QBCore: 'qb-core',
  ESX: 'es_extended',
  Qbox: 'qbx_core',
  Standalone: 'No framework',
};

const STEPS: { title: string; body: string }[] = [
  { title: 'Pick a framework and model', body: 'QBCore, ESX, Qbox or Standalone. Standard for most scripts; Advanced and RPForge 2.0 for bigger ones.' },
  { title: 'Describe the script', body: 'Plain words, English or Bulgarian. Turn on Plan to see and edit a free plan first.' },
  { title: 'Get every file', body: 'Watch the files being written, then download the zip, read the README, or deploy it.' },
];

const FEATURES: { icon: IconName; title: string; body: string }[] = [
  { icon: 'code', title: 'The whole resource', body: 'fxmanifest, client, server, config and NUI files — not a snippet to finish yourself.' },
  { icon: 'shield', title: 'Checked automatically', body: 'Every build is compiled as Lua 5.4 and run through FiveM security and manifest checks. A draft that fails is corrected once before you get it.' },
  { icon: 'clipboard', title: 'README in every script', body: 'Install steps, dependencies, config notes and the check results, in the zip.' },
  { icon: 'lightbulb', title: 'Free script plans', body: 'Plan on: see the files, events, config options and dependencies first, edit them, then generate.' },
  { icon: 'server', title: 'Deploy to Server', body: 'Pair your FiveM server once, then send a script to it from its result card.' },
  { icon: 'credits', title: 'Pay only for what\'s delivered', body: 'A build that comes back incomplete, or whose Lua still won\'t compile after the automatic retry, is not delivered and costs nothing. Each button shows its price first.' },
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
    <div className="result shadow-2xl">
      <div className="flex items-center gap-2 px-4 py-3 border-b border-line">
        <span className="fw-badge fw-qbcore">QBCore</span>
        <span className="truncate text-xs text-subtle">Example output · Police alert</span>
      </div>
      <div className="result-tabs" role="tablist" aria-label="Example files">
        {SCRIPT_FILES.map((f, i) => (
          <button
            key={f.name}
            type="button"
            role="tab"
            aria-selected={i === index}
            onClick={() => setIndex(i)}
            className={`chat-file-tab ${i === index ? 'is-active' : ''}`}
          >
            {f.name}
          </button>
        ))}
      </div>
      <div className="max-h-[22rem] overflow-y-auto bg-[#111827]">
        <pre className="hljs-pre"><code ref={codeRef} className="language-lua" /></pre>
      </div>
    </div>
  );
}

export default function Home() {
  const t = useT();
  const { tiers } = useTiers();
  // The prerender's build-time prices; null in the browser (lib/prerenderCatalog.ts).
  const [catalog, setCatalog] = useState<Catalog | null>(useContext(PrerenderCatalog));
  useEffect(() => {
    apiFetch<unknown>('/credits/packs').then((data) => setCatalog(parseCatalog(data))).catch(() => setCatalog(null));
  }, []);

  const standard = tiers?.standard;
  const pro = tiers?.pro;
  const advanced = tiers?.advanced;
  // What the free credit covers in Fix mode: the smallest Standard fix bracket (/models/tiers).
  const firstFix = standard?.fix?.slice().sort((a, b) => a.max_bytes - b.max_bytes)[0];
  const wholeResource = advanced ?? catalog?.tiers.advanced;

  return (
    <>
      {/* HERO — fills the screen below the 4rem navbar; grows past it when the content is taller */}
      <section className="relative flex min-h-[calc(100svh-4rem)] flex-col overflow-hidden border-b border-line">
        <div
          className="pointer-events-none absolute inset-0"
          aria-hidden="true"
          style={{ background: 'radial-gradient(ellipse 70% 60% at 85% 0%, rgba(249,115,22,0.10), transparent 60%)' }}
        />
        <HalloweenHero />
        <div className="page relative flex flex-1 flex-col justify-center gap-12 py-12 sm:py-16">
          <div className="grid gap-12 lg:grid-cols-[1.05fr_1fr] lg:items-center">
            <div>
              <div className="eyebrow mb-5">FiveM script generator</div>
              <h1 className="h-display">
                Describe a FiveM script.<br />
                <span className="text-gradient">Get every file.</span>
              </h1>
              <p className="lead mt-5 max-w-xl">
                RP Forge writes complete resources for QBCore, ESX, Qbox or Standalone — checked automatically, with a
                README, ready to test on your dev server. Already have a script? Convert it to another framework, or fix it from its
                console error.
              </p>
              {/* Three large buttons overflow the hero column: the generator gets a row of its own. */}
              <div className="mt-8 flex flex-col gap-3 sm:items-start">
                <Link to="/scriptforge" className="btn-primary btn-lg"><Icon name="sparkles" /> Open ScriptForge</Link>
                <div className="flex flex-col gap-3 sm:flex-row">
                  <Link to={FIX_LINK} className="btn-outline btn-lg"><Icon name="wrench" /> Fix my script</Link>
                  <Link to={CONVERT_LINK} className="btn-outline btn-lg"><Icon name="convert" /> Convert a script</Link>
                </div>
              </div>
              <p className="mt-4 text-sm text-subtle">{t('home.hero.note')}</p>
            </div>
            <ScriptPreview />
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {FRAMEWORKS.map((fw) => (
              <div key={fw} className="card-quiet flex items-center gap-3 !p-4">
                <FrameworkMark framework={fw} size={26} />
                <div className="min-w-0">
                  <div className="font-display font-semibold leading-tight">{fw}</div>
                  <div className="mono text-xs text-subtle">{FRAMEWORK_NOTE[fw]}</div>
                </div>
              </div>
            ))}
          </div>
          <p className="-mt-8 text-sm text-subtle">
            How it writes for each framework:{' '}
            {FRAMEWORK_PAGES.map((path, i) => (
              <span key={path}>
                {i > 0 && ' · '}
                <Link to={path} className="link">{LANDING_LINK_LABELS[path]}</Link>
              </span>
            ))}
          </p>
        </div>
      </section>

      {/* HOW IT WORKS */}
      <section className="page section">
        <div className="max-w-2xl">
          <div className="eyebrow mb-3">How it works</div>
          <h2 className="h-section">Three steps, one chat</h2>
          <p className="lead mt-3">ScriptForge is a chat. Ask for changes in the same conversation; every chat and its files stay in your history.</p>
        </div>
        <ol className="mt-10 grid gap-4 md:grid-cols-3">
          {STEPS.map((s, i) => (
            <li key={s.title} className="card">
              <span className="step-num">{i + 1}</span>
              <h3 className="h-card mt-4">{s.title}</h3>
              <p className="mt-2 text-sm text-muted">{s.body}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* WHAT YOU GET */}
      <section className="border-y border-line bg-surface/60">
        <div className="page section">
          <div className="max-w-2xl">
            <div className="eyebrow mb-3">What you get</div>
            <h2 className="h-section">Built to run on a real server</h2>
          </div>
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f) => (
              <div key={f.title} className="card">
                <span className="icon-tile"><Icon name={f.icon} /></span>
                <h3 className="h-card mt-4">{f.title}</h3>
                <p className="mt-2 text-sm text-muted">{f.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CONVERTER */}
      <section className="page section">
        <div className="card card-accent grid gap-8 md:grid-cols-[1.2fr_1fr] md:items-center">
          <div>
            <div className="eyebrow mb-3">Framework Converter</div>
            <h2 className="h-section">Convert an existing script</h2>
            <p className="lead mt-3">
              Attach a resource written for one framework and get it ported to another: the converter is told to keep every
              check and message and to switch to the new framework's functions. Compare the result with your original.
            </p>
            <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-3">
              <Link to={CONVERT_LINK} className="btn-primary"><Icon name="convert" /> Convert a script</Link>
              <Link to="/fivem-framework-converter" className="link text-sm">What changes between QBCore, ESX and Qbox</Link>
            </div>
          </div>
          <ol className="flex flex-col gap-3">
            {['Attach the .zip', 'Pick From and To', 'See the price, then Convert'].map((s, i) => (
              <li key={s} className="card-quiet flex items-center gap-3 !p-4">
                <span className="step-num">{i + 1}</span>
                <span className="font-medium">{s}</span>
              </li>
            ))}
            <li className="px-1 text-sm text-subtle">
              {standard && advanced
                ? `A single file costs ${creditsText(standard.credits)}; a whole resource costs ${creditsText(advanced.credits)}.`
                : ' '}
            </li>
          </ol>
        </div>
      </section>

      {/* PRICING */}
      <section className="border-t border-line">
        <div className="page section">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="max-w-2xl">
              <div className="eyebrow mb-3">Pricing</div>
              <h2 className="h-section">Pay for what you generate</h2>
              <p className="lead mt-3">
                Buy a credit pack once, or get credits every month. {standard && advanced && pro
                  ? `A script costs ${creditsText(standard.credits)} on ${standard.label}, ${creditsText(advanced.credits)} on ${advanced.label} and ${creditsText(pro.credits)} on ${pro.label}. Planning a script is free.`
                  : 'Planning a script is free.'}
              </p>
            </div>
            <Link to="/pricing" className="btn-outline">See pricing</Link>
          </div>
          <div className="mt-10 grid gap-4 sm:grid-cols-3">
            {PACK_KEYS.map((key) => {
              const pack = catalog?.[key];
              return (
                <Link key={key} to="/pricing" className="card card-link">
                  <div className="font-display font-semibold">{PACK_NAMES[key]}</div>
                  <div className="mt-4 font-display text-4xl font-bold tabular-nums">
                    {pack ? formatPrice(pack.amount_cents, pack.currency) : '—'}
                  </div>
                  <div className="mt-1 text-sm text-subtle">
                    {pack ? `${pack.total_credits} credits · ${formatPrice(Math.round(pack.amount_cents / pack.total_credits), pack.currency)} per credit` : ' '}
                  </div>
                  {pack && catalog && <div className="mt-1 text-sm text-subtle">{generationsText(pack.total_credits, catalog.tiers)}</div>}
                </Link>
              );
            })}
            <Link to="/pricing#monthly" className="card card-link">
              <div className="font-display font-semibold">Monthly</div>
              <div className="mt-4 font-display text-4xl font-bold tabular-nums">
                {catalog ? formatPrice(catalog.subscription.options[0].amount_cents, catalog.subscription.currency) : '—'}
              </div>
              <div className="mt-1 text-sm text-subtle">
                {catalog ? `from ${catalog.subscription.min_credits} credits a month, up to ${catalog.subscription.max_credits}` : ''}
              </div>
              <div className="mt-1 text-sm text-subtle">Cancel any time</div>
            </Link>
          </div>
          <p className="mt-6 text-sm text-subtle">Pack credits never expire. Prices in EUR.</p>
          <LeadCapture className="mt-8 max-w-2xl" />
        </div>
      </section>

      {/* CTA */}
      <section className="page section text-center">
        <h2 className="h-section">Start with one free credit</h2>
        <p className="lead mx-auto mt-3 max-w-xl">
          Verify your email and it's yours: one Standard build, one single-file conversion or one
          {firstFix?.credits === 1 ? ` fix of up to ${firstFix.max_bytes / 1000} KB of code` : ' small fix'}.
          {wholeResource ? ` A whole-resource conversion is ${creditsText(wholeResource.credits)}, however many files it has.` : ''}
        </p>
        <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row sm:flex-wrap">
          <Link to="/scriptforge" className="btn-primary btn-lg"><Icon name="sparkles" /> Open ScriptForge</Link>
          <Link to={FIX_LINK} className="btn-outline btn-lg"><Icon name="wrench" /> Fix my script</Link>
          <Link to={CONVERT_LINK} className="btn-outline btn-lg"><Icon name="convert" /> Convert a script</Link>
        </div>
      </section>
    </>
  );
}

import { useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import CtaBand from '../components/CtaBand';
import Icon from '../components/Icon';
import LeadCapture from '../components/LeadCapture';
import { HalloweenHero } from '../components/Halloween';
import { ChristmasHero, useChristmas } from '../components/Christmas';
import { FRAMEWORKS, FrameworkMark } from '../components/FrameworkPicker';
import BuildReplay from '../components/home/BuildReplay';
import Checks from '../components/home/Checks';
import GameClip from '../components/home/GameClip';
import Prompt from '../components/home/Prompt';
import Showcase from '../components/home/Showcase';
import Tools from '../components/home/Tools';
import { apiFetch } from '../lib/api';
import { formatPrice, generationsText, parseCatalog, PACK_KEYS, type Catalog, type PackKey, type TierCosts } from '../lib/catalog';
import { msToTableSwitch } from '../lib/priceTable';
import { useT } from '../lib/i18n';
import { LANDING_LINK_LABELS, OX_STACK_LINE } from '../lib/landingPages';
import { PrerenderCatalog } from '../lib/prerenderCatalog';
import { BUILD_CATALOG_V2 } from '../lib/buildCatalogV2';
import { freeStart, isV2Catalog, parseCatalogV2, perCredit, signupNote, type CatalogV2 } from '../lib/creditsV2';
import { creditsText, useTiers } from '../lib/scriptforge';

const CONVERT_LINK = '/scriptforge?mode=convert';
const FIX_LINK = '/scriptforge?mode=fix';

const FRAMEWORK_PAGES: Partial<Record<(typeof FRAMEWORKS)[number], string>> = {
  QBCore: '/qbcore-script-generator',
  ESX: '/esx-script-generator',
  Qbox: '/qbox-script-generator',
};

const PACK_NAMES: Record<PackKey, string> = { starter: 'Starter', builder: 'Builder' };

const FRAMEWORK_NOTE: Record<(typeof FRAMEWORKS)[number], string> = {
  QBCore: 'qb-core',
  ESX: 'es_extended',
  Qbox: 'qbx_core',
  Standalone: 'No framework',
};

/** What "not delivered, not charged" covers (backend main.py's charging rule). */
const CHARGE_RULES = [
  'A build that comes back incomplete is not delivered and costs nothing.',
  'Lua that still won\'t compile after the automatic retry: not delivered, not charged.',
  'Closing the tab while the code is still being written cancels the build, and nothing is charged.',
  'Each button shows its price before you press it. Planning a script is free.',
];

/** A section's title at the left, what it is about beside it. */
function SectionHead({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="sec-head">
      <h2 className="h-section">{title}</h2>
      {children && <p className="lead">{children}</p>}
    </div>
  );
}

/** One pack or plan on Home: what it is at the left, its price at the right. */
function PackRow({ to, name, price, lines }: { to: string; name: string; price: string; lines: string[] }) {
  return (
    <Link to={to} className="pack-card">
      <span className="pack-name">{name}</span>
      <span className="pack-price">{price}</span>
      {lines.map((line) => <span key={line} className="pack-sub">{line}</span>)}
    </Link>
  );
}

/** The home page. A prompt to start from, and the product itself instead of
 * claims about it: in-game
 * footage of a resource built with it, a replay of one real build with what
 * the checks found in it, more resources made with it, then every tool and
 * what it costs. Prerendered (prerender.ts): every section is complete in the
 * static HTML, the replay on its delivered result. */
export default function Home() {
  const t = useT();
  const { tiers } = useTiers();
  const christmas = useChristmas();
  // The prerender's build-time prices; null in the browser (lib/prerenderCatalog.ts).
  const [catalog, setCatalog] = useState<Catalog | null>(useContext(PrerenderCatalog));
  // Credits v2, only once the server says it is live: the catalog the build
  // read from it until this page's own read answers (lib/buildCatalogV2.ts).
  const [v2, setV2] = useState<CatalogV2 | null>(BUILD_CATALOG_V2);
  // When, on the visitor's clock, the server's catalog arrived (0: not yet).
  const [readAt, setReadAt] = useState(0);
  const loadCatalog = useCallback(() => {
    apiFetch<unknown>('/credits/packs').then((data) => {
      if (isV2Catalog(data)) { setV2(parseCatalogV2(data)); setCatalog(null); return; }
      setV2(null);
      setCatalog(parseCatalog(data));
      setReadAt(Date.now());
    }).catch(() => { setCatalog(null); setV2(null); });
  }, []);
  useEffect(loadCatalog, [loadCatalog]);
  // A price table that takes over while the page is open (pricing.py
  // PRICE_TABLES): ask the server again at that moment, on its own clock.
  useEffect(() => {
    if (!catalog || !readAt) return;
    const left = msToTableSwitch(catalog.price_table, catalog.promo.server_now, readAt, Date.now());
    if (!(left > 0) || left > 2_147_000_000) return;
    const id = window.setTimeout(loadCatalog, left + 1000);
    return () => window.clearTimeout(id);
  }, [catalog, readAt, loadCatalog]);

  // The tier prices: the chat's own once they load, the catalog's until then.
  const costs: TierCosts | null = tiers?.standard && tiers.advanced && tiers.pro
    ? { standard: tiers.standard, advanced: tiers.advanced, pro: tiers.pro }
    : v2?.tiers ?? catalog?.tiers ?? null;
  const start = v2 ? freeStart(v2.signup_credits) : null;
  // What the free credit covers in Fix mode: the smallest Standard fix bracket (/models/tiers).
  const firstFix = tiers?.standard?.fix?.slice().sort((a, b) => a.max_bytes - b.max_bytes)[0];

  return (
    <>
      {/* HERO: the claim, a prompt that opens in ScriptForge, and a resource
          built with it running in game. */}
      <section className="band-hot relative overflow-hidden">
        <HalloweenHero />
        <ChristmasHero />
        <div className={`page relative pt-10 sm:pt-14 ${christmas ? 'pb-14 sm:pb-24' : 'pb-14 sm:pb-20'}`}>
          <div className="hero-in">
            <h1 className="home-title"><span>Describe a script. </span><span className="text-accent">Get every file.</span></h1>
          </div>
          <p className="lead mt-5 max-w-4xl sm:mt-6">
            RP Forge builds complete FiveM resources from plain words: manifest, client, server, config, NUI, SQL
            and a README, checked before you get them.
          </p>
          <div className="mt-6 sm:mt-8"><Prompt /></div>
          <p className="mt-3 text-muted">
            {v2 ? signupNote(v2.signup_credits) : t('home.hero.note')} Already have a script?{' '}
            <Link to={FIX_LINK} className="link">Fix it</Link> or <Link to={CONVERT_LINK} className="link">convert it</Link>.
          </p>

          <div className="hero-show mt-8 sm:mt-10">
            <GameClip />
            <ul className="fw-stack" aria-label="Supported frameworks">
              {FRAMEWORKS.map((fw) => {
                const path = FRAMEWORK_PAGES[fw];
                const label = (
                  <>
                    <FrameworkMark framework={fw} size={36} />
                    <span className="min-w-0">
                      <b>{fw}</b>
                      <small>{FRAMEWORK_NOTE[fw]}</small>
                    </span>
                  </>
                );
                return (
                  <li key={fw} className="band-night">
                    {path ? (
                      <Link to={path} className="fw-cell" aria-label={LANDING_LINK_LABELS[path]}>
                        {label}<Icon name="arrowRight" className="fw-arrow" />
                      </Link>
                    ) : <div className="fw-cell">{label}</div>}
                  </li>
                );
              })}
            </ul>
          </div>
          <p className="mt-4 text-sm text-subtle">{OX_STACK_LINE}</p>
        </div>
      </section>

      {/* HOW IT WORKS: one real build, replayed. */}
      <section className="band-paper pixel-edge"><div className="page section">
        <SectionHead title="Watch a real build, start to finish">
          ScriptForge is a chat. This is one of its builds, replayed: the description, the files it wrote and the
          checks they went through. Ask for changes in the same conversation.
        </SectionHead>
        <div className="mt-8 sm:mt-12">
          <BuildReplay tier={costs?.standard} />
        </div>
      </div></section>

      {/* THE CHECKS, and what they caught in that build. */}
      <section className="band-quiet pixel-edge"><div className="page section">
        <SectionHead title="Checked before you get it">
          Every build goes through the same five stages before it reaches you. A draft that fails is corrected once;
          Lua that still won't compile after that is not delivered and not charged.
        </SectionHead>
        <div className="mt-8 sm:mt-12">
          <Checks />
        </div>
        <p className="mt-6 max-w-3xl text-sm text-subtle sm:mt-8">{t('verify.disclaimer')} Test on a dev server first.</p>
      </div></section>

      {/* MADE WITH RP FORGE */}
      <section className="band-night pixel-edge"><div className="page section">
        <SectionHead title="What it looks like in game">
          Two resources built with RP Forge: a HUD, in in-game screenshots, and a phone app. Both are free to download.
        </SectionHead>
        <div className="mt-8 sm:mt-12">
          <Showcase />
        </div>
      </div></section>

      {/* THE TOOLS */}
      <section className="band-paper pixel-edge"><div className="page section">
          <SectionHead title="One chat, every tool">
            Generate, convert and fix in the same conversation, then change the result by asking. Already have a
            resource from somewhere else? The Script Checker reads it for free.
          </SectionHead>
          <div className="mt-8 sm:mt-12">
            <Tools tiers={costs} actions={v2?.actions} />
          </div>
      </div></section>

      {/* THE PRICES */}
      <section className="band-quiet pixel-edge"><div className="page section">
          <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-20">
            <div>
              <h2 className="h-section">Pay only for what's delivered</h2>
              <p className="lead mt-4">
                {v2 ? 'Pick a monthly plan, or buy the Starter pack once. ' : 'Buy a credit pack once, or get credits every month. '}{costs
                  ? `A script costs ${creditsText(costs.standard.credits)} on ${costs.standard.label}, ${creditsText(costs.advanced.credits)} on ${costs.advanced.label} and ${creditsText(costs.pro.credits)} on ${costs.pro.label}.`
                  : ''}
              </p>
              <ul className="rule-list mt-6 sm:mt-8">
                {CHARGE_RULES.map((rule) => (
                  <li key={rule}><Icon name="check" /><span>{rule}</span></li>
                ))}
              </ul>
            </div>

            <div>
              <div className="packs">
                {v2 ? (
                  <>
                    {v2.plans.map((p) => (
                      <PackRow key={p.key} to="/pricing" name={p.label} price={formatPrice(p.amount_cents, p.currency)} lines={[
                        `${p.credits} credits a month, ${perCredit(p.amount_cents, p.credits, p.currency)} each`,
                        generationsText(p.credits, v2.tiers),
                      ]} />
                    ))}
                    {v2.packs.map((p) => (
                      <PackRow key={p.key} to="/pricing" name={p.label} price={formatPrice(p.amount_cents, p.currency)} lines={[
                        `${p.credits} credits, one-time, ${perCredit(p.amount_cents, p.credits, p.currency)} each`,
                        generationsText(p.credits, v2.tiers),
                      ]} />
                    ))}
                  </>
                ) : (
                  <>
                    {PACK_KEYS.map((key) => {
                      const pack = catalog?.[key];
                      return (
                        <PackRow key={key} to="/pricing" name={PACK_NAMES[key]}
                          price={pack ? formatPrice(pack.amount_cents, pack.currency) : '—'}
                          lines={pack && catalog ? [
                            `${pack.total_credits} credits, ${formatPrice(Math.round(pack.amount_cents / pack.total_credits), pack.currency)} each`,
                            generationsText(pack.total_credits, catalog.tiers),
                          ] : []} />
                      );
                    })}
                    <PackRow to="/pricing#monthly" name="Monthly"
                      price={catalog ? formatPrice(catalog.subscription.options[0].amount_cents, catalog.subscription.currency) : '—'}
                      lines={catalog ? [
                        `From ${catalog.subscription.min_credits} credits a month, up to ${catalog.subscription.max_credits}`,
                        'Cancel any time',
                      ] : []} />
                  </>
                )}
              </div>
              <div className="mt-6 flex flex-wrap items-center justify-between gap-4">
                <p className="text-sm text-subtle">
                  {v2 ? 'Starter pack credits never expire. Monthly credits roll over once. Prices in EUR.' : 'Pack credits never expire. Prices in EUR.'}
                </p>
                <Link to="/pricing" className="btn-outline">See pricing</Link>
              </div>
            </div>
          </div>
      </div></section>

      {/* THE CALL TO START */}
      <CtaBand
        title={start ? start.title : 'Start with one free credit'}
        body={start ? start.body : (
          <>
            Verify your email and it's yours: one Standard build, one single-file conversion or one
            {firstFix?.credits === 1 ? ` fix of up to ${firstFix.max_bytes / 1000} KB of code` : ' small fix'}.
            {costs ? ` A whole-resource conversion is ${creditsText(costs.advanced.credits)}, however many files it has.` : ''}
          </>
        )}
      >
        <Link to="/scriptforge" className="btn-primary btn-lg">Open ScriptForge <Icon name="arrowRight" /></Link>
      </CtaBand>

      <div className="page py-10 sm:py-14 empty:hidden"><LeadCapture /></div>
    </>
  );
}

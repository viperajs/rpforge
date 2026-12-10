import { useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import Icon from '../components/Icon';
import LeadCapture from '../components/LeadCapture';
import { HalloweenHero } from '../components/Halloween';
import { ChristmasHero } from '../components/Christmas';
import { FRAMEWORKS, FrameworkMark } from '../components/FrameworkPicker';
import BuildReplay from '../components/home/BuildReplay';
import Checks from '../components/home/Checks';
import GameClip from '../components/home/GameClip';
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

function SectionHead({ eyebrow, title, children }: { eyebrow: string; title: string; children?: ReactNode }) {
  return (
    <div className="max-w-3xl">
      <div className="eyebrow mb-4">{eyebrow}</div>
      <h2 className="h-section">{title}</h2>
      {children && <p className="lead mt-4">{children}</p>}
    </div>
  );
}

/** The home page. It shows the product instead of describing it: in-game
 * footage of a resource built with it, a replay of one real build with what
 * the checks found in it, more resources made with it, then every tool and
 * what it costs. Prerendered (prerender.ts): every section is complete in the
 * static HTML, the replay on its delivered result. */
export default function Home() {
  const t = useT();
  const { tiers } = useTiers();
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
      {/* HERO: the claim, and a resource built with the product running in game. */}
      {/* The whole screen under the sticky navbar (64px + its border). */}
      <section className="relative flex min-h-[calc(100svh-65px)] flex-col overflow-hidden border-b border-line">
        <div className="ground" aria-hidden="true" />
        <HalloweenHero />
        <ChristmasHero />
        <div className="page relative my-auto pb-8 pt-9 sm:pb-10 sm:pt-12 lg:pt-16">
          <div className="grid items-center gap-7 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)] lg:gap-12">
            <div>
              <div className="eyebrow mb-4">FiveM script generator</div>
              <h1 className="home-title">
                Describe a script.<br />
                <span>Get every file.</span>
              </h1>
              <p className="mt-5 max-w-md text-base leading-relaxed text-muted sm:text-lg">
                Tell ScriptForge what you want to build. Get a complete FiveM resource with automated checks and a README, ready to test on your server.
              </p>
              <div className="home-actions mt-6">
                <Link to="/scriptforge" className="btn-primary home-start">
                  Open ScriptForge <Icon name="arrowRight" />
                </Link>
                <p className="home-note mt-3 text-sm text-muted">{v2 ? signupNote(v2.signup_credits) : t('home.hero.note')}</p>
                <div className="home-tools">
                  <Link to={FIX_LINK} className="home-tool"><Icon name="wrench" />Fix my script</Link>
                  <Link to={CONVERT_LINK} className="home-tool"><Icon name="convert" />Convert a script</Link>
                </div>
              </div>
            </div>
            <GameClip />
          </div>

          <ul className="fw-strip mt-8 lg:mt-12" aria-label="Supported frameworks">
            {FRAMEWORKS.map((fw) => {
              const path = FRAMEWORK_PAGES[fw];
              const label = (
                <>
                  <FrameworkMark framework={fw} size={26} />
                  <span className="min-w-0">
                    <span className="block font-display font-semibold leading-tight">{fw}</span>
                    <span className="mono block text-xs text-muted">{FRAMEWORK_NOTE[fw]}</span>
                  </span>
                </>
              );
              return (
                <li key={fw}>
                  {path ? (
                    <Link to={path} className="fw-cell" aria-label={LANDING_LINK_LABELS[path]}>
                      {label}<Icon name="arrowRight" className="fw-arrow" />
                    </Link>
                  ) : <div className="fw-cell">{label}</div>}
                </li>
              );
            })}
          </ul>
          <p className="mt-2 text-sm text-subtle">{OX_STACK_LINE}</p>
        </div>
      </section>

      {/* HOW IT WORKS: one real build, replayed. */}
      <section className="page section">
        <SectionHead eyebrow="How it works" title="Watch a real build, start to finish">
          ScriptForge is a chat. This is one of its builds, replayed: the description, the files it wrote and the
          checks they went through. Ask for changes in the same conversation; every chat and its files stay in your
          history.
        </SectionHead>
        <div className="mt-7 sm:mt-10">
          <BuildReplay tier={costs?.standard} />
        </div>
      </section>

      {/* THE CHECKS, and what they caught in that build. */}
      <section className="border-y border-line bg-surface/60">
        <div className="page section">
          <SectionHead eyebrow="Automated checks" title="Checked before you get it">
            Every build goes through the same five stages before it reaches you. A draft that fails is corrected once;
            Lua that still won't compile after that is not delivered and not charged.
          </SectionHead>
          <div className="mt-7 sm:mt-10">
            <Checks />
          </div>
          <p className="mt-6 max-w-3xl text-sm text-subtle sm:mt-8">{t('verify.disclaimer')} Test on a dev server first.</p>
        </div>
      </section>

      {/* MADE WITH RP FORGE */}
      <section className="page section">
        <SectionHead eyebrow="Made with RP Forge" title="What it looks like in game">
          Two resources built with RP Forge: a HUD, in in-game screenshots, and a phone app.
        </SectionHead>
        <div className="mt-7 sm:mt-10">
          <Showcase />
        </div>
      </section>

      {/* THE TOOLS */}
      <section className="border-y border-line bg-surface/60">
        <div className="page section">
          <SectionHead eyebrow="The tools" title="One chat, every tool">
            Generate, convert and fix in the same conversation, then change the result by asking. Already have a
            resource from somewhere else? The Script Checker reads it for free.
          </SectionHead>
          <div className="mt-7 sm:mt-10">
            <Tools tiers={costs} actions={v2?.actions} />
          </div>
        </div>
      </section>

      {/* PRICING */}
      <section className="page section">
        <div className="grid gap-10 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] lg:gap-14">
          <div>
            <div className="eyebrow mb-4">Pricing</div>
            <h2 className="h-section">Pay only for what's delivered</h2>
            <p className="lead mt-4">
              {v2 ? 'Pick a monthly plan, or buy the Starter pack once. ' : 'Buy a credit pack once, or get credits every month. '}{costs
                ? `A script costs ${creditsText(costs.standard.credits)} on ${costs.standard.label}, ${creditsText(costs.advanced.credits)} on ${costs.advanced.label} and ${creditsText(costs.pro.credits)} on ${costs.pro.label}.`
                : ''}
            </p>
            <ul className="rule-list mt-6 sm:mt-7">
              {CHARGE_RULES.map((rule) => (
                <li key={rule}><Icon name="check" /><span>{rule}</span></li>
              ))}
            </ul>
            <Link to="/pricing" className="btn-outline mt-6 w-full sm:mt-8 sm:w-auto">See pricing</Link>
          </div>

          <div>
            {v2 ? (
              <div className="grid gap-2.5 sm:grid-cols-2 sm:gap-4">
                {v2.plans.map((p) => (
                  <Link key={p.key} to="/pricing" className="card card-link pack-card">
                    <div className="pack-name font-display font-semibold">{p.label}</div>
                    <div className="pack-price font-display text-[1.625rem] font-bold tabular-nums sm:mt-4 sm:text-4xl">
                      {formatPrice(p.amount_cents, p.currency)}
                    </div>
                    <div className="pack-sub text-[0.8125rem] text-subtle sm:mt-1 sm:text-sm">
                      {p.credits} credits a month · {perCredit(p.amount_cents, p.credits, p.currency)} per credit
                    </div>
                    <div className="pack-sub text-[0.8125rem] text-subtle sm:mt-1 sm:text-sm">{generationsText(p.credits, v2.tiers)}</div>
                  </Link>
                ))}
                {v2.packs.map((p) => (
                  <Link key={p.key} to="/pricing" className="card card-link pack-card">
                    <div className="pack-name font-display font-semibold">{p.label}</div>
                    <div className="pack-price font-display text-[1.625rem] font-bold tabular-nums sm:mt-4 sm:text-4xl">
                      {formatPrice(p.amount_cents, p.currency)}
                    </div>
                    <div className="pack-sub text-[0.8125rem] text-subtle sm:mt-1 sm:text-sm">
                      {p.credits} credits, one-time · {perCredit(p.amount_cents, p.credits, p.currency)} per credit
                    </div>
                    <div className="pack-sub text-[0.8125rem] text-subtle sm:mt-1 sm:text-sm">{generationsText(p.credits, v2.tiers)}</div>
                  </Link>
                ))}
              </div>
            ) : (
              <div className="grid gap-2.5 sm:grid-cols-3 sm:gap-4">
                {PACK_KEYS.map((key) => {
                  const pack = catalog?.[key];
                  return (
                    <Link key={key} to="/pricing" className="card card-link pack-card">
                      <div className="pack-name font-display font-semibold">{PACK_NAMES[key]}</div>
                      <div className="pack-price font-display text-[1.625rem] font-bold tabular-nums sm:mt-4 sm:text-4xl">
                        {pack ? formatPrice(pack.amount_cents, pack.currency) : '—'}
                      </div>
                      <div className="pack-sub text-[0.8125rem] text-subtle sm:mt-1 sm:text-sm">
                        {pack ? `${pack.total_credits} credits · ${formatPrice(Math.round(pack.amount_cents / pack.total_credits), pack.currency)} per credit` : ' '}
                      </div>
                      {pack && catalog && <div className="pack-sub text-[0.8125rem] text-subtle sm:mt-1 sm:text-sm">{generationsText(pack.total_credits, catalog.tiers)}</div>}
                    </Link>
                  );
                })}
                <Link to="/pricing#monthly" className="card card-link pack-card">
                  <div className="pack-name font-display font-semibold">Monthly</div>
                  <div className="pack-price font-display text-[1.625rem] font-bold tabular-nums sm:mt-4 sm:text-4xl">
                    {catalog ? formatPrice(catalog.subscription.options[0].amount_cents, catalog.subscription.currency) : '—'}
                  </div>
                  <div className="pack-sub text-[0.8125rem] text-subtle sm:mt-1 sm:text-sm">
                    {catalog ? `from ${catalog.subscription.min_credits} credits a month, up to ${catalog.subscription.max_credits}` : ''}
                  </div>
                  <div className="pack-sub text-[0.8125rem] text-subtle sm:mt-1 sm:text-sm">Cancel any time</div>
                </Link>
              </div>
            )}
            <p className="mt-5 text-sm text-subtle">
              {v2 ? 'Starter pack credits never expire. Monthly credits roll over once. Prices in EUR.' : 'Pack credits never expire. Prices in EUR.'}
            </p>
            <LeadCapture className="mt-6" />
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="page pb-4">
        <div className="frame relative px-5 py-10 text-center sm:px-10 sm:py-20">
          <div className="ground" aria-hidden="true" />
          <div className="relative">
            <h2 className="h-section">{start ? start.title : 'Start with one free credit'}</h2>
            {start ? <p className="lead mx-auto mt-4 max-w-xl">{start.body}</p> : (
              <p className="lead mx-auto mt-4 max-w-xl">
                Verify your email and it's yours: one Standard build, one single-file conversion or one
                {firstFix?.credits === 1 ? ` fix of up to ${firstFix.max_bytes / 1000} KB of code` : ' small fix'}.
                {costs ? ` A whole-resource conversion is ${creditsText(costs.advanced.credits)}, however many files it has.` : ''}
              </p>
            )}
            <div className="mt-6 flex flex-col justify-center gap-2.5 sm:mt-8 sm:flex-row sm:flex-wrap sm:gap-3">
              <Link to="/scriptforge" className="btn-primary btn-lg"><Icon name="sparkles" /> Open ScriptForge</Link>
              <Link to={FIX_LINK} className="btn-outline btn-lg"><Icon name="wrench" /> Fix my script</Link>
              <Link to={CONVERT_LINK} className="btn-outline btn-lg"><Icon name="convert" /> Convert a script</Link>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}

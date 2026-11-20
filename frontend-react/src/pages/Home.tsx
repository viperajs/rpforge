import { useContext, useEffect, useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import Icon from '../components/Icon';
import LeadCapture from '../components/LeadCapture';
import { HalloweenHero } from '../components/Halloween';
import { FRAMEWORKS, FrameworkMark } from '../components/FrameworkPicker';
import BuildReplay from '../components/home/BuildReplay';
import Checks from '../components/home/Checks';
import GameClip from '../components/home/GameClip';
import Showcase from '../components/home/Showcase';
import Tools from '../components/home/Tools';
import { apiFetch } from '../lib/api';
import { formatPrice, generationsText, parseCatalog, PACK_KEYS, type Catalog, type PackKey, type TierCosts } from '../lib/catalog';
import { useT } from '../lib/i18n';
import { LANDING_LINK_LABELS, OX_STACK_LINE } from '../lib/landingPages';
import { PrerenderCatalog } from '../lib/prerenderCatalog';
import { creditsText, useTiers } from '../lib/scriptforge';

const CONVERT_LINK = '/scriptforge?mode=convert';
const FIX_LINK = '/scriptforge?mode=fix';

/** The per-framework generator pages, linked under the framework strip. */
const FRAMEWORK_PAGES = ['/qbcore-script-generator', '/esx-script-generator', '/qbox-script-generator'];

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
  useEffect(() => {
    apiFetch<unknown>('/credits/packs').then((data) => setCatalog(parseCatalog(data))).catch(() => setCatalog(null));
  }, []);

  // The tier prices: the chat's own once they load, the catalog's until then.
  const costs: TierCosts | null = tiers?.standard && tiers.advanced && tiers.pro
    ? { standard: tiers.standard, advanced: tiers.advanced, pro: tiers.pro }
    : catalog?.tiers ?? null;
  // What the free credit covers in Fix mode: the smallest Standard fix bracket (/models/tiers).
  const firstFix = tiers?.standard?.fix?.slice().sort((a, b) => a.max_bytes - b.max_bytes)[0];

  return (
    <>
      {/* HERO: the claim, and a resource built with the product running in game. */}
      <section className="relative overflow-hidden border-b border-line">
        <div className="ground" aria-hidden="true" />
        <HalloweenHero />
        <div className="page relative pb-12 pt-12 sm:pt-16 lg:pb-14 lg:pt-20">
          <div className="grid gap-10 lg:grid-cols-[minmax(0,0.84fr)_minmax(0,1.16fr)] lg:items-center lg:gap-14">
            <div>
              <div className="eyebrow mb-6">FiveM script generator</div>
              <h1 className="h-display">
                Describe a FiveM script.<br />
                <span className="text-gradient">Get every file.</span>
              </h1>
              <p className="lead mt-6 max-w-xl">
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
              <p className="mt-5 max-w-xl text-sm text-subtle">{t('home.hero.note')}</p>
            </div>
            <GameClip />
          </div>

          <div className="mt-12 lg:mt-16">
            <ul className="fw-strip">
              {FRAMEWORKS.map((fw) => (
                <li key={fw} className="fw-cell">
                  <FrameworkMark framework={fw} size={28} />
                  <div className="min-w-0">
                    <div className="font-display font-semibold leading-tight">{fw}</div>
                    <div className="mono truncate text-xs text-subtle">{FRAMEWORK_NOTE[fw]}</div>
                  </div>
                </li>
              ))}
            </ul>
            <p className="mt-4 text-sm text-subtle">
              How it writes for each framework:{' '}
              {FRAMEWORK_PAGES.map((path, i) => (
                <span key={path}>
                  {i > 0 && ' · '}
                  <Link to={path} className="link">{LANDING_LINK_LABELS[path]}</Link>
                </span>
              ))}
            </p>
            <p className="mt-2 text-sm text-subtle">{OX_STACK_LINE}</p>
          </div>
        </div>
      </section>

      {/* HOW IT WORKS: one real build, replayed. */}
      <section className="page section">
        <SectionHead eyebrow="How it works" title="Watch a real build, start to finish">
          ScriptForge is a chat. This is one of its builds, replayed: the description, the files it wrote and the
          checks they went through. Ask for changes in the same conversation; every chat and its files stay in your
          history.
        </SectionHead>
        <div className="mt-10">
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
          <div className="mt-10">
            <Checks />
          </div>
          <p className="mt-8 max-w-3xl text-sm text-subtle">{t('verify.disclaimer')} Test on a dev server first.</p>
        </div>
      </section>

      {/* MADE WITH RP FORGE */}
      <section className="page section">
        <SectionHead eyebrow="Made with RP Forge" title="What it looks like in game">
          Two resources built with RP Forge: a HUD, in in-game screenshots, and a phone app.
        </SectionHead>
        <div className="mt-10">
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
          <div className="mt-10">
            <Tools tiers={costs} />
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
              Buy a credit pack once, or get credits every month. {costs
                ? `A script costs ${creditsText(costs.standard.credits)} on ${costs.standard.label}, ${creditsText(costs.advanced.credits)} on ${costs.advanced.label} and ${creditsText(costs.pro.credits)} on ${costs.pro.label}.`
                : ''}
            </p>
            <ul className="rule-list mt-7">
              {CHARGE_RULES.map((rule) => (
                <li key={rule}><Icon name="check" /><span>{rule}</span></li>
              ))}
            </ul>
            <Link to="/pricing" className="btn-outline mt-8">See pricing</Link>
          </div>

          <div>
            <div className="grid gap-4 sm:grid-cols-3">
              {PACK_KEYS.map((key) => {
                const pack = catalog?.[key];
                return (
                  <Link key={key} to="/pricing" className="card card-link">
                    <div className="font-display font-semibold">{PACK_NAMES[key]}</div>
                    <div className="mt-4 font-display text-4xl font-bold tabular-nums">
                      {pack ? formatPrice(pack.amount_cents, pack.currency) : '—'}
                    </div>
                    <div className="mt-1 text-sm text-subtle">
                      {pack ? `${pack.total_credits} credits · ${formatPrice(Math.round(pack.amount_cents / pack.total_credits), pack.currency)} per credit` : ' '}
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
            <p className="mt-5 text-sm text-subtle">Pack credits never expire. Prices in EUR.</p>
            <LeadCapture className="mt-6" />
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="page pb-4">
        <div className="frame relative px-6 py-14 text-center sm:px-10 sm:py-20">
          <div className="ground" aria-hidden="true" />
          <div className="relative">
            <h2 className="h-section">Start with one free credit</h2>
            <p className="lead mx-auto mt-4 max-w-xl">
              Verify your email and it's yours: one Standard build, one single-file conversion or one
              {firstFix?.credits === 1 ? ` fix of up to ${firstFix.max_bytes / 1000} KB of code` : ' small fix'}.
              {costs ? ` A whole-resource conversion is ${creditsText(costs.advanced.credits)}, however many files it has.` : ''}
            </p>
            <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row sm:flex-wrap">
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

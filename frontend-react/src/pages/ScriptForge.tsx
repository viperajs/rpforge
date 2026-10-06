import { Link } from 'react-router-dom';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import Icon from '../components/Icon';
import AuthModal from '../components/AuthModal';
import UpgradeModal from '../components/UpgradeModal';
import FilesCard from '../components/chat/FilesCard';
import FrameworkPicker, { type Framework } from '../components/FrameworkPicker';
import { useAuth } from '../lib/auth';
import { affordableTier, covers, notifyCreditsChanged, trialText, useCredits } from '../lib/credits';
import { useT } from '../lib/i18n';
import { ApiError, type SSEEvent } from '../lib/api';
import { trackEvent } from '../lib/presence';
import {
  createConversation, localMessage, sendMessage,
  type ChatAction, type ChatMessage, type SendBody,
} from '../lib/chat';
import {
  EXAMPLES, SCRIPT_TIERS, creditsText, errorMessage, joinPlan, readLastFramework,
  saveLastFramework, splitPlan, usePlanStatus, useTiers,
} from '../lib/scriptforge';

type Tier = (typeof SCRIPT_TIERS)[number];
type Phase = 'compose' | 'planning' | 'plan' | 'building' | 'result';

const DESCRIPTION_MAX = 6000;

const TIER_NOTE: Record<Tier, string> = {
  standard: 'Good for most scripts.',
  pro: 'The strongest model we offer, with more room to write — for big multi-file resources.',
};

interface Notice {
  tone: 'error' | 'warn';
  text: string;
  /** framework_mismatch: one click picks the framework the text asks for. */
  useFramework?: Framework;
}

/** `trialOnly`: the user has trial credits, but this tier can't take them. */
interface Shortfall { required: number; balance: number; trialOnly: boolean }

/** A build whose message couldn't be saved still reaches the user: the done
 * event then carries the result itself. */
function messageFromDone(evt: SSEEvent): ChatMessage | null {
  if (evt.chat_message?.files?.length) return evt.chat_message as ChatMessage;
  const files = evt.result?.files;
  if (!Array.isArray(files) || !files.length || typeof evt.generation_id !== 'number') return null;
  return {
    ...localMessage('assistant', 'build', ''),
    generation_id: evt.generation_id,
    files,
    title: evt.result.title ?? null,
    framework: evt.result.to_framework ?? evt.result.framework ?? null,
    verification: evt.result.verification,
  };
}

function StepHead({ n, title, hint, done }: { n: number; title: string; hint?: ReactNode; done?: boolean }) {
  return (
    <div className="flex items-start gap-3 mb-4">
      <span className={`step-num ${done ? 'is-done' : ''}`}>{done ? <Icon name="check" /> : n}</span>
      <div className="min-w-0 pt-0.5">
        <h2 className="text-lg font-semibold leading-tight">{title}</h2>
        {hint && <p className="text-sm text-subtle mt-0.5">{hint}</p>}
      </div>
    </div>
  );
}

/** ScriptForge (2026-10 redesign): one page, four steps — framework, describe,
 * options, generate. Plan off: Generate builds straight from the description.
 * Plan on: a free, editable plan comes first; credits move only on Generate. */
export default function ScriptForge() {
  const t = useT();
  const { token } = useAuth();
  const { credits, trial } = useCredits();
  const { tiers, failed: tiersFailed, reload: reloadTiers } = useTiers();
  const { status: planStatus, refresh: refreshPlanStatus } = usePlanStatus();

  const [framework, setFramework] = useState<Framework | null>(readLastFramework);
  const [description, setDescription] = useState('');
  const [tier, setTier] = useState<Tier>('standard');
  const [planOn, setPlanOn] = useState(false);
  const [phase, setPhase] = useState<Phase>('compose');
  const [planTail, setPlanTail] = useState('');
  const [planDraft, setPlanDraft] = useState('');
  const [live, setLive] = useState<{ text: string; files: string[] }>({ text: '', files: [] });
  const [result, setResult] = useState<ChatMessage | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [change, setChange] = useState('');
  const [changeOpen, setChangeOpen] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'register' | null>(null);
  const [shortfall, setShortfall] = useState<Shortfall | null>(null);

  // One conversation per script: the plan, the build and any change to it.
  const convRef = useRef<number | null>(null);
  // Synchronous double-submit guard for the moment before `phase` renders.
  const inFlight = useRef(false);
  // Streamed text is buffered and applied once per frame.
  const pendingChunk = useRef<{ text: string; files: string[] }>({ text: '', files: [] });
  const frame = useRef<number | null>(null);
  // Everything streamed in the current turn, readable right after it ends.
  const streamed = useRef('');
  const progressRef = useRef<HTMLDivElement>(null);
  const stepGoRef = useRef<HTMLElement>(null);

  const busy = phase === 'planning' || phase === 'building';
  const locked = phase !== 'compose';
  const cost = tiers?.[tier]?.credits ?? null;
  const trialOk = !!tiers?.[tier]?.trial;
  const affordable = credits === null || cost === null || covers(credits, trial, cost, trialOk);
  const outOfCredits = !!token && credits === 0 && !trial;
  const described = description.trim().length >= 3;
  const plansLeft = planStatus?.left ?? null;
  const switchTo = !affordable && tiers ? affordableTier(
    Object.fromEntries(SCRIPT_TIERS.filter((k) => tiers[k]).map((k) => [k, tiers[k]])), credits, trial) : null;

  useEffect(() => { if (framework) saveLastFramework(framework); }, [framework]);
  useEffect(() => () => { if (frame.current !== null) cancelAnimationFrame(frame.current); }, []);
  useEffect(() => {
    if (phase === 'building' || phase === 'result') {
      progressRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else if (phase === 'plan') {
      stepGoRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [phase]);

  function flushChunks() {
    frame.current = null;
    const { text, files } = pendingChunk.current;
    if (!text && !files.length) return;
    pendingChunk.current = { text: '', files: [] };
    setLive((s) => ({ text: s.text + text, files: [...s.files, ...files] }));
  }

  function queueChunk(text: string, file?: string) {
    streamed.current += text;
    pendingChunk.current.text += text;
    if (file) pendingChunk.current.files.push(file);
    if (frame.current === null) frame.current = requestAnimationFrame(flushChunks);
  }

  function resetStream() {
    if (frame.current !== null) cancelAnimationFrame(frame.current);
    frame.current = null;
    pendingChunk.current = { text: '', files: [] };
    streamed.current = '';
    setLive({ text: '', files: [] });
  }

  /** Sends one turn. Returns the terminal event, or null when it never got one
   * (refused before streaming, or the connection dropped) — `notice` or the
   * credit modal already says why. */
  async function send(body: Omit<SendBody, 'framework' | 'model'>, label: string): Promise<SSEEvent | null> {
    if (!framework) return null;
    let id = convRef.current;
    try {
      if (id === null) {
        id = (await createConversation(framework, tier)).id;
        convRef.current = id;
      }
    } catch (e) {
      setNotice({ tone: 'error', text: errorMessage(e) });
      return null;
    }
    let terminal: SSEEvent | null = null;
    try {
      for await (const evt of sendMessage(id, { ...body, framework, model: tier })) {
        if (evt.type === 'chunk') queueChunk(evt.text);
        else if (evt.type === 'file_start') queueChunk('', evt.name);
        else if (evt.type === 'done' || evt.type === 'error') terminal = evt;
      }
      if (!terminal) setNotice({ tone: 'error', text: 'Connection lost — no credits were charged.' });
    } catch (e) {
      const detail = e instanceof ApiError ? e.body?.detail ?? {} : {};
      if (e instanceof ApiError && e.status === 402) {
        const trialOnly = detail.error === 'trial_standard_only';
        trackEvent('action', `${label}: showed credit packs`);
        setShortfall({ required: detail.required ?? cost ?? 1, balance: detail.credits ?? credits ?? 0, trialOnly });
      } else if (detail.error === 'framework_mismatch') {
        setNotice({ tone: 'warn', text: detail.message, useFramework: detail.plan_framework });
      } else {
        if (detail.error === 'price_changed') reloadTiers();
        setNotice({ tone: e instanceof ApiError && e.status === 429 ? 'warn' : 'error', text: errorMessage(e) });
        trackEvent('error', `${label} failed: ${errorMessage(e)}`);
      }
    }
    if (terminal?.type === 'error') {
      setNotice({ tone: 'error', text: typeof terminal.message === 'string' ? terminal.message : 'Something went wrong. No credits were charged.' });
      trackEvent('error', `${label} failed`);
    }
    return terminal;
  }

  function needsSignIn(label: string): boolean {
    if (token) return false;
    trackEvent('action', `${label}: asked to sign up`);
    setAuthMode('register');
    return true;
  }

  async function makePlan() {
    if (!framework || !described || inFlight.current || needsSignIn('Plan')) return;
    inFlight.current = true;
    setNotice(null);
    resetStream();
    // A fresh conversation per plan: "make a new plan" starts over rather
    // than revising the last one.
    convRef.current = null;
    setPhase('planning');
    trackEvent('action', 'Plan');
    const evt = await send({ action: 'plan' as ChatAction, text: description.trim() }, 'Plan');
    if (evt?.type === 'done') {
      const { body, tail } = splitPlan(evt.chat_message?.content || streamed.current);
      setPlanDraft(body);
      setPlanTail(tail);
      setPhase('plan');
    } else {
      convRef.current = null;
      setPhase('compose');
    }
    resetStream();
    refreshPlanStatus();
    inFlight.current = false;
  }

  async function generate(extra: { plan?: string; text?: string }, label: string) {
    if (!framework || cost === null || inFlight.current || needsSignIn(label)) return;
    if (credits !== null && !covers(credits, trial, cost, trialOk)) {
      trackEvent('action', `${label}: showed credit packs (costs ${cost}, has ${credits})`);
      setShortfall({ required: cost, balance: credits, trialOnly: !trialOk && trial !== null });
      return;
    }
    inFlight.current = true;
    const back = phase;
    setNotice(null);
    resetStream();
    setPhase('building');
    trackEvent('action', `${label} · ${tiers?.[tier]?.label ?? tier}`);
    const evt = await send({ action: 'build', expected_credits: cost, ...extra }, label);
    const built = evt?.type === 'done' ? messageFromDone(evt) : null;
    if (built) {
      setResult(built);
      setChange('');
      setChangeOpen(false);
      setPhase('result');
      trackEvent('action', `${label} finished`);
    } else {
      setPhase(back);
    }
    resetStream();
    notifyCreditsChanged();
    inFlight.current = false;
  }

  function onGenerate() {
    if (!token) { trackEvent('action', 'Generate: asked to sign up'); setAuthMode('register'); return; }
    if (planOn && phase === 'plan') void generate({ plan: joinPlan(planDraft, planTail) }, 'Build from plan');
    else if (planOn) void makePlan();
    else void generate({ text: description.trim() }, 'Build');
  }

  function discardPlan() {
    convRef.current = null;
    setPlanDraft('');
    setPlanTail('');
    setNotice(null);
    setPhase('compose');
  }

  function startOver() {
    if (busy) return;
    convRef.current = null;
    setResult(null);
    setPlanDraft('');
    setPlanTail('');
    setDescription('');
    setNotice(null);
    setChange('');
    setPhase('compose');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  const tierLabel = tiers?.[tier]?.label ?? (tier === 'pro' ? 'RPForge 2.0' : 'Standard');
  const priceLabel = cost === null ? '…' : creditsText(cost);
  const primaryLabel = !token ? 'Sign up to generate'
    : planOn && phase !== 'plan' ? 'Make a plan · free'
    : `Generate · ${priceLabel}`;
  const primaryDisabled = !token ? busy : busy || !framework || (planOn && phase === 'plan' ? planDraft.trim().length < 3 : !described)
    || (!!token && cost === null && !(planOn && phase !== 'plan'))
    || (!!token && planOn && phase !== 'plan' && plansLeft === 0);
  const missing = !framework ? 'Pick a framework in step 1.' : !described ? 'Describe your script in step 2.' : null;

  return (
    <>
      <div className="page-narrow pt-10 sm:pt-14 pb-6">
        <div className="eyebrow mb-3">ScriptForge</div>
        <h1 className="h-page">Generate a FiveM script</h1>
        <p className="lead mt-3 max-w-xl">
          Pick a framework, describe what you want, and get every file of the resource — checked and ready to install.
        </p>

        <Link to="/converter" className="card card-link mt-6 !p-4 flex items-center gap-4">
          <span className="icon-tile"><Icon name="convert" /></span>
          <span className="min-w-0 flex-1">
            <span className="block font-semibold">Convert an existing script</span>
            <span className="block text-sm text-subtle">Move a resource between QBCore, ESX and Qbox.</span>
          </span>
          <span className="text-subtle text-lg" aria-hidden="true">→</span>
        </Link>
      </div>

      <div className="page-narrow pb-8 flex flex-col gap-4">
        {/* 1 · Framework */}
        <section className="card" aria-labelledby="step-fw">
          <StepHead n={1} title="Framework" hint="The framework your server runs." done={!!framework} />
          <span id="step-fw" className="sr-only">Step 1: Framework</span>
          <fieldset disabled={locked} className={locked ? 'opacity-60' : ''}>
            <FrameworkPicker value={framework} onChange={setFramework} label="Framework" />
          </fieldset>
        </section>

        {/* 2 · Describe */}
        <section className="card" aria-labelledby="step-desc">
          <StepHead n={2} title="Describe it" hint="What it does, who can use it, prices, items, commands. English or Bulgarian." done={described} />
          <label id="step-desc" htmlFor="sf-description" className="sr-only">Describe your script</label>
          <fieldset disabled={locked} className={locked ? 'opacity-60' : ''}>
            <textarea
              id="sf-description"
              className="input-dark text-base"
              rows={5}
              maxLength={DESCRIPTION_MAX}
              value={description}
              placeholder="e.g. A weed farm: plant at 3 spots, harvest after 10 minutes, sell to an NPC for $150 per bag, police get an alert 20% of the time."
              onChange={(e) => setDescription(e.target.value)}
            />
            <div className="mt-1 flex justify-end text-xs text-faint tabular-nums">
              {description.length.toLocaleString()} / {DESCRIPTION_MAX.toLocaleString()}
            </div>
            <div className="mt-3">
              <div className="text-xs text-subtle mb-2">Try an example</div>
              <div className="flex flex-wrap gap-2">
                {EXAMPLES.map((ex) => (
                  <button key={ex} type="button" className="chip" onClick={() => setDescription(ex)}>
                    {ex}
                  </button>
                ))}
              </div>
            </div>
          </fieldset>
        </section>

        {/* 3 · Options */}
        <section className="card" aria-labelledby="step-opts">
          <StepHead n={3} title="Options" />
          <span id="step-opts" className="sr-only">Step 3: Options</span>
          <fieldset disabled={busy}>
            <div className="field-label">Model</div>
            {tiersFailed ? (
              <div className="notice notice-error">
                <Icon name="warning" />
                <span>Couldn't load prices. <button type="button" className="link" onClick={reloadTiers}>Try again</button></span>
              </div>
            ) : (
              <div className="seg" role="group" aria-label="Model">
                {SCRIPT_TIERS.map((key) => (
                  <button
                    key={key}
                    type="button"
                    className="seg-btn"
                    aria-pressed={tier === key}
                    onClick={() => setTier(key)}
                  >
                    <span className="font-semibold">{tiers?.[key]?.label ?? (key === 'pro' ? 'RPForge 2.0' : 'Standard')}</span>
                    <span className="text-xs text-subtle tabular-nums">
                      {tiers?.[key] ? creditsText(tiers[key].credits) : '…'}
                    </span>
                  </button>
                ))}
              </div>
            )}
            <p className="mt-2 text-sm text-subtle">{TIER_NOTE[tier]}</p>
            {trial && !trialOk && tier !== 'standard' && (
              <p className="mt-1 text-sm text-sky-400">{t('credits.trialStandardOnly')}</p>
            )}

            <div className="mt-6 flex items-start justify-between gap-4">
              <div className="min-w-0">
                <div id="plan-switch-label" className="font-semibold">Plan first</div>
                <p id="plan-switch-desc" className="text-sm text-subtle mt-0.5">
                  See a short plan — files, events, config options, dependencies — and edit it before you generate.
                  Plans are free{plansLeft !== null && planStatus ? ` (${plansLeft} of ${planStatus.hourly_limit} left this hour)` : ''}.
                </p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={planOn}
                aria-labelledby="plan-switch-label"
                aria-describedby="plan-switch-desc"
                className="switch mt-1"
                disabled={phase === 'plan' || busy}
                onClick={() => setPlanOn((v) => !v)}
              />
            </div>
          </fieldset>
        </section>

        {/* 4 · Generate */}
        <section className="card scroll-mt-20" aria-labelledby="step-go" ref={stepGoRef}>
          <StepHead n={4} title={planOn && (phase === 'compose' || phase === 'planning') ? 'Plan, then generate' : 'Generate'} />
          <span id="step-go" className="sr-only">Step 4: Generate</span>

          {phase === 'planning' && (
            <div className="mb-4" aria-live="polite">
              <div className="chat-status"><span className="chat-dot" /> Writing your plan…</div>
              {live.text && <pre className="plan-live">{splitPlan(live.text).body}</pre>}
            </div>
          )}

          {phase === 'plan' && (
            <div className="mb-5">
              <label htmlFor="sf-plan" className="field-label">Your plan — edit anything</label>
              <textarea
                id="sf-plan"
                className="input-dark text-[0.9rem]"
                rows={14}
                maxLength={15000}
                value={planDraft}
                onChange={(e) => setPlanDraft(e.target.value)}
              />
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-subtle">The script is built from this text. Credits are charged only when you generate.</p>
                <button type="button" className="btn-ghost btn-sm" onClick={discardPlan}>Discard plan</button>
              </div>
            </div>
          )}

          {(phase === 'compose' || phase === 'planning' || phase === 'plan') && (
            <>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mb-4 text-sm text-subtle">
                <span>{framework ?? 'No framework picked'}</span>
                <span aria-hidden="true">·</span>
                <span>{tierLabel}</span>
                <span aria-hidden="true">·</span>
                <span className="cost">Costs <strong>{priceLabel}</strong> when you generate</span>
              </div>

              {notice && <NoticeBox notice={notice} onUseFramework={(fw) => { setFramework(fw); setNotice(null); }} />}

              {outOfCredits ? (
                <div className="notice notice-accent mb-4">
                  <Icon name="credits" />
                  <span>
                    You're out of credits. {planOn ? 'Plans are still free. ' : ''}To generate, pick a credit pack —
                    credits never expire. <Link to="/pricing" className="link">See pricing</Link>
                  </span>
                </div>
              ) : !affordable && credits !== null && cost !== null ? (
                <div className="notice notice-warn mb-4">
                  <Icon name="credits" />
                  <span>
                    {tierLabel} needs {creditsText(cost)} — you have {credits}.{' '}
                    {switchTo && switchTo.tier !== tier && (
                      <button type="button" className="link" onClick={() => setTier(switchTo.tier as Tier)}>
                        Use {switchTo.label} instead
                      </button>
                    )}{' '}
                    <Link to="/pricing" className="link">Buy credits</Link>
                  </span>
                </div>
              ) : null}

              {planOn && phase !== 'plan' && plansLeft === 0 && (
                <div className="notice notice-warn mb-4">
                  <Icon name="info" />
                  <span>No free plans left for now. Turn Plan first off to generate straight from your description.</span>
                </div>
              )}

              <button
                type="button"
                className="btn-primary btn-lg btn-block"
                disabled={primaryDisabled || (!!token && !planOn && outOfCredits) || (phase === 'plan' && outOfCredits)}
                onClick={onGenerate}
              >
                {phase === 'planning' ? 'Planning…' : <><Icon name="sparkles" /> {primaryLabel}</>}
              </button>
              {!token && (
                <p className="mt-3 text-sm text-subtle text-center">
                  Already have an account? <button type="button" className="link" onClick={() => setAuthMode('login')}>Log in</button>
                </p>
              )}
              {token && missing && <p className="mt-3 text-sm text-subtle text-center">{missing}</p>}
              {token && credits !== null && !outOfCredits && (
                <p className="mt-3 text-sm text-subtle text-center">
                  Balance: {creditsText(credits)}{trial ? ` · ${trialText(t, trial)}` : ''}. Failed generations are never charged.
                </p>
              )}
            </>
          )}

          {(phase === 'building' || phase === 'result') && (
            <p className="text-sm text-subtle">{phase === 'building' ? 'Generating — see below.' : 'Done — your files are below.'}</p>
          )}
        </section>
      </div>

      {(phase === 'building' || phase === 'result') && (
        <div ref={progressRef} className="page-narrow pb-10 scroll-mt-20">
          {phase === 'building' && (
            <section className="card" aria-live="polite">
              <div className="chat-status !text-sm !text-ink"><span className="chat-dot" /> Generating your script…</div>
              {live.files.length > 0 && (
                <ul className="chat-file-progress mt-3">
                  {live.files.map((f, i) => (
                    <li key={`${f}-${i}`} className="flex items-center gap-2">
                      <Icon name={i < live.files.length - 1 ? 'check' : 'code'} /> {i < live.files.length - 1 ? 'Wrote' : 'Writing'} <span className="mono">{f}</span>
                    </li>
                  ))}
                </ul>
              )}
              {live.text && <pre className="chat-live-tail">{live.text.split('\n').slice(-12).join('\n')}</pre>}
              <p className="text-sm text-subtle mt-4">
                Once the files are written they are checked automatically; if the checks find a problem, the draft is
                corrected once before you get it. This can take a few minutes.
              </p>
              <p className="text-xs text-faint mt-2">
                You can keep using the site — the script also lands in My scripts. Closing the tab cancels it, and nothing is charged then.
              </p>
            </section>
          )}

          {phase === 'result' && result && (
            <div className="flex flex-col gap-4">
              <div className="notice notice-ok">
                <Icon name="check" />
                <span>
                  Your script is ready{result.credits_charged ? ` — ${creditsText(result.credits_charged)} charged` : ''}.
                  It is also saved under <Link to="/dashboard#history" className="link">My scripts</Link>.
                </span>
              </div>
              <FilesCard
                key={result.generation_id ?? result.id}
                files={result.files || []}
                title={result.title || ''}
                generationId={result.generation_id}
                framework={result.framework}
                resourceName={result.resource_name}
                verification={result.verification}
                feedback={result.feedback}
              />

              {notice && <NoticeBox notice={notice} onUseFramework={(fw) => { setFramework(fw); setNotice(null); }} />}

              <div className="card">
                {!changeOpen ? (
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="font-semibold">Need a change?</div>
                      <p className="text-sm text-subtle">Describe it and every file is rebuilt with it, for {priceLabel}.</p>
                    </div>
                    <div className="flex gap-2">
                      <button type="button" className="btn-outline btn-sm" onClick={() => setChangeOpen(true)}>Request a change</button>
                      <button type="button" className="btn-primary btn-sm" onClick={startOver}>New script</button>
                    </div>
                  </div>
                ) : (
                  <form onSubmit={(e) => { e.preventDefault(); if (change.trim().length >= 3) void generate({ text: change.trim() }, 'Update'); }}>
                    <label htmlFor="sf-change" className="field-label">What should change?</label>
                    <textarea
                      id="sf-change"
                      className="input-dark"
                      rows={3}
                      maxLength={DESCRIPTION_MAX}
                      value={change}
                      placeholder="e.g. Add a 10 minute cooldown per player and log every sale to Discord."
                      onChange={(e) => setChange(e.target.value)}
                    />
                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      <button type="submit" className="btn-primary btn-sm" disabled={change.trim().length < 3 || cost === null}>
                        Update script · {priceLabel}
                      </button>
                      <button type="button" className="btn-ghost btn-sm" onClick={() => setChangeOpen(false)}>Cancel</button>
                      <span className="text-xs text-subtle">Uses {tierLabel}. Pick another model in step 3.</span>
                    </div>
                  </form>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      <AuthModal mode={authMode} onClose={() => setAuthMode(null)} onSwitchMode={setAuthMode} />
      <UpgradeModal
        open={shortfall !== null}
        required={shortfall?.required}
        balance={shortfall?.balance}
        trialOnly={shortfall?.trialOnly}
        onClose={() => setShortfall(null)}
      />
    </>
  );
}

function NoticeBox({ notice, onUseFramework }: { notice: Notice; onUseFramework: (fw: Framework) => void }) {
  return (
    <div role="alert" className={`notice ${notice.tone === 'error' ? 'notice-error' : 'notice-warn'} mb-4`}>
      <Icon name="warning" />
      <span>
        {notice.text}{' '}
        {notice.useFramework && (
          <button type="button" className="link" onClick={() => onUseFramework(notice.useFramework!)}>
            Use {notice.useFramework}
          </button>
        )}
      </span>
    </div>
  );
}

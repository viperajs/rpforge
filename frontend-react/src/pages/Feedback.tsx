import { useEffect, useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import Spinner from '../components/Spinner';
import { ApiError } from '../lib/api';
import { useT } from '../lib/i18n';
import { trackEvent } from '../lib/presence';
import {
  answerSurvey, FEEDBACK_TEXT_MAX, lookupSurvey,
  type Blocker, type PurchaseStatus,
} from '../lib/feedback';

type View = 'loading' | 'invalid' | 'expired' | 'answered' | 'error' | 'form' | 'thanks';

const SCORES = [1, 2, 3, 4, 5];
const PURCHASE_OPTIONS: PurchaseStatus[] = ['bought', 'plan_to', 'no'];
const BLOCKER_OPTIONS: Blocker[] = ['price', 'script_quality', 'not_needed', 'missing_feature', 'other'];

/** The one-time product survey (/feedback?t=…), opened from the email link.
 * No login: the link's token is the only key, so the page works signed in or
 * out. Answering is optional and earns nothing. */
export default function Feedback() {
  const t = useT();
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  // From ?t= on arrival; from this history entry's state once moved there.
  const [token] = useState<string>(() => params.get('t')
    || (typeof location.state?.t === 'string' ? location.state.t : ''));
  const [view, setView] = useState<View>(token ? 'loading' : 'invalid');
  const [attempt, setAttempt] = useState(0);
  const [usefulness, setUsefulness] = useState<number | null>(null);
  const [purchase, setPurchase] = useState<PurchaseStatus | null>(null);
  const [blocker, setBlocker] = useState<Blocker | null>(null);
  const [improve, setImprove] = useState('');
  const [busy, setBusy] = useState(false);
  const [submitError, setSubmitError] = useState('');

  // Move the token out of the address bar into the history entry: a reload
  // still finds it, but a copied URL and the page views reported from here on
  // (Vercel Web Analytics loads after this runs) never carry it.
  useEffect(() => {
    if (params.has('t')) navigate(location.pathname, { replace: true, state: { t: token } });
  }, []);

  useEffect(() => {
    if (!token) return;
    let live = true;
    setView('loading');
    lookupSurvey(token)
      .then(({ status }) => {
        if (!live) return;
        setView(status === 'open' ? 'form' : status === 'answered' || status === 'expired' ? status : 'error');
      })
      .catch((err) => {
        // 422: not even shaped like a token — cut short or padded when copied.
        if (live) setView(err instanceof ApiError && (err.status === 404 || err.status === 422) ? 'invalid' : 'error');
      });
    return () => { live = false; };
  }, [token, attempt]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (usefulness === null || purchase === null || busy) return;
    setBusy(true);
    setSubmitError('');
    try {
      await answerSurvey(token, {
        usefulness,
        purchase_status: purchase,
        blocker: purchase === 'bought' ? null : blocker,
        improve: improve.trim() || null,
      });
      trackEvent('action', 'Answered feedback survey');
      setView('thanks');
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      if (status === 409) setView('answered');
      else if (status === 410) setView('expired');
      else if (status === 404) setView('invalid');
      else setSubmitError(t('survey.error'));
    } finally {
      setBusy(false);
    }
  }

  if (view !== 'form') {
    return (
      <div className="max-w-md mx-auto mt-16 pb-16 px-4">
        {view === 'loading' ? (
          <div className="flex flex-col items-center gap-3 text-gray-500 text-sm" aria-live="polite">
            <Spinner size={28} />
            {t('common.loading')}
          </div>
        ) : view === 'thanks' ? (
          <>
            <h1 className="text-2xl font-bold font-display mb-3">{t('survey.thanks.title')}</h1>
            <p className="text-gray-300 text-sm">{t('survey.thanks.body')}</p>
            <Link to="/" className="btn-ghost text-sm mt-6">{t('survey.backHome')}</Link>
          </>
        ) : view === 'error' ? (
          <>
            <h1 className="text-2xl font-bold font-display mb-3">{t('survey.title')}</h1>
            <p className="text-red-400 text-sm" role="alert">{t('survey.error')}</p>
            <button type="button" className="btn-ghost text-sm mt-6" onClick={() => setAttempt((n) => n + 1)}>
              {t('survey.retry')}
            </button>
          </>
        ) : (
          <>
            <h1 className="text-2xl font-bold font-display mb-3">{t('survey.title')}</h1>
            <p className={`text-sm ${view === 'answered' ? 'text-gray-300' : 'text-red-400'}`}>{t(`survey.${view}`)}</p>
            <Link to="/" className="btn-ghost text-sm mt-6">{t('survey.backHome')}</Link>
          </>
        )}
      </div>
    );
  }

  const low = t('survey.usefulness.low');
  const high = t('survey.usefulness.high');
  return (
    <div className="max-w-md mx-auto mt-16 pb-16 px-4">
      <h1 className="text-2xl font-bold font-display mb-2">{t('survey.title')}</h1>
      <p className="text-gray-400 text-sm mb-8">{t('survey.intro')}</p>
      <form onSubmit={submit} className="space-y-8">
        <fieldset>
          <legend className="text-sm font-semibold text-white">{t('survey.usefulness')}</legend>
          <div className="grid grid-cols-5 gap-2 mt-3">
            {SCORES.map((n) => (
              <button
                key={n}
                type="button"
                className="choice-btn h-12 px-0 text-base font-bold"
                aria-pressed={usefulness === n}
                aria-label={n === 1 ? `1 · ${low}` : n === 5 ? `5 · ${high}` : String(n)}
                onClick={() => setUsefulness(n)}
              >
                {n}
              </button>
            ))}
          </div>
          <div className="flex justify-between gap-4 mt-2 text-xs text-gray-500" aria-hidden="true">
            <span>{low}</span>
            <span className="text-right">{high}</span>
          </div>
        </fieldset>

        <fieldset>
          <legend className="text-sm font-semibold text-white">{t('survey.purchase')}</legend>
          <div className="grid gap-2 mt-3">
            {PURCHASE_OPTIONS.map((p) => (
              <button
                key={p}
                type="button"
                className="choice-btn w-full justify-start text-left py-2.5"
                aria-pressed={purchase === p}
                onClick={() => setPurchase(p)}
              >
                {t(`survey.purchase.${p}`)}
              </button>
            ))}
          </div>
        </fieldset>

        {/* Buyers aren't asked what keeps them from buying. */}
        {purchase !== null && purchase !== 'bought' && (
          <fieldset>
            <legend className="text-sm font-semibold text-white">{t('survey.blocker')}</legend>
            <div className="grid gap-2 mt-3">
              {BLOCKER_OPTIONS.map((b) => (
                <button
                  key={b}
                  type="button"
                  className="choice-btn w-full justify-start text-left py-2.5"
                  aria-pressed={blocker === b}
                  onClick={() => setBlocker((cur) => (cur === b ? null : b))}
                >
                  {t(`survey.blocker.${b}`)}
                </button>
              ))}
            </div>
          </fieldset>
        )}

        <div>
          <label htmlFor="survey-improve" className="block text-sm font-semibold text-white">{t('survey.improve')}</label>
          <textarea
            id="survey-improve"
            className="input-dark mt-3 resize-y"
            rows={4}
            maxLength={FEEDBACK_TEXT_MAX}
            value={improve}
            aria-describedby="survey-improve-left"
            onChange={(e) => setImprove(e.target.value)}
          />
          <p id="survey-improve-left" className="text-xs text-gray-500 text-right mt-1">
            {t('survey.charsLeft').replace('{n}', String(FEEDBACK_TEXT_MAX - improve.length))}
          </p>
        </div>

        <div>
          <button
            type="submit"
            disabled={busy || usefulness === null || purchase === null}
            className="btn-primary w-full justify-center disabled:opacity-50"
          >
            {busy ? '…' : t('survey.submit')}
          </button>
          {submitError && <p className="text-center text-xs text-red-400 mt-3" role="alert">{submitError}</p>}
        </div>
      </form>
    </div>
  );
}

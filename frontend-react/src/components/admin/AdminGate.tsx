import { useEffect, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import Icon from '../Icon';
import Spinner from '../Spinner';
import { ApiError } from '../../lib/api';
import { adminFetch, endAdminSession, onAdminLocked, setAdminToken, setReauthHandler } from '../../lib/admin';
import type { TwoFactorStatus } from '../../lib/admin';
import { copyToClipboard, downloadFile } from '../../lib/format';
import { useDialog } from '../../lib/useDialog';

type Stage = 'setup' | 'unlock' | 'open' | 'unreadable';

function message(err: unknown, fallback: string): string {
  if (err instanceof ApiError) return err.body?.detail?.message || err.message || fallback;
  return fallback;
}

/** The admin panel's lock: two-factor setup the first time, a code on every
 * visit after that, a fresh code before money and access actions, and an
 * automatic lock after the idle limit. `children` is the panel itself and gets
 * a function that locks it. */
export default function AdminGate({ initial, email, children }: {
  initial: TwoFactorStatus;
  email: string;
  children: (lock: () => void, refreshStatus: () => void) => ReactNode;
}) {
  const [status, setStatus] = useState(initial);
  const [stage, setStage] = useState<Stage>(
    !initial.readable ? 'unreadable' : !initial.enrolled ? 'setup' : initial.session ? 'open' : 'unlock');
  const [notice, setNotice] = useState<string | null>(null);
  const [reauth, setReauth] = useState<((ok: boolean) => void) | null>(null);

  async function refreshStatus() {
    try { setStatus(await adminFetch<TwoFactorStatus>('/admin/2fa/status')); } catch { /* keep the old one */ }
  }

  async function lock(reason?: string) {
    await endAdminSession();
    setNotice(reason ?? null);
    setStage('unlock');
  }

  // The server ended the session (idle, too old, or reset elsewhere).
  useEffect(() => onAdminLocked((why) => {
    setNotice(why === 'expired' ? 'Your admin session timed out. Enter a new code to continue.' : null);
    setStage((s) => (s === 'setup' ? s : 'unlock'));
  }), []);

  // Money and access actions: ask for a fresh code, then let adminFetch retry.
  useEffect(() => {
    if (stage !== 'open') return;
    setReauthHandler(() => new Promise<boolean>((resolve) => setReauth(() => resolve)));
    return () => setReauthHandler(null);
  }, [stage]);

  // Lock the panel after the idle limit without a click or a key press — the
  // server would refuse the next request anyway.
  const lastActive = useRef(Date.now());
  useEffect(() => {
    if (stage !== 'open') return;
    const touch = () => { lastActive.current = Date.now(); };
    window.addEventListener('pointerdown', touch);
    window.addEventListener('keydown', touch);
    const timer = window.setInterval(() => {
      if (Date.now() - lastActive.current > status.idle_minutes * 60_000) {
        void lock(`Locked after ${status.idle_minutes} minutes without activity.`);
      }
    }, 15_000);
    return () => {
      window.removeEventListener('pointerdown', touch);
      window.removeEventListener('keydown', touch);
      window.clearInterval(timer);
    };
  }, [stage, status.idle_minutes]);

  function opened(token: string) {
    setAdminToken(token);
    lastActive.current = Date.now();
    setNotice(null);
    setStage('open');
    void refreshStatus();
  }

  if (stage === 'unreadable') return <Unreadable email={email} />;
  if (stage === 'setup') return <Setup email={email} onDone={opened} />;
  if (stage === 'unlock') return <Unlock notice={notice} onDone={opened} />;
  return (
    <>
      {children(() => void lock('Admin panel locked.'), () => void refreshStatus())}
      <AnimatePresence>
        {reauth && (
          <ReauthDialog
            minutes={status.reauth_minutes}
            onClose={(ok) => { reauth(ok); setReauth(null); }}
          />
        )}
      </AnimatePresence>
    </>
  );
}

function GateCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="page-narrow py-16 sm:py-24">
      <div className="card mx-auto max-w-md">
        <span className="icon-tile"><Icon name="shield" /></span>
        <h1 className="h-card mt-4 text-xl">{title}</h1>
        {children}
      </div>
    </div>
  );
}

function CodeInput({ value, onChange, backup, autoFocus = true, id }: {
  value: string; onChange: (v: string) => void; backup?: boolean; autoFocus?: boolean; id?: string;
}) {
  return (
    <input
      id={id}
      className="input-dark mono text-center text-lg tracking-[0.3em]"
      value={value}
      onChange={(e) => onChange(backup ? e.target.value.slice(0, 11) : e.target.value.replace(/\D/g, '').slice(0, 6))}
      inputMode={backup ? 'text' : 'numeric'}
      autoComplete={backup ? 'off' : 'one-time-code'}
      placeholder={backup ? 'xxxxx-xxxxx' : '123456'}
      aria-label={backup ? 'Backup code' : 'Code from your authenticator app'}
      autoFocus={autoFocus}
      spellCheck={false}
    />
  );
}

function Unlock({ notice, onDone }: { notice: string | null; onDone: (token: string) => void }) {
  const [code, setCode] = useState('');
  const [backup, setBackup] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await adminFetch<{ admin_token: string }>('/admin/2fa/verify', {
        method: 'POST', body: JSON.stringify(backup ? { backup_code: code } : { code }),
      });
      onDone(r.admin_token);
    } catch (err) {
      setError(message(err, 'Could not check the code.'));
      setCode('');
    } finally {
      setBusy(false);
    }
  }

  return (
    <GateCard title="Unlock the admin panel">
      <p className="mt-2 text-sm text-muted">
        {backup ? 'Enter one of your backup codes. Each works once.' : 'Enter the 6-digit code from your authenticator app.'}
      </p>
      {notice && <div className="notice mt-4"><Icon name="info" /> {notice}</div>}
      <form onSubmit={submit} className="mt-5 space-y-3">
        <CodeInput value={code} onChange={setCode} backup={backup} />
        {error && <div className="notice notice-error" role="alert"><Icon name="warning" /> {error}</div>}
        <button type="submit" className="btn-primary btn-block" disabled={busy || (backup ? code.length < 10 : code.length !== 6)}>
          {busy ? 'Checking…' : 'Unlock'}
        </button>
      </form>
      <button type="button" className="link mt-4 text-sm" onClick={() => { setBackup((b) => !b); setCode(''); setError(null); }}>
        {backup ? 'Use the authenticator app instead' : 'Use a backup code instead'}
      </button>
      <p className="mt-4 text-xs text-subtle">
        Lost your phone and your backup codes? Another admin can reset your two-factor from Admin → Security,
        or run <span className="mono">python3 tools/admin_2fa_reset.py --email you@…</span> on the server.
      </p>
    </GateCard>
  );
}

function Setup({ email, onDone }: { email: string; onDone: (token: string) => void }) {
  const [step, setStep] = useState<'password' | 'scan' | 'codes'>('password');
  const [password, setPassword] = useState('');
  const [secret, setSecret] = useState<{ secret: string; otpauth_uri: string; qr_svg: string } | null>(null);
  const [code, setCode] = useState('');
  const [result, setResult] = useState<{ admin_token: string; backup_codes: string[] } | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setSecret(await adminFetch('/admin/2fa/setup', { method: 'POST', body: JSON.stringify({ password }) }));
      setPassword('');
      setStep('scan');
    } catch (err) {
      setError(message(err, 'Could not start the setup.'));
    } finally {
      setBusy(false);
    }
  }

  async function confirm(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setResult(await adminFetch('/admin/2fa/confirm', { method: 'POST', body: JSON.stringify({ code }) }));
      setStep('codes');
    } catch (err) {
      setError(message(err, 'Could not check the code.'));
      setCode('');
    } finally {
      setBusy(false);
    }
  }

  if (step === 'password') {
    return (
      <GateCard title="Turn on two-factor for the admin panel">
        <p className="mt-2 text-sm text-muted">
          The admin panel now needs a code from an authenticator app (Google Authenticator, 1Password, Authy…)
          on top of your password. Confirm your password to start.
        </p>
        <form onSubmit={start} className="mt-5 space-y-3">
          <input type="email" value={email} readOnly autoComplete="username" className="sr-only" aria-hidden="true" tabIndex={-1} />
          <label className="field-label" htmlFor="tfa-password">Password</label>
          <input id="tfa-password" type="password" className="input-dark" value={password} autoComplete="current-password"
                 onChange={(e) => setPassword(e.target.value)} autoFocus maxLength={200} />
          {error && <div className="notice notice-error" role="alert"><Icon name="warning" /> {error}</div>}
          <button type="submit" className="btn-primary btn-block" disabled={busy || !password}>{busy ? 'Checking…' : 'Continue'}</button>
        </form>
      </GateCard>
    );
  }

  if (step === 'scan' && secret) {
    const grouped = secret.secret.match(/.{1,4}/g)?.join(' ') ?? secret.secret;
    return (
      <GateCard title="Scan this with your authenticator app">
        <div className="mt-5 flex justify-center">
          <img src={secret.qr_svg} alt="QR code for your authenticator app" width={220} height={220} className="rounded-lg" />
        </div>
        <p className="mt-4 text-xs text-subtle">Can't scan? Add an account by hand with this key (time-based, 6 digits):</p>
        <div className="mt-2 flex items-center gap-2">
          <code className="mono text-sm text-ink break-all flex-1">{grouped}</code>
          <button type="button" className="btn-ghost btn-sm" onClick={() => void copyToClipboard(secret.secret)}>Copy</button>
        </div>
        <form onSubmit={confirm} className="mt-5 space-y-3">
          <label className="field-label" htmlFor="tfa-first-code">Code the app shows now</label>
          <CodeInput id="tfa-first-code" value={code} onChange={setCode} autoFocus={false} />
          {error && <div className="notice notice-error" role="alert"><Icon name="warning" /> {error}</div>}
          <button type="submit" className="btn-primary btn-block" disabled={busy || code.length !== 6}>
            {busy ? 'Checking…' : 'Turn on two-factor'}
          </button>
        </form>
      </GateCard>
    );
  }

  const codes = result?.backup_codes ?? [];
  return (
    <GateCard title="Save your backup codes">
      <p className="mt-2 text-sm text-muted">
        If you lose your phone, each of these opens the admin panel once. They are shown only now — store them
        somewhere safe, away from this computer.
      </p>
      <ul className="mt-4 grid grid-cols-2 gap-2 mono text-sm text-ink">
        {codes.map((c) => <li key={c} className="card-quiet !p-2 text-center">{c}</li>)}
      </ul>
      <div className="mt-3 flex gap-2">
        <button type="button" className="btn-ghost btn-sm" onClick={() => void copyToClipboard(codes.join('\n'))}>Copy</button>
        <button type="button" className="btn-ghost btn-sm"
                onClick={() => downloadFile(`RP Forge admin backup codes\n\n${codes.join('\n')}\n`, 'rpforge-backup-codes.txt', 'text/plain')}>
          <Icon name="download" /> Download
        </button>
      </div>
      <label className="mt-5 flex items-center gap-2 text-sm text-muted">
        <input type="checkbox" className="w-4 h-4 accent-orange-500" checked={saved} onChange={(e) => setSaved(e.target.checked)} />
        I saved these codes
      </label>
      <button type="button" className="btn-primary btn-block mt-4" disabled={!saved || !result}
              onClick={() => result && onDone(result.admin_token)}>Open the admin panel</button>
    </GateCard>
  );
}

function Unreadable({ email }: { email: string }) {
  return (
    <GateCard title="Two-factor needs a reset">
      <p className="mt-2 text-sm text-muted">
        The server can no longer read this account's authenticator secret — JWT_SECRET or ADMIN_MFA_KEY changed.
        Run this on the server (Render → backend → Shell), then reload this page to set it up again:
      </p>
      <code className="mono mt-4 block text-sm text-ink break-all">python3 tools/admin_2fa_reset.py --email {email}</code>
    </GateCard>
  );
}

function ReauthDialog({ minutes, onClose }: { minutes: number; onClose: (ok: boolean) => void }) {
  const [code, setCode] = useState('');
  const [backup, setBackup] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const boxRef = useDialog<HTMLDivElement>(true, () => { if (!busy) onClose(false); });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await adminFetch('/admin/2fa/reauth', {
        method: 'POST', body: JSON.stringify(backup ? { backup_code: code } : { code }),
      });
      onClose(true);
    } catch (err) {
      setError(message(err, 'Could not check the code.'));
      setCode('');
      setBusy(false);
    }
  }

  return (
    <motion.div className="modal-overlay" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                onClick={(e) => { if (e.target === e.currentTarget && !busy) onClose(false); }}>
      <motion.div ref={boxRef} role="dialog" aria-modal="true" aria-labelledby="reauth-title" className="modal-box"
                  initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 16 }}>
        <div className="flex items-center gap-3">
          <span className="icon-tile"><Icon name="lock" /></span>
          <h2 id="reauth-title" className="h-card">Confirm it's you</h2>
        </div>
        <p className="mt-3 text-sm text-muted">
          Changing credits, trials, admin rights, deleting a user or resetting two-factor needs a fresh code.
          It stays valid for {minutes} minutes.
        </p>
        <form onSubmit={submit} className="mt-4 space-y-3">
          <CodeInput value={code} onChange={setCode} backup={backup} />
          {error && <div className="notice notice-error" role="alert"><Icon name="warning" /> {error}</div>}
          <div className="flex gap-2">
            <button type="button" className="btn-ghost flex-1" onClick={() => onClose(false)} disabled={busy}>Cancel</button>
            <button type="submit" className="btn-primary flex-1" disabled={busy || (backup ? code.length < 10 : code.length !== 6)}>
              {busy ? <Spinner size={16} /> : 'Confirm'}
            </button>
          </div>
        </form>
        <button type="button" className="link mt-3 text-sm" onClick={() => { setBackup((b) => !b); setCode(''); setError(null); }}>
          {backup ? 'Use the authenticator app instead' : 'Use a backup code instead'}
        </button>
      </motion.div>
    </motion.div>
  );
}

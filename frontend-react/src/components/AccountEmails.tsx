import { useEffect, useState } from 'react';
import { useToast } from '../lib/toast';
import { ACCOUNT_EMAILS_HINT, ACCOUNT_EMAILS_LABEL } from '../lib/accountEmails';
import { getAccountEmails, setAccountEmails } from '../lib/accountEmailsApi';

/** Account page: the switch for the automatic account emails. Off works like the
 * unsubscribe link in them; on clears only the account's own opt-out. */
export default function AccountEmails() {
  const { show } = useToast();
  const [on, setOn] = useState<boolean | null>(null);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    getAccountEmails()
      .then((r) => { if (live) setOn(r.account_emails); })
      .catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, []);

  async function toggle() {
    if (on === null || saving) return;
    setSaving(true);
    try {
      const r = await setAccountEmails(!on);
      setOn(r.account_emails);
    } catch {
      show('Couldn’t save your email setting. Try again.', 'error');
    } finally {
      setSaving(false);
    }
  }

  return (
    <section id="emails" className="card scroll-mt-24 flex items-start justify-between gap-4">
      <div className="min-w-0">
        <div className="field-label">{ACCOUNT_EMAILS_LABEL}</div>
        <p id="account-emails-hint" className="mt-1 text-sm text-subtle">{ACCOUNT_EMAILS_HINT}</p>
        {failed && <p className="mt-2 text-sm text-subtle">Couldn’t load this setting. Reload the page to change it.</p>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={on === true}
        aria-label={ACCOUNT_EMAILS_LABEL}
        aria-describedby="account-emails-hint"
        className="switch mt-1 disabled:opacity-50"
        disabled={on === null || saving}
        onClick={toggle}
      />
    </section>
  );
}

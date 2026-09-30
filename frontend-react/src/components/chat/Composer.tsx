import { useRef, useState } from 'react';
import Icon from '../Icon';
import { useT } from '../../lib/i18n';
import { useToast } from '../../lib/toast';
import { convertTier, MAX_CONVERT_CHARS, zipToBlocks } from '../../lib/chat';
import { covers, type TrialBalance } from '../../lib/credits';
import type { ModelTiers } from '../../types';

const FRAMEWORKS = ['QBCore', 'ESX', 'Qbox', 'Standalone'];

interface Props {
  framework: string;
  onFramework: (f: string) => void;
  tier: string;
  onTier: (t: string) => void;
  tiers: ModelTiers;
  busy: boolean;
  /** A paid build/convert is still running in this thread elsewhere. */
  paidLocked: boolean;
  credits: number | null;
  /** Active trial bucket — pays only for tiers marked `trial` in `tiers`. */
  trial: TrialBalance | null;
  /** Both resolve true once the server accepted the turn; false gives the
   * user their input back (sign-in needed, too few credits, plan limit…). */
  onPlan: (text: string) => Promise<boolean>;
  onConvert: (code: string, fromFramework: string, note: string, cost: number) => Promise<boolean>;
}

/** Bottom input. Text alone = a free plan message. With code attached (zip or
 * paste) the send button becomes an explicit priced "Convert to X". */
export default function Composer({
  framework, onFramework, tier, onTier, tiers, busy, paidLocked, credits, trial, onPlan, onConvert,
}: Props) {
  const t = useT();
  const { show } = useToast();
  const [text, setText] = useState('');
  const [code, setCode] = useState<string | null>(null);
  const [codeLabel, setCodeLabel] = useState('');
  const [pasting, setPasting] = useState(false);
  // No default: converting from the wrong framework is charged all the same,
  // so the source is always the user's explicit pick.
  const [from, setFrom] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  // Read after an await, to see whether the user typed/attached again since.
  const textRef = useRef(text);
  textRef.current = text;
  const codeRef = useRef(code);
  codeRef.current = code;

  const converting = code !== null;
  const convertCost = converting ? tiers[convertTier(code)]?.credits ?? 1 : 0;
  const convertTrialOk = converting && !!tiers[convertTier(code)]?.trial;
  const canSend = !busy && (converting
    ? code.trim().length > 0 && from !== '' && from !== framework && !paidLocked
    : text.trim().length >= 3);

  function autoGrow() {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 240)}px`;
  }

  function clearCode() {
    setCode(null);
    setCodeLabel('');
    setPasting(false);
  }

  function startPaste() {
    setPasting(true);
    setCode('');
    setCodeLabel(t('chat.pastedCode'));
  }

  async function submit() {
    if (!canSend) return;
    const snapshot = { text, code, codeLabel, pasting };
    const note = text.trim();
    setText('');
    requestAnimationFrame(autoGrow);
    let accepted: boolean;
    if (converting) {
      clearCode();
      accepted = await onConvert(snapshot.code!, from, note, convertCost);
    } else {
      accepted = await onPlan(note);
    }
    if (accepted) return;
    // Nothing was sent — hand the input back, unless they've typed or
    // attached something new in the meantime.
    if (!textRef.current) {
      setText(snapshot.text);
      requestAnimationFrame(autoGrow);
    }
    if (snapshot.code !== null && codeRef.current === null) {
      setCode(snapshot.code);
      setCodeLabel(snapshot.codeLabel);
      setPasting(snapshot.pasting);
    }
  }

  async function onZip(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    try {
      const { code: blocks, count, tooLarge } = await zipToBlocks(file);
      if (!count) { show(t('chat.noCodeFiles'), 'error'); return; }
      if (tooLarge) { show(t('chat.tooLarge'), 'error'); return; }
      setPasting(false);
      setCode(blocks);
      setCodeLabel(`${file.name} · ${count} ${t('chat.filesAttached')}`);
    } catch {
      show(t('chat.noCodeFiles'), 'error');
    }
  }

  const creditsText = (n: number) => `${n} ${n === 1 ? t('common.credit') : t('common.credits')}`;
  const shortForConvert = converting && credits !== null && !covers(credits, trial, convertCost, convertTrialOk);

  return (
    <form className="chat-composer" onSubmit={(e) => { e.preventDefault(); void submit(); }}>
      {pasting && (
        <textarea
          className="chat-paste"
          rows={6}
          maxLength={MAX_CONVERT_CHARS}
          placeholder={t('chat.pastePlaceholder')}
          value={code ?? ''}
          onChange={(e) => { setCode(e.target.value); setCodeLabel(t('chat.pastedCode')); }}
          aria-label={t('chat.pasteCode')}
        />
      )}
      {converting && !pasting && (
        <div className="chat-attachment">
          <Icon name="code" /> <span className="truncate flex-1">{codeLabel}</span>
          <button type="button" className="chat-icon-btn" onClick={clearCode}>{t('chat.removeCode')}</button>
        </div>
      )}
      <textarea
        ref={inputRef}
        rows={1}
        className="chat-input"
        value={text}
        maxLength={6000}
        placeholder={converting ? t('chat.placeholderCode') : t('chat.placeholder')}
        aria-label={t('chat.placeholder')}
        onChange={(e) => { setText(e.target.value); autoGrow(); }}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            void submit();
          }
        }}
      />
      <div className="chat-composer-bar">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <button type="button" className="chat-icon-btn" disabled={busy} onClick={() => fileRef.current?.click()}>
            <Icon name="upload" /> {t('chat.attachZip')}
          </button>
          <input ref={fileRef} type="file" accept=".zip" className="hidden" onChange={onZip} />
          <button
            type="button"
            className="chat-icon-btn"
            disabled={busy}
            onClick={() => (pasting ? clearCode() : startPaste())}
          >
            {pasting ? t('chat.removeCode') : t('chat.pasteCode')}
          </button>
          {converting && (
            <label className="chat-select-label is-labeled">
              {t('chat.from')}
              <select
                className="chat-select"
                value={from}
                aria-label={t('chat.from')}
                required
                onChange={(e) => setFrom(e.target.value)}
              >
                <option value="" disabled>{t('chat.fromPick')}</option>
                {FRAMEWORKS.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </label>
          )}
          <label className={`chat-select-label ${converting ? 'is-labeled' : ''}`}>
            {converting ? t('chat.convertTo') : t('chat.framework')}
            <select
              className="chat-select"
              value={framework}
              aria-label={converting ? t('chat.convertTo') : t('chat.framework')}
              onChange={(e) => onFramework(e.target.value)}
            >
              {FRAMEWORKS.map((f) => <option key={f} value={f}>{f}</option>)}
            </select>
          </label>
          {!converting && (
            <label className="chat-select-label">
              {t('chat.model')}
              <select
                className="chat-select"
                value={tier}
                aria-label={t('chat.model')}
                onChange={(e) => onTier(e.target.value)}
              >
                {Object.entries(tiers).map(([key, opt]) => (
                  <option key={key} value={key}>
                    {opt.label} · {creditsText(opt.credits)}{key === 'standard' ? ' ⚠' : ''}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <button type="submit" className="btn-primary text-sm" disabled={!canSend}>
          {converting
            ? `${t('chat.convertTo')} ${framework} · ${creditsText(convertCost)}`
            : <><Icon name="sparkles" /> {t('chat.send')}</>}
        </button>
      </div>
      {!converting && tier === 'standard' && <p role="alert" className="chat-warning">⚠ {t('sf.model.standard.issue')}</p>}
      {converting && from === '' && <p className="chat-warning">⚠ {t('chat.pickFrom')}</p>}
      {converting && from !== '' && from === framework && <p role="alert" className="chat-warning">⚠ {t('chat.sameFramework')}</p>}
      {converting && paidLocked && <p className="chat-warning">⚠ {t('chat.stillRunning')}</p>}
      {shortForConvert && (
        <p className="chat-warning">
          {!convertTrialOk && trial && `${t('credits.trialStandardOnly')} `}
          {t('chat.needsCredits').replace('{required}', String(convertCost)).replace('{balance}', String(credits))}
        </p>
      )}
      {!converting && <p className="chat-hint">{t('chat.planFree')}</p>}
    </form>
  );
}

import { useRef, useState } from 'react';
import Icon from '../Icon';
import { useT } from '../../lib/i18n';
import { useToast } from '../../lib/toast';
import { countFileBlocks, MAX_CONVERT_CHARS, zipToBlocks } from '../../lib/chat';
import type { ModelTiers } from '../../types';

const FRAMEWORKS = ['QBCore', 'ESX', 'Qbox', 'Standalone'];

/** The first framework in the list that isn't `target` — used to auto-switch
 * the "from" framework away from the target whenever they'd otherwise collide
 * (see F5: when code is attached with from === framework). */
function firstOtherFramework(target: string): string {
  return FRAMEWORKS.find((f) => f !== target) ?? FRAMEWORKS[0];
}

interface Props {
  framework: string;
  onFramework: (f: string) => void;
  tier: string;
  onTier: (t: string) => void;
  tiers: ModelTiers;
  busy: boolean;
  onPlan: (text: string) => void;
  onConvert: (code: string, fromFramework: string, note: string, cost: number) => void;
}

/** Bottom input. Text alone = a free plan message. With code attached (zip or
 * paste) the send button becomes an explicit priced "Convert to X". */
export default function Composer({ framework, onFramework, tier, onTier, tiers, busy, onPlan, onConvert }: Props) {
  const t = useT();
  const { show } = useToast();
  const [text, setText] = useState('');
  const [code, setCode] = useState<string | null>(null);
  const [codeLabel, setCodeLabel] = useState('');
  const [pasting, setPasting] = useState(false);
  const [from, setFrom] = useState(framework === 'ESX' ? 'QBCore' : 'ESX');
  const fileRef = useRef<HTMLInputElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const converting = code !== null;
  const convertCost = converting
    ? (countFileBlocks(code) >= 2 ? tiers.advanced?.credits ?? 4 : tiers.standard?.credits ?? 1)
    : 0;
  const canSend = !busy && (converting
    ? code.trim().length > 0 && from !== framework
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
    if (from === framework) setFrom(firstOtherFramework(framework));
  }

  function submit() {
    if (!canSend) return;
    if (converting) {
      onConvert(code!, from, text.trim(), convertCost);
      clearCode();
    } else {
      onPlan(text.trim());
    }
    setText('');
    requestAnimationFrame(autoGrow);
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
      if (from === framework) setFrom(firstOtherFramework(framework));
    } catch {
      show(t('chat.noCodeFiles'), 'error');
    }
  }

  const credits = (n: number) => `${n} ${n === 1 ? t('common.credit') : t('common.credits')}`;

  return (
    <form className="chat-composer" onSubmit={(e) => { e.preventDefault(); submit(); }}>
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
            submit();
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
            <label className="chat-select-label">
              {t('chat.from')}
              <select
                className="chat-select"
                value={from}
                aria-label={t('chat.from')}
                onChange={(e) => setFrom(e.target.value)}
              >
                {FRAMEWORKS.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </label>
          )}
          <label className="chat-select-label">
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
                    {opt.label} · {credits(opt.credits)}{key === 'standard' ? ' ⚠' : ''}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <button type="submit" className="btn-primary text-sm" disabled={!canSend}>
          {converting
            ? `${t('chat.convertTo')} ${framework} · ${credits(convertCost)}`
            : <><Icon name="sparkles" /> {t('chat.send')}</>}
        </button>
      </div>
      {!converting && tier === 'standard' && <p role="alert" className="chat-warning">⚠ {t('sf.model.standard.issue')}</p>}
      {converting && from === framework && <p role="alert" className="chat-warning">⚠ {t('chat.sameFramework')}</p>}
      {!converting && <p className="chat-hint">{t('chat.planFree')}</p>}
    </form>
  );
}

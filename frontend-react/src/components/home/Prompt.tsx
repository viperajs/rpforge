import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';
import Icon from '../Icon';
import { FrameworkChips, type Framework } from '../FrameworkPicker';
import { draftState } from '../../lib/draft';
import { EXAMPLES } from '../../lib/emptyState';
import { trackEvent } from '../../lib/presence';
import { readLastFramework } from '../../lib/scriptforge';

const IDEAS = EXAMPLES.slice(0, 3);

/** The home page's prompt box: the description and the framework, which open
 * in ScriptForge's own composer (lib/draft.ts). Nothing is sent from here and
 * nothing is charged; the chat's button names the price first. */
export default function Prompt() {
  const navigate = useNavigate();
  const [text, setText] = useState('');
  // The prerendered page shows QBCore; a returning visitor's own pick follows.
  const [framework, setFramework] = useState<Framework>('QBCore');
  useEffect(() => { const last = readLastFramework(); if (last) setFramework(last); }, []);

  function open(e?: FormEvent) {
    e?.preventDefault();
    trackEvent('action', text.trim() ? 'Home prompt: opened with a description' : 'Home prompt: opened empty');
    navigate('/scriptforge', { state: draftState(text, framework) });
  }

  return (
    <form className="prompt-box sheet" onSubmit={open}>
      <div className="prompt-main">
      <label htmlFor="home-prompt" className="sr-only">Describe the script you want</label>
      <textarea
        id="home-prompt"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="A coffee shop job with brewing, a till and a boss menu…"
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); open(); }
        }}
      />
      <div className="prompt-foot">
        <FrameworkChips value={framework} onChange={setFramework} label="Framework" />
        <button type="submit" className="btn-primary">Open in ScriptForge <Icon name="arrowRight" /></button>
      </div>
      </div>
      <div className="prompt-ideas" role="group" aria-label="Ideas to start from">
        {IDEAS.map((idea) => (
          <button key={idea} type="button" onClick={() => setText(idea)}>
            {idea}<Icon name="plus" />
          </button>
        ))}
      </div>
    </form>
  );
}

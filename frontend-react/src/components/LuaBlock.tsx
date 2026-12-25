import hljs from 'highlight.js/lib/core';
import lua from 'highlight.js/lib/languages/lua';
import Icon from './Icon';

if (!hljs.getLanguage('lua')) hljs.registerLanguage('lua', lua);

/** A Lua sample with its file name (the landing and guide pages). Highlighted
 * once at render, not in an effect, so the prerendered HTML (prerender.ts)
 * already carries the colours and the client renders the same markup.
 * highlight.js escapes the code itself. */
export default function LuaBlock({ file, code }: { file: string; code: string }) {
  const html = hljs.highlight(code, { language: 'lua' }).value;
  return (
    <div className="result">
      <div className="flex items-center gap-2 border-b border-line px-4 py-3">
        <Icon name="code" />
        <span className="mono truncate text-xs text-subtle">{file}</span>
      </div>
      <div className="max-h-[32rem] overflow-y-auto bg-[var(--code-bg)]">
        <pre className="hljs-pre"><code className="hljs language-lua" dangerouslySetInnerHTML={{ __html: html }} /></pre>
      </div>
    </div>
  );
}

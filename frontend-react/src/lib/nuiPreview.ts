/** UI Preview (2026-10-26), the browser half: which file is the NUI page,
 * the page assembled from the generation's files with the FiveM runtime
 * stand-in in front of it, and what the parent accepts from the frame.
 *
 * The page runs in /nui-preview.html (public/), framed with
 * sandbox="allow-scripts" and never allow-same-origin: an opaque origin with
 * its own Content-Security-Policy (no network, inline code only). It can't be
 * a srcdoc frame — a srcdoc document inherits the site's own policy, which
 * only runs scripts by hash, so no NUI script would ever run in production.
 *
 * The backend reads the same files the same way (backend/nui_preview.py:
 * ui_page, the page's references) and sends the events the Lua sends.
 * Pure — tests/nuiPreview.test.mjs loads it straight in node. */

export interface NuiFile { name: string; content: string }

/** The frame the preview runs in (public/nui-preview.html). */
export const PREVIEW_FRAME_SRC = '/nui-preview.html';
/** The size FiveM pages are designed for; the frame is scaled to fit. */
export const PREVIEW_WIDTH = 1920;
export const PREVIEW_HEIGHT = 1080;

const MANIFESTS = ['fxmanifest.lua', '__resource.lua'];
const PAGE_EXT = /\.html?$/i;
const NAME_RE = /^-?[A-Za-z_][\w-]{0,63}$/;
const TAG_RE = /^[a-z][a-z0-9-]{0,31}$/;

export const MAX_SELECTOR = 500;
export const MAX_TEXT = 200;
export const MAX_HTML = 2048;
const MAX_BODY = 2000;

function dirname(path: string): string {
  const i = path.lastIndexOf('/');
  return i === -1 ? '' : path.slice(0, i);
}

/** posix-normalised `base/path`, or null when it climbs out of the resource. */
function joinPath(base: string, path: string): string | null {
  const out: string[] = [];
  for (const seg of `${base ? `${base}/` : ''}${path}`.split('/')) {
    if (!seg || seg === '.') continue;
    if (seg === '..') {
      if (!out.length) return null;
      out.pop();
    } else out.push(seg);
  }
  return out.length ? out.join('/') : null;
}

/** The resource file a page reference names, or null for anything outside
 * the resource (another site, a data: URL) — backend nui_preview.local_path.
 * `nui://<res>/x` and `https://cfx-nui-<res>/x` are the resource's own;
 * '/x' is from its root. */
export function localPath(ref: string, baseDir: string): string | null {
  const r = (ref || '').trim();
  if (!r || /^(#|data:|blob:|javascript:|about:)/i.test(r)) return null;
  let path = r;
  let base = baseDir;
  const own = /^(?:nui:\/\/[^/]+|https?:\/\/cfx-nui-[^/]+)\/(.*)$/i.exec(r);
  if (own) {
    path = own[1];
    base = '';
  } else if (/^[A-Za-z][A-Za-z0-9+.-]*:/.test(r) || r.startsWith('//')) {
    return null;
  }
  path = path.split('#')[0].split('?')[0];
  if (path.startsWith('/')) {
    path = path.replace(/^\/+/, '');
    base = '';
  }
  return path ? joinPath(base, path) : null;
}

/** fxmanifest's `ui_page`, as written. */
export function uiPageOf(manifest: string): string | null {
  const m = /^[ \t]*ui_page[ \t]*\(?[ \t]*(['"])(.+?)\1/m.exec(manifest || '');
  return m ? m[2] : null;
}

/** The NUI page: fxmanifest's ui_page, else the resource's index (or first)
 * HTML file — backend nui_preview.page_name. */
export function pageName(files: NuiFile[]): string | null {
  const byLower = new Map(files.map((f) => [f.name.toLowerCase(), f]));
  const manifest = MANIFESTS.map((n) => byLower.get(n)).find(Boolean);
  const ui = manifest ? uiPageOf(manifest.content) : null;
  const path = ui ? localPath(ui, '') : null;
  if (path && byLower.has(path.toLowerCase())) return byLower.get(path.toLowerCase())!.name;
  const pages = files.map((f) => f.name).filter((n) => PAGE_EXT.test(n));
  pages.sort((a, b) => {
    const ai = a.slice(a.lastIndexOf('/') + 1).toLowerCase() === 'index.html' ? 0 : 1;
    const bi = b.slice(b.lastIndexOf('/') + 1).toLowerCase() === 'index.html' ? 0 : 1;
    return ai - bi || a.split('/').length - b.split('/').length || a.toLowerCase().localeCompare(b.toLowerCase());
  });
  return pages[0] ?? null;
}

export const hasUi = (files: NuiFile[]) => pageName(files) !== null;

function attr(tag: string, name: string): string | null {
  const m = new RegExp(`\\s${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)'|([^\\s"'>]+))`, 'i').exec(tag);
  return m ? (m[1] ?? m[2] ?? m[3] ?? '') : null;
}

const escAttr = (s: string) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

/** JSON that can sit inside a <script> element. */
const jsonForScript = (value: unknown) => JSON.stringify(value).replace(/</g, '\\u003c')
  .replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');

/** What the page's own HTML holds, as `tag`, `tag#id` and `tag.class`: an
 * element the picker finds among them is written in the page; one that
 * isn't, a script built. */
export function staticSignatures(html: string): string[] {
  const text = (html || '').replace(/<!--[\s\S]*?-->/g, '')
    .replace(/<(script|style|template)\b[^>]*>[\s\S]*?<\/\1\s*>/gi, '');
  const out = new Set<string>();
  for (const m of text.matchAll(/<([a-zA-Z][a-zA-Z0-9-]*)\b([^>]*)>/g)) {
    const tag = m[1].toLowerCase();
    const id = attr(m[0], 'id');
    const classes = (attr(m[0], 'class') || '').split(/\s+/).filter((c) => NAME_RE.test(c));
    if (id && NAME_RE.test(id)) out.add(`${tag}#${id}`);
    classes.forEach((c) => out.add(`${tag}.${c}`));
    if (!id && !classes.length) out.add(tag);
    if (out.size >= 4000) break;
  }
  return [...out];
}

export interface AssembledPreview {
  html: string;
  page: string;
  /** The page has its own browser preview (sample data when
   * GetParentResourceName is undefined — what ai/prompts/nui_design.md asks
   * every build for). */
  ownPreview: boolean;
  /** How this assembly runs it: 'own' leaves GetParentResourceName undefined
   * so the page's own preview runs; 'game' defines it, so the page waits for
   * the Lua's messages as in the game. */
  mode: PreviewMode;
  /** Scripts and stylesheets from outside the resource: not loaded. */
  blocked: string[];
  /** Files the page loads that the resource doesn't have. */
  missing: string[];
}

export type PreviewMode = 'game' | 'own';

/** What a NUI callback answers the page (backend nui_preview.ui_messages). */
export interface CallbackAnswer { name: string; response: unknown }

export interface AssembleOptions {
  /** Default: the page's own preview when it has one, else the game. */
  mode?: PreviewMode;
  /** Answers for the page's NUI callbacks; any other gets {"ok":true}. */
  callbacks?: CallbackAnswer[] | null;
  /** @font-face rules for the fonts the page asks for, as data: URLs
   * (lib/nuiFonts.ts fontFaceCss): written after the page's own styles. */
  fontCss?: string;
}

/** The callbacks as the runtime takes them: name → the JSON it answers. */
export function callbackAnswers(callbacks: CallbackAnswer[] | null | undefined): Record<string, string> {
  const out: Record<string, string> = {};
  for (const c of callbacks || []) {
    if (!c || typeof c.name !== 'string' || !c.name || c.name.length > 200 || c.response === undefined) continue;
    if (Object.prototype.hasOwnProperty.call(out, c.name)) continue;
    try { out[c.name] = JSON.stringify(c.response); } catch { /* not JSON: the default answer */ }
  }
  return out;
}

/** What the page got for a callback, as the developer log shows it. */
export function answerFor(name: string, answers: Record<string, string>): string {
  return Object.prototype.hasOwnProperty.call(answers, name) ? answers[name] : '{"ok":true}';
}

// `typeof GetParentResourceName === 'function'` / `!== 'undefined'` / `'GetParentResourceName' in window`:
// the page tells the game from a plain browser, and has a preview for the latter.
const OWN_PREVIEW_RE = /typeof\s+(?:window\.)?GetParentResourceName\s*[!=]==?\s*['"](?:function|undefined)['"]|['"]GetParentResourceName['"]\s+in\s+window/;
// The same test only to pick the resource's name, with a fallback —
// `typeof GetParentResourceName === 'function' ? GetParentResourceName() : 'x'`, in
// either order — is no preview: such a page waits for the Lua like any other.
const NAME_FALLBACK_RE = /typeof\s+(?:window\.)?GetParentResourceName\s*[!=]==?\s*['"](?:function|undefined)['"]\s*\)?\s*\?\s*(?:[^:;\n]*:\s*)?(?:window\.)?GetParentResourceName\s*\(\s*\)/g;

/** Whether page code tells the game from a plain browser (and so has a browser preview). */
export const hasOwnPreview = (code: string) => OWN_PREVIEW_RE.test((code || '').replace(NAME_FALLBACK_RE, ''));

/** The page with its local stylesheets and scripts written into it and the
 * runtime (previewRuntime) first in <head>. `resource` is what
 * GetParentResourceName() returns. Null when the files have no page. */
export function assemblePreview(files: NuiFile[], resource: string, options: AssembleOptions = {}): AssembledPreview | null {
  const page = pageName(files);
  if (!page) return null;
  const byLower = new Map(files.map((f) => [f.name.toLowerCase(), f]));
  const base = dirname(page);
  const source = byLower.get(page.toLowerCase())!.content;
  const blocked: string[] = [];
  const missing: string[] = [];
  const deferred: string[] = [];

  const load = (ref: string): NuiFile | null => {
    const path = localPath(ref, base);
    if (path === null) { blocked.push(ref); return null; }
    const f = byLower.get(path.toLowerCase());
    if (!f) missing.push(path);
    return f ?? null;
  };

  // One pass, so nothing written in is read again.
  let html = source.replace(/<link\b[^>]*>|<script\b([^>]*)>([\s\S]*?)<\/script\s*>|<base\b[^>]*>/gi, (tag, attrs) => {
    if (/^<base\b/i.test(tag)) return '';
    if (/^<link\b/i.test(tag)) {
      const href = attr(tag, 'href');
      if (!href || !/\bstylesheet\b/i.test(attr(tag, 'rel') || '')) return tag;
      const f = load(href);
      return f ? `<style data-rpforge-file="${escAttr(f.name)}">\n${f.content.replace(/<\/style/gi, '<\\/style')}\n</style>` : '';
    }
    const open = `<script${attrs}>`;
    const src = attr(open, 'src');
    if (src === null) return tag;                                  // an inline script, as written
    const f = load(src);
    if (!f) return '';
    const isModule = (attr(open, 'type') || '').toLowerCase() === 'module';
    const code = `<script${isModule ? ' type="module"' : ''} data-rpforge-file="${escAttr(f.name)}">\n${
      f.content.replace(/<\/script/gi, '<\\/script')}\n</script>`;
    // defer/async run once the page is parsed: at the end of <body>, in order.
    if (!isModule && (attr(open, 'defer') !== null || attr(open, 'async') !== null
      || /\s(defer|async)(\s|$)/i.test(attrs))) {
      deferred.push(code);
      return '';
    }
    return code;
  });
  if (deferred.length) {
    const end = html.search(/<\/body\s*>(?![\s\S]*<\/body)/i);
    html = end === -1 ? `${html}\n${deferred.join('\n')}` : `${html.slice(0, end)}${deferred.join('\n')}\n${html.slice(end)}`;
  }
  // The page's fonts, after its own styles: an @font-face of its own whose
  // file the frame can't load gives way to ours.
  if (options.fontCss) {
    const fonts = `<style data-rpforge-fonts>\n${options.fontCss.replace(/<\/style/gi, '<\\/style')}\n</style>`;
    const close = html.search(/<\/head\s*>/i);
    html = close === -1 ? `${fonts}\n${html}` : `${html.slice(0, close)}${fonts}\n${html.slice(close)}`;
  }
  const ownPreview = hasOwnPreview(html);
  const mode: PreviewMode = options.mode ?? (ownPreview ? 'own' : 'game');
  const config: RuntimeConfig = {
    resource, page, statics: staticSignatures(source), ownPreview: mode === 'own', callbacks: callbackAnswers(options.callbacks),
  };
  const runtime = `<script data-rpforge-runtime>(${previewRuntime.toString()})(window, ${jsonForScript(config)});</script>`;
  if (/<head\b[^>]*>/i.test(html)) html = html.replace(/<head\b[^>]*>/i, (m) => `${m}\n${runtime}`);
  else if (/<html\b[^>]*>/i.test(html)) html = html.replace(/<html\b[^>]*>/i, (m) => `${m}\n<head>${runtime}</head>`);
  else if (/^\s*<!doctype[^>]*>/i.test(html)) html = html.replace(/^\s*<!doctype[^>]*>/i, (m) => `${m}\n${runtime}`);
  else html = `${runtime}\n${html}`;
  return { html, page, ownPreview, mode, blocked: [...new Set(blocked)], missing: [...new Set(missing)] };
}

export interface RuntimeConfig {
  resource: string;
  page: string;
  statics: string[];
  /** Leave GetParentResourceName undefined: the page's own preview runs. */
  ownPreview?: boolean;
  /** name → the JSON a NUI callback answers (callbackAnswers). */
  callbacks?: Record<string, string>;
}

/** Runs in the preview frame before any of the page's own scripts. Injected
 * as source text (assemblePreview), so it must not use anything from outside
 * its own body.
 *
 * - GetParentResourceName() returns the resource's folder name — unless the
 *   page has its own browser preview (cfg.ownPreview), which runs instead.
 * - localStorage, sessionStorage and document.cookie, which throw in a
 *   sandboxed frame, work for as long as the page is shown (localStorage in
 *   memory, a cookie is dropped): a page reading its settings at the top of
 *   its script would otherwise die before it listens for anything.
 * - fetch / XMLHttpRequest to https://<resource>/<callback> never reach the
 *   network: the parent is told ({rpforge:'callback'}) and the page gets what
 *   the Lua answers that callback (cfg.callbacks — the server's rows for an
 *   MDT search, say), else {"ok":true}. Anything else is refused
 *   ({rpforge:'blocked'}).
 * - {rpforge:'event', payload} from the parent reaches the page as a window
 *   'message' event whose data is the payload — what SendNUIMessage does in
 *   the game; the parent's own message never reaches the page's listeners.
 * - The element picker ({rpforge:'picker', on}): the element under the
 *   pointer is posted ({rpforge:'hover', rect, tag}); a click (which the page
 *   never sees) posts {rpforge:'picked', element, rect}. The parent draws the
 *   outline, the label and the pins over the scaled frame.
 * - {rpforge:'track', items:[{id, selector}]} keeps posting where those
 *   elements are ({rpforge:'rects'}) as the page scrolls, moves or re-renders.
 * - {rpforge:'check'} answers whether anything is visible; {rpforge:'reveal'}
 *   shows what the page hides until the Lua opens it (never an empty screen).
 * - S and Esc pressed over the page reach the parent ({rpforge:'key'}).
 *   Page errors go to the parent. */
export function previewRuntime(win: any, cfg: RuntimeConfig): void {
  const parentWin = win.parent;
  const doc = win.document;
  const resource = String(cfg.resource || '');
  const statics: Record<string, boolean> = {};
  (cfg.statics || []).forEach((s) => { statics[s] = true; });
  const NAME = /^-?[A-Za-z_][\w-]{0,63}$/;
  const OK = '{"ok":true}';
  const answers: Record<string, string> = cfg.callbacks && typeof cfg.callbacks === 'object' ? cfg.callbacks : {};
  const answer = (name: string | null) => (name !== null && Object.prototype.hasOwnProperty.call(answers, name)
    && typeof answers[name] === 'string' ? answers[name] : OK);

  const post = (msg: Record<string, unknown>) => {
    try { parentWin.postMessage(msg, '*'); } catch (e) { /* the parent is gone */ }
  };

  const callbackName = (url: unknown): string | null => {
    let u: any;
    try { u = new win.URL(String(url)); } catch (e) { return null; }
    if (u.protocol !== 'https:' && u.protocol !== 'http:') return null;
    const host = String(u.hostname).toLowerCase();
    const res = resource.toLowerCase();
    if (!res || (host !== res && host !== `cfx-nui-${res}`)) return null;
    let name = String(u.pathname).replace(/^\/+/, '');
    try { name = decodeURIComponent(name); } catch (e) { /* keep it as written */ }
    return name.slice(0, 200);
  };
  const bodyText = (body: any): string => {
    if (body === null || body === undefined) return '';
    if (typeof body === 'string') return body.slice(0, 2000);
    return `[${(body && body.constructor && body.constructor.name) || typeof body}]`;
  };
  const callback = (name: string, method: unknown, body: unknown) => {
    post({ rpforge: 'callback', name, method: String(method || 'GET').toUpperCase().slice(0, 10), body: bodyText(body) });
  };

  if (!cfg.ownPreview) win.GetParentResourceName = () => resource;

  const memoryStorage = () => {
    const items = new Map<string, string>();
    return {
      get length() { return items.size; },
      key: (i: number) => [...items.keys()][i] ?? null,
      getItem: (k: unknown) => items.get(String(k)) ?? null,
      setItem: (k: unknown, v: unknown) => { items.set(String(k), String(v)); },
      removeItem: (k: unknown) => { items.delete(String(k)); },
      clear: () => items.clear(),
    };
  };
  ['localStorage', 'sessionStorage'].forEach((name) => {
    Object.defineProperty(win, name, { value: memoryStorage(), configurable: true });
  });
  Object.defineProperty(doc, 'cookie', { get: () => '', set: () => {}, configurable: true });

  win.fetch = (input: any, init?: any) => {
    const url = input && typeof input === 'object' && 'url' in input ? input.url : String(input);
    const name = callbackName(url);
    if (name === null) {
      post({ rpforge: 'blocked', url: String(url).slice(0, 300) });
      return Promise.reject(new TypeError('The UI preview has no network access.'));
    }
    callback(name, (init && init.method) || (input && input.method) || 'GET', init && init.body);
    return Promise.resolve(new win.Response(answer(name), { status: 200, headers: { 'Content-Type': 'application/json' } }));
  };

  const XHR = win.XMLHttpRequest;
  if (XHR && XHR.prototype) {
    const realOpen = XHR.prototype.open;
    const realSend = XHR.prototype.send;
    XHR.prototype.open = function (this: any, method: unknown, url: unknown) {
      this.rpforgeName = callbackName(url);
      this.rpforgeMethod = method;
      if (this.rpforgeName === null) post({ rpforge: 'blocked', url: String(url).slice(0, 300) });
      // eslint-disable-next-line prefer-rest-params
      return realOpen.apply(this, arguments as any);
    };
    XHR.prototype.send = function (this: any, body?: unknown) {
      const xhr = this;
      // eslint-disable-next-line prefer-rest-params
      if (xhr.rpforgeName === null || xhr.rpforgeName === undefined) return realSend.apply(xhr, arguments as any);
      callback(xhr.rpforgeName, xhr.rpforgeMethod, body);
      const text = answer(xhr.rpforgeName);
      let parsed: unknown = null;
      try { parsed = JSON.parse(text); } catch (e) { /* the text itself */ }
      const fixed: Record<string, unknown> = {
        readyState: 4, status: 200, statusText: 'OK', responseText: text, responseURL: '',
        response: xhr.responseType === 'json' ? parsed : text,
      };
      Object.keys(fixed).forEach((k) => Object.defineProperty(xhr, k, { value: fixed[k], configurable: true }));
      xhr.getAllResponseHeaders = () => 'content-type: application/json\r\n';
      xhr.getResponseHeader = (h: string) => (String(h).toLowerCase() === 'content-type' ? 'application/json' : null);
      win.setTimeout(() => {
        ['readystatechange', 'load', 'loadend'].forEach((type) => xhr.dispatchEvent(new win.Event(type)));
      }, 0);
      return undefined;
    };
  }

  // ─── the picker, the tracked elements and the page's visibility ───────────
  // The parent draws every outline, pin and label over the scaled frame, from
  // the rects posted here (page px), so they stay crisp at any scale.
  let picking = false;
  let hovered: any = null;
  let tracked: Array<{ id: string; selector: string }> = [];
  let trackTimer: any = null;
  let lastRects = '';
  const ours = (el: any) => el && el.hasAttribute && el.hasAttribute('data-rpforge');
  const pickable = (el: any) => el && el.nodeType === 1 && !ours(el) && el !== doc.documentElement;
  const find = (selector: unknown) => {
    try { return typeof selector === 'string' && selector ? doc.querySelector(selector) : null; } catch (e) { return null; }
  };
  const rectOf = (el: any) => {
    if (!el || !el.getBoundingClientRect || el.isConnected === false) return null;
    const r = el.getBoundingClientRect();
    const n = (v: unknown) => Math.round(Number(v) * 10) / 10 || 0;
    return { x: n(r.left), y: n(r.top), w: n(r.width), h: n(r.height) };
  };
  const esc = (s: string) => (win.CSS && win.CSS.escape ? win.CSS.escape(s) : String(s).replace(/[^\w-]/g, '\\$&'));
  const classesOf = (el: any) => {
    const out: string[] = [];
    const list = el.classList || [];
    for (let i = 0; i < list.length && out.length < 20; i += 1) if (NAME.test(list[i])) out.push(list[i]);
    return out;
  };
  const uniqueId = (el: any) => {
    if (!el.id || !NAME.test(el.id)) return false;
    try { return doc.querySelectorAll(`#${esc(el.id)}`).length === 1; } catch (e) { return false; }
  };
  const selectorOf = (el: any) => {
    if (uniqueId(el)) return `#${esc(el.id)}`;
    const parts: string[] = [];
    for (let node = el; node && node.nodeType === 1 && node !== doc.documentElement; node = node.parentElement) {
      if (node !== el && uniqueId(node)) { parts.unshift(`#${esc(node.id)}`); break; }
      let part = node.tagName.toLowerCase() + classesOf(node).filter((c) => !/^is-|^active$|^hidden$|^show$/.test(c))
        .slice(0, 3).map((c) => `.${esc(c)}`).join('');
      const parent = node.parentElement;
      if (parent) {
        let same = 0;
        let index = 0;
        for (let i = 0; i < parent.children.length; i += 1) {
          const child = parent.children[i];
          if (child.tagName === node.tagName && !ours(child)) {
            same += 1;
            if (child === node) index = same;
          }
        }
        if (same > 1) part += `:nth-of-type(${index})`;
      }
      parts.unshift(part);
      if (node.tagName === 'BODY') break;
    }
    return parts.join(' > ').slice(0, 500);
  };
  const describe = (el: any) => {
    const tag = String(el.tagName).toLowerCase();
    const classes = classesOf(el);
    const id = el.id && NAME.test(el.id) ? el.id : null;
    const text = String(el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 200);
    const html = String(el.outerHTML || '').slice(0, 2048);
    const written = (id && statics[`${tag}#${id}`]) || classes.some((c) => statics[`${tag}.${c}`])
      || (!id && !classes.length && statics[tag]);
    return { selector: selectorOf(el), tag, id, classes, text, html, file: written ? cfg.page : null };
  };
  const swallow = (event: any) => {
    if (!picking) return;
    event.preventDefault();
    event.stopPropagation();
    event.stopImmediatePropagation();
  };
  const hover = (el: any) => {
    hovered = el;
    post({ rpforge: 'hover', rect: el ? rectOf(el) : null, tag: el ? String(el.tagName).toLowerCase() : '' });
  };
  const setPicking = (on: boolean) => {
    picking = on;
    if (!on && hovered) hover(null);
    if (doc.documentElement) doc.documentElement.style.cursor = on ? 'crosshair' : '';
  };
  const postRects = () => {
    trackTimer = null;
    const rects = tracked.map((t) => ({ id: t.id, rect: rectOf(find(t.selector)) }));
    const key = JSON.stringify(rects);
    if (key === lastRects) return;
    lastRects = key;
    post({ rpforge: 'rects', rects });
  };
  const soon = () => { if (!trackTimer && tracked.length) trackTimer = win.setTimeout(postRects, 40); };
  let tracking: any = null;
  const track = (items: unknown) => {
    tracked = (Array.isArray(items) ? items : []).slice(0, 20)
      .filter((t: any) => t && typeof t.id === 'string' && t.id.length <= 40 && typeof t.selector === 'string')
      .map((t: any) => ({ id: t.id, selector: t.selector.slice(0, 500) }));
    lastRects = '';
    postRects();
    // An animation or a re-render moves an element without a scroll.
    if (tracked.length && !tracking) tracking = win.setInterval(postRects, 400);
    if (!tracked.length && tracking) { win.clearInterval(tracking); tracking = null; }
  };

  const SKIP = /^(SCRIPT|STYLE|LINK|META|TITLE|TEMPLATE|NOSCRIPT|HEAD)$/;
  const MEDIA = /^(IMG|SVG|CANVAS|VIDEO|INPUT|BUTTON|SELECT|TEXTAREA|PROGRESS|METER)$/;
  const style = (el: any) => (win.getComputedStyle ? win.getComputedStyle(el) : el.style || {});
  const clear = (c: unknown) => !c || c === 'transparent' || /rgba\([^)]*,\s*0\)$/.test(String(c));
  // Something the player would see: on screen, not hidden or faded out, and
  // with text, a fill, a border or media of its own (an empty wrapper is not).
  const shows = (el: any) => {
    const cs = style(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    const r = el.getBoundingClientRect ? el.getBoundingClientRect() : null;
    if (!r || r.width < 4 || r.height < 4 || r.right <= 0 || r.bottom <= 0
      || r.left >= (win.innerWidth || 1920) || r.top >= (win.innerHeight || 1080)) return false;
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) if (Number(style(n).opacity) === 0) return false;
    let text = false;
    for (let i = 0; i < el.childNodes.length && !text; i += 1) {
      text = el.childNodes[i].nodeType === 3 && /\S/.test(el.childNodes[i].nodeValue || '');
    }
    return text || MEDIA.test(String(el.tagName).toUpperCase()) || !clear(cs.backgroundColor)
      || (cs.backgroundImage && cs.backgroundImage !== 'none') || (parseFloat(cs.borderTopWidth) > 0 && !clear(cs.borderTopColor));
  };
  const anyVisible = () => {
    const all = doc.body ? doc.body.querySelectorAll('*') : [];
    for (let i = 0; i < all.length && i < 3000; i += 1) {
      const el = all[i];
      if (!ours(el) && !SKIP.test(String(el.tagName).toUpperCase()) && shows(el)) return true;
    }
    return false;
  };
  const force = (el: any) => {
    const cs = style(el);
    if (el.removeAttribute) el.removeAttribute('hidden');
    if (cs.display === 'none') el.style.setProperty('display', 'block', 'important');
    if (cs.visibility === 'hidden') el.style.setProperty('visibility', 'visible', 'important');
    if (Number(cs.opacity) === 0) el.style.setProperty('opacity', '1', 'important');
  };
  // The Lua sends nothing we could read that opens the page: show what it
  // hides until then — the page itself and its top-level containers.
  const reveal = () => {
    let count = 0;
    [doc.documentElement, doc.body].forEach((el) => { if (el) force(el); });
    const top = doc.body ? doc.body.children : [];
    for (let i = 0; i < top.length && i < 50; i += 1) {
      const el = top[i];
      if (ours(el) || SKIP.test(String(el.tagName).toUpperCase())) continue;
      force(el);
      count += 1;
    }
    post({ rpforge: 'revealed', count });
  };

  ['mousedown', 'mouseup', 'pointerdown', 'pointerup', 'dblclick', 'contextmenu', 'submit'].forEach((type) => {
    win.addEventListener(type, swallow, true);
  });
  win.addEventListener('mouseover', (event: any) => {
    if (picking && pickable(event.target) && event.target !== hovered) hover(event.target);
  }, true);
  win.addEventListener('mouseout', (event: any) => {
    if (picking && !event.relatedTarget && hovered) hover(null);
  }, true);
  win.addEventListener('click', (event: any) => {
    if (!picking) return;
    swallow(event);
    if (pickable(event.target)) post({ rpforge: 'picked', element: describe(event.target), rect: rectOf(event.target) });
  }, true);
  const moved = () => {
    if (picking && hovered) hover(hovered);
    soon();
  };
  win.addEventListener('scroll', moved, true);
  win.addEventListener('resize', moved);
  // S and Esc reach the parent while the pointer is over the page, unless the
  // page's own input has the keyboard.
  win.addEventListener('keydown', (event: any) => {
    const t = event.target;
    const typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(String(t.tagName).toUpperCase()));
    if (typing || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.key === 'Escape') post({ rpforge: 'key', key: 'Escape' });
    else if (event.key === 's' || event.key === 'S') post({ rpforge: 'key', key: 's' });
  }, true);

  // ─── the parent's messages ───────────────────────────────────────────────
  if (parentWin && parentWin !== win) {
    win.addEventListener('message', (event: any) => {
      if (event.source !== parentWin) return;            // the page's own postMessage passes untouched
      const data = event.data;
      if (!data || typeof data !== 'object' || typeof data.rpforge !== 'string') return;
      event.stopImmediatePropagation();
      if (data.rpforge === 'event') {
        win.dispatchEvent(new win.MessageEvent('message', { data: data.payload }));
        soon();
      } else if (data.rpforge === 'picker') setPicking(!!data.on);
      else if (data.rpforge === 'track') track(data.items);
      else if (data.rpforge === 'reveal') reveal();
      else if (data.rpforge === 'check') post({ rpforge: 'visibility', visible: anyVisible() });
    }, true);
  }

  win.addEventListener('error', (event: any) => {
    if (event && event.message) post({ rpforge: 'error', message: String(event.message).slice(0, 300), line: Number(event.lineno) || 0 });
  });
  win.addEventListener('unhandledrejection', (event: any) => {
    const reason = event && event.reason;
    const text = reason && reason.message ? reason.message : String(reason);
    if (/no network access/.test(text)) return;          // our own refusal: already posted as blocked
    post({ rpforge: 'error', message: `Unhandled promise rejection: ${text}`.slice(0, 300), line: 0 });
  });
  win.addEventListener('load', () => post({ rpforge: 'loaded' }));
}

// ─── what the parent accepts from the frame ──────────────────────────────────

export interface PickedElement {
  selector: string;
  tag: string;
  id: string | null;
  classes: string[];
  text: string;
  html: string;
  /** The page file it is written in; null when a script built it. */
  file: string | null;
}

/** Where an element is in the page (CSS px of the 1920 × 1080 page). */
export interface PreviewRect { x: number; y: number; w: number; h: number }

export type PreviewMessage =
  | { type: 'ready' }
  | { type: 'loaded' }
  | { type: 'callback'; name: string; method: string; body: string }
  | { type: 'blocked'; url: string }
  | { type: 'error'; message: string; line: number }
  | { type: 'picked'; element: PickedElement; rect: PreviewRect | null }
  | { type: 'hover'; rect: PreviewRect | null; tag: string }
  | { type: 'rects'; rects: Record<string, PreviewRect | null> }
  | { type: 'visibility'; visible: boolean }
  | { type: 'revealed'; count: number }
  | { type: 'key'; key: 'Escape' | 's' };

const MAX_COORD = 100_000;
const MAX_TRACKED = 20;

const str = (v: unknown, max: number): string | null => (typeof v === 'string' && v.length <= max ? v : null);
// eslint-disable-next-line no-control-regex
const clean = (s: string) => s.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, '');

/** A message from the preview frame, checked field by field — or null: it
 * didn't come from `frame` (the frame's window, iframe.contentWindow), or it
 * isn't one of ours, or a field is the wrong type or too long. Everything in
 * it is the page's (untrusted) and is only ever shown as text. */
export function readPreviewMessage(event: { source: unknown; data: unknown }, frame: unknown): PreviewMessage | null {
  if (!frame || event.source !== frame) return null;
  const d = event.data as Record<string, unknown> | null;
  if (!d || typeof d !== 'object' || Array.isArray(d) || typeof d.rpforge !== 'string') return null;
  switch (d.rpforge) {
    case 'ready':
    case 'loaded':
      return { type: d.rpforge };
    case 'callback': {
      const name = str(d.name, 200);
      const method = str(d.method, 10);
      const body = str(d.body, MAX_BODY);
      return name !== null && method !== null && body !== null
        ? { type: 'callback', name: clean(name), method: clean(method), body: clean(body) } : null;
    }
    case 'blocked': {
      const url = str(d.url, 300);
      return url !== null ? { type: 'blocked', url: clean(url) } : null;
    }
    case 'error': {
      const message = str(d.message, 300);
      return message !== null ? { type: 'error', message: clean(message), line: Number.isFinite(d.line) ? Number(d.line) : 0 } : null;
    }
    case 'picked': {
      const element = readElement(d.element);
      const rect = d.rect === undefined || d.rect === null ? null : readRect(d.rect);
      return element && rect !== undefined ? { type: 'picked', element, rect } : null;
    }
    case 'hover': {
      const rect = d.rect === null ? null : readRect(d.rect);
      if (rect === undefined) return null;
      if (rect === null) return { type: 'hover', rect: null, tag: '' };
      return typeof d.tag === 'string' && TAG_RE.test(d.tag) ? { type: 'hover', rect, tag: d.tag } : null;
    }
    case 'rects': {
      if (!Array.isArray(d.rects) || d.rects.length > MAX_TRACKED) return null;
      const rects: Record<string, PreviewRect | null> = {};
      for (const item of d.rects as unknown[]) {
        if (!item || typeof item !== 'object') return null;
        const { id, rect } = item as Record<string, unknown>;
        const read = rect === null ? null : readRect(rect);
        if (typeof id !== 'string' || id.length > 40 || read === undefined) return null;
        rects[id] = read;
      }
      return { type: 'rects', rects };
    }
    case 'visibility':
      return typeof d.visible === 'boolean' ? { type: 'visibility', visible: d.visible } : null;
    case 'revealed':
      return Number.isInteger(d.count) ? { type: 'revealed', count: Number(d.count) } : null;
    case 'key':
      return d.key === 'Escape' || d.key === 's' ? { type: 'key', key: d.key } : null;
    default:
      return null;
  }
}

/** A rect the frame posted, or undefined when it isn't one. */
function readRect(v: unknown): PreviewRect | undefined {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return undefined;
  const r = v as Record<string, unknown>;
  const ok = (n: unknown, min: number) => typeof n === 'number' && Number.isFinite(n) && n >= min && n <= MAX_COORD;
  if (!ok(r.x, -MAX_COORD) || !ok(r.y, -MAX_COORD) || !ok(r.w, 0) || !ok(r.h, 0)) return undefined;
  return { x: r.x as number, y: r.y as number, w: r.w as number, h: r.h as number };
}

function readElement(v: unknown): PickedElement | null {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return null;
  const e = v as Record<string, unknown>;
  const selector = str(e.selector, MAX_SELECTOR);
  const tag = str(e.tag, 32);
  const text = str(e.text, MAX_TEXT);
  const html = str(e.html, MAX_HTML);
  if (!selector || !tag || !TAG_RE.test(tag) || text === null || html === null) return null;
  if (e.id !== null && (typeof e.id !== 'string' || !NAME_RE.test(e.id))) return null;
  if (!Array.isArray(e.classes) || e.classes.length > 20 || !e.classes.every((c) => typeof c === 'string' && NAME_RE.test(c))) return null;
  if (e.file !== null && str(e.file, 300) === null) return null;
  return {
    selector: clean(selector), tag, id: (e.id as string | null) ?? null, classes: e.classes as string[],
    text: clean(text).trim(), html: clean(html), file: (e.file as string | null) ?? null,
  };
}

/** "button.btn.close-btn – 'Close'" — an element as the developer log names it. */
export function elementLabel(el: Pick<PickedElement, 'tag' | 'id' | 'classes' | 'text'>): string {
  const name = el.tag + (el.id ? `#${el.id}` : el.classes.slice(0, 2).map((c) => `.${c}`).join(''));
  const text = el.text.length > 40 ? `${el.text.slice(0, 39)}…` : el.text;
  return text ? `${name} – '${text}'` : name;
}

/** A Send event button's label: the dispatch value, else its fields. */
export function eventLabel(ev: { key: string | null; value: string | null; payload: Record<string, unknown> }): string {
  if (ev.key && ev.value) return `${ev.key}: ${ev.value}`;
  const keys = Object.keys(ev.payload);
  return keys.length ? `{ ${keys.slice(0, 3).join(', ')}${keys.length > 3 ? ', …' : ''} }` : '{ }';
}


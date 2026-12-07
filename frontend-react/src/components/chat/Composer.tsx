import {
  forwardRef, useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState, type ClipboardEvent,
  type DragEvent,
} from 'react';
import Icon from '../Icon';
import { FrameworkChips, type Framework } from '../FrameworkPicker';
import { useToast } from '../../lib/toast';
import { ApiError } from '../../lib/api';
import { convertTier, countFileBlocks, zipToBlocks } from '../../lib/chat';
import { convertLines } from '../../lib/convertBlocks';
import {
  QUOTE_FAILED, QUOTE_LOADING, QUOTE_LOADING_INLINE, countLine, partLine, quoteLine, type PartQuote,
} from '../../lib/quote';
import { useQuote } from '../../lib/useQuote';
import { charCount, counterText, counterVisible, overBy } from '../../lib/limits';
import { useLimits } from '../../lib/useLimits';
import { creditsText, SCRIPT_TIERS } from '../../lib/scriptforge';
import { buildPrice, convertPrice, isMetered, priceLabel, usageLine, type Prices } from '../../lib/creditsV2';
import { tierTitle } from '../../lib/tierStrengths';
import {
  FIX_CODE_ACCEPT, FIX_ERROR_MIN_CHARS, FIX_PICK_ACCEPT, FixInputError, detectFramework, fixAttachKind,
  fixErrorToast, fixPrice, parsePastedFiles, readFixFiles, readFixZip, shownLines, sizeText, type FixSource,
} from '../../lib/fix';
import {
  IMAGE_ACCEPT, MAX_IMAGES, SCREENSHOT_TEXT_MIN_CHARS, ScreenshotError, pastedFiles, screenshotProblem,
  screenshotsToAttach, sniffImageType,
} from '../../lib/images';
import { readyScreenshot, type ReadyScreenshot } from '../../lib/imageShrink';
import { deleteScreenshot, rememberLocalScreenshot, uploadScreenshot } from '../../lib/imageApi';
import { controlsOnEntry, controlsSummary, fixInputs, type ComposerMode } from '../../lib/composer';
import type { ModelTiers } from '../../types';

export type { ComposerMode };
type Tier = (typeof SCRIPT_TIERS)[number];

/** A Fix my script turn, as the Composer hands it to the page. */
export interface FixTurn {
  source: FixSource;
  errorText: string;
  note: string;
  tier: Tier;
  cost: number;
  /** The size quote's price is above the tier's own, and was shown. */
  confirmQuote?: boolean;
}

/** A screenshot picked for the next Generate message: being read and shrunk
 * (no url yet), uploading (no id yet), or uploaded. `caption`/`info` describe
 * what is uploaded — the shrunk copy when the picture was too big. */
interface Shot { key: number; id: number | null; url: string | null; name: string; caption: string[]; info: string }

interface Props {
  mode: ComposerMode;
  onMode: (m: ComposerMode) => void;
  framework: Framework;
  onFramework: (f: Framework) => void;
  tier: Tier;
  onTier: (t: Tier) => void;
  tiers: ModelTiers | null;
  planOn: boolean;
  onPlanOn: (on: boolean) => void;
  /** Free plans left (both windows), null when unknown. */
  plansLeft: number | null;
  text: string;
  onText: (t: string) => void;
  /** The thread already has a build — a message is then a change to it. */
  hasBuild: boolean;
  /** The thread already has a fix request — Fix's introduction is left out. */
  hasFix: boolean;
  busy: boolean;
  /** A paid build/convert is still running in this thread elsewhere. */
  paidLocked: boolean;
  /** Send is blocked on credits (the page shows why above the composer). */
  blocked: boolean;
  /** The abuse guard paused or blocked sending (the page says why above the
   * composer, and until when): the send button stays disabled. */
  guardLocked?: boolean;
  /** Each resolves true once the server accepted the turn; false gives the
   * user their input back (sign-in needed, too few credits, plan limit…). */
  onSend: (text: string, imageIds: number[]) => Promise<boolean>;
  /** `opts`: a size quote's confirmation (a price above the tier's own), and
   * the one part of the resource to convert ("convert in parts"). */
  onConvert: (code: string, from: Framework, note: string, cost: number, tierKey: string,
    opts?: { confirmQuote?: boolean; part?: string }) => Promise<boolean>;
  onFix: (turn: FixTurn) => Promise<boolean>;
  /** Signed in: screenshots are uploaded the moment they are picked. */
  signedIn: boolean;
  /** Credits v2 (lib/creditsV2.ts), all optional — without them, and until
   * the server says it is live, the composer is what it always was: what GET
   * /credits/prices said, what can pay for a turn (pack and plan credits, and
   * the trial credits), and whether a build would use screenshots the thread
   * already holds (a plan made from one), which has its own price. */
  prices?: Prices | null;
  balance?: number | null;
  trialCredits?: number;
  threadShots?: boolean;
}

/** What the page can do with the composer: send what it holds, as its own
 * send button would ("Build anyway" after a too_large_to_build warning). */
export interface ComposerHandle {
  submit: () => void;
}

let shotKeys = 0;

/** Bottom input. Above it, the controls a message uses: framework, model and
 * the Plan switch — or, in Convert mode, From → To; in Fix mode the framework
 * (detected from the resource) and the model. The send button always says
 * what it costs before anything is sent. */
const Composer = forwardRef<ComposerHandle, Props>(function Composer(p, ref) {
  const { show } = useToast();
  const [code, setCode] = useState<string | null>(null);
  const [codeLabel, setCodeLabel] = useState('');
  const [pasting, setPasting] = useState(false);
  // No default: converting from the wrong framework is charged all the same,
  // so the source is always the user's explicit pick.
  const [from, setFrom] = useState<Framework | null>(null);
  const [controlsOpen, setControlsOpen] = useState(false);
  // Fix my script
  // A zip, or code files attached on their own (lib/fix.ts readFixFiles).
  const [fixAttached, setFixAttached] = useState<FixSource | null>(null);
  const [fixPasting, setFixPasting] = useState(false);
  const [fixPaste, setFixPaste] = useState('');
  const [errorText, setErrorText] = useState('');
  const [fixTier, setFixTier] = useState<Tier>('standard');
  const [reading, setReading] = useState(false);
  // Screenshots (Generate)
  const [shots, setShots] = useState<Shot[]>([]);
  const [dropping, setDropping] = useState(false);
  const dragDepth = useRef(0);
  const fileRef = useRef<HTMLInputElement>(null);
  const fixFileRef = useRef<HTMLInputElement>(null);
  const fixAddRef = useRef<HTMLInputElement>(null);
  const shotRef = useRef<HTMLInputElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  // Read after an await, to see whether the user typed/attached again since.
  const codeRef = useRef(code);
  codeRef.current = code;
  const textRef = useRef(p.text);
  textRef.current = p.text;
  // The screenshots as they are right now, set together with the state: two
  // pastes in a row (or a paste while a pick is still being read) see each
  // other's slot before React renders either, so there are never more than
  // MAX_IMAGES. The ones it drops without sending — removed mid-upload, or
  // left behind when the composer goes away (a thread switch, New chat, a
  // reload or a closed tab) — are deleted, not left waiting.
  const shotsNow = useRef<Shot[]>([]);
  const updateShots = (next: (s: Shot[]) => Shot[]) => {
    shotsNow.current = next(shotsNow.current);
    setShots(shotsNow.current);
  };
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      for (const s of shotsNow.current) {
        if (s.url) URL.revokeObjectURL(s.url);
        if (s.id !== null) void deleteScreenshot(s.id).catch(() => { /* it expires anyway */ });
      }
    };
  }, []);
  // A reload or a closed tab never unmounts the composer. Best effort: the
  // server deletes a screenshot 24 hours after upload, or when newer ones
  // need the room. Back from the back/forward cache, they are gone.
  useEffect(() => {
    const onPageHide = () => {
      const left = shotsNow.current.filter((s) => s.id !== null);
      if (!left.length) return;
      for (const s of left) void deleteScreenshot(s.id!, { keepalive: true }).catch(() => { /* it expires anyway */ });
      left.forEach((s) => s.url && URL.revokeObjectURL(s.url));
      updateShots((list) => list.filter((s) => !left.includes(s)));
    };
    window.addEventListener('pagehide', onPageHide);
    return () => window.removeEventListener('pagehide', onPageHide);
  }, []);

  const converting = p.mode === 'convert';
  const fixing = p.mode === 'fix';
  const building = p.mode === 'build';
  // Convert needs From picked, so its controls open even where they fold away.
  useEffect(() => {
    const open = controlsOnEntry(p.mode, p.blocked);
    if (open !== null) setControlsOpen(open);
  }, [p.mode, p.blocked]);
  const hasCode = !!code && code.trim().length > 0;
  const v2 = !!p.prices?.credits_v2;
  // Priced by its size (lib/quote.ts): the server says so in the catalog
  // until it is on credits v2, which has its own prices.
  const sizeQuoted = !v2 && !!p.tiers?.standard?.size_quote;
  const [quoteAsk, setQuoteAsk] = useState(0);
  const convertBody = useMemo(() => (sizeQuoted && converting && p.signedIn && hasCode && from && from !== p.framework
    ? { action: 'convert', code, from_framework: from, framework: p.framework, text: p.text.trim(),
      model: convertTier(code!) }
    // `quoteAsk`: a refused turn asks again — the server may price it otherwise now.
    : null), [sizeQuoted, converting, p.signedIn, hasCode, code, from, p.framework, p.text, quoteAsk]);
  const convertQuote = useQuote(convertBody);
  const convertKey = hasCode ? convertQuote.quote?.tier ?? convertTier(code!) : null;
  // A conversion is quoted by its size once the server sends size brackets
  // (credits v2); until then by its lines of Lua and JavaScript (2026-12-06).
  const convertBrackets = convertKey ? p.tiers?.[convertKey]?.convert : null;
  const convertRule = convertKey ? p.tiers?.[convertKey]?.convert_lines : null;
  const convertChars = useMemo(() => (convertBrackets?.length && code ? charCount(code) : 0), [convertBrackets, code]);
  const convertLineCount = useMemo(() => (convertRule && code ? convertLines(code) : 0), [convertRule, code]);
  const convertCost = !convertKey ? null
    : sizeQuoted ? (convertBody ? convertQuote.quote?.credits ?? null : p.tiers?.[convertKey]?.credits ?? null)
      : convertPrice(p.tiers?.[convertKey], convertChars, convertLineCount);
  // A build that uses screenshots — attached here, or already in the thread —
  // has its own price where the server sends one (credits v2).
  const withShots = shots.length > 0 || !!p.threadShots;
  const cost = buildPrice(p.tiers?.[p.tier], withShots);
  const planning = building && p.planOn;

  // The server's input caps in force (GET /limits; the env can lower them).
  const limits = useLimits();
  // The console error once it is long enough to be one (a turn needs that
  // much): the quote is asked with it from then on, and a pasted file is named
  // after the file it points at — not re-read, and re-asked, on every keystroke
  // before it.
  const quoteError = errorText.trim().length >= FIX_ERROR_MIN_CHARS ? errorText.trim() : '';
  // Fix: the pasted code is read as you type; a zip or files once, when attached.
  const pasted = useMemo<FixSource | FixInputError | null>(() => {
    if (!fixPasting || !fixPaste.trim()) return null;
    try { return parsePastedFiles(fixPaste, quoteError, limits.fix_code_bytes); } catch (e) { return e as FixInputError; }
  }, [fixPasting, fixPaste, quoteError, limits.fix_code_bytes]);
  const fixSource: FixSource | null = fixAttached ?? (pasted && !(pasted instanceof FixInputError) ? pasted : null);
  const fixProblem = pasted instanceof FixInputError ? pasted.message : null;
  const fixTiers = SCRIPT_TIERS.filter((k) => p.tiers?.[k]?.fix?.length);
  const fixBracket = fixSource ? fixPrice(p.tiers, fixTier, fixSource.codeBytes) : null;
  // Asked as soon as the code is attached (the server quotes a fix without
  // its error), the error joining the request at quoteError.
  const fixBody = useMemo(() => (sizeQuoted && fixing && p.signedIn && fixSource && fixBracket !== null
    ? { action: 'fix', model: fixTier, framework: p.framework, files: fixSource.files,
      other_files: fixSource.otherFiles, error_text: quoteError, text: p.text.trim(),
      source_name: fixSource.label }
    : null), [sizeQuoted, fixing, p.signedIn, fixSource, fixBracket, quoteError, fixTier, p.framework, p.text, quoteAsk]);
  const fixQuote = useQuote(fixBody);
  // Signed out, or on credits v2: the bracket's price.
  const fixCost = sizeQuoted && fixBody ? fixQuote.quote?.credits ?? null : fixBracket;
  // "3 files · 1,240 lines · 2 credits" once the code is attached: the
  // server's quote when it is in (its numbers), the page's count until then.
  const fixLineCount = useMemo(() => (fixSource ? shownLines(fixSource.files) : 0), [fixSource]);
  const fixLine = !fixSource ? null
    : fixBody && fixQuote.quote ? quoteLine(fixQuote.quote)
    : countLine(fixSource.files.length, fixLineCount, fixBody
      ? (fixQuote.loading ? QUOTE_LOADING_INLINE : null)
      : fixCost !== null ? priceLabel(fixCost, isMetered(p.prices ?? null, 'fix')) : null);
  const detected = useMemo(() => (fixSource ? detectFramework(fixSource.files) : null), [fixSource]);
  const fixLayout = fixInputs({ attached: !!fixSource, pasting: fixPasting, errorText, threadHasFix: p.hasFix });
  // A fix runs on Standard or RPForge 2.0 only.
  useEffect(() => {
    if (fixing && fixTiers.length && !fixTiers.includes(fixTier)) setFixTier(fixTiers[0]);
  }, [fixing, fixTiers, fixTier]);
  // The detected framework is picked for the user when it changes (a new zip,
  // or a paste that now reads differently) — never on every keystroke, and not
  // when a refused fix hands the same resource back, so a framework they
  // picked by hand stays picked.
  const lastDetected = useRef<string | null>(null);
  const onFramework = p.onFramework;
  useEffect(() => {
    const fw = detected?.framework ?? null;
    if (!fw) return;
    if (fw !== lastDetected.current) onFramework(fw);
    lastDetected.current = fw;
  }, [detected?.framework, onFramework]);

  // The server's input caps (GET /limits): a counter near and over each, and
  // no send while one is over — the server would answer 413 anyway.
  const textCap = converting || fixing ? limits.note_chars : limits.message_chars;
  const textCount = charCount(p.text);
  const textOver = overBy(textCount, textCap) > 0;
  // Counted once per change of the code, not on every keystroke in the note:
  // a pasted resource can be 250,000 characters.
  const codeCount = useMemo(() => (converting && pasting ? charCount(code ?? '') : 0), [converting, pasting, code]);
  const codeOver = overBy(codeCount, limits.convert_chars) > 0;
  const errorCount = fixing ? charCount(errorText) : 0;
  const errorOver = overBy(errorCount, limits.fix_error_chars) > 0;
  const overCap = textOver || codeOver || errorOver;

  const shotsReady = shots.every((s) => s.id !== null);
  const shotsTextOk = !shots.length || p.text.trim().length >= SCREENSHOT_TEXT_MIN_CHARS;
  const errorOk = errorText.trim().length >= FIX_ERROR_MIN_CHARS;

  const canSend = !p.busy && !overCap && !p.guardLocked && (converting
    ? hasCode && !!from && from !== p.framework && !p.paidLocked && convertCost !== null && !p.blocked
    : fixing
      ? !!fixSource && errorOk && fixCost !== null && !p.paidLocked && !p.blocked && !reading
      : p.text.trim().length >= 3 && shotsReady && shotsTextOk
        && (planning ? p.plansLeft !== 0 : cost !== null && !p.paidLocked && !p.blocked));

  const sendLabel = converting
    ? `Convert to ${p.framework}${convertCost !== null ? ` · ${priceLabel(convertCost, isMetered(p.prices ?? null, 'convert'))}` : ''}`
    : fixing ? `Fix${fixCost !== null ? ` · ${priceLabel(fixCost, isMetered(p.prices ?? null, 'fix'))}` : ''}`
    : planning ? 'Plan · free'
    : `${p.hasBuild ? 'Update' : 'Generate'} · ${cost !== null ? creditsText(cost) : '…'}`;
  // Credits v2: what this turn will use and what can pay for it, before it is
  // sent — a plan is free and says nothing.
  const paidCost = planning ? null : converting ? convertCost : fixing ? fixCost : cost;
  const paidTier = converting ? convertKey : fixing ? fixTier : p.tier;
  const usage = v2 && paidCost !== null && p.signedIn
    ? usageLine(paidCost, p.balance ?? null, {
      metered: isMetered(p.prices ?? null, converting ? 'convert' : fixing ? 'fix' : 'build'),
      trial: paidTier && p.tiers?.[paidTier]?.trial ? p.trialCredits : 0,
    })
    : null;

  const rows = converting || fixing ? 1 : 2;
  const placeholder = converting ? 'Anything to keep in mind? (optional)'
    : fixing ? 'What did you expect to happen? (optional)'
    : shots.length ? 'Say what this UI does — e.g. "a shop menu: browse items, buy with cash or bank"'
    : p.hasBuild ? 'Ask for a change, e.g. "add a config option for the cooldown"'
    : 'Describe your script — English or Bulgarian';

  function autoGrow() {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }
  // Fits its text, or its placeholder when empty (which wraps on a phone),
  // re-measured whenever the text, the rows or the placeholder change — not
  // only on a keystroke: a height measured in Convert (one row) kept the
  // Generate box one row high, cutting off the screenshot placeholder.
  useLayoutEffect(autoGrow, [p.text, rows, placeholder]);

  function clearCode() {
    setCode(null);
    setCodeLabel('');
    setPasting(false);
  }

  function clearFix() {
    setFixAttached(null);
    setFixPasting(false);
    setFixPaste('');
    setErrorText('');
  }

  useImperativeHandle(ref, () => ({ submit: () => void submit() }));

  // "Convert in parts": one part of the resource, at its own quote. The code
  // stays attached, so the other parts can follow.
  function convertPart(part: PartQuote) {
    if (p.busy || !hasCode || !from) return;
    void p.onConvert(code!, from, p.text.trim(), part.credits, part.tier,
      { confirmQuote: part.needsConfirm, part: part.part });
  }
  // The quote of what is attached, shown before the send button confirms it.
  // Fix's own line (fixLine) is under its attachment.
  const shownQuote = converting && convertBody ? convertQuote : null;

  async function submit() {
    // A screenshot pasted since the last render is still being read.
    if (!canSend || (building && shotsNow.current.some((s) => s.id === null))) return;
    const snapshot = { text: p.text, code, codeLabel, pasting };
    p.onText('');
    let accepted: boolean;
    if (converting) {
      clearCode();
      accepted = await p.onConvert(snapshot.code!, from!, snapshot.text.trim(), convertCost!, convertKey!,
        { confirmQuote: !!convertQuote.quote?.needsConfirm });
    } else if (fixing) {
      const turn = { source: fixSource!, errorText: errorText.trim(), note: snapshot.text.trim(), tier: fixTier,
        cost: fixCost!, confirmQuote: !!fixQuote.quote?.needsConfirm };
      const kept = { fixAttached, fixPasting, fixPaste, errorText };
      clearFix();
      accepted = await p.onFix(turn);
      if (!accepted && !textRef.current) {
        setFixAttached(kept.fixAttached);
        setFixPasting(kept.fixPasting);
        setFixPaste(kept.fixPaste);
        setErrorText(kept.errorText);
      }
    } else {
      // Out of the composer while the turn runs, like the text: the message
      // shows them now, and the composer never deletes one that was sent.
      const sent = shotsNow.current;
      updateShots(() => []);
      accepted = await p.onSend(snapshot.text.trim(), sent.map((s) => s.id!));
      if (accepted || !alive.current || shotsNow.current.length) {
        sent.forEach((s) => s.url && URL.revokeObjectURL(s.url));
        // Not sent, and nowhere to go back to (the page was left, or others
        // were attached since).
        if (!accepted) sent.forEach((s) => void deleteScreenshot(s.id!).catch(() => { /* it expires anyway */ }));
      } else {
        updateShots(() => sent);
      }
    }
    if (accepted) return;
    if (alive.current) setQuoteAsk((n) => n + 1);
    // Nothing was sent — hand the input back, unless they've typed or
    // attached something new in the meantime.
    if (!textRef.current) p.onText(snapshot.text);
    if (snapshot.code !== null && codeRef.current === null) {
      setCode(snapshot.code);
      setCodeLabel(snapshot.codeLabel);
      setPasting(snapshot.pasting);
    }
  }

  async function onFile(file: File) {
    try {
      if (file.name.toLowerCase().endsWith('.zip')) {
        const { code: blocks, count, tooLarge } = await zipToBlocks(file, limits.convert_chars);
        if (tooLarge) { show(`That resource is too large to convert in one go (max ${limits.convert_chars.toLocaleString('en-US')} characters).`, 'error'); return; }
        if (!count) { show('No supported code files found in that zip.', 'error'); return; }
        setCode(blocks);
        setCodeLabel(`${file.name} · ${count} ${count === 1 ? 'file' : 'files'}`);
      } else {
        const text = await file.text();
        if (charCount(text) > limits.convert_chars) { show(`That file is too large to convert (max ${limits.convert_chars.toLocaleString('en-US')} characters).`, 'error'); return; }
        setCode(text);
        setCodeLabel(file.name);
      }
      setPasting(false);
    } catch {
      show("Couldn't read that file. Is it a valid .zip?", 'error');
    }
  }

  /** One .zip, or code files — `adding`: to the loose files already attached. */
  async function onFixFiles(files: File[], adding = false) {
    setReading(true);
    try {
      const kind = fixAttachKind(files.map((f) => f.name), adding);
      setFixAttached(kind === 'zip'
        ? await readFixZip(files[0], files[0].name, limits.fix_code_bytes)
        : await readFixFiles(files, limits.fix_code_bytes, adding ? fixAttached : null));
      setFixPasting(false);
    } catch (e) {
      const zip = files.length === 1 && files[0].name.toLowerCase().endsWith('.zip');
      const { message, log } = fixErrorToast(e, zip ? "Couldn't read that zip." : "Couldn't read those files.");
      show(message, 'error', log);
    } finally {
      setReading(false);
    }
  }

  /** Picked, pasted or dropped: each that may be a screenshot takes its slot
   * at once, then is read, shrunk when it is too big (lib/imageShrink.ts) and
   * uploaded. */
  function addShots(files: File[]) {
    if (!p.signedIn) { show('Sign in to attach screenshots.', 'info'); return; }
    const { take, problems } = screenshotsToAttach(files, shotsNow.current.length);
    problems.forEach((message) => show(message, 'error'));
    const added = take.map((file): Shot => (
      { key: ++shotKeys, id: null, url: null, name: file.name || 'screenshot', caption: [], info: '' }));
    if (!added.length) return;
    updateShots((s) => [...s, ...added]);
    added.forEach((shot, i) => void attachShot(shot, take[i]));
  }

  const holds = (shot: Shot) => alive.current && shotsNow.current.some((x) => x.key === shot.key);

  async function attachShot(shot: Shot, file: File) {
    // Messages are our own and never name the file: error toasts are logged.
    const refuse = (message: string) => {
      if (!holds(shot)) return;
      show(message, 'error');
      updateShots((s) => s.filter((x) => x.key !== shot.key));
    };
    let ready: ReadyScreenshot;
    try {
      const head = new Uint8Array(await file.slice(0, 16).arrayBuffer());
      const problem = screenshotProblem(file, head);
      if (problem) { refuse(problem); return; }
      ready = await readyScreenshot(file, sniffImageType(head)!, limits.screenshot_bytes);
    } catch (e) {
      refuse(e instanceof ScreenshotError ? e.message : "Couldn't read that image.");
      return;
    }
    if (!holds(shot)) return;                     // removed while it was read
    const url = URL.createObjectURL(ready.file);
    updateShots((s) => s.map((x) => (x.key === shot.key ? { ...x, url, caption: ready.caption, info: ready.info } : x)));
    try {
      const up = await uploadScreenshot(ready.file);
      if (!holds(shot)) {
        // Removed while it uploaded, or the composer is gone.
        void deleteScreenshot(up.id).catch(() => { /* it expires anyway */ });
        return;
      }
      rememberLocalScreenshot(up.id, ready.file);
      updateShots((s) => s.map((x) => (x.key === shot.key ? { ...x, id: up.id } : x)));
    } catch (e) {
      if (!holds(shot)) return;
      URL.revokeObjectURL(url);
      refuse(e instanceof ApiError ? e.message : "Couldn't upload that screenshot.");
    }
  }

  function removeShot(key: number) {
    const shot = shotsNow.current.find((x) => x.key === key);
    if (!shot) return;
    updateShots((s) => s.filter((x) => x.key !== key));
    if (shot.url) URL.revokeObjectURL(shot.url);
    if (shot.id !== null) void deleteScreenshot(shot.id).catch(() => { /* it expires anyway */ });
  }

  // Drag and drop onto the composer, in Generate mode only: elsewhere a drop
  // is left alone. Entering a child element fires a leave on its parent, so
  // the drop state is counted, not toggled.
  const draggingFiles = (e: DragEvent) => building && Array.from(e.dataTransfer.types).includes('Files');

  function onDragEnter(e: DragEvent<HTMLFormElement>) {
    if (!draggingFiles(e)) return;
    e.preventDefault();
    dragDepth.current += 1;
    setDropping(true);
  }

  function onDragOver(e: DragEvent<HTMLFormElement>) {
    if (!draggingFiles(e)) return;
    e.preventDefault();                           // the drop lands here, not as a page that opens the file
    e.dataTransfer.dropEffect = 'copy';
  }

  function onDragLeave(e: DragEvent<HTMLFormElement>) {
    if (!draggingFiles(e)) return;
    dragDepth.current = Math.max(0, dragDepth.current - 1);
    if (!dragDepth.current) setDropping(false);
  }

  function onDrop(e: DragEvent<HTMLFormElement>) {
    dragDepth.current = 0;
    setDropping(false);
    if (!draggingFiles(e)) return;
    e.preventDefault();
    const files = Array.from(e.dataTransfer.files);
    if (files.length) addShots(files);
  }

  function onPaste(e: ClipboardEvent<HTMLTextAreaElement>) {
    if (!building) return;
    const files = pastedFiles(Array.from(e.clipboardData.files));
    if (files.length) {
      e.preventDefault();                         // a copied file would also paste its name as text
      addShots(files);
    }
  }

  const tierLabel = p.tiers?.[p.tier]?.label ?? p.tier;
  const summary = controlsSummary({
    mode: p.mode, from, framework: p.framework, planOn: p.planOn,
    tierLabel: fixing ? p.tiers?.[fixTier]?.label ?? fixTier : tierLabel,
  });

  const others = fixSource?.otherFiles.length ?? 0;
  const fixSummary = fixSource && (
    <>
      {fixSource.files.length} code file{fixSource.files.length === 1 ? '' : 's'} sent ({sizeText(fixSource.codeBytes)})
      {others > 0 && <> · {others} other file{others === 1 ? '' : 's'} {fixSource.kind === 'files' ? 'not sent' : `kept as ${others === 1 ? 'it is' : 'they are'}`}</>}
    </>
  );

  return (
    <form
      className={`chat-composer ${dropping ? 'is-dropping' : ''}`}
      onSubmit={(e) => { e.preventDefault(); void submit(); }}
      onDragEnter={onDragEnter}
      onDragOver={onDragOver}
      onDragLeave={onDragLeave}
      onDrop={onDrop}
    >
      {dropping && (
        <div className="chat-drop-hint" aria-hidden="true">
          <Icon name="image" />
          {shots.length >= MAX_IMAGES ? `${MAX_IMAGES} screenshots are the most for one message` : 'Drop a screenshot to attach it'}
        </div>
      )}
      {!converting && (
        // The framework is the one choice that is always on screen, on every width.
        <div className="composer-fw">
          <span className="composer-label hidden md:inline">Framework</span>
          <FrameworkChips value={p.framework} onChange={p.onFramework} label="Framework" />
        </div>
      )}
      {fixing && detected && (
        <p className="chat-hint !mt-0 mb-2">
          {detected.framework === p.framework
            ? <>Detected {detected.framework} — {detected.reason}.</>
            : <>You picked {p.framework}; the code looks like {detected.framework} ({detected.reason}).</>}
        </p>
      )}

      {/* Below md these fold away to keep the thread visible; the summary beside
          the send button opens them. */}
      <div id="composer-controls" className={`composer-controls ${controlsOpen ? 'is-open' : ''}`}>
        {converting ? (
          <>
            <div className="composer-control">
              <span className="composer-label">From</span>
              <FrameworkChips value={from} onChange={setFrom} label="Convert from" />
            </div>
            <div className="composer-control">
              <span className="composer-label">To</span>
              <FrameworkChips value={p.framework} onChange={p.onFramework} label="Convert to" disabled={from ? [from] : []} />
            </div>
          </>
        ) : fixing ? (
          <div className="composer-control composer-control-row">
            <div className="mini-seg" role="group" aria-label="Model">
              {fixTiers.map((key) => {
                // No price before the code is attached: a fix is priced by it.
                // Then the picked model shows its size quote, the other its
                // bracket's price.
                const price = !fixSource ? null : key === fixTier && fixBody ? fixQuote.quote?.credits ?? null
                  : fixPrice(p.tiers, key, fixSource.codeBytes);
                return (
                  <button
                    key={key}
                    type="button"
                    aria-pressed={fixTier === key}
                    title={fixSource && p.tiers?.[key]?.fix ? p.tiers[key].fix!.map((b) => `${creditsText(b.credits)} up to ${b.max_bytes / 1000} KB of code`).join(' · ') : undefined}
                    onClick={() => setFixTier(key)}
                  >
                    {p.tiers?.[key]?.label ?? key}
                    {fixSource && (
                      <span className="mini-seg-cost">
                        <Icon name="credits" />{price ?? '…'}
                        <span className="sr-only"> {price === 1 ? 'credit' : 'credits'}</span>
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        ) : (
          <div className="composer-control composer-control-row">
            <div className="mini-seg" role="group" aria-label="Model">
              {SCRIPT_TIERS.filter((key) => !p.tiers || p.tiers[key]).map((key) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={p.tier === key}
                  title={p.tiers?.[key] ? tierTitle(key, p.tiers[key].label, creditsText(buildPrice(p.tiers[key], withShots)!)) : undefined}
                  onClick={() => p.onTier(key)}
                >
                  {p.tiers?.[key]?.label ?? key}
                  <span className="mini-seg-cost">
                    <Icon name="credits" />{p.tiers?.[key] ? buildPrice(p.tiers[key], withShots) : '…'}
                    <span className="sr-only"> {buildPrice(p.tiers?.[key], withShots) === 1 ? 'credit' : 'credits'}</span>
                  </span>
                </button>
              ))}
            </div>
            <label className="plan-toggle">
              <button
                type="button"
                role="switch"
                aria-checked={p.planOn}
                className="switch"
                onClick={() => p.onPlanOn(!p.planOn)}
              />
              <span>
                Plan <span className="text-subtle">· free{p.plansLeft !== null ? `, ${p.plansLeft} left` : ''}</span>
              </span>
            </label>
          </div>
        )}
      </div>

      {converting && (
        pasting ? (
          <>
            <textarea
              className="chat-paste"
              rows={6}
              placeholder="-- paste one file here"
              value={code ?? ''}
              onChange={(e) => { setCode(e.target.value); setCodeLabel('Pasted code'); }}
              aria-label="Paste code"
              aria-describedby={counterVisible(codeCount, limits.convert_chars) ? 'paste-counter' : undefined}
            />
            {counterVisible(codeCount, limits.convert_chars) && (
              <p id="paste-counter" className={`chat-counter ${codeOver ? 'is-over' : ''}`} aria-live="polite">
                {counterText(codeCount, limits.convert_chars)}{codeOver ? ' — shorten the code to convert it' : ''}
              </p>
            )}
          </>
        ) : hasCode ? (
          <div className="chat-attachment">
            <Icon name="archive" /> <span className="truncate flex-1">{codeLabel}</span>
            <span className="text-xs text-subtle whitespace-nowrap">{countFileBlocks(code!) >= 2 ? 'Whole resource' : 'Single file'}</span>
            <button type="button" className="chat-icon-btn" onClick={clearCode}><Icon name="close" /> Remove</button>
          </div>
        ) : (
          <div className="chat-attach-row">
            <button type="button" className="btn-outline btn-sm" disabled={p.busy} onClick={() => fileRef.current?.click()}>
              <Icon name="paperclip" /> Attach .zip
            </button>
            <button type="button" className="chat-icon-btn" disabled={p.busy} onClick={() => { setPasting(true); setCode(''); setCodeLabel('Pasted code'); }}>
              or paste a single file
            </button>
          </div>
        )
      )}
      <input ref={fileRef} type="file" accept=".zip,.lua,.js" className="hidden" onChange={(e) => {
        const f = e.target.files?.[0];
        e.target.value = '';
        if (f) void onFile(f);
      }} />

      {fixing && (
        <>
          {fixAttached ? (
            <div className="chat-attachment">
              <Icon name={fixAttached.kind === 'zip' ? 'archive' : 'files'} />
              <span className="min-w-0 flex-1">
                <span className="block truncate" title={fixAttached.kind === 'files' ? fixAttached.files.map((f) => f.name).join(', ') : undefined}>
                  {fixAttached.label}
                </span>
                <span className="block text-xs text-subtle">{fixSummary}</span>
              </span>
              {fixAttached.kind === 'files' && (
                <button type="button" className="chat-icon-btn" disabled={p.busy || reading} onClick={() => fixAddRef.current?.click()}>
                  <Icon name="plus" /> {reading ? 'Reading…' : 'Add files'}
                </button>
              )}
              <button type="button" className="chat-icon-btn" disabled={reading} onClick={() => setFixAttached(null)}><Icon name="close" /> Remove</button>
            </div>
          ) : fixPasting ? (
            <>
              <textarea
                className="chat-paste"
                rows={6}
                value={fixPaste}
                placeholder={'=== fxmanifest.lua ===\n...\n=== client/main.lua ===\n...   (or one file on its own)'}
                onChange={(e) => setFixPaste(e.target.value)}
                aria-label="Paste the resource's files"
              />
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-subtle mb-1">
                <span>{fixProblem ? <span className="text-amber-300">{fixProblem}</span> : fixSummary}</span>
                <button type="button" className="chat-icon-btn" onClick={() => { setFixPasting(false); setFixPaste(''); }}>
                  <Icon name="close" /> Cancel
                </button>
              </div>
            </>
          ) : (
            <div className="chat-attach-row">
              <button type="button" className="btn-outline btn-sm" disabled={p.busy || reading} onClick={() => fixFileRef.current?.click()}>
                <Icon name="paperclip" /> {reading ? 'Reading…' : 'Attach files or a .zip'}
              </button>
              <button type="button" className="chat-icon-btn" disabled={p.busy} onClick={() => setFixPasting(true)}>
                or paste the code
              </button>
            </div>
          )}
          <textarea
            className="chat-paste chat-error-input"
            rows={fixLayout.errorRows}
            value={errorText}
            placeholder="Paste the console error — the red text from your server console or F8 (required)"
            aria-label="Console error"
            aria-describedby={counterVisible(errorCount, limits.fix_error_chars) ? 'error-counter' : undefined}
            onChange={(e) => setErrorText(e.target.value)}
          />
          {counterVisible(errorCount, limits.fix_error_chars) && (
            <p id="error-counter" className={`chat-counter ${errorOver ? 'is-over' : ''}`} aria-live="polite">
              {counterText(errorCount, limits.fix_error_chars)}{errorOver ? ' — the first lines of the error are the ones that matter' : ''}
            </p>
          )}
        </>
      )}
      <input ref={fixFileRef} type="file" accept={FIX_PICK_ACCEPT} multiple className="hidden" onChange={(e) => {
        const files = Array.from(e.target.files || []);
        e.target.value = '';
        if (files.length) void onFixFiles(files);
      }} />
      <input ref={fixAddRef} type="file" accept={FIX_CODE_ACCEPT} multiple className="hidden" onChange={(e) => {
        const files = Array.from(e.target.files || []);
        e.target.value = '';
        if (files.length) void onFixFiles(files, true);
      }} />

      {building && shots.length > 0 && (
        <div className="chat-shots" aria-label="Screenshots">
          {shots.map((s) => (
            <figure
              key={s.key}
              className={`chat-shot ${s.url === null ? 'is-preparing' : s.id === null ? 'is-uploading' : ''}`}
              title={s.info || (s.url === null ? 'Reading the screenshot…' : undefined)}
            >
              {s.url && <img src={s.url} alt={s.name} />}
              {s.caption.length > 0 && (
                <figcaption className="chat-shot-size">
                  <span className="sr-only">{s.info}</span>
                  <span aria-hidden="true">{s.caption.map((line) => <span key={line} className="block">{line}</span>)}</span>
                </figcaption>
              )}
              <button type="button" className="chat-shot-remove" aria-label={`Remove ${s.name}`} onClick={() => removeShot(s.key)}>
                <Icon name="close" />
              </button>
            </figure>
          ))}
        </div>
      )}
      <input ref={shotRef} type="file" accept={IMAGE_ACCEPT} multiple className="hidden" onChange={(e) => {
        const files = Array.from(e.target.files || []);
        e.target.value = '';
        if (files.length) addShots(files);
      }} />

      <textarea
        ref={inputRef}
        rows={rows}
        className="chat-input"
        value={p.text}
        placeholder={placeholder}
        aria-label={converting ? 'Note for the conversion' : fixing ? 'Note for the fix' : 'Message'}
        aria-describedby={counterVisible(textCount, textCap) ? 'message-counter' : undefined}
        onChange={(e) => p.onText(e.target.value)}
        onPaste={onPaste}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            void submit();
          }
        }}
      />

      {counterVisible(textCount, textCap) && (
        <p id="message-counter" className={`chat-counter ${textOver ? 'is-over' : ''}`} aria-live="polite">
          {counterText(textCount, textCap)}{textOver ? (converting || fixing ? ' — shorten the note to send it' : ' — shorten the message to send it') : ''}
        </p>
      )}

      <div className="chat-composer-bar">
        <div className="composer-modes">
          <div className="mode-toggle" role="group" aria-label="Mode">
            <button type="button" aria-pressed={building} disabled={p.busy} onClick={() => p.onMode('build')}>
              <Icon name="sparkles" /> Generate
            </button>
            <button type="button" aria-pressed={converting} disabled={p.busy} onClick={() => p.onMode('convert')}>
              <Icon name="convert" /> Convert
            </button>
            <button type="button" aria-pressed={fixing} disabled={p.busy} onClick={() => p.onMode('fix')}>
              <Icon name="wrench" /> Fix
            </button>
          </div>
          {building && (
            <button
              type="button"
              className="chat-icon-btn composer-shot"
              disabled={p.busy || shots.length >= MAX_IMAGES}
              title="Attach a screenshot of a UI to rebuild (PNG, JPEG, WebP or GIF, up to 20 MB — big ones are shrunk first). You can also paste or drop one here."
              onClick={() => shotRef.current?.click()}
            >
              <Icon name="image" /> <span className="sr-only md:not-sr-only">Screenshot</span>
            </button>
          )}
        </div>
        <div className="composer-send">
          {/* Phones only: what the folded controls are set to, and the way to them. */}
          <button
            type="button"
            className="composer-summary md:hidden"
            aria-expanded={controlsOpen}
            aria-controls="composer-controls"
            onClick={() => setControlsOpen((v) => !v)}
          >
            <Icon name="sliders" /> <span className="truncate">{summary}</span>
            <svg className={`ml-auto flex-shrink-0 transition-transform ${controlsOpen ? 'rotate-180' : ''}`} width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true"><path d="m6 15 6-6 6 6" /></svg>
          </button>
          <button type="submit" className="btn-primary btn-sm" disabled={!canSend}
                  title={overCap ? 'Over the size limit — shorten it to send' : undefined}>
            {sendLabel}
          </button>
        </div>
      </div>

      {converting && !hasCode && !pasting && <p className="chat-hint">Convert rewrites a script for another framework. Attach the resource, pick From and To.</p>}
      {converting && hasCode && !from && <p className="chat-warning">Pick the framework the code is written for (From).</p>}
      {converting && p.tiers?.standard && p.tiers?.advanced && (
        p.tiers.standard.convert?.length && p.tiers.advanced.convert?.length ? (
          // Credits v2: quoted by size, charged by what the run really used.
          <p className="chat-hint">
            A single file costs up to {creditsText(p.tiers.standard.convert[0].credits)}, a whole resource (on {p.tiers.advanced.label}) up
            to {creditsText(p.tiers.advanced.convert[0].credits)}; very large ones more. The button shows the most this one can cost.
          </p>
        ) : sizeQuoted ? (
          // Priced by its size (lib/quote.ts): the tier's price is the least it costs.
          <p className="chat-hint">
            A single file costs {creditsText(p.tiers.standard.credits)}; a whole resource runs on {p.tiers.advanced.label} and
            costs {creditsText(p.tiers.advanced.credits)}. A large one is priced by its size — the price is shown here before
            anything runs.
          </p>
        ) : (
          <p className="chat-hint">A single file costs {creditsText(p.tiers.standard.credits)}; a whole resource runs on {p.tiers.advanced.label} and costs {creditsText(p.tiers.advanced.credits)}.</p>
        )
      )}
      {fixing && fixLayout.intro && (
        <p className="chat-hint">
          Fix repairs your own resource from its console error. Attach the file the error points at, a few files, or
          the whole resource as a .zip. Only the code (.lua, .js, .html, .css, .json) is sent; a zip's stream files,
          images and sounds stay in it and come back exactly as they were. Zips up to 20 MB, code up
          to {sizeText(limits.fix_code_bytes)}. Asset Escrow (encrypted) resources can't be fixed.
        </p>
      )}
      {fixing && fixSource && !errorOk && <p className="chat-warning">Paste the console error — it's what the fix starts from.</p>}
      {fixing && !fixSource && fixTiers.length > 0 && (
        // No price before the code is attached; it folds with the model below md.
        <p className={`chat-hint ${controlsOpen ? '' : 'hidden md:block'}`}>
          The price is shown here once the code is attached. Not fixed? Not charged.
        </p>
      )}
      {fixing && fixLine && (
        // The one line with a price: the send button confirms it.
        <p className={fixBody && fixQuote.quote?.needsConfirm ? 'chat-quote is-over' : 'chat-quote'} aria-live="polite">
          <Icon name="credits" /> {fixLine}
          <span className="chat-quote-note">
            {' '}· {fixBody && fixQuote.quote?.needsConfirm ? 'priced by its size. ' : ''}Not fixed? Not charged.
          </span>
        </p>
      )}
      {fixing && fixBody && fixQuote.failed && <p className="chat-warning" aria-live="polite">{QUOTE_FAILED}</p>}
      {building && shots.length > 0 && (
        <p className={shotsTextOk ? 'chat-hint' : 'chat-warning'}>
          {shotsTextOk
            ? 'The screenshot is rebuilt as an original UI — its layout, colors and flow; logos and brand names are replaced. Screenshots are deleted within 24 hours.'
            : `Say what the UI does (at least ${SCREENSHOT_TEXT_MIN_CHARS} characters) — the screenshot only shows how it looks.`}
        </p>
      )}
      {shownQuote?.quote && (
        // "142 files · 2,380 lines · 12 credits": the send button confirms it.
        <p className={shownQuote.quote.needsConfirm ? 'chat-quote is-over' : 'chat-quote'} aria-live="polite">
          <Icon name="credits" /> {quoteLine(shownQuote.quote)}
          {shownQuote.quote.needsConfirm && <span className="chat-quote-note"> · priced by its size. Not delivered? Not charged.</span>}
        </p>
      )}
      {shownQuote && !shownQuote.quote && (shownQuote.loading || shownQuote.failed) && (
        <p className={shownQuote.failed ? 'chat-warning' : 'chat-hint'} aria-live="polite">
          {shownQuote.failed ? QUOTE_FAILED : QUOTE_LOADING}
        </p>
      )}
      {converting && convertBody && convertQuote.parts.length > 0 && (
        <div className="chat-quote-parts" role="group" aria-label="Convert in parts">
          <p className="chat-hint">Or convert it in parts — each part on its own, at its own price:</p>
          <div className="flex flex-wrap gap-2">
            {convertQuote.parts.map((part) => (
              <button key={part.part} type="button" className="btn-outline btn-sm" disabled={p.busy || p.paidLocked || p.blocked}
                      onClick={() => convertPart(part)}>
                {partLine(part)}
              </button>
            ))}
          </div>
        </div>
      )}
      {usage && <p className="chat-hint" aria-live="polite">{usage}</p>}
      {!converting && !fixing && planning && p.plansLeft === 0 && <p className="chat-warning">No free plans left for now — turn Plan off to generate directly.</p>}
      {p.paidLocked && <p className="chat-warning">A build is still running in this chat.</p>}
    </form>
  );
});

export default Composer;

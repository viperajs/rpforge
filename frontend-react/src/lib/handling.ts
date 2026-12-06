/** The Handling Tuner's pure half (pages/HandlingTuner.tsx renders it): the
 * form, the limits the page checks before it sends anything, what a check and
 * a tune say, the install notes and the page's copy. The limits, the presets
 * and the list of checks mirror the backend (handling_meta.py,
 * handling_tune.py, model_tiers.py) — backend/tests/test_handling_api.py and
 * tests/handling.test.mjs keep them equal — and the server re-checks
 * everything. tests/handling.test.mjs loads this file straight in node.
 *
 * What the page never says: that a value was tested, that handling is
 * "realistic physics" or "perfect", or a top speed without "approx." — the
 * values are a starting point (speedText is the only place a speed is written). */

export const HANDLING_PATH = '/fivem-handling-tuner';

/** model_tiers.HANDLING_CREDITS: what one tune costs (tools/check_claims.py compares the two). */
export const HANDLING_CREDITS = 1;
/** The price as every sentence on the page says it: the number and the word.
 * Under credits v2 the number is the server's (GET /credits/prices
 * `handling`, or the catalog the build read), never this file's. */
export const tunePrice = (credits: number): string => `${credits} credit${credits === 1 ? '' : 's'}`;
export const TUNE_PRICE = tunePrice(HANDLING_CREDITS);
/** handling_meta.MAX_HANDLING_BYTES / MAX_VEHICLES_BYTES. */
export const MAX_HANDLING_BYTES = 300_000;
export const MAX_VEHICLES_BYTES = 1_000_000;
/** handling_tune.NOTE_MAX_CHARS. */
export const NOTE_MAX_CHARS = 500;
/** handling_tune.TOP_SPEED_KMH: a top speed target the setting can express. */
export const TOP_SPEED_KMH = [40, 400] as const;
export const KMH_PER_MPH = 1.609344;
/** handling_meta.APPROX_KMH_PER_FLAT_VEL: fInitialDriveMaxFlatVel × this ≈ km/h. */
export const APPROX_KMH_PER_FLAT_VEL = 1.2;

export type Severity = 'error' | 'warning' | 'note';
export type SliderValue = 'less' | 'same' | 'more';
export type Drivetrain = 'keep' | 'rwd' | 'awd' | 'fwd';
export type SpeedUnit = 'kmh' | 'mph';

/** key, label: handling_tune.PRESETS. `text` is the page's own line for it. */
export const PRESETS = [
  { key: 'realistic', label: 'Realistic RP', text: 'A believable street car. Nothing arcade-fast.' },
  { key: 'sport', label: 'Sport', text: 'Quick and sharp, still stable at speed.' },
  { key: 'super', label: 'Super', text: 'High power, high grip, strong brakes.' },
  { key: 'drift', label: 'Drift', text: 'Lets go progressively and is easy to hold.' },
  { key: 'drag', label: 'Drag', text: 'Launches hard in a straight line.' },
  { key: 'offroad', label: 'Off-road', text: 'Grip on dirt, long soft travel, raised.' },
  { key: 'police', label: 'Police', text: 'Fast, stable and tough for pursuits.' },
  { key: 'heavy', label: 'Heavy', text: 'A truck, van or armoured feel.' },
] as const;
export type PresetKey = typeof PRESETS[number]['key'];

/** key, label and the two words: handling_tune.SLIDERS. */
export const SLIDERS = [
  { key: 'acceleration', label: 'Acceleration', less: 'less', more: 'more' },
  { key: 'grip', label: 'Grip', less: 'less', more: 'more' },
  { key: 'braking', label: 'Braking', less: 'weaker', more: 'stronger' },
  { key: 'stiffness', label: 'Suspension stiffness', less: 'softer', more: 'stiffer' },
  { key: 'ride_height', label: 'Ride height', less: 'lower', more: 'higher' },
] as const;
export type SliderKey = typeof SLIDERS[number]['key'];

export const DRIVETRAINS: { key: Drivetrain; label: string; title: string }[] = [
  { key: 'keep', label: 'Keep', title: 'Leave the drivetrain as it is' },
  { key: 'rwd', label: 'RWD', title: 'Rear-wheel drive' },
  { key: 'awd', label: 'AWD', title: 'All-wheel drive' },
  { key: 'fwd', label: 'FWD', title: 'Front-wheel drive' },
];

// ── the free checks ───────────────────────────────────────────────────────────

export interface CheckFinding {
  rule: string;
  severity: Severity;
  file: string;
  line: number | null;
  item: string | null;
  field: string | null;
  message: string;
  fix: string;
}

export interface CheckItem {
  name: string;
  line: number;
  class: string;
  tunable: boolean;
  why_not: string | null;
  editable: number;
  gears: number | null;
  drivetrain: 'RWD' | 'AWD' | 'FWD' | null;
  approx_top_speed_kmh: number | null;
  /** The vehicles.meta models that use it; null when no vehicles.meta was sent. */
  models: string[] | null;
}

export interface CheckResult {
  ok: boolean;
  errors: number;
  warnings: number;
  /** Notes: listed under the result, never counted in the summary. */
  minor: number;
  file: { bytes: number; encoding: string; line_endings: string; items: number };
  items: CheckItem[];
  findings: CheckFinding[];
  vehicles: { models: number; matched: number } | null;
  notes: string[];
}

/** The page's list of what the free check looks for: id and severity equal to
 * handling_meta.RULES (a backend test compares them), `text` the page's words. */
export const CHECKS: { id: string; severity: Severity; title: string; text: string }[] = [
  { id: 'xml-error', severity: 'error', title: 'XML that does not parse',
    text: 'A tag that is never closed, a stray < or &, a missing quote. A tag left open is named on its own line, not on the line where the parser gave up.' },
  { id: 'xml-unsupported', severity: 'error', title: 'XML a .meta file does not use',
    text: 'Valid XML with namespaces or other constructs the game\'s files never have, so its values cannot be located.' },
  { id: 'not-handling-meta', severity: 'error', title: 'Not a handling.meta',
    text: 'Another file in the handling.meta box: a vehicles.meta, a carvariations.meta. The file is named by its root element.' },
  { id: 'no-items', severity: 'error', title: 'No vehicle in the file',
    text: 'A <HandlingData> list with no <Item type="CHandlingData"> in it.' },
  { id: 'handling-name-missing', severity: 'error', title: 'Item without a handlingName',
    text: 'An item no vehicle can use, because it has no name to point a handlingId at.' },
  { id: 'handling-name-duplicate', severity: 'error', title: 'handlingName used more than once',
    text: 'Two items with one name, compared without case as the game compares them. The game keeps one, so edits to the other do nothing.' },
  { id: 'value-missing', severity: 'error', title: 'Field without a value',
    text: 'A field written as <fMass>1500</fMass> or with a missing x, y or z, where the game reads the value="" attribute.' },
  { id: 'value-not-number', severity: 'error', title: 'Value that is not a number',
    text: 'A decimal comma (1,5), a word or an empty value in a field the tuner edits.' },
  { id: 'field-duplicate', severity: 'warning', title: 'Field listed twice in one item',
    text: 'The same field on two lines of one vehicle. Only one of them takes effect.' },
  { id: 'value-out-of-range', severity: 'warning', title: 'Value outside the range stock vehicles use',
    text: 'A steering lock of 400 or a brake force of 0.01: usually a missing dot or an extra digit. The ranges hold every stock car and bike, so a value the game itself ships is never flagged. Aircraft, boats, submarines and trailers are not compared.' },
  { id: 'traction-min-above-max', severity: 'warning', title: 'Sliding grip above peak grip',
    text: 'fTractionCurveMin above fTractionCurveMax: the car would grip more while sliding than before it slides.' },
  { id: 'suspension-limits-crossed', severity: 'warning', title: 'Suspension limits the wrong way round',
    text: 'fSuspensionLowerLimit above fSuspensionUpperLimit, which leaves the wheels no travel.' },
  { id: 'not-vehicles-meta', severity: 'error', title: 'Second file is not a vehicles.meta',
    text: 'The optional second file has no <InitDatas> list of vehicles.' },
  { id: 'handling-id-unmatched', severity: 'error', title: 'handlingId with no matching handlingName',
    text: 'With a vehicles.meta: a vehicle whose <handlingId> names no item in this handling.meta. This is the usual reason an edit "does nothing". It is a warning when every item here is used, since the handling may live in another file.' },
  { id: 'handling-unused', severity: 'warning', title: 'Handling that no vehicle uses',
    text: 'With a vehicles.meta: an item no vehicle points at. An item that replaces a base game handling is not counted.' },
  { id: 'handling-id-base-game', severity: 'note', title: 'Vehicle on a base game handling',
    text: 'With a vehicles.meta: a vehicle that uses a stock handling, which this file does not change. Shown as a note, never counted.' },
];

/** Rounded up, so a size over a cap never reads as the cap (handling_meta._kb). */
export function sizeText(bytes: number): string {
  return `${Math.ceil(bytes / 1000).toLocaleString('en-US')} KB`;
}

/** Why a picked file cannot be sent, or null when it can. `what` is
 * "handling.meta" or "vehicles.meta". */
export function fileProblem(what: string, name: string, size: number, cap: number): string | null {
  if (size === 0) return `That ${what} is empty.`;
  if (size > cap) return `This ${what} is ${sizeText(size)}; the limit is ${sizeText(cap)}.`;
  if (/\.(zip|rar|7z|rpf|ytd|yft|ydr|png|jpe?g|lua)$/i.test(name)) {
    return `'${name}' is not a ${what}. Choose the ${what} file itself, from the resource's folder.`;
  }
  return null;
}

/** "No problems found by these checks." / "2 errors, 1 warning" — notes are never counted. */
export function summaryText(result: Pick<CheckResult, 'errors' | 'warnings'>): string {
  const parts: string[] = [];
  if (result.errors) parts.push(`${result.errors} error${result.errors === 1 ? '' : 's'}`);
  if (result.warnings) parts.push(`${result.warnings} warning${result.warnings === 1 ? '' : 's'}`);
  return parts.length ? parts.join(', ') : 'No problems found by these checks.';
}

export function countedFindings(result: CheckResult): CheckFinding[] {
  return result.findings.filter((f) => f.severity !== 'note');
}

export function noteFindings(result: CheckResult): CheckFinding[] {
  return result.findings.filter((f) => f.severity === 'note');
}

/** The vehicle picked when a file is checked: the only one that can be tuned,
 * else none — with several, the owner picks. */
export function defaultPick(items: CheckItem[]): string | null {
  const tunable = items.filter((i) => i.tunable);
  return tunable.length === 1 ? tunable[0].name : null;
}

/** Every speed figure the page writes: never without "approx.". */
export function speedText(kmh: number, unit: SpeedUnit = 'kmh'): string {
  return unit === 'mph' ? `approx. ${Math.round(kmh / KMH_PER_MPH)} mph` : `approx. ${Math.round(kmh)} km/h`;
}

/** "car · AWD · 6 gears · top speed approx. 186 km/h" for the vehicle list. */
export function itemLine(item: CheckItem, unit: SpeedUnit = 'kmh'): string {
  const parts = [item.class];
  if (item.tunable) {
    if (item.drivetrain) parts.push(item.drivetrain);
    if (item.gears) parts.push(`${item.gears} gear${item.gears === 1 ? '' : 's'}`);
    if (item.approx_top_speed_kmh) parts.push(`top speed ${speedText(item.approx_top_speed_kmh, unit)}`);
  }
  if (item.models && item.models.length) parts.push(`used by ${item.models.slice(0, 3).join(', ')}${item.models.length > 3 ? ` and ${item.models.length - 3} more` : ''}`);
  return parts.join(' · ');
}

export function checkErrorMessage(status: number | null, body: any): string {
  const server = typeof body?.detail?.message === 'string' ? body.detail.message : null;
  if (status === null) return 'Could not reach the checker. Check your connection and try again.';
  if (server && [400, 413, 429, 503].includes(status)) return server;
  if (status === 413) return `That upload is too large. A handling.meta can be up to ${sizeText(MAX_HANDLING_BYTES)}.`;
  if (status === 429) return 'Too many checks from this network. Try again in an hour.';
  if (status === 422) return 'The file could not be sent. Choose it again.';
  return 'The check could not run. Try again in a moment.';
}

// ── the form ─────────────────────────────────────────────────────────────────

export interface TuneForm {
  preset: PresetKey;
  sliders: Record<SliderKey, SliderValue>;
  drivetrain: Drivetrain;
  /** As typed; empty means no target. */
  topSpeed: string;
  unit: SpeedUnit;
  note: string;
}

export function defaultForm(): TuneForm {
  return {
    preset: 'realistic',
    sliders: { acceleration: 'same', grip: 'same', braking: 'same', stiffness: 'same', ride_height: 'same' },
    drivetrain: 'keep',
    topSpeed: '',
    unit: 'kmh',
    note: '',
  };
}

/** The word a slider position shows: "less" / "same" / "more", in the slider's own words. */
export function sliderWord(key: SliderKey, value: SliderValue): string {
  const slider = SLIDERS.find((s) => s.key === key)!;
  return value === 'same' ? 'same' : value === 'less' ? slider.less : slider.more;
}

/** The typed top speed as a number, null when the field is empty, NaN when it is not a number. */
export function topSpeedValue(text: string): number | null {
  const t = text.trim().replace(',', '.');
  if (!t) return null;
  return /^\d+(\.\d+)?$/.test(t) ? Number(t) : NaN;
}

/** Why the top speed field cannot be sent, or null (empty is fine: no target). */
export function topSpeedProblem(text: string, unit: SpeedUnit): string | null {
  const value = topSpeedValue(text);
  if (value === null) return null;
  const [lo, hi] = unit === 'mph'
    ? [Math.round(TOP_SPEED_KMH[0] / KMH_PER_MPH), Math.floor(TOP_SPEED_KMH[1] / KMH_PER_MPH)]
    : [TOP_SPEED_KMH[0], TOP_SPEED_KMH[1]];
  if (Number.isNaN(value) || value < lo || value > hi) {
    return `A top speed target is a number between ${lo} and ${hi} ${unit === 'mph' ? 'mph' : 'km/h'}. Leave it empty for none.`;
  }
  return null;
}

/** What a typed target means for the file, said before it is sent. */
export function topSpeedHint(text: string, unit: SpeedUnit): string | null {
  const value = topSpeedValue(text);
  if (value === null || Number.isNaN(value) || topSpeedProblem(text, unit)) return null;
  const kmh = unit === 'mph' ? value * KMH_PER_MPH : value;
  return `Aims fInitialDriveMaxFlatVel at about ${Math.round(kmh / APPROX_KMH_PER_FLAT_VEL)}. Drag, mass and gearing decide what the car really reaches.`;
}

/** Characters as the server counts them (code points of the trimmed text). */
export function noteLength(note: string): number {
  return Array.from(note.trim()).length;
}

/** Why the form cannot be sent, or null. */
export function formProblem(form: TuneForm, noteCap: number = NOTE_MAX_CHARS): string | null {
  const speed = topSpeedProblem(form.topSpeed, form.unit);
  if (speed) return speed;
  const length = noteLength(form.note);
  if (length > noteCap) return `The note is ${length} characters; keep it under ${noteCap}.`;
  return null;
}

/** The body of POST /handling/tune. */
export function tuneBody(
  fileB64: string, fileName: string, handlingName: string, form: TuneForm, expectedCredits: number = HANDLING_CREDITS,
): Record<string, unknown> {
  const speed = topSpeedValue(form.topSpeed);
  return {
    handling_b64: fileB64,
    file_name: fileName || 'handling.meta',
    handling_name: handlingName,
    preset: form.preset,
    sliders: { ...form.sliders },
    drivetrain: form.drivetrain,
    top_speed: speed === null || Number.isNaN(speed) ? null : speed,
    top_speed_unit: form.unit,
    note: form.note.trim(),
    // The price the page showed; the server refuses a tune that costs more.
    expected_credits: expectedCredits,
  };
}

// ── bytes ────────────────────────────────────────────────────────────────────
// The file travels as base64 of its bytes, both ways: a .meta is not always
// UTF-8, and the tuned file is the upload byte for byte but for its new values.

export function toBase64(bytes: Uint8Array): string {
  let binary = '';
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}

export function fromBase64(encoded: string): Uint8Array<ArrayBuffer> {
  const binary = atob(encoded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

/** Pasted text as the file it would be: UTF-8. */
export function textBytes(text: string): Uint8Array {
  return new TextEncoder().encode(text);
}

// ── a tune's result ──────────────────────────────────────────────────────────

export interface TuneChange { field: string; label: string; old: string; new: string; reason: string }
export interface TuneAdjusted { field: string; proposed: string | null; applied: string; why: string }
export interface TuneDropped { field: string; why: string }
export interface TopSpeed { before_kmh: number; after_kmh: number; target_kmh: number | null; unit: SpeedUnit }

export interface TuneResult {
  kind: 'handling';
  title: string;
  handling_name: string;
  vehicle_class: string;
  file_name: string;
  request: { preset: string; drivetrain: string; note: string; top_speed: number | null; top_speed_unit: SpeedUnit;
    sliders: Record<string, SliderValue> };
  changes: TuneChange[];
  adjusted: TuneAdjusted[];
  dropped: TuneDropped[];
  notes: string[];
  top_speed: TopSpeed | null;
  file_b64: string;
  bytes: number;
  retried: boolean;
}

export interface TuneRow {
  id: number;
  created_at: string | null;
  handling_name: string | null;
  file_name: string | null;
  preset: string | null;
  preset_label: string | null;
}

/** A done event's or a stored tune's result, or null when it is not one. */
export function tuneResult(value: unknown): TuneResult | null {
  const r = value as TuneResult | null;
  if (!r || typeof r !== 'object' || r.kind !== 'handling' || typeof r.file_b64 !== 'string'
      || !Array.isArray(r.changes)) return null;
  return {
    ...r,
    adjusted: Array.isArray(r.adjusted) ? r.adjusted : [],
    dropped: Array.isArray(r.dropped) ? r.dropped : [],
    notes: Array.isArray(r.notes) ? r.notes.filter((n) => typeof n === 'string') : [],
    file_name: typeof r.file_name === 'string' && r.file_name ? r.file_name : 'handling.meta',
  };
}

/** "8 values changed in RPFSEDAN" */
export function changesText(result: Pick<TuneResult, 'changes' | 'handling_name'>): string {
  const n = result.changes.length;
  return `${n} value${n === 1 ? '' : 's'} changed in ${result.handling_name}`;
}

/** The line under the diff when the top speed setting moved or a target was
 * given: both figures "approx.", and why they are no promise. */
export function topSpeedLine(speed: TopSpeed | null): string | null {
  if (!speed || (speed.before_kmh === speed.after_kmh && speed.target_kmh === null)) return null;
  const moved = speed.before_kmh === speed.after_kmh
    ? `Top speed setting unchanged: ${speedText(speed.after_kmh, speed.unit)}`
    : `Top speed setting: ${speedText(speed.before_kmh, speed.unit)} before, ${speedText(speed.after_kmh, speed.unit)} now`;
  const target = speed.target_kmh === null ? '' : ` (you asked for ${speedText(speed.target_kmh, speed.unit)})`;
  return `${moved}${target}. This is a rule of thumb from fInitialDriveMaxFlatVel; drag, mass and gearing decide what the car really reaches.`;
}

/** What a value was held to, in one line. */
export function adjustedText(a: TuneAdjusted): string {
  return a.proposed === null
    ? `${a.field} set to ${a.applied}. ${a.why}`
    : `${a.field}: the AI proposed ${a.proposed}, written as ${a.applied}. ${a.why}`;
}

/** The resource path a line of fxmanifest.lua names: the file's own name (the
 * owner adds the folder it sits in). */
export function manifestLines(fileName: string): string[] {
  const name = fileName.replace(/'/g, '');
  return [`files { '${name}' }`, `data_file 'HANDLING_FILE' '${name}'`];
}

/** What to do with the downloaded file, in order. */
export function installNotes(handlingName: string, fileName: string): string[] {
  return [
    `Put the downloaded ${fileName} in the vehicle's resource in place of the old one. Keep a copy of the old file.`,
    `In vehicles.meta, the vehicle's <handlingId> must be ${handlingName}: the same name as this item's <handlingName>. If the two differ, the game does not use this handling.`,
    `fxmanifest.lua has to list the file and load it as handling data, with the path the file has inside the resource: ${manifestLines(fileName).join(' and ')}.`,
    'Restart the resource, then spawn the vehicle again. If it drives as before, restart the server and reconnect.',
    'Test-drive it and adjust. These values are a starting point: nothing here was driven in-game.',
  ];
}

/** Said beside every result and on the page itself. */
export const HONESTY = [
  'The new values are a starting point, not tested in-game. Drive the car and adjust.',
  'A top speed is never exact: drag, mass and gearing all move it, so every figure here says approx.',
] as const;

/** What the streaming row says before and after the model's answer is in. */
export function tuneStatus(written: boolean): { label: string; note: string } {
  return written
    ? { label: 'Writing the new values into your file…', note: 'This finishes on the server; the tune is saved to your account even if this tab closes.' }
    : { label: 'Working out the changes…', note: 'Closing the tab now cancels the tune. Nothing is charged for a cancelled one.' };
}

/** A refusal's or a failure's sentence. The server's own words when it sent
 * some (every one of them says nothing was charged). */
export function tuneErrorMessage(status: number | null, body: any): string {
  const server = typeof body?.detail?.message === 'string' ? body.detail.message : null;
  if (status === null) return 'Could not reach the server. If the tune had started it may still finish: look under Recent tunes. Otherwise nothing was charged.';
  if (server) return server;
  if (status === 401) return 'Sign in to tune a vehicle. Nothing was charged.';
  if (status === 413) return `That handling.meta is too large (up to ${sizeText(MAX_HANDLING_BYTES)}). Nothing was charged.`;
  if (status === 422) return 'The form could not be sent as it is. Nothing was charged.';
  return 'The tune could not start. Nothing was charged.';
}

// ── the page ─────────────────────────────────────────────────────────────────

export const HANDLING_SEO = {
  title: 'FiveM Handling Tuner: Check and Tune a handling.meta',
  description:
    'Upload a FiveM handling.meta, say how the car should drive and get the file back with new values and a diff of what changed and why. The file check is free.',
};

/** What a tune may change, as the page lists it (handling_meta.FIELDS). */
export const TUNED_GROUPS = [
  'mass and drag',
  'centre of mass and inertia',
  'drive bias, drive force, drive inertia and the top speed setting',
  'clutch rates (shift speed)',
  'brake force and bias, handbrake',
  'steering lock',
  'the traction curve, tyre spring, grip bias and grip loss',
  'suspension force, damping, travel limits, raise and bias',
  'anti-roll bar and roll centre',
  'damage multipliers',
] as const;

/** What a tune never touches (handling_meta.NEVER_EDITED). */
export const NEVER_TUNED = ['handlingName', 'nInitialDriveGears', 'strModelFlags', 'strHandlingFlags', 'strDamageFlags',
  'AIHandling', 'SubHandlingData'] as const;

/** The page's questions, with what a tune costs in the "What does it cost?"
 * answer — the old price unless the caller knows the server's. */
export function handlingFaq(credits: number = HANDLING_CREDITS): { q: string; a: string }[] {
  return [
  {
    q: 'Do I still have to test-drive the car?',
    a: 'Yes. A tune is a starting point worked out from the file\'s current values and what you asked for, not tested in-game. Drive the car and adjust: the diff tells you which values moved and why, which is where to start.',
  },
  {
    q: 'Why did my handling.meta changes do nothing?',
    a: 'Most often the vehicle\'s <handlingId> in vehicles.meta does not match the item\'s <handlingName> in handling.meta, so the game never uses the item you edited. Upload both files and the free check lists every handlingId with no match. The other usual causes: the same handlingName twice in one file, an fxmanifest.lua without the files entry and data_file \'HANDLING_FILE\' line, or a resource that was not restarted.',
  },
  {
    q: 'What does a tune change in my file?',
    a: 'Only the numbers of the vehicle you picked, and only in fields the tuner knows: mass, drag, drive, brakes, steering, grip, suspension, anti-roll and damage values. The AI answers with a list of changes, not a file; RPForge checks every one against a range table and writes the ones that pass into the value attributes. Comments, formatting, flags, sub-handling data and every other vehicle stay exactly as they were.',
  },
  {
    q: 'Can it give my car an exact top speed?',
    a: 'No. fInitialDriveMaxFlatVel sets roughly where the car tops out, and a target moves that value, but drag, mass and gearing decide the speed you reach. Every speed on the page says approx. for that reason.',
  },
  {
    q: 'What does it cost?',
    a: `Checking a file is free and needs no account. A tune costs ${tunePrice(credits)} and is charged only when the tuned file is delivered: if the AI's answer cannot be used, nothing is charged.`,
  },
  {
    q: 'Is my file stored?',
    a: 'A check keeps nothing. A tune sends the picked vehicle\'s values and your request to Anthropic\'s API, never the whole file, and the tuned file is kept with the tune in your account so you can download it again.',
  },
  {
    q: 'Does it work for bikes, boats and aircraft?',
    a: 'Cars and bikes can be tuned. Boats, aircraft, submarines and trailers use the same fields on different scales, so they are checked for structure and names but not tuned, and their values are not compared with the ranges.',
  },
  ];
}

export const HANDLING_FAQ = handlingFaq();

export function handlingFaqJsonLd(credits: number = HANDLING_CREDITS): object {
  return {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: handlingFaq(credits).map((f) => ({
      '@type': 'Question',
      name: f.q,
      acceptedAnswer: { '@type': 'Answer', text: f.a },
    })),
  };
}

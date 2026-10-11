/**
 * Every timed event, in frames at 30 fps. Pure numbers — read by the scenes,
 * the camera (timeline.ts) and the sound design (scripts/sfx.ts), so picture
 * and sound can't drift apart.
 */
export const T = {
  // Beat 1 — hook
  hookEyebrow: 0,
  hookLead: -4, // starts before frame 0, so the very first frame is already moving
  hookEq: 6,
  hookTail: 9,
  hookToken: 21,

  // Transition 1 — dive
  teaser: 36, // the composer surfaces in the gap beside "="
  fly: [46, 70] as const,

  // Beat 2 — composer
  uiReveal: 26,
  typeStart: 76,
  typeEnd: 104,
  priceTag: 106,
  callout: 113,
  cursorIn: 116,
  click: 134,
  genStart: 141,
  genEnd: 176,
  tilt: [135, 163] as const,

  // Transition 2 — whip right
  whip: [180, 202] as const,

  // Beat 3 — price list (the title is already in place when the camera arrives)
  listTitle: 166,
  rowsStart: 190,
  rowStagger: 5,

  // Transition 3 — rack focus from the list to the promise
  drop: [278, 296] as const,
  promise1: 281,

  // Transition 4 — pull back to the end card
  pull: [336, 360] as const,
  cardIn: 344,
  logoIn: 352,
  tokensIn: 358,
  urlIn: 368,
  tokenWave: 404, // one slow ripple across the 50 credits while the card holds

  end: 450,
} as const;

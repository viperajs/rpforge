/**
 * The voiceover's words. SCRIPT is what the video says (and what the captions
 * show); SPOKEN is the text sent to the voice, which only spells the two names
 * the way they are pronounced. src/timing.ts reads SPOKEN's word order.
 */
export const SCRIPT =
  "When a blacksmith forges a sword, the steel is heated until it glows orange. " +
  "Then it's hammered flat, folded, and hammered again, to push the weak spots out. " +
  'Then the blade is plunged into oil, and it hardens in seconds... ' +
  'straight out of RPForge, where you describe a FiveM script and it gets built.';
export const SPOKEN = SCRIPT.replace('RPForge', 'R P Forge').replace('FiveM', 'Five M');

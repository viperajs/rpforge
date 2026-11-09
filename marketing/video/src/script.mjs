// The script. Captions are these lines, word for word — nothing in the video
// says more than this. Plain .mjs so the voiceover script and the
// compositions read one source.

export const VOICE_ID = '9hb1f7xQcMLB90qbYSY3'; // ElevenLabs "Noah"

export const SCRIPT = [
  { id: 1, text: "Your FiveM resource won't start?" },
  { id: 2, text: 'Paste it into the free RPForge Script Checker.' },
  { id: 3, text: 'It reads your fxmanifest and your Lua, and shows every mistake it finds, with the file and the line.' },
  { id: 4, text: "'gtav' instead of 'gta5'. io calls FiveM doesn't have. A text box with no SetNuiFocus." },
  { id: 5, text: "QBCore, ESX, Qbox or standalone. No account. Your code isn't stored." },
  { id: 6, text: 'And job scripts from RPForge are now built to check rank on the server, keep a ledger for society money, and lock the job stash.' },
  { id: 7, text: 'Free script checker. rpforge.co' },
];

// What the narrator is given: acronyms spelled for TTS.
export const TTS_TEXT = {
  1: "Your FiveM resource won't start?",
  2: 'Paste it into the free R-P Forge Script Checker.',
  3: 'It reads your F-X manifest and your Lua, and shows every mistake it finds, with the file and the line.',
  4: '"G-T-A-V" instead of "G-T-A-five". I-O calls FiveM doesn\'t have. A text box with no Set-NUI-Focus.',
  5: "Q-B Core, E-S-X, Q-box or standalone. No account. Your code isn't stored.",
  6: 'And job scripts from R-P Forge are now built to check rank on the server, keep a ledger for society money, and lock the job stash.',
  7: 'Free script checker. R-P Forge dot co.',
};

// The 15-second showreel cut: the narrator on what the checker does and how
// to use it. Same honesty rules: every line is a fact about the tool.
export const SHOWREEL_SCRIPT = [
  { id: 1, text: "Your FiveM script won't start?" },
  { id: 2, text: 'Drop it into the free RPForge Script Checker.' },
  { id: 3, text: 'It reads the manifest and the Lua, and points at the line.' },
  { id: 4, text: 'QBCore, ESX, Qbox or standalone. No account, nothing stored.' },
  { id: 5, text: 'rpforge.co. Free.' },
];

export const SHOWREEL_TTS = {
  1: "Your FiveM script won't start?",
  2: 'Drop it into the free R-P Forge Script Checker.',
  3: 'It reads the manifest and the Lua, and points at the line.',
  4: 'Q-B Core, E-S-X, Q-box or standalone. No account, nothing stored.',
  5: 'R-P Forge dot co. Free.',
};

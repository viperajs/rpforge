/**
 * Everything the video says, with the code it quotes. Every snippet line is
 * verbatim from the other generator's output (file and line as in the zip);
 * `null` is an elision row. CLAIMS.md has the proof for each claim.
 */
export const PROMPT = 'generate a heist mini game with an NUI scoreboard';

export type Line = [number | null, string, boolean?];   // line number, text, highlighted
export type Block = { file: string; lines: Line[] };
export type Bug = { title: string; where: string; detail: string; note: string; blocks: Block[] };

export const BUGS: Bug[] = [
  {
    title: "Can't be won",
    where: 'server/main.lua:118',
    detail: 'You need 100 to win. The server throws out any score over 40 as "Invalid score".',
    note: 'KeySequenceLength 8 × ScorePerHit 5 = 40',
    blocks: [
      { file: 'config.lua', lines: [[5, 'Config.TargetScore = 100 -- score needed to succeed', true]] },
      { file: 'server/main.lua', lines: [
        [118, '    local maxPossibleScore = Config.KeySequenceLength * Config.ScorePerHit', true],
        [119, '    if score > maxPossibleScore or score < 0 then', true],
        [null, ''],
        [121, "        return {success = false, message = 'Invalid score'}", true],
      ] },
    ],
  },
  {
    title: 'Errors on the first click',
    where: 'client/main.lua:19',
    detail: '"Start Heist" calls startHeist before it is declared, so it is nil: attempt to call a nil value.',
    note: 'called on line 19 · declared on line 36',
    blocks: [
      { file: 'client/main.lua', lines: [
        [18, "                    onSelect = function()"],
        [19, '                        startHeist(i)', true],
        [20, '                    end'],
        [null, ''],
        [36, 'local function startHeist(locationIndex)', true],
      ] },
    ],
  },
  {
    title: 'Infinite money exploit',
    where: 'server/main.lua:109',
    detail: 'It never checks that a heist was started. Call it in a loop: $500 cash every time.',
    note: 'FailureReward = $500 cash',
    blocks: [
      { file: 'server/main.lua', lines: [
        [109, "lib.callback.register('rp-heist:server:submitScore', function(source, locationIndex, score)", true],
        [null, ''],
        [130, '    local reward = success and Config.SuccessReward or Config.FailureReward'],
        [null, ''],
        [134, "        Player.Functions.AddMoney(reward.moneyType, reward.money, 'heist-reward')", true],
      ] },
    ],
  },
];

export const STAGES = ['Lockpick', 'Thermite weld', 'Wire cut', 'Keypad drop-off'];

export const LABELS = {
  stages: '4 stages',
  verified: 'Server-verified\nmini-games',
  money: 'No client-trusted\nmoney',
  validated: 'Auto-validated\nbefore delivery',
};

export type Cell = string | boolean;
export const TABLE: [string, Cell, Cell][] = [
  ['Mini-games', '1', '4'],
  ['Can it be won?', false, true],
  ['Starts without errors', false, true],
  ['No money exploit', false, true],
];

export const SITE = 'rpforge.co';

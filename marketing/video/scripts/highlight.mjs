// Shiki-highlights the scene 6 snippet into src/generated/snippet.json so the
// composition renders tokens synchronously. The snippet is our own, written
// for the video: a QBCore server handler that checks the job, then compares
// grade to grade before changing anyone's job.

import { createHighlighter } from 'shiki';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');

export const SNIPPET = `RegisterNetEvent('mech:server:promote', function(id, grade)
    local boss = QBCore.Functions.GetPlayer(source)
    local who  = QBCore.Functions.GetPlayer(id)
    if not boss or not who then return end

    -- job check: same job, and a boss
    local job = boss.PlayerData.job
    if job.name ~= 'mechanic' then return end
    if who.PlayerData.job.name ~= job.name then return end
    if not job.isboss then return end

    -- rank check: grade compared to grade
    local mine = job.grade.level
    if who.PlayerData.job.grade.level >= mine then return end
    if type(grade) ~= 'number' or grade >= mine then return end

    who.Functions.SetJob(job.name, grade)
end)`;

const hl = await createHighlighter({ themes: ['vitesse-dark'], langs: ['lua'] });
const { tokens } = hl.codeToTokens(SNIPPET, { lang: 'lua', theme: 'vitesse-dark' });
const lines = tokens.map((line) => line.map((t) => ({ c: t.content, color: t.color })));
mkdirSync(join(root, 'src', 'generated'), { recursive: true });
writeFileSync(join(root, 'src', 'generated', 'snippet.json'), JSON.stringify({ lines }, null, 1));
console.log(`highlighted ${lines.length} lines → src/generated/snippet.json`);

/* Records each generated resource's NUI being used, in Chromium — the engine
   FiveM's NUI itself runs on. Not gameplay: this is the real generated
   interface, driven by the same messages client.lua sends it.
   usage: node record_nui.js <slug> */
const path = require('path');
const { chromium } = require('playwright');

const SP = '/tmp/claude-0/-home-user-rpforge/ca52d18f-30bd-5771-8966-5d54ad03dd16/scratchpad';
const RESOURCE = 'rpf_demo';

// Canned replies for the NUI callbacks the MDT makes, so its tabs populate the
// way they would against a live server.
const MOCK = {
  searchCitizens: [{
    citizenid: 'ABC12345', firstname: 'Marcus', lastname: 'Reyes', dob: '1991-04-17',
    licences: 'Driver, Weapon', criminal_record: 'Grand theft auto (2025), Assault (2024)',
    vehicles: [
      { plate: 'REY 442', model: 'Sultan RS', colour: 'Matte Black', stolen: 0 },
      { plate: 'LS 9981', model: 'Blista',    colour: 'White',       stolen: 1 },
    ],
  }, {
    citizenid: 'XYZ88120', firstname: 'Dana', lastname: 'Whitlock', dob: '1988-11-02',
    licences: 'Driver, Pilot', criminal_record: 'None', vehicles: [],
  }],
  searchVehicle: {
    plate: 'REY 442', model: 'Sultan RS', colour: 'Matte Black', stolen: 1,
    owner: 'ABC12345', owner_name: 'Marcus Reyes',
  },
  listReports: [
    { id: 41, title: 'Armed robbery — Pacific Standard', description: 'Four suspects, thermite breach of the vault door. Dispatch received automatic alarm.', involved: 'Marcus Reyes', charges: 'Armed robbery, Grand larceny', officer: 'Ofc. J. Hale', created_at: '2026-08-25 21:14' },
    { id: 40, title: 'Traffic stop — reckless driving', description: 'Vehicle exceeded 140 km/h on the Del Perro freeway.', involved: 'Dana Whitlock', charges: 'Reckless driving', officer: 'Ofc. K. Mendes', created_at: '2026-08-25 18:02' },
  ],
  listWarrants: [
    { id: 7, citizenid: 'ABC12345', citizen_name: 'Marcus Reyes', reason: 'Failure to appear — armed robbery', status: 'active', served_by: null, created_at: '2026-08-24 09:31' },
  ],
  createReport: { ok: true, id: 42 },
  serveWarrant: { ok: true },
};

async function open(slug) {
  const dir = `/home/user/rpforge/generated/${slug}`;
  const outDir = path.join(SP, 'nui', slug);
  const browser = await chromium.launch({
    executablePath: '/opt/pw-browsers/chromium-1194/chrome-linux/chrome',
  });
  const ctx = await browser.newContext({
    viewport: { width: 1600, height: 900 },
    recordVideo: { dir: outDir, size: { width: 1600, height: 900 } },
  });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.addInitScript(([res, mock]) => {
    window.GetParentResourceName = () => res;
    window.__nuiCalls = [];
    window.fetch = (url, opts) => {
      let body = null;
      try { body = JSON.parse(opts && opts.body); } catch (e) {}
      const cb = String(url).split('/').pop();
      window.__nuiCalls.push({ cb, body });
      const reply = Object.prototype.hasOwnProperty.call(mock, cb) ? mock[cb] : {};
      return Promise.resolve(new Response(JSON.stringify(reply),
        { status: 200, headers: { 'Content-Type': 'application/json' } }));
    };
  }, [RESOURCE, MOCK]);
  await page.goto('file://' + path.resolve(dir, 'html/index.html'));
  // An NUI page is a transparent overlay drawn over the game, so on its own it
  // renders against white. Put a neutral dark backdrop behind it so the
  // interface is legible on camera — deliberately NOT a game-like scene, so the
  // recording reads as a UI demo rather than implying gameplay.
  await page.addStyleTag({ content: `
    html { background:
      radial-gradient(1200px 700px at 50% 38%, rgba(249,115,22,.10), transparent 60%),
      linear-gradient(160deg, #101017 0%, #0a0a0f 55%, #08080c 100%) !important;
      background-attachment: fixed !important; }
  ` }).catch(() => {});
  await page.waitForTimeout(700);
  return { browser, ctx, page, errors, outDir };
}

const send = (page, msg) => page.evaluate(m => window.postMessage(m, '*'), msg);
const wait = (page, ms) => page.waitForTimeout(ms);

async function heist(page) {
  await send(page, { action: 'open', time: 45000, attempts: 3 });
  await wait(page, 1400);
  // A wrong guess first, so the failure state is on camera.
  for (const [r, c] of [[0,0],[1,1],[3,3]]) {
    await page.locator(`.tile[data-r="${r}"][data-c="${c}"]`).click(); await wait(page, 340);
  }
  await wait(page, 500);
  await page.locator('#submit').click();
  await wait(page, 1100);
  // Then trace a real path across the middle.
  for (let c = 0; c < 5; c++) {
    await page.locator(`.tile[data-r="2"][data-c="${c}"]`).click(); await wait(page, 380);
  }
  await wait(page, 700);
  await page.locator('#submit').click();
  await wait(page, 1600);
}

async function hud(page) {
  await send(page, { action: 'settings', settings: {
    showHealth: true, showArmour: true, showHunger: true, showThirst: true,
    showStamina: true, showVoice: true, showVehicle: true, useMph: false, scale: 1.0 } });
  await send(page, { action: 'visible', visible: true });
  await wait(page, 900);
  // Walk the stats down over time so every ring animates on camera.
  let hp = 100, ar = 100, hu = 92, th = 88, st = 100, sp = 0, fu = 78;
  for (let i = 0; i < 26; i++) {
    hp = Math.max(12, hp - (i > 8 ? 4 : 1));
    ar = Math.max(0,  ar - (i > 5 ? 5 : 0));
    hu = Math.max(14, hu - 3);
    th = Math.max(18, th - 2.5);
    st = 60 + Math.sin(i / 2) * 40;
    sp = Math.min(180, i * 8);
    fu = Math.max(20, fu - 2);
    await send(page, { action: 'stats',
      health: hp, armour: ar, hunger: hu, thirst: th, stamina: st,
      voice: i % 3,
      // updateVehicle() hides the panel unless v.driving is truthy, and reads
      // v.unit for the speed label — both are required, not optional.
      vehicle: { driving: i > 3, speed: Math.round(sp), unit: 'km/h', fuel: fu,
                 engine: Math.max(30, 100 - i * 2), seatbelt: i > 10 } });
    if (i === 11) await send(page, { action: 'seatbelt', on: true });
    await wait(page, 320);
  }
  await wait(page, 800);
  await send(page, { action: 'openMenu', settings: {
    showHealth: true, showArmour: true, showHunger: true, showThirst: true,
    showStamina: true, showVoice: true, showVehicle: true, useMph: false, scale: 1.0 } });
  await wait(page, 2200);
}

async function mdt(page) {
  await send(page, { action: 'open' });
  await wait(page, 1400);

  const tab = async (name) => {
    const t = page.locator(`[data-tab="${name}"], .tab`, { hasText: new RegExp(name, 'i') }).first();
    if (await t.count()) { await t.click().catch(() => {}); }
    else {
      const alt = page.locator('.tab, .nav-item, aside li, nav li', { hasText: new RegExp(name, 'i') }).first();
      if (await alt.count()) await alt.click().catch(() => {});
    }
    await wait(page, 1000);
  };
  // The page wires each search to its own ids, so drive those directly rather
  // than guessing at the first visible input.
  const search = async (inputId, buttonId, text) => {
    const inp = page.locator('#' + inputId);
    if (!(await inp.count())) return;
    await inp.click();
    await inp.type(text, { delay: 80 });
    await wait(page, 450);
    const btn = page.locator('#' + buttonId);
    if (await btn.count()) await btn.click().catch(() => {});
    else await page.keyboard.press('Enter');
    await wait(page, 2200);
  };

  await tab('Citizens');
  await search('citizenQuery', 'citizenSearch', 'Reyes');
  await tab('Vehicles');
  await search('vehicleQuery', 'vehicleSearch', 'REY 442');
  await tab('Reports');
  await wait(page, 2200);
  await tab('Warrants');
  await wait(page, 2200);
}

(async () => {
  const slug = process.argv[2];
  const runner = { rpf_bankheist: heist, rpf_hud: hud, rpf_mdt: mdt }[slug];
  if (!runner) { console.error('unknown slug'); process.exit(2); }
  const { browser, ctx, page, errors, outDir } = await open(slug);
  await runner(page);
  await ctx.close(); await browser.close();
  const fs = require('fs');
  const vid = fs.readdirSync(outDir).find(f => f.endsWith('.webm'));
  console.log(JSON.stringify({ slug, video: vid, jsErrors: errors.slice(0, 5) }, null, 2));
})();

#!/usr/bin/env node
// Synthesise the sound effects listed by render_overlay.py (<overlay>.sfx.json) with ../sfx.js.
// usage: node make_sfx.js work/edit/overlay_fb.sfx.json work/edit/sfx.wav
const fs = require('fs');
const path = require('path');
const { synth } = require(path.join(__dirname, '..', 'sfx.js'));
const [cuesPath, out] = process.argv.slice(2);
fs.writeFileSync(out, synth(JSON.parse(fs.readFileSync(cuesPath)), 60));
console.log('sfx', out);

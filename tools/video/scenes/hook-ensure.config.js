// The run both hook-ensure scenes show: the 16:9 opener (hook-ensure.html) and
// the Short (hook-ensure-short.html). Set it to the real run before the final
// render; while `sample` is on, every frame of both carries a SAMPLE tag, so a
// preview can't go out as the real run.
window.HOOK = {
  sample: true,
  idea: 'A tow truck job: pick up broken-down cars around the city and get paid for each one.',
  framework: 'QBCore',
  tier: 'Standard',
  button: 'Generate · 1 credit',   // the send button exactly as it read
  resource: 'tow-truck-job',       // the folder name you `ensure`
  files: ['fxmanifest.lua', 'config.lua', 'client.lua', 'server.lua', 'README.md'],
};

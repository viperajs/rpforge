### Base: HUD (status, money, vehicle, compass, notifications — nothing the player clicks)

Copy this markup, keep the class names, delete the parts this resource does
not show and repeat the rest as needed. Each `.hud-zone` is a place on screen:
`tl tc tr ml mr bl bc br` (top/middle/bottom, left/centre/right). `bl` already
sits to the right of the minimap; nothing else goes in the bottom-left corner.

```html
<div class="hud" id="hud">
  <div class="hud-zone hud-zone--tr">
    <div class="card card--tab hud-card">
      <div class="card-head">
        <div><small class="over over--accent">Los Santos RP</small><h3 id="job">Police · Sergeant</h3></div>
        <span class="tag" id="pid">ID 10</span>
      </div>
      <div class="kv" data-kv="cash"><i class="ico ico-cash"></i><span>Cash</span><b id="cash">$12,450</b></div>
      <div class="kv" data-kv="bank"><i class="ico ico-bank"></i><span>Bank</span><b id="bank">$284,900</b></div>
    </div>
  </div>
  <div class="hud-zone hud-zone--tc">
    <div class="compass"><b id="dir">NW</b><span class="compass-deg" id="deg">315°</span><div><small class="over" id="street">Vinewood Blvd</small><span id="area">Downtown</span></div></div>
  </div>
  <div class="hud-zone hud-zone--mr">
    <div class="toasts" id="toasts">
      <div class="toast toast--ok" style="--ms:5000"><i class="ico ico-check"></i><div><b>Paid</b><p>You received $250 for the delivery.</p></div></div>
    </div>
  </div>
  <div class="hud-zone hud-zone--bl">
    <div class="stats" id="stats">
      <div class="stat" data-stat="health" style="--v:82"><i class="ico ico-heart"></i><b>82</b></div>
      <div class="stat" data-stat="armor" style="--v:45"><i class="ico ico-shield"></i><b>45</b></div>
      <div class="stat" data-stat="hunger" style="--v:64"><i class="ico ico-burger"></i><b>64</b></div>
      <div class="stat is-low" data-stat="thirst" style="--v:18"><i class="ico ico-drop"></i><b>18</b></div>
      <div class="stat" data-stat="stamina" style="--v:100"><i class="ico ico-bolt"></i><b>100</b></div>
      <div class="stat" data-stat="stress" style="--v:35"><i class="ico ico-pulse"></i><b>35</b></div>
    </div>
  </div>
  <div class="hud-zone hud-zone--br" id="vehicle">
    <div class="card card--tab veh">
      <div class="meter" data-stat="fuel" style="--v:64"><i class="ico ico-fuel"></i><span class="bar bar--seg"></span><b>64%</b></div>
      <div class="meter" data-stat="engine" style="--v:92"><i class="ico ico-engine"></i><span class="bar bar--seg"></span><b>92%</b></div>
      <div class="lamps"><i class="ico ico-belt is-on" id="belt"></i><i class="ico ico-gauge" id="cruise"></i><i class="ico ico-lights is-on" id="lights"></i></div>
    </div>
    <div class="speedo" id="speedo" style="--v:38; --rpm:62">
      <span class="tag speedo-gear" id="gear">3</span>
      <b class="speedo-num" id="speed"><i>0</i>85</b>
      <small id="unit">KM/H</small>
    </div>
  </div>
</div>
```

- A level is the CSS variable `--v` (0-100) on `.stat`, `.meter` or `.speedo`:
  `el.style.setProperty('--v', value)`. It animates by itself; never animate it
  in JS and never set a width. `.speedo` takes `--v` = speed as a percentage of
  the dial's top speed (config, default 240) and, when the resource reads the
  engine's RPM, `--rpm` (0-100) for the outer ticks — without it they follow
  the speed; pad the number to three characters, the leading zeros in `<i>`.
- In a vehicle the dial shows the gear in `.speedo-gear` when the resource
  reads it (`GetVehicleCurrentGear`, 0 = R) and the engine's RPM as `--rpm`
  (`GetVehicleCurrentRpm` × 100); both are optional, speed and fuel are not.
- `data-stat` picks the colour: health armor hunger thirst stamina stress
  oxygen voice fuel engine. Icons for them: heart shield burger drop bolt
  pulse wind mic fuel engine.
- States are classes: `.is-low` under 25 (turns red and pulses), `.is-on` /
  `.is-warn` on a lamp, `.is-hidden` hides anything, `.is-off` on `.hud` fades
  the whole HUD (pause menu, death).
- Variants: `<div class="stats stats--sm">` smaller badges without numbers;
  `<div class="stats stats--bars card card--tab">` the same stats as a list of
  bars; `<div class="money">` with the two `.kv` rows for money without a
  card; `<div class="speedo speedo--flat card card--tab">` speed as a plain
  readout; `<div class="card card--tab chip"><small class="over
  over--accent">Job</small><b>Mechanic</b></div>` one small labelled value;
  `<div class="progress" style="--v:40"><div class="progress-top"><span>Repairing</span><b>40%</b></div><span
  class="bar"></span></div>` a progress bar (zone `bc`);
  `<div class="hint"><span class="kbd">E</span>Open the shop</div>` a key hint.
- A toast is built in JS from the same markup (text through `textContent`),
  with `--ms` = its duration; add `.is-leaving` 220 ms before removing it.
  Types: `toast--ok`, `toast--warn`, `toast--bad`, none for info.
- A position from config is the zone's class: `zone.className = 'hud-zone
  hud-zone--' + position`.

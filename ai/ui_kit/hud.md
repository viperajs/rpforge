### Base: HUD (status, money, vehicle, compass, notifications — nothing the player clicks)

Copy this markup, keep the class names and the root's `data-layout`, delete
the parts this resource does not show and repeat the rest. Each `.hud-zone`
is a place: `tl tc tr ml mr bl bc br` (top/middle/bottom, left/centre/right);
`bl` sits right of the minimap, nothing else goes in the bottom-left corner.

<!-- layout: badges -->
Layout BADGES (`data-layout="badges"`): status badges in the theme's own shape, the number under each; its speedometer is `data-speedo="dial"`.

```html
<div class="hud" id="hud" data-layout="badges">
  <div class="hud-zone hud-zone--tr">
    <div class="card card--tab hud-card">
      <div class="card-head">
        <div><small class="over over--accent">Los Santos RP</small><h3 id="job">Police Department · Lieutenant</h3></div>
        <span class="tag" id="pid">ID 10</span>
      </div>
      <div class="kv" data-kv="cash"><i class="ico ico-cash"></i><span>Cash</span><b id="cash">$12,450</b></div>
      <div class="kv" data-kv="bank"><i class="ico ico-bank"></i><span>Bank</span><b id="bank">$284,900</b></div>
    </div>
  </div>
  <div class="hud-zone hud-zone--tc">
    <div class="compass"><b id="dir">NW</b><span class="compass-deg" id="deg">315°</span><div><small class="over" id="street">Great Ocean Highway</small><span id="area">Paleto Bay</span></div></div>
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
      <div class="meter is-low" data-stat="engine" style="--v:22"><i class="ico ico-engine"></i><span class="bar bar--seg"></span><b>22%</b></div>
      <div class="lamps"><i class="ico ico-belt is-on" id="belt"></i><i class="ico ico-gauge" id="cruise"></i><i class="ico ico-lights is-warn" id="lights"></i></div>
    </div>
    <div class="speedo" id="speedo" data-speedo="dial" style="--v:38; --rpm:62">
      <span class="tag speedo-gear" id="gear">3</span>
      <b class="speedo-num" id="speed"><i>0</i>85</b>
      <small id="unit">KM/H</small>
    </div>
  </div>
</div>
```
<!-- /layout -->

<!-- layout: bars -->
Layout BARS (`data-layout="bars"`): the status values as labelled bars in one card; its speedometer is `data-speedo="linear"`.

```html
<div class="hud" id="hud" data-layout="bars">
  <div class="hud-zone hud-zone--tr">
    <div class="card card--tab hud-card">
      <div class="card-head">
        <div><small class="over over--accent">Los Santos RP</small><h3 id="job">Police Department · Lieutenant</h3></div>
        <span class="tag" id="pid">ID 10</span>
      </div>
      <div class="kv" data-kv="cash"><i class="ico ico-cash"></i><span>Cash</span><b id="cash">$12,450</b></div>
      <div class="kv" data-kv="bank"><i class="ico ico-bank"></i><span>Bank</span><b id="bank">$284,900</b></div>
    </div>
  </div>
  <div class="hud-zone hud-zone--tc">
    <div class="compass"><b id="dir">NW</b><span class="compass-deg" id="deg">315°</span><div><small class="over" id="street">Great Ocean Highway</small><span id="area">Paleto Bay</span></div></div>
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
      <div class="meter is-low" data-stat="engine" style="--v:22"><i class="ico ico-engine"></i><span class="bar bar--seg"></span><b>22%</b></div>
      <div class="lamps"><i class="ico ico-belt is-on" id="belt"></i><i class="ico ico-gauge" id="cruise"></i><i class="ico ico-lights is-warn" id="lights"></i></div>
    </div>
    <div class="speedo" id="speedo" data-speedo="linear" style="--v:38; --rpm:62">
      <span class="tag speedo-gear" id="gear">3</span>
      <b class="speedo-num" id="speed"><i>0</i>85</b>
      <small id="unit">KM/H</small>
    </div>
  </div>
</div>
```
<!-- /layout -->

<!-- layout: rings -->
Layout RINGS (`data-layout="rings"`): round gauges, the value inside each; its speedometer is `data-speedo="sweep"`.

```html
<div class="hud" id="hud" data-layout="rings">
  <div class="hud-zone hud-zone--tr">
    <div class="card card--tab hud-card">
      <div class="card-head">
        <div><small class="over over--accent">Los Santos RP</small><h3 id="job">Police Department · Lieutenant</h3></div>
        <span class="tag" id="pid">ID 10</span>
      </div>
      <div class="kv" data-kv="cash"><i class="ico ico-cash"></i><span>Cash</span><b id="cash">$12,450</b></div>
      <div class="kv" data-kv="bank"><i class="ico ico-bank"></i><span>Bank</span><b id="bank">$284,900</b></div>
    </div>
  </div>
  <div class="hud-zone hud-zone--tc">
    <div class="compass"><b id="dir">NW</b><span class="compass-deg" id="deg">315°</span><div><small class="over" id="street">Great Ocean Highway</small><span id="area">Paleto Bay</span></div></div>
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
      <div class="meter is-low" data-stat="engine" style="--v:22"><i class="ico ico-engine"></i><span class="bar bar--seg"></span><b>22%</b></div>
      <div class="lamps"><i class="ico ico-belt is-on" id="belt"></i><i class="ico ico-gauge" id="cruise"></i><i class="ico ico-lights is-warn" id="lights"></i></div>
    </div>
    <div class="speedo" id="speedo" data-speedo="sweep" style="--v:38; --rpm:62">
      <span class="tag speedo-gear" id="gear">3</span>
      <b class="speedo-num" id="speed"><i>0</i>85</b>
      <small id="unit">KM/H</small>
    </div>
  </div>
</div>
```
<!-- /layout -->

<!-- layout: pills -->
Layout PILLS (`data-layout="pills"`): icon capsules in two columns, the level filling each; its speedometer is `data-speedo="digital"`.

```html
<div class="hud" id="hud" data-layout="pills">
  <div class="hud-zone hud-zone--tr">
    <div class="card card--tab hud-card">
      <div class="card-head">
        <div><small class="over over--accent">Los Santos RP</small><h3 id="job">Police Department · Lieutenant</h3></div>
        <span class="tag" id="pid">ID 10</span>
      </div>
      <div class="kv" data-kv="cash"><i class="ico ico-cash"></i><span>Cash</span><b id="cash">$12,450</b></div>
      <div class="kv" data-kv="bank"><i class="ico ico-bank"></i><span>Bank</span><b id="bank">$284,900</b></div>
    </div>
  </div>
  <div class="hud-zone hud-zone--tc">
    <div class="compass"><b id="dir">NW</b><span class="compass-deg" id="deg">315°</span><div><small class="over" id="street">Great Ocean Highway</small><span id="area">Paleto Bay</span></div></div>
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
      <div class="meter is-low" data-stat="engine" style="--v:22"><i class="ico ico-engine"></i><span class="bar bar--seg"></span><b>22%</b></div>
      <div class="lamps"><i class="ico ico-belt is-on" id="belt"></i><i class="ico ico-gauge" id="cruise"></i><i class="ico ico-lights is-warn" id="lights"></i></div>
    </div>
    <div class="speedo" id="speedo" data-speedo="digital" style="--v:38; --rpm:62">
      <span class="tag speedo-gear" id="gear">3</span>
      <b class="speedo-num" id="speed"><i>0</i>85</b>
      <small id="unit">KM/H</small>
    </div>
  </div>
</div>
```
<!-- /layout -->

<!-- layout: strip -->
Layout BOTTOM STRIP (`data-layout="strip"`): one slim bar along the bottom edge holding the stats, money and street; its speedometer is `data-speedo="linear"`. The strip fills `bl` from the minimap to the right edge: keep `br` for the vehicle only.

```html
<div class="hud" id="hud" data-layout="strip">
  <div class="hud-zone hud-zone--tr">
    <div class="card card--tab chip"><small class="over over--accent">Job</small><b id="job">Police Department · Lieutenant</b></div>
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
    <div class="money"><div class="kv" data-kv="cash"><i class="ico ico-cash"></i><span>Cash</span><b id="cash">$12,450</b></div><div class="kv" data-kv="bank"><i class="ico ico-bank"></i><span>Bank</span><b id="bank">$284,900</b></div></div>
    <div class="compass"><b id="dir">NW</b><span class="compass-deg" id="deg">315°</span><div><small class="over" id="street">Great Ocean Highway</small><span id="area">Paleto Bay</span></div></div>
  </div>
  <div class="hud-zone hud-zone--br" id="vehicle">
    <div class="card card--tab veh">
      <div class="meter" data-stat="fuel" style="--v:64"><i class="ico ico-fuel"></i><span class="bar bar--seg"></span><b>64%</b></div>
      <div class="meter is-low" data-stat="engine" style="--v:22"><i class="ico ico-engine"></i><span class="bar bar--seg"></span><b>22%</b></div>
      <div class="lamps"><i class="ico ico-belt is-on" id="belt"></i><i class="ico ico-gauge" id="cruise"></i><i class="ico ico-lights is-warn" id="lights"></i></div>
    </div>
    <div class="speedo" id="speedo" data-speedo="linear" style="--v:38; --rpm:62">
      <span class="tag speedo-gear" id="gear">3</span>
      <b class="speedo-num" id="speed"><i>0</i>85</b>
      <small id="unit">KM/H</small>
    </div>
  </div>
</div>
```
<!-- /layout -->

<!-- layout: arc -->
Layout MINIMAP ARC (`data-layout="arc"`): the status values curving round the minimap's top and right edge; its speedometer is `data-speedo="sweep"`. Up to seven stats follow the arc; `bl` holds the stats alone.

```html
<div class="hud" id="hud" data-layout="arc">
  <div class="hud-zone hud-zone--tr">
    <div class="card card--tab hud-card">
      <div class="card-head">
        <div><small class="over over--accent">Los Santos RP</small><h3 id="job">Police Department · Lieutenant</h3></div>
        <span class="tag" id="pid">ID 10</span>
      </div>
      <div class="kv" data-kv="cash"><i class="ico ico-cash"></i><span>Cash</span><b id="cash">$12,450</b></div>
      <div class="kv" data-kv="bank"><i class="ico ico-bank"></i><span>Bank</span><b id="bank">$284,900</b></div>
    </div>
  </div>
  <div class="hud-zone hud-zone--tc">
    <div class="compass"><b id="dir">NW</b><span class="compass-deg" id="deg">315°</span><div><small class="over" id="street">Great Ocean Highway</small><span id="area">Paleto Bay</span></div></div>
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
      <div class="meter is-low" data-stat="engine" style="--v:22"><i class="ico ico-engine"></i><span class="bar bar--seg"></span><b>22%</b></div>
      <div class="lamps"><i class="ico ico-belt is-on" id="belt"></i><i class="ico ico-gauge" id="cruise"></i><i class="ico ico-lights is-warn" id="lights"></i></div>
    </div>
    <div class="speedo" id="speedo" data-speedo="sweep" style="--v:38; --rpm:62">
      <span class="tag speedo-gear" id="gear">3</span>
      <b class="speedo-num" id="speed"><i>0</i>85</b>
      <small id="unit">KM/H</small>
    </div>
  </div>
</div>
```
<!-- /layout -->

<!-- layout: bare -->
Layout BARE (`data-layout="bare"`): icons and numbers straight on the game, no boxes; its speedometer is `data-speedo="digital"`.

```html
<div class="hud" id="hud" data-layout="bare">
  <div class="hud-zone hud-zone--tr">
    <div class="card card--tab hud-card">
      <div class="card-head">
        <div><small class="over over--accent">Los Santos RP</small><h3 id="job">Police Department · Lieutenant</h3></div>
        <span class="tag" id="pid">ID 10</span>
      </div>
      <div class="kv" data-kv="cash"><i class="ico ico-cash"></i><span>Cash</span><b id="cash">$12,450</b></div>
      <div class="kv" data-kv="bank"><i class="ico ico-bank"></i><span>Bank</span><b id="bank">$284,900</b></div>
    </div>
  </div>
  <div class="hud-zone hud-zone--tc">
    <div class="compass"><b id="dir">NW</b><span class="compass-deg" id="deg">315°</span><div><small class="over" id="street">Great Ocean Highway</small><span id="area">Paleto Bay</span></div></div>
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
      <div class="meter is-low" data-stat="engine" style="--v:22"><i class="ico ico-engine"></i><span class="bar bar--seg"></span><b>22%</b></div>
      <div class="lamps"><i class="ico ico-belt is-on" id="belt"></i><i class="ico ico-gauge" id="cruise"></i><i class="ico ico-lights is-warn" id="lights"></i></div>
    </div>
    <div class="speedo" id="speedo" data-speedo="digital" style="--v:38; --rpm:62">
      <span class="tag speedo-gear" id="gear">3</span>
      <b class="speedo-num" id="speed"><i>0</i>85</b>
      <small id="unit">KM/H</small>
    </div>
  </div>
</div>
```
<!-- /layout -->

- A level is the CSS variable `--v` (0-100) on `.stat`, `.meter` or `.speedo`:
  `el.style.setProperty('--v', value)`; the kit animates it, never set a
  width. `.speedo`: `--v` = speed as % of the top speed (config, default
  240), `--rpm` (0-100, `GetVehicleCurrentRpm` × 100) for the ticks when
  read; the gear (`GetVehicleCurrentGear`, 0 = R) in `.speedo-gear`; the
  number padded to three, leading zeros in `<i>`. Speedometer styles
  (`data-speedo`): dial sweep linear digital.
- `data-stat` picks the colour: health armor hunger thirst stamina stress
  oxygen voice fuel engine. Their icons: heart shield burger drop bolt pulse
  wind mic fuel engine.
- States are classes: `.is-low` under 25 (red, pulses), `.is-on` /
  `.is-warn` on a lamp, `.is-hidden` hides anything, `.is-off` on `.hud`
  fades it (pause menu, death).
- Parts: `<div class="money">` with the two `.kv` rows (money without a
  card); `<div class="card card--tab chip"><small class="over
  over--accent">Job</small><b>Mechanic</b></div>` one labelled value;
  `<div class="progress" style="--v:40"><div class="progress-top"><span>Repairing</span><b>40%</b></div><span
  class="bar"></span></div>` (zone `bc`); `<div class="hint"><span
  class="kbd">E</span>Open the shop</div>` a key hint.
- A toast is built in JS from the same markup (text through `textContent`),
  `--ms` = its duration; add `.is-leaving` 220 ms before removing it. Types:
  `toast--ok`, `toast--warn`, `toast--bad`, none for info.
- A position from config is the zone's class: `zone.className = 'hud-zone
  hud-zone--' + position`.

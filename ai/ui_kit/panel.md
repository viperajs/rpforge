### Base: PANEL (a menu the player clicks — shop, garage, boss menu, crafting, bank, a form)

Copy the markup that fits, keep the class names, delete what this resource
does not need and repeat the rest. A menu is `.screen` > `.panel` >
`.panel-head`, optional `.tabs`, `.panel-body`, optional `.panel-foot`.
Things to pick from are a `.grid` of `.item` (pictures, prices) or a `.list`
of `.row` (records with a status); a second column is `.split` + `.aside`.

```html
<div class="screen" id="app" hidden>
  <section class="panel panel--xl panel--tall">
    <header class="panel-head">
      <span class="panel-ico"><i class="ico ico-cart"></i></span>
      <div class="panel-title"><small class="over over--accent">24/7 Supermarket</small><h2 id="title">Grove Street Store</h2></div>
      <div class="balance" data-kv="cash"><small class="over">Cash</small><b id="cash">$12,450</b></div>
      <div class="balance" data-kv="bank"><small class="over">Bank</small><b id="bank">$284,900</b></div>
      <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
    </header>
    <nav class="tabs" id="tabs">
      <button class="tab is-active">All<b>12</b></button><button class="tab">Food</button><button class="tab">Drinks</button><button class="tab">Tools</button><button class="tab">Electronics</button>
    </nav>
    <div class="panel-body split">
      <div class="grid" id="items">
        <article class="item"><span class="item-ico"><i class="ico ico-burger"></i></span><b>Sandwich</b><small>Restores hunger</small><div class="item-foot"><span class="price">$8</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item is-selected"><span class="item-ico"><i class="ico ico-drop"></i></span><b>Water</b><small>Restores thirst</small><div class="item-foot"><span class="price">$3</span><div class="stepper"><button>−</button><output>2</output><button>+</button></div></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-phone"></i></span><b>Phone</b><small>Calls and messages</small><div class="item-foot"><span class="price">$450</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-wrench"></i></span><b>Repair kit</b><small>Fixes an engine once</small><div class="item-foot"><span class="price">$250</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-radio"></i></span><b>Radio</b><small>Talk on a channel</small><div class="item-foot"><span class="price">$120</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item is-locked"><span class="pill pill--bad">Sold out</span><span class="item-ico"><i class="ico ico-cross"></i></span><b>Bandage</b><small>Restores some health</small><div class="item-foot"><span class="price">$45</span><button class="btn btn--sm" disabled>Add</button></div></article>
      </div>
      <aside class="aside">
        <h3>Your cart</h3>
        <div class="line"><span>Water <small>×2</small></span><b>$6</b></div>
        <div class="line"><span>Sandwich <small>×1</small></span><b>$8</b></div>
        <div class="grow"></div>
        <div class="seg" id="pay"><button class="is-active">Cash</button><button>Bank</button></div>
        <div class="total"><span>Total</span><b id="total">$14</b></div>
        <button class="btn btn--primary btn--block" id="buy"><i class="ico ico-check"></i>Pay $14</button>
      </aside>
    </div>
  </section>
</div>
```

```html
<div class="screen screen--right" id="app" hidden>
  <section class="panel panel--lg panel--tall">
    <header class="panel-head">
      <span class="panel-ico"><i class="ico ico-car"></i></span>
      <div class="panel-title"><small class="over over--accent">Public garage</small><h2 id="title">Legion Square</h2></div>
      <label class="search"><i class="ico ico-search"></i><input id="search" placeholder="Search a plate or model"></label>
      <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
    </header>
    <nav class="tabs" id="tabs">
      <button class="tab is-active">All<b>4</b></button><button class="tab">Stored<b>2</b></button><button class="tab">Out<b>1</b></button><button class="tab">Impounded<b>1</b></button>
    </nav>
    <div class="panel-body">
      <div class="list" id="vehicles">
        <div class="row is-selected"><span class="row-ico"><i class="ico ico-car"></i></span>
          <div class="row-main"><b>Sultan RS</b><small><span class="plate">ESG 1001</span></small></div>
          <div class="row-meters">
            <div class="meter" data-stat="fuel" style="--v:64"><i class="ico ico-fuel"></i><span class="bar"></span><b>64%</b></div>
            <div class="meter" data-stat="engine" style="--v:92"><i class="ico ico-engine"></i><span class="bar"></span><b>92%</b></div>
          </div>
          <span class="pill pill--ok">Stored</span><button class="btn btn--primary btn--sm">Take out</button></div>
        <div class="row"><span class="row-ico"><i class="ico ico-car"></i></span>
          <div class="row-main"><b>Bati 801</b><small><span class="plate">ESG 2002</span></small></div>
          <div class="row-meters">
            <div class="meter" data-stat="fuel" style="--v:38"><i class="ico ico-fuel"></i><span class="bar"></span><b>38%</b></div>
            <div class="meter is-low" data-stat="engine" style="--v:21"><i class="ico ico-engine"></i><span class="bar"></span><b>21%</b></div>
          </div>
          <span class="pill pill--ok">Stored</span><button class="btn btn--primary btn--sm">Take out</button></div>
        <div class="row"><span class="row-ico"><i class="ico ico-car"></i></span>
          <div class="row-main"><b>Baller LE</b><small><span class="plate">ESG 3003</span></small></div>
          <div class="row-meters">
            <div class="meter" data-stat="fuel" style="--v:81"><i class="ico ico-fuel"></i><span class="bar"></span><b>81%</b></div>
            <div class="meter" data-stat="engine" style="--v:100"><i class="ico ico-engine"></i><span class="bar"></span><b>100%</b></div>
          </div>
          <span class="pill pill--warn">Out</span><button class="btn btn--sm" disabled>Take out</button></div>
        <div class="row"><span class="row-ico"><i class="ico ico-lock"></i></span>
          <div class="row-main"><b>Kuruma</b><small><span class="plate">ESG 4004</span></small></div>
          <div class="row-meters">
            <div class="meter" data-stat="fuel" style="--v:12"><i class="ico ico-fuel"></i><span class="bar"></span><b>12%</b></div>
            <div class="meter" data-stat="engine" style="--v:55"><i class="ico ico-engine"></i><span class="bar"></span><b>55%</b></div>
          </div>
          <span class="pill pill--bad">Impounded</span><button class="btn btn--sm">Pay $500</button></div>
      </div>
    </div>
    <footer class="panel-foot"><small class="grow">2 of 4 vehicles stored here</small><button class="btn" id="store"><i class="ico ico-key"></i>Store my vehicle</button></footer>
  </section>
</div>
```

- Sizes: `panel--sm` (27rem, a question or a short form), none (40rem),
  `panel--lg` (58rem), `panel--xl` (74rem); `panel--tall` gives a fixed
  height so the body scrolls. Place: `.screen` centres it, `.screen--right` /
  `.screen--left` dock it to a side, `.screen--clear` drops the dimming.
- The menu starts with `hidden` on `.screen`; the open message removes it,
  close and Escape put it back. Rows, items and cart lines are built in JS
  from this markup with `textContent`; an empty list shows `<div
  class="empty"><i class="ico ico-box"></i>Nothing here yet</div>`.
- With categories, the first tab is `All` and shows everything; the other
  tabs filter. A tab's count is a `<b>` inside it.
- States are classes: `.is-active` (tab, `.seg` button), `.is-selected`
  (item, row), `.is-locked` (item), `.is-low` (meter), `disabled` on a button.
- Buttons: `.btn` (quiet), `.btn--primary` (ONE per view: the main action),
  `.btn--danger`, `.btn--ghost`, `.btn--sm`, `.btn--block`. Status words are
  `<span class="pill pill--ok|warn|bad|accent">`.
- Forms: `<div class="form">` of `<label class="field"><span>Title</span><input
  class="input"></label>` (also `.select`, `.textarea`), two in a line with
  `<div class="form-row">`; amounts with `.stepper`; one of a few with `.seg`.
- A question on top of a menu is a second `.screen` holding `<section
  class="panel panel--sm modal">` with an icon, an `<h3>`, a `<p>` in its
  body and two buttons in its foot.

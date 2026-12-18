### Base: PANEL (a menu the player clicks — shop, garage, boss menu, crafting, bank, a form)

Copy the markup, keep the class names and the root's `data-layout`, delete
what this resource does not need and repeat the rest. A menu is `.screen`
(its root) > `.panel` > `.panel-head`, optional `.tabs`, `.panel-body`,
optional `.panel-foot`. Things to pick from are a `.grid` of `.item`
(pictures, prices) or a `.list` of `.row` (records with a status); a second
column is `.split` + `.aside`. Every layout arranges these same parts.

<!-- layout: grid -->
Layout CARD GRID (`data-layout="grid"`): a grid of cards with a cart beside it.

```html
<div class="screen" id="app" data-layout="grid" hidden>
  <section class="panel panel--xl panel--tall">
    <header class="panel-head">
      <span class="panel-ico"><i class="ico ico-cart"></i></span>
      <div class="panel-title"><small class="over over--accent">24/7 Supermarket</small><h2 id="title">Grove Street Store</h2></div>
      <div class="balance" data-kv="cash"><small class="over">Cash</small><b id="cash">$12,450</b></div>
      <div class="balance" data-kv="bank"><small class="over">Bank</small><b id="bank">$284,900</b></div>
      <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
    </header>
    <nav class="tabs" id="tabs">
      <button class="tab is-active">All<b>12</b></button><button class="tab">Food</button><button class="tab">Drinks</button><button class="tab">Tools</button><button class="tab">Favourites<b>0</b></button>
    </nav>
    <div class="panel-body split">
      <div class="grid" id="items">
        <article class="item"><span class="item-ico"><i class="ico ico-burger"></i></span><b>Sandwich</b><small>Restores hunger</small><div class="item-foot"><span class="price">$8</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item is-selected"><span class="item-ico"><i class="ico ico-drop"></i></span><b>Water</b><small>Restores thirst</small><div class="item-foot"><span class="price">$3</span><div class="stepper"><button>−</button><output>2</output><button>+</button></div></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-phone"></i></span><b>Phone</b><small>Calls and messages</small><div class="item-foot"><span class="price">$450</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-wrench"></i></span><b>Heavy-duty repair kit for engines</b><small>Fixes an engine once</small><div class="item-foot"><span class="price">$250</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item is-locked"><span class="pill pill--bad">Sold out</span><span class="item-ico"><i class="ico ico-cross"></i></span><b>Bandage</b><small>Restores some health</small><div class="item-foot"><span class="price">$45</span><button class="btn btn--sm" disabled>Add</button></div></article>
        <article class="item is-loading"></article>
      </div>
      <aside class="aside">
        <h3>Your cart</h3>
        <div class="line"><span>Water <small>×2</small></span><b>$6</b></div>
        <div class="line"><span>Sandwich <small>×1</small></span><b>$8</b></div>
        <div class="grow"></div>
        <p class="alert is-error"><i class="ico ico-warn"></i>Not enough cash. Pay by bank.</p>
        <div class="seg" id="pay"><button>Cash</button><button class="is-active">Bank</button></div>
        <div class="total"><span>Total</span><b id="total">$14</b></div>
        <button class="btn btn--primary btn--block" id="buy"><i class="ico ico-check"></i>Pay $14</button>
      </aside>
    </div>
  </section>
</div>
```
An empty tab or cart shows `<div class="empty"><i class="ico ico-bag"></i>Nothing in Favourites yet</div>` in its place.
<!-- /layout -->

<!-- layout: catalog -->
Layout CATALOG (`data-layout="catalog"`): the tabs as a category rail down the left, big picture cards.

```html
<div class="screen" id="app" data-layout="catalog" hidden>
  <section class="panel panel--xl panel--tall">
    <header class="panel-head">
      <span class="panel-ico"><i class="ico ico-shirt"></i></span>
      <div class="panel-title"><small class="over over--accent">Ponsonbys</small><h2 id="title">Clothing Store</h2></div>
      <div class="balance" data-kv="cash"><small class="over">Cash</small><b id="cash">$12,450</b></div>
      <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
    </header>
    <nav class="tabs" id="tabs">
      <button class="tab is-active">All<b>48</b></button><button class="tab">Tops<b>14</b></button><button class="tab">Trousers<b>9</b></button><button class="tab">Shoes<b>11</b></button><button class="tab">Hats<b>8</b></button><button class="tab">Accessories<b>6</b></button>
    </nav>
    <div class="panel-body split">
      <div class="grid" id="items">
        <article class="item is-selected"><span class="item-ico"><i class="ico ico-shirt"></i></span><b>Denim jacket</b><small>Blue, sizes S–XL</small><div class="item-foot"><span class="price">$180</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-shirt"></i></span><b>Plain white tee</b><small>Cotton</small><div class="item-foot"><span class="price">$25</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-bag"></i></span><b>Leather messenger bag with brass buckles</b><small>Holds 10 kg</small><div class="item-foot"><span class="price">$340</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item is-locked"><span class="pill pill--bad">Sold out</span><span class="item-ico"><i class="ico ico-star"></i></span><b>Gold chain</b><small>Limited</small><div class="item-foot"><span class="price">$1,200</span><button class="btn btn--sm" disabled>Add</button></div></article>
        <article class="item is-loading"></article>
      </div>
      <aside class="aside">
        <h3>Basket</h3>
        <div class="empty"><i class="ico ico-bag"></i>Your basket is empty</div>
        <div class="grow"></div>
        <p class="alert is-error"><i class="ico ico-warn"></i>Pick a size first.</p>
        <button class="btn btn--primary btn--block" id="buy" disabled>Buy</button>
      </aside>
    </div>
  </section>
</div>
```
<!-- /layout -->

<!-- layout: list-detail -->
Layout LIST + DETAIL (`data-layout="list-detail"`): rows on the left, the picked record in full on the right (its `.aside`).

```html
<div class="screen" id="app" data-layout="list-detail" hidden>
  <section class="panel panel--xl panel--tall">
    <header class="panel-head">
      <span class="panel-ico"><i class="ico ico-car"></i></span>
      <div class="panel-title"><small class="over over--accent">Public garage</small><h2 id="title">Legion Square</h2></div>
      <label class="search"><i class="ico ico-search"></i><input id="search" placeholder="Search a plate or model"></label>
      <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
    </header>
    <nav class="tabs" id="tabs">
      <button class="tab is-active">All<b>4</b></button><button class="tab">Stored<b>2</b></button><button class="tab">Out<b>1</b></button><button class="tab">Impounded<b>1</b></button>
    </nav>
    <div class="panel-body split">
      <div class="list" id="vehicles">
        <div class="row is-selected"><span class="row-ico"><i class="ico ico-car"></i></span>
          <div class="row-main"><b>Sultan RS</b><small><span class="plate">ESG 1001</span></small></div>
          <span class="pill pill--ok">Stored</span><button class="btn btn--sm btn--primary">Take out</button></div>
        <div class="row"><span class="row-ico"><i class="ico ico-car"></i></span>
          <div class="row-main"><b>Albany Emperor Classic Limousine</b><small><span class="plate">ESG 2002</span></small></div>
          <span class="pill pill--ok">Stored</span><button class="btn btn--sm btn--primary">Take out</button></div>
        <div class="row"><span class="row-ico"><i class="ico ico-car"></i></span>
          <div class="row-main"><b>Baller LE</b><small><span class="plate">ESG 3003</span></small></div>
          <span class="pill pill--warn">Out</span><button class="btn btn--sm" disabled>Take out</button></div>
        <div class="row"><span class="row-ico"><i class="ico ico-lock"></i></span>
          <div class="row-main"><b>Kuruma</b><small><span class="plate">ESG 4004</span></small></div>
          <span class="pill pill--bad">Impounded</span><button class="btn btn--sm">Pay $500</button></div>
        <div class="row is-loading"></div>
      </div>
      <aside class="aside" id="details">
        <small class="over over--accent">Sports · ESG 1001</small>
        <h3>Sultan RS</h3>
        <div class="meter" data-stat="fuel" style="--v:64"><i class="ico ico-fuel"></i><span class="bar"></span><b>64%</b></div>
        <div class="meter is-low" data-stat="engine" style="--v:21"><i class="ico ico-engine"></i><span class="bar"></span><b>21%</b></div>
        <div class="kv"><i class="ico ico-pin"></i><span>Garage</span><b>Legion Square</b></div>
        <div class="kv"><i class="ico ico-key"></i><span>Shared keys</span><b>None</b></div>
        <div class="empty"><i class="ico ico-file"></i>No damage reports</div>
        <div class="grow"></div>
        <p class="alert is-error"><i class="ico ico-warn"></i>Repair the engine before a long drive.</p>
        <button class="btn btn--primary btn--block" id="take"><i class="ico ico-key"></i>Take out</button>
      </aside>
    </div>
  </section>
</div>
```
<!-- /layout -->

<!-- layout: drawer -->
Layout SIDE DRAWER (`data-layout="drawer"`): the full height of the right edge (`screen--left`: the left).

```html
<div class="screen" id="app" data-layout="drawer" hidden>
  <section class="panel panel--tall">
    <header class="panel-head">
      <span class="panel-ico"><i class="ico ico-box"></i></span>
      <div class="panel-title"><small class="over over--accent">Police armoury</small><h2 id="title">Evidence Stash</h2></div>
      <div class="balance"><small class="over">Weight</small><b id="weight">38 / 120 kg</b></div>
      <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
    </header>
    <nav class="tabs" id="tabs">
      <button class="tab is-active">All<b>5</b></button><button class="tab">Weapons<b>2</b></button><button class="tab">Evidence<b>3</b></button>
    </nav>
    <div class="panel-body">
      <div class="list" id="items">
        <div class="row is-selected"><span class="row-ico"><i class="ico ico-shield"></i></span>
          <div class="row-main"><b>Body armour</b><small>×4 · 10 kg</small></div>
          <span class="pill pill--ok">Stock</span><button class="btn btn--sm btn--primary">Take</button></div>
        <div class="row"><span class="row-ico"><i class="ico ico-gun"></i></span>
          <div class="row-main"><b>Combat pistol with flashlight and suppressor</b><small>×2 · 2.4 kg</small></div>
          <span class="pill pill--ok">Stock</span><button class="btn btn--sm btn--primary">Take</button></div>
        <div class="row"><span class="row-ico"><i class="ico ico-file"></i></span>
          <div class="row-main"><b>Case file 1042</b><small>×1 · 0.1 kg</small></div>
          <span class="pill pill--warn">Sealed</span><button class="btn btn--sm" disabled>Take</button></div>
        <div class="row"><span class="row-ico"><i class="ico ico-pill"></i></span>
          <div class="row-main"><b>Seized pills</b><small>×36 · 1.8 kg</small></div>
          <span class="pill pill--bad">Evidence</span><button class="btn btn--sm">Log</button></div>
        <div class="row is-loading"></div>
        <div class="empty"><i class="ico ico-box"></i>Nothing else in this stash</div>
      </div>
    </div>
    <footer class="panel-foot"><p class="alert is-error grow"><i class="ico ico-warn"></i>Stash is full.</p><button class="btn btn--primary" id="store"><i class="ico ico-plus"></i>Store an item</button></footer>
  </section>
</div>
```
<!-- /layout -->

<!-- layout: sheet -->
Layout BOTTOM SHEET (`data-layout="sheet"`): a tray rising from the bottom, its cards in one scrolling row.

```html
<div class="screen" id="app" data-layout="sheet" hidden>
  <section class="panel panel--xl">
    <header class="panel-head">
      <span class="panel-ico"><i class="ico ico-car"></i></span>
      <div class="panel-title"><small class="over over--accent">Premium Deluxe Motorsport</small><h2 id="title">Pick your car</h2></div>
      <div class="balance" data-kv="cash"><small class="over">Cash</small><b id="cash">$12,450</b></div>
      <div class="balance" data-kv="bank"><small class="over">Bank</small><b id="bank">$284,900</b></div>
      <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
    </header>
    <nav class="tabs" id="tabs">
      <button class="tab is-active">All<b>6</b></button><button class="tab">Sports</button><button class="tab">Sedans</button><button class="tab">Motorbikes</button>
    </nav>
    <div class="panel-body split">
      <div class="grid" id="items">
        <article class="item is-selected"><span class="item-ico"><i class="ico ico-car"></i></span><b>Sultan RS</b><small>Sports · 4 seats</small><div class="item-foot"><span class="price">$48,000</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-car"></i></span><b>Pegassi Zentorno Carbon Edition</b><small>Super · 2 seats</small><div class="item-foot"><span class="price">$725,000</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-car"></i></span><b>Asea</b><small>Sedan · 4 seats</small><div class="item-foot"><span class="price">$12,000</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item is-locked"><span class="pill pill--bad">Sold out</span><span class="item-ico"><i class="ico ico-car"></i></span><b>Bati 801</b><small>Motorbike</small><div class="item-foot"><span class="price">$15,000</span><button class="btn btn--sm" disabled>Add</button></div></article>
        <article class="item is-loading"></article>
      </div>
      <aside class="aside">
        <h3>Sultan RS</h3>
        <div class="line"><span>Price</span><b>$48,000</b></div>
        <div class="empty"><i class="ico ico-key"></i>No test drive booked</div>
        <p class="alert is-error"><i class="ico ico-warn"></i>Your bank cannot cover it.</p>
        <button class="btn btn--primary btn--block" id="buy"><i class="ico ico-check"></i>Buy for $48,000</button>
      </aside>
    </div>
  </section>
</div>
```
<!-- /layout -->

<!-- layout: showcase -->
Layout SHOWCASE (`data-layout="showcase"`): the `.is-selected` card becomes a big stage above the others.

```html
<div class="screen" id="app" data-layout="showcase" hidden>
  <section class="panel panel--xl panel--tall">
    <header class="panel-head">
      <span class="panel-ico"><i class="ico ico-car"></i></span>
      <div class="panel-title"><small class="over over--accent">Luxury Autos</small><h2 id="title">Showroom</h2></div>
      <div class="balance" data-kv="bank"><small class="over">Bank</small><b id="bank">$284,900</b></div>
      <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
    </header>
    <nav class="tabs" id="tabs">
      <button class="tab is-active">All<b>5</b></button><button class="tab">Super</button><button class="tab">Sports</button><button class="tab">SUV</button>
    </nav>
    <div class="panel-body split">
      <div class="grid" id="items">
        <article class="item is-selected"><span class="item-ico"><i class="ico ico-car"></i></span><b>Pegassi Zentorno</b><small>Super · 2 seats · 0–100 in 2.9 s</small><div class="item-foot"><span class="price">$725,000</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-car"></i></span><b>Grotti Turismo Classic Limited Edition</b><small>Sports</small><div class="item-foot"><span class="price">$705,000</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-car"></i></span><b>Benefactor Schafter</b><small>Sedan</small><div class="item-foot"><span class="price">$65,000</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item is-locked"><span class="pill pill--bad">Sold out</span><span class="item-ico"><i class="ico ico-car"></i></span><b>Truffade Adder</b><small>Super</small><div class="item-foot"><span class="price">$1,000,000</span><button class="btn btn--sm" disabled>Add</button></div></article>
        <article class="item is-loading"></article>
      </div>
      <aside class="aside">
        <h3>Finance</h3>
        <div class="seg" id="plan"><button class="is-active">Pay now</button><button>12 months</button></div>
        <div class="line"><span>Price</span><b>$725,000</b></div>
        <div class="empty"><i class="ico ico-tag"></i>No trade-in added</div>
        <div class="grow"></div>
        <p class="alert is-error"><i class="ico ico-warn"></i>Needs a driving licence.</p>
        <button class="btn btn--primary btn--block" id="buy">Buy for $725,000</button>
      </aside>
    </div>
  </section>
</div>
```
<!-- /layout -->

<!-- layout: compact -->
Layout COMPACT MENU (`data-layout="compact"`): a slim one-column menu at the left (`screen--right`: the right), cards as lines.

```html
<div class="screen" id="app" data-layout="compact" hidden>
  <section class="panel panel--tall">
    <header class="panel-head">
      <span class="panel-ico"><i class="ico ico-wrench"></i></span>
      <div class="panel-title"><small class="over over--accent">Mechanic</small><h2 id="title">Workbench</h2></div>
      <div class="balance" data-kv="cash"><small class="over">Cash</small><b id="cash">$12,450</b></div>
      <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
    </header>
    <nav class="tabs" id="tabs">
      <button class="tab is-active">All</button><button class="tab">Repairs</button><button class="tab">Parts</button>
    </nav>
    <div class="panel-body">
      <div class="grid" id="items">
        <article class="item is-selected"><span class="item-ico"><i class="ico ico-wrench"></i></span><b>Repair kit</b><small>1 × steel, 2 × plastic</small><div class="item-foot"><span class="price">$250</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-engine"></i></span><b>Turbocharger for street engines</b><small>Needs level 3</small><div class="item-foot"><span class="price">$1,800</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item"><span class="item-ico"><i class="ico ico-fuel"></i></span><b>Jerry can</b><small>Holds 20 L</small><div class="item-foot"><span class="price">$90</span><button class="btn btn--sm">Add</button></div></article>
        <article class="item is-locked"><span class="pill pill--bad">Sold out</span><span class="item-ico"><i class="ico ico-gauge"></i></span><b>Racing gearbox</b><small>Needs level 5</small><div class="item-foot"><span class="price">$4,500</span><button class="btn btn--sm" disabled>Add</button></div></article>
        <article class="item is-loading"></article>
        <div class="empty"><i class="ico ico-box"></i>No more recipes</div>
      </div>
    </div>
    <footer class="panel-foot"><p class="alert is-error grow"><i class="ico ico-warn"></i>Missing 1 × steel.</p><button class="btn btn--primary" id="craft">Craft</button></footer>
  </section>
</div>
```
<!-- /layout -->

<!-- layout: dashboard -->
Layout DASHBOARD (`data-layout="dashboard"`): `.tiles` of big numbers on top, a list and a side column under them.

```html
<div class="screen" id="app" data-layout="dashboard" hidden>
  <section class="panel panel--xl panel--tall">
    <header class="panel-head">
      <span class="panel-ico"><i class="ico ico-briefcase"></i></span>
      <div class="panel-title"><small class="over over--accent">Boss menu</small><h2 id="title">Los Santos Customs</h2></div>
      <div class="balance" data-kv="bank"><small class="over">Society</small><b id="society">$1,284,900</b></div>
      <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
    </header>
    <nav class="tabs" id="tabs">
      <button class="tab is-active">Overview</button><button class="tab">Employees<b>6</b></button><button class="tab">Finance</button>
    </nav>
    <div class="panel-body">
      <div class="tiles">
        <div class="tile"><small class="over">On duty</small><b id="duty">4</b><span>of 6 employees</span></div>
        <div class="tile"><small class="over">This week</small><b id="week">$84,200</b><span>+12% on last week</span></div>
        <div class="tile"><small class="over">Open orders</small><b id="orders">7</b><span>2 waiting for parts</span></div>
      </div>
      <div class="split">
        <div class="list" id="employees">
        <div class="row is-selected"><span class="row-ico"><i class="ico ico-user"></i></span>
          <div class="row-main"><b>Maria Reyes</b><small>Manager · grade 3</small></div>
          <span class="pill pill--ok">On duty</span><button class="btn btn--sm">Promote</button></div>
        <div class="row"><span class="row-ico"><i class="ico ico-user"></i></span>
          <div class="row-main"><b>Jonathan Alexander Whitmore III</b><small>Mechanic · grade 1</small></div>
          <span class="pill pill--ok">On duty</span><button class="btn btn--sm">Promote</button></div>
        <div class="row"><span class="row-ico"><i class="ico ico-user"></i></span>
          <div class="row-main"><b>Ali Kim</b><small>Recruit · grade 0</small></div>
          <span class="pill pill--warn">Off duty</span><button class="btn btn--sm" disabled>Promote</button></div>
        <div class="row is-loading"></div>
        </div>
        <aside class="aside">
          <h3>Society funds</h3>
          <label class="field is-error"><span>Amount</span><input class="input" id="amount" value="2,000,000"><small class="field-msg">More than the society holds</small></label>
          <div class="empty"><i class="ico ico-users"></i>No applications waiting</div>
          <button class="btn btn--primary btn--block" id="withdraw">Withdraw</button>
        </aside>
      </div>
    </div>
  </section>
</div>
```
<!-- /layout -->

<!-- layout: dialog -->
Layout DIALOG (`data-layout="dialog"`): one small centred card: a question or a short form.

```html
<div class="screen" id="app" data-layout="dialog" hidden>
  <section class="panel panel--sm">
    <header class="panel-head">
      <span class="panel-ico"><i class="ico ico-bank"></i></span>
      <div class="panel-title"><small class="over over--accent">Fleeca Bank</small><h2 id="title">Send money</h2></div>
      <div class="balance" data-kv="bank"><small class="over">Bank</small><b id="bank">$284,900</b></div>
      <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
    </header>
    <div class="panel-body">
      <div class="form">
        <label class="field"><span>Player ID</span><input class="input" id="target" placeholder="ID of the player" value="214"></label>
        <label class="field is-error"><span>Amount</span><input class="input" id="amount" value="$300,000"><small class="field-msg">More than your balance</small></label>
        <div class="seg" id="from"><button class="is-active">Bank</button><button>Cash</button></div>
        <div class="empty"><i class="ico ico-clock"></i>No transfers today</div>
      </div>
    </div>
    <footer class="panel-foot"><button class="btn btn--ghost" id="cancel">Cancel</button><button class="btn btn--primary is-loading" id="send">Send $300,000</button></footer>
  </section>
</div>
```
<!-- /layout -->

- Sizes: `panel--sm` (27rem), none (40rem), `panel--lg` (58rem),
  `panel--xl` (74rem); `panel--tall` a fixed height, the body scrolls.
  `.screen--right` / `.screen--left` dock it to a side, `.screen--clear`
  drops the dimming.
- The menu starts with `hidden` on `.screen`; the open message removes it,
  close and Escape add `.is-closing`, then `hidden` 220 ms later. Rows,
  cards and lines are built in JS from this markup with `textContent`.
- Parts: a card `<article class="item"><span class="item-ico"><i class="ico
  ico-box"></i></span><b>Water</b><small>0.5 kg</small><div
  class="item-foot"><span class="price">$3</span><button class="btn
  btn--sm">Add</button></div></article>` in a `.grid`; a row `<div
  class="row"><span class="row-ico"><i class="ico ico-car"></i></span><div
  class="row-main"><b>Sultan RS</b><small><span class="plate">ESG
  1001</span></small></div><span class="pill pill--ok">Stored</span><button
  class="btn btn--sm">Take out</button></div>` in a `.list` (levels: two
  `.meter` in `<div class="row-meters">`); numbers at a glance `<div
  class="tiles"><div class="tile"><small class="over">On duty</small><b>4</b><span>of
  6</span></div></div>`; a cart or detail line `<div
  class="line"><span>Water</span><b>$6</b></div>` and `<div
  class="total">`.
- With categories, the first tab is `All`; a count is a `<b>` in the tab.
- States: `.is-active` (tab, `.seg` button), `.is-selected` (card, row),
  `.is-locked` (a card that can't be picked, with a `pill--bad`),
  `disabled` on a button, `.is-loading` on a card, row or button while data
  comes, `<div class="empty"><i class="ico ico-box"></i>Nothing here
  yet</div>` for an empty list, `<p class="alert is-error"><i class="ico
  ico-warn"></i>…</p>` for a failed action and `.field.is-error` with a
  `<small class="field-msg">` for a wrong value (`.alert.is-ok` a success).
- Buttons: `.btn`, `.btn--primary` (ONE per view), `.btn--danger`,
  `.btn--ghost`, `.btn--sm`, `.btn--block`. Status words: `<span
  class="pill pill--ok|warn|bad|accent">`.
- Forms: `<div class="form">` of `<label class="field"><span>Title</span><input
  class="input"></label>` (also `.select`, `.textarea`), two in a line in
  `<div class="form-row">`; amounts `.stepper`; one of a few `.seg`; a
  search `<label class="search">`.
- A question on top of a menu is a second `.screen` with
  `data-layout="dialog"` holding `<section class="panel panel--sm">`.

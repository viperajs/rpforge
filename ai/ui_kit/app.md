### Base: APP (a tablet, laptop or MDT with several pages — dispatch, boss tablet, admin panel, job computer)

Copy this markup, keep the class names and the root's `data-layout`, delete
what this resource does not need and repeat the rest. An app is `.screen`
(its root) > `.device` > `.app`: `.app-side` (brand, the pages in `.nav`,
the signed-in user) and `.app-main` (`.app-top` + one `.app-page` per page,
all but the open one `hidden`). Every layout arranges these same parts.
Inside a page use the PANEL parts too: `.btn`, `.tabs`, `.list`/`.row`,
`.grid`/`.item`, `.form`/`.field`, `.pill`.

<!-- layout: sidebar -->
Layout SIDEBAR (`data-layout="sidebar"`): the pages down the left, a top bar, one page at a time.

```html
<div class="screen" id="app" data-layout="sidebar" hidden>
  <div class="device">
    <div class="app">
      <aside class="app-side">
        <div class="app-brand"><span class="panel-ico"><i class="ico ico-shield"></i></span><b>LSPD<br>Terminal</b></div>
        <nav class="nav" id="nav">
          <button class="nav-item is-active" data-page="dashboard"><i class="ico ico-home"></i>Dashboard</button>
          <button class="nav-item" data-page="people"><i class="ico ico-users"></i>People</button>
          <button class="nav-item" data-page="vehicles"><i class="ico ico-car"></i>Vehicles</button>
          <button class="nav-item" data-page="reports"><i class="ico ico-file"></i>Reports<b>3</b></button>
          <button class="nav-item" data-page="warrants"><i class="ico ico-warn"></i>Warrants</button>
        </nav>
        <div class="app-user"><span class="avatar" id="initials">JD</span><div><b id="user">John Doe</b><small id="rank">Sergeant · 214</small></div></div>
      </aside>
      <main class="app-main">
        <header class="app-top">
          <h2 id="page-title">Dashboard</h2>
          <label class="search"><i class="ico ico-search"></i><input id="search" placeholder="Search a name or plate"></label>
          <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
        </header>
        <section class="app-page app-page--split" data-page="dashboard">
          <div class="app-col">
            <div class="tiles">
              <div class="tile"><small class="over">Units on duty</small><b id="units">12</b><span>3 on patrol</span></div>
              <div class="tile"><small class="over">Open reports</small><b id="open">7</b><span>2 filed today</span></div>
              <div class="tile is-loading"></div>
            </div>
            <div class="section-head"><h3>Recent reports</h3><button class="btn btn--primary btn--sm" id="new"><i class="ico ico-plus"></i>New report</button></div>
            <table class="table">
              <thead><tr><th>Report</th><th>Officer</th><th>Filed</th><th>Status</th></tr></thead>
              <tbody id="rows">
                <tr class="is-selected"><td>Armed robbery · Fleeca</td><td>J. Doe</td><td>14:02</td><td><span class="pill pill--warn">Open</span></td></tr>
                <tr><td>Stolen vehicle · Albany Emperor Classic Limousine</td><td>A. Kim</td><td>12:15</td><td><span class="pill pill--warn">Open</span></td></tr>
                <tr><td>Traffic stop · Route 68</td><td>M. Reyes</td><td>13:40</td><td><span class="pill pill--ok">Closed</span></td></tr>
                <tr><td>Assault · Vespucci Beach</td><td>J. Doe</td><td>11:58</td><td><span class="pill pill--bad">Warrant</span></td></tr>
              </tbody>
            </table>
          </div>
          <aside class="drawer" id="details">
            <small class="over over--accent">Report 1042</small>
            <h3>Armed robbery · Fleeca</h3>
            <div class="kv"><i class="ico ico-user"></i><span>Officer</span><b>J. Doe</b></div>
            <div class="kv"><i class="ico ico-pin"></i><span>Place</span><b>Legion Sq.</b></div>
            <p class="note">Two suspects left in a black Kuruma heading north.</p>
            <div class="empty"><i class="ico ico-camera"></i>No photos attached</div>
            <p class="alert is-error"><i class="ico ico-warn"></i>Only the author can edit this report.</p>
            <button class="btn btn--block" disabled><i class="ico ico-edit"></i>Edit report</button>
          </aside>
        </section>
      </main>
    </div>
  </div>
</div>
```
<!-- /layout -->

<!-- layout: tabs -->
Layout TOP TABS (`data-layout="tabs"`): the pages as tabs across the top, beside the brand and the user.

```html
<div class="screen" id="app" data-layout="tabs" hidden>
  <div class="device">
    <div class="app">
      <aside class="app-side">
        <div class="app-brand"><span class="panel-ico"><i class="ico ico-coffee"></i></span><b>Bean Machine</b></div>
        <nav class="nav" id="nav">
          <button class="nav-item is-active" data-page="overview"><i class="ico ico-home"></i>Overview</button>
          <button class="nav-item" data-page="staff"><i class="ico ico-users"></i>Staff<b>6</b></button>
          <button class="nav-item" data-page="stock"><i class="ico ico-box"></i>Stock</button>
          <button class="nav-item" data-page="orders"><i class="ico ico-receipt"></i>Orders<b>2</b></button>
          <button class="nav-item" data-page="finance"><i class="ico ico-chart"></i>Finance</button>
        </nav>
        <div class="app-user"><span class="avatar" id="initials">MR</span><div><b id="user">Maria Reyes</b><small id="rank">Owner</small></div></div>
      </aside>
      <main class="app-main">
        <header class="app-top">
          <h2 id="page-title">Overview</h2>
          <label class="search"><i class="ico ico-search"></i><input id="search" placeholder="Search staff or stock"></label>
          <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
        </header>
        <section class="app-page app-page--split" data-page="overview">
          <div class="app-col">
            <div class="tiles">
              <div class="tile"><small class="over">Sales today</small><b id="sales">$4,820</b><span>+8% on yesterday</span></div>
              <div class="tile"><small class="over">On shift</small><b id="staff">3</b><span>of 6 staff</span></div>
              <div class="tile is-loading"></div>
            </div>
            <div class="section-head"><h3>Stock running low</h3><button class="btn btn--primary btn--sm" id="new"><i class="ico ico-plus"></i>Order stock</button></div>
            <table class="table">
              <thead><tr><th>Item</th><th>In stock</th><th>Reorder at</th><th>Status</th></tr></thead>
              <tbody id="rows">
                <tr class="is-selected"><td>Coffee beans · dark roast</td><td>12 kg</td><td>10 kg</td><td><span class="pill pill--warn">Low</span></td></tr>
                <tr><td>Oat milk barista edition, one litre cartons</td><td>4</td><td>12</td><td><span class="pill pill--bad">Reorder</span></td></tr>
                <tr><td>Paper cups</td><td>640</td><td>200</td><td><span class="pill pill--ok">Fine</span></td></tr>
                <tr><td>Blueberry muffins</td><td>18</td><td>10</td><td><span class="pill pill--ok">Fine</span></td></tr>
              </tbody>
            </table>
          </div>
          <aside class="drawer" id="details">
            <small class="over over--accent">Supplier</small>
            <h3>Coffee beans · dark roast</h3>
            <div class="kv"><i class="ico ico-truck"></i><span>Next delivery</span><b>Friday</b></div>
            <div class="kv"><i class="ico ico-cash"></i><span>Price</span><b>$18 / kg</b></div>
            <div class="empty"><i class="ico ico-receipt"></i>No open orders</div>
            <p class="alert is-error"><i class="ico ico-warn"></i>The society account is short by $240.</p>
            <button class="btn btn--block" disabled><i class="ico ico-cart"></i>Order 20 kg</button>
          </aside>
        </section>
      </main>
    </div>
  </div>
</div>
```
<!-- /layout -->

<!-- layout: dock -->
Layout DOCK (`data-layout="dock"`): a tablet home screen: the pages in a dock along the bottom.

```html
<div class="screen" id="app" data-layout="dock" hidden>
  <div class="device">
    <div class="app">
      <aside class="app-side">
        <div class="app-brand"><span class="panel-ico"><i class="ico ico-users"></i></span><b>Families Crew</b></div>
        <nav class="nav" id="nav">
          <button class="nav-item is-active" data-page="home"><i class="ico ico-home"></i>Home</button>
          <button class="nav-item" data-page="members"><i class="ico ico-users"></i>Members</button>
          <button class="nav-item" data-page="turf"><i class="ico ico-map"></i>Turf</button>
          <button class="nav-item" data-page="bank"><i class="ico ico-wallet"></i>Bank<b>1</b></button>
          <button class="nav-item" data-page="chat"><i class="ico ico-send"></i>Chat</button>
        </nav>
        <div class="app-user"><span class="avatar" id="initials">BJ</span><div><b id="user">Big Jay</b><small id="rank">Leader</small></div></div>
      </aside>
      <main class="app-main">
        <header class="app-top">
          <h2 id="page-title">Home</h2>
          <label class="search"><i class="ico ico-search"></i><input id="search" placeholder="Search members"></label>
          <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
        </header>
        <section class="app-page app-page--split" data-page="home">
          <div class="app-col">
            <div class="tiles">
              <div class="tile"><small class="over">Reputation</small><b id="rep">1,240</b><span>Rank 3 of 8</span></div>
              <div class="tile"><small class="over">Turf held</small><b id="turf">4</b><span>Grove, Davis, Strawberry, Chamberlain</span></div>
              <div class="tile is-loading"></div>
            </div>
            <div class="section-head"><h3>Crew activity</h3><button class="btn btn--primary btn--sm" id="new"><i class="ico ico-plus"></i>New job</button></div>
            <table class="table">
              <thead><tr><th>What</th><th>Who</th><th>When</th><th>Result</th></tr></thead>
              <tbody id="rows">
                <tr class="is-selected"><td>Corner sale · Davis</td><td>Lil' Tee</td><td>14:02</td><td><span class="pill pill--ok">+$1,200</span></td></tr>
                <tr><td>Turf war · Chamberlain Hills against the Ballas</td><td>Big Jay</td><td>13:10</td><td><span class="pill pill--warn">Holding</span></td></tr>
                <tr><td>Stash run</td><td>Kay</td><td>12:45</td><td><span class="pill pill--ok">Done</span></td></tr>
                <tr><td>Police raid · Grove St</td><td>—</td><td>11:20</td><td><span class="pill pill--bad">Lost $800</span></td></tr>
              </tbody>
            </table>
          </div>
          <aside class="drawer" id="details">
            <small class="over over--accent">Turf</small>
            <h3>Chamberlain Hills</h3>
            <div class="meter" data-stat="health" style="--v:62"><i class="ico ico-flag"></i><span class="bar"></span><b>62%</b></div>
            <div class="kv"><i class="ico ico-users"></i><span>Members there</span><b>3</b></div>
            <div class="empty"><i class="ico ico-pin"></i>No spray spots claimed</div>
            <p class="alert is-error"><i class="ico ico-warn"></i>Only the leader can start a war.</p>
            <button class="btn btn--block" disabled><i class="ico ico-fire"></i>Start a war</button>
          </aside>
        </section>
      </main>
    </div>
  </div>
</div>
```
<!-- /layout -->

<!-- layout: window -->
Layout WINDOW (`data-layout="window"`): a desktop program: a title bar, the pages in a narrow pane.

```html
<div class="screen" id="app" data-layout="window" hidden>
  <div class="device device--laptop">
    <div class="app">
      <aside class="app-side">
        <div class="app-brand"><span class="panel-ico"><i class="ico ico-bolt"></i></span><b>Breach Toolkit</b></div>
        <nav class="nav" id="nav">
          <button class="nav-item is-active" data-page="targets"><i class="ico ico-pin"></i>Targets</button>
          <button class="nav-item" data-page="tools"><i class="ico ico-wrench"></i>Tools</button>
          <button class="nav-item" data-page="logs"><i class="ico ico-file"></i>Logs<b>4</b></button>
          <button class="nav-item" data-page="market"><i class="ico ico-cart"></i>Market</button>
        </nav>
        <div class="app-user"><span class="avatar" id="initials">0x</span><div><b id="user">ghost_0x41</b><small id="rank">Level 7</small></div></div>
      </aside>
      <main class="app-main">
        <header class="app-top">
          <h2 id="page-title">Targets</h2>
          <label class="search"><i class="ico ico-search"></i><input id="search" placeholder="Search an address"></label>
          <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
        </header>
        <section class="app-page app-page--split" data-page="targets">
          <div class="app-col">
            <div class="tiles">
              <div class="tile"><small class="over">Targets online</small><b id="online">9</b><span>3 unpatched</span></div>
              <div class="tile"><small class="over">Heat</small><b id="heat">42%</b><span>Police alert at 80%</span></div>
              <div class="tile is-loading"></div>
            </div>
            <div class="section-head"><h3>Open targets</h3><button class="btn btn--primary btn--sm" id="new"><i class="ico ico-plus"></i>New scan</button></div>
            <table class="table">
              <thead><tr><th>Address</th><th>Owner</th><th>Security</th><th>State</th></tr></thead>
              <tbody id="rows">
                <tr class="is-selected"><td>10.4.22.81 · Fleeca</td><td>Fleeca Bank</td><td>3 / 5</td><td><span class="pill pill--warn">Scanning</span></td></tr>
                <tr><td>10.4.31.7 · Maze Bank Arena ticket server</td><td>Maze Bank</td><td>5 / 5</td><td><span class="pill pill--bad">Firewall</span></td></tr>
                <tr><td>10.2.0.14 · Lifeinvader</td><td>Lifeinvader</td><td>2 / 5</td><td><span class="pill pill--ok">Open</span></td></tr>
                <tr><td>10.9.1.3 · Paleto ATM</td><td>Blaine Co.</td><td>1 / 5</td><td><span class="pill pill--ok">Open</span></td></tr>
              </tbody>
            </table>
          </div>
          <aside class="drawer" id="details">
            <small class="over over--accent">Target</small>
            <h3>Fleeca · 10.4.22.81</h3>
            <div class="progress" style="--v:64"><div class="progress-top"><span>Port scan</span><b>64%</b></div><span class="bar"></span></div>
            <div class="kv"><i class="ico ico-lock"></i><span>Firewall</span><b>Level 3</b></div>
            <div class="empty"><i class="ico ico-file"></i>No passwords found yet</div>
            <p class="alert is-error"><i class="ico ico-warn"></i>You need a USB drive to connect.</p>
            <button class="btn btn--block" disabled><i class="ico ico-bolt"></i>Breach</button>
          </aside>
        </section>
      </main>
    </div>
  </div>
</div>
```
<!-- /layout -->

<!-- layout: mdt -->
Layout MDT (`data-layout="mdt"`): a dense records screen: the pages a strip of keys under the status bar.

```html
<div class="screen" id="app" data-layout="mdt" hidden>
  <div class="device">
    <div class="app">
      <aside class="app-side">
        <div class="app-brand"><span class="panel-ico"><i class="ico ico-shield"></i></span><b>Mission Row MDT</b></div>
        <nav class="nav" id="nav">
          <button class="nav-item is-active" data-page="dispatch"><i class="ico ico-radio"></i>Dispatch<b>3</b></button>
          <button class="nav-item" data-page="people"><i class="ico ico-users"></i>People</button>
          <button class="nav-item" data-page="vehicles"><i class="ico ico-car"></i>Vehicles</button>
          <button class="nav-item" data-page="reports"><i class="ico ico-file"></i>Reports</button>
          <button class="nav-item" data-page="warrants"><i class="ico ico-warn"></i>Warrants</button>
          <button class="nav-item" data-page="bolos"><i class="ico ico-eye"></i>BOLOs</button>
        </nav>
        <div class="app-user"><span class="avatar" id="initials">JD</span><div><b id="user">J. Doe</b><small id="rank">Sgt · 214 · 1-ADAM-12</small></div></div>
      </aside>
      <main class="app-main">
        <header class="app-top">
          <h2 id="page-title">Dispatch</h2>
          <label class="search"><i class="ico ico-search"></i><input id="search" placeholder="Name, plate or case number"></label>
          <button class="btn-x" id="close" aria-label="Close"><i class="ico ico-x"></i></button>
        </header>
        <section class="app-page app-page--split" data-page="dispatch">
          <div class="app-col">
            <div class="tiles">
              <div class="tile"><small class="over">Active calls</small><b id="calls">5</b><span>2 unassigned</span></div>
              <div class="tile"><small class="over">Units free</small><b id="units">4</b><span>of 12</span></div>
              <div class="tile"><small class="over">Avg response</small><b id="wait">3:40</b><span>minutes</span></div>
              <div class="tile is-loading"></div>
            </div>
            <div class="section-head"><h3>Active calls</h3><button class="btn btn--primary btn--sm" id="new"><i class="ico ico-plus"></i>New call</button></div>
            <table class="table">
              <thead><tr><th>Code</th><th>Call</th><th>Place</th><th>Units</th><th>State</th></tr></thead>
              <tbody id="rows">
                <tr class="is-selected"><td>10-90</td><td>Robbery in progress</td><td>Fleeca · Legion Sq.</td><td>2</td><td><span class="pill pill--bad">Priority</span></td></tr>
                <tr><td>10-50</td><td>Vehicle collision with injuries on the Great Ocean Highway</td><td>Route 1</td><td>1</td><td><span class="pill pill--warn">En route</span></td></tr>
                <tr><td>10-31</td><td>Suspicious person</td><td>Vinewood Hills</td><td>0</td><td><span class="pill pill--warn">Pending</span></td></tr>
                <tr><td>10-16</td><td>Domestic disturbance</td><td>Mirror Park</td><td>1</td><td><span class="pill pill--ok">On scene</span></td></tr>
              </tbody>
            </table>
          </div>
          <aside class="drawer" id="details">
            <small class="over over--accent">Call 10-90 · 14:02</small>
            <h3>Robbery in progress</h3>
            <div class="kv"><i class="ico ico-pin"></i><span>Place</span><b>Fleeca · Legion Sq.</b></div>
            <div class="kv"><i class="ico ico-users"></i><span>Units</span><b>1-ADAM-12, 2-LINCOLN-4</b></div>
            <p class="note">Two armed suspects, black Kuruma, plate unknown.</p>
            <div class="empty"><i class="ico ico-camera"></i>No camera footage</div>
            <p class="alert is-error"><i class="ico ico-warn"></i>You are already on a call.</p>
            <button class="btn btn--block" disabled><i class="ico ico-radio"></i>Attach to call</button>
          </aside>
        </section>
      </main>
    </div>
  </div>
</div>
```
<!-- /layout -->

- The app starts with `hidden` on `.screen`; the open message removes it,
  close and Escape add `.is-closing`, then `hidden` 220 ms later. A
  `.nav-item` click sets `.is-active` on it and un-hides the `.app-page`
  with the same `data-page`; a count beside an entry is a `<b>` in it.
- A page is `<section class="app-page">` (one column) or `<section
  class="app-page app-page--split">` holding an `.app-col` and a `.drawer`
  for the selected record. Rows, tiles and the drawer are filled in JS with
  `textContent`; nothing a player typed is ever inserted as HTML.
- `<div class="device device--laptop">` squares the frame for a laptop or a
  desk computer.
- States: `.is-active` (nav entry, tab), `.is-selected` (table row, list
  row), `.is-loading` (a tile or row waiting for data), `disabled` on a
  button, `.empty` for nothing to show, `.alert.is-error` for a failed
  action, `.field.is-error` for a wrong value.

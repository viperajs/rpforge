### Base: APP (a tablet, laptop or MDT with several pages — dispatch, boss tablet, admin panel, job computer)

Copy this markup, keep the class names, delete what this resource does not
need and repeat the rest. An app is `.screen` > `.device` > `.app` with a
sidebar (`.app-side`) and a main column (`.app-top` + one `.app-page` per
page, all but the open one `hidden`). Inside a page use the PANEL parts too:
`.btn`, `.tabs`, `.list`/`.row`, `.grid`/`.item`, `.form`/`.field`, `.pill`.

```html
<div class="screen" id="app" hidden>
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
        <div class="app-user"><span class="avatar" id="initials">JD</span><div><b id="officer">John Doe</b><small id="rank">Sergeant · 214</small></div></div>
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
              <div class="tile"><small class="over">Active warrants</small><b id="warrants">4</b><span>1 marked dangerous</span></div>
            </div>
            <div class="section-head"><h3>Recent reports</h3><button class="btn btn--primary btn--sm" id="new"><i class="ico ico-plus"></i>New report</button></div>
            <table class="table">
              <thead><tr><th>Report</th><th>Officer</th><th>Filed</th><th>Status</th></tr></thead>
              <tbody id="reports">
                <tr class="is-selected"><td>Armed robbery · Fleeca</td><td>J. Doe</td><td>14:02</td><td><span class="pill pill--warn">Open</span></td></tr>
                <tr><td>Traffic stop · Route 68</td><td>M. Reyes</td><td>13:40</td><td><span class="pill pill--ok">Closed</span></td></tr>
                <tr><td>Stolen vehicle · Sultan RS</td><td>A. Kim</td><td>12:15</td><td><span class="pill pill--warn">Open</span></td></tr>
                <tr><td>Assault · Vespucci Beach</td><td>J. Doe</td><td>11:58</td><td><span class="pill pill--bad">Warrant</span></td></tr>
                <tr><td>Noise complaint · Mirror Park</td><td>S. Novak</td><td>10:21</td><td><span class="pill pill--ok">Closed</span></td></tr>
              </tbody>
            </table>
          </div>
          <aside class="drawer" id="details">
            <small class="over over--accent">Report 1042</small>
            <h3>Armed robbery · Fleeca</h3>
            <div class="kv"><i class="ico ico-user"></i><span>Officer</span><b>J. Doe</b></div>
            <div class="kv"><i class="ico ico-pin"></i><span>Place</span><b>Legion Sq.</b></div>
            <div class="kv"><i class="ico ico-clock"></i><span>Filed</span><b>14:02</b></div>
            <p class="note">Two suspects left in a black Kuruma heading north. One hostage released unharmed.</p>
            <div class="grow"></div>
            <button class="btn btn--block"><i class="ico ico-edit"></i>Edit report</button>
          </aside>
        </section>
      </main>
    </div>
  </div>
</div>
```

- The app starts with `hidden` on `.screen`; the open message removes it,
  close and Escape put it back. A `.nav-item` click sets `.is-active` on it
  and un-hides the `.app-page` with the same `data-page`.
- A page is `<section class="app-page">` (one column) or `<section
  class="app-page app-page--split">` holding an `.app-col` and a `.drawer`
  for the selected record. Rows, tiles and the drawer are filled in JS with
  `textContent`; nothing a player typed is ever inserted as HTML.
- `<div class="device device--laptop">` squares the frame for a laptop or a
  desk computer. A count beside a nav entry is a `<b>` inside it.
- States are classes: `.is-active` (nav entry, tab), `.is-selected` (table
  row, list row), `disabled` on a button.

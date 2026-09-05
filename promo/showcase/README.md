# rpf_mdt — "actually running"

A showcase of one generated resource (`generated/rpf_mdt`) doing real work,
rather than a tour of the web UI that produced it.

| File | |
|---|---|
| `../rpforge-mdt-real.mp4` | 1920x1080, 52.5s — the finished video |
| `../covers/mdt-real.png` | end-card still |
| `nui-capture.mp4` | 24s of the resource's own NUI being driven for real |

Silent, like the rest of `promo/` — add music on upload (`../HOW-TO-ADD-SOUND.md`).

## What is real, and what is not

This is the whole point of the video, so it is also the last card in it.

**Real**

- `server.lua` and `config.lua` are loaded **unmodified** and executed on Lua 5.4
  (the version `fxmanifest.lua` declares with `lua54 'yes'`).
- The NUI is the resource's own `html/index.html`, `style.css` and `script.js`,
  loaded off disk and driven by real clicks and keystrokes in Chromium.
- The database is MariaDB 10.11, with the schema created by the resource's own
  generated `sql/install.sql`.
- Every gate, every validation message and every row on screen is produced by
  the generated code. The rank gate, the trim-and-upper-case on the plate, the
  100-char title cap, the `AND status = 'active'` double-serve guard — all of it
  is the resource deciding, not the harness.

**Not real**

- `qb-core`, `ox_lib` and `oxmysql` are stubbed in `mdt_env.lua`. They are third-party
  resources, not ours to ship. The stubs provide their API surface and nothing else.
- The NUI → client Lua → server Lua hop is replaced by HTTP. In FiveM, CEF routes
  `https://<resource>/<endpoint>` to the client; here `nui_backend.py` routes it to
  the same server callback `client.lua` would have called.
- **No FiveM server is running.** FXServer boots and scans resources, then stops at
  `svadhesive`: it will not start any resource without a Cfx licence key, which is
  free but tied to an account. With a key in `server.cfg` the same resource can be
  `ensure`d for real.
- **No game world.** Nothing here is gameplay footage and the video says so.

## Pieces

| File | Role |
|---|---|
| `mdt_env.lua` | Loads the generated resource; the only place anything is stubbed |
| `run_mdt.lua` | Drives the callbacks through the interesting cases, prints the transcript |
| `nui_bridge.lua` | One NUI endpoint → one server callback → JSON (mirrors `client.lua`) |
| `nui_backend.py` | HTTP front for the bridge, so the NUI's real `fetch` has somewhere to land |
| `capture_nui.mjs` | Drives the NUI in Chromium and records it |
| `scene.html` / `render.mjs` | The finished video, rendered deterministically |
| `seed.sql` | Demo rows only — the schema is the resource's own `install.sql` |

## Rebuilding

```bash
# 1 · a real database with the resource's own schema
mariadb-install-db --user=root --datadir=/tmp/mdt/data --auth-root-authentication-method=normal
mariadbd --datadir=/tmp/mdt/data --port=3307 --user=root &
mariadb -P 3307 -u root -e "CREATE DATABASE rpforge_mdt;
  CREATE USER 'mdt'@'127.0.0.1' IDENTIFIED BY 'mdt'; GRANT ALL ON rpforge_mdt.* TO 'mdt'@'127.0.0.1';"
mariadb -h 127.0.0.1 -P 3307 -u mdt -pmdt rpforge_mdt < generated/rpf_mdt/sql/install.sql
mariadb -h 127.0.0.1 -P 3307 -u mdt -pmdt rpforge_mdt < promo/showcase/seed.sql

# 2 · the transcript (needs lua5.4 + lua-sql-mysql)
RPFORGE_ROOT=. lua5.4 promo/showcase/run_mdt.lua

# 3 · the NUI capture
python3 promo/showcase/nui_backend.py 8799 &
node promo/showcase/capture_nui.mjs

# 4 · the video
node promo/showcase/render.mjs
```

To refresh the on-screen transcript after changing `run_mdt.lua`, re-run step 2
into `transcript.ansi` and regenerate `transcript.json` (the converter lives in
the commit that added this directory).

## Two things that will bite you

- **Playwright's Chromium has no H.264 decoder.** `nui-capture.mp4` cannot be played
  by the scene; `render.mjs` transcodes it to `nui-capture.webm` (VP9, gitignored)
  and the page consumes that.
- **The renderer's static server must answer range requests.** Chromium will not seek
  a `<video>` without them, and seeking is exactly how each frame parks the capture.

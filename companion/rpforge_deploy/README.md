# rpforge_deploy

A **server-side FiveM companion resource** that pulls scripts generated in
[RP Forge](../../README.md) onto your server. Pair it once, then click
**Deploy to Server** on any generation in the RP Forge web UI — the companion
downloads and writes the files for you, which skips the download/unzip/upload
steps you'd otherwise do by hand. **It cannot start the resource for you** (see
"Why deploys aren't fully automatic" below) — the last step, moving one folder
and running `ensure`, is still manual.

There is **no client code**. It only talks to the RP Forge API, writes files
into its own resource folder, and (once you've done the manual step) the
`ensure` command starts your new resource — you run that part.

## Install

1. In the RP Forge web UI → **Dashboard → Paired Servers → Download Companion**.
   This downloads a zip with your RP Forge backend's URL already baked into
   `config.lua` — no editing required.
2. Unzip it into your server's `resources/` directory (you should end up with
   `resources/rpforge_deploy/`).
3. Add to `server.cfg`:

   ```cfg
   ensure rpforge_deploy
   ```

   (Only add `set rpforge_api_url "..."` if you built this from source instead
   of downloading it, or need to point at a different backend.)

4. Start the server and pair it (below). Pairing caches the deploy token in
   `.rpforge_token` inside this resource, which is all it needs. To keep it in
   `server.cfg` instead, copy that file's one line into
   `set rpforge_deploy_token "..."` and delete the file. The token is never
   printed to the console: treat it like a password.

## Why deploys aren't fully automatic

FiveM's server-side sandbox blocks a resource from writing into another
resource's folder unless that target is explicitly granted via
`add_filesystem_permission rpforge_deploy write <slug>` — and that command is
**only accepted while the server is starting up** (in `server.cfg`), not at
runtime. So the companion can't self-grant write access to a brand-new,
dynamically-named resource per deployment, and there's no wildcard form of the
permission to grant it in advance either.

The obvious workaround — write the new resource *nested inside*
`rpforge_deploy`'s own folder and let FXServer discover it there — doesn't work:
FXServer's resource scanner stops at the first `fxmanifest.lua` it finds in a
directory and never looks deeper inside it for more manifests. A resource
cannot contain another resource.

So the companion writes every deployment into its **own** folder, at
`resources/rpforge_deploy/deployed/<slug>/` — a location `SaveResourceFile`
always permits, with no `server.cfg` edit, no restart, and no per-slug config.
The tradeoff: those files aren't live yet. Deploys land in the `action_required`
state, and the deploy status tells you the one command left to run:

```
resources/rpforge_deploy/deployed/<slug>/  →  move to  →  resources/<slug>/
ensure <slug>
```

This still replaces the manual download → unzip → upload steps; only the final
move + `ensure` is left to you.

## Pairing

1. In the RP Forge web UI → **Settings → Paired servers → Pair new server**. You
   get a one-time code (valid 10 minutes).
2. In your **server console**, run:

   ```
   rpforge_pair ABCD-2345
   ```

3. The companion exchanges the code for a long-lived **deploy token** and caches it
   locally (in the gitignored `.rpforge_token`). It says where the token is and how
   to move it to `server.cfg`; it never prints the token itself, because a server
   console is shown live and kept in logs.

Your server now appears under Paired servers with a last-seen indicator.

## Commands (console only)

| Command | Description |
| --- | --- |
| `rpforge_pair <code>` | First-time pairing with a code from the web UI. |
| `rpforge_deploy` | Check for pending deployments immediately (don't wait for the poll). |

## Deploying

After a generation, click **Deploy to Server**, pick the target server, and the
companion (on its next poll, ≤ the poll interval) writes the files. Watch the
web UI for `queued → installing → action_required` — the last status shows the
exact folder to move and the `ensure <slug>` command to run. (`failed` means the
companion never got as far as writing anything, e.g. a rejected file or a
network error — check the reported error.)

## Security model

Every payload from the API is treated as hostile:

- Files are only ever written via `SaveResourceFile(RES, 'deployed/<slug>/...', ...)`
  — always into the companion's **own** resource folder, where `<slug>` is
  validated to `[a-z0-9_-]` (a single path segment — no separators, no `..`) —
  never via raw filesystem paths (`io`/`os.execute` are unavailable server-side
  and unused here). Because every write stays inside the companion's own
  folder, a deployment can never touch or overwrite an unrelated resource.
- Filenames are rejected if they contain `..`, are absolute, use backslashes or a
  drive/colon, or have a non-whitelisted extension. Allowed: `.lua .html .css .js
  .json .md .sql .cfg`.
- Any single file over **1 MB**, or a deployment over **10 MB** total, is refused.
- `installed_manifest.json` tracks every slug this companion has staged, purely
  for logging/history — re-deploying the same slug just overwrites its own prior
  copy under `deployed/<slug>/`.
- The deploy token lives in a convar or the gitignored cache file — never in a
  committed file.
- **SQL is never executed.** `.sql` files are written to disk and the console/log
  tells you to import `schema.sql` manually. The companion never touches a
  database.
- Every deployment is logged to `deploy_log.txt` (what was written, when, from
  which deployment/generation id).
- `fxmanifest.lua` lists `server_scripts` explicitly (`config.lua`, `server.lua`)
  rather than a glob — a wildcard that picked up `deployed/**/*.lua` would
  execute arbitrary generated scripts inside the companion's own security
  context.

## Revoking

Revoke a server from the web UI (**Settings → Paired servers → Revoke**). The
deploy token stops working on the companion's very next request. To fully
disconnect, also remove `set rpforge_deploy_token` and delete `.rpforge_token`.

## Runtime files (gitignored)

`.rpforge_token`, `.rpforge_server_id`, `installed_manifest.json`,
`deploy_log.txt`, `deployed/` — all generated at runtime, never committed.

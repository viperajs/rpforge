# rpforge_deploy

A **server-side FiveM companion resource** that installs scripts generated in
[RP Forge](../../README.md) directly into your server. Pair it once, then click
**Deploy to Server** on any generation in the RP Forge web UI — the files land in
`resources/`, get `refresh`ed and `ensure`d, and the UI shows the result.

There is **no client code**. It only talks to the RP Forge API, writes resource
files, and runs `refresh`/`ensure`.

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

4. Start the server and pair it (below). Once paired, add the printed
   `set rpforge_deploy_token "..."` line to `server.cfg` for production.

## Pairing

1. In the RP Forge web UI → **Settings → Paired servers → Pair new server**. You
   get a one-time code (valid 10 minutes).
2. In your **server console**, run:

   ```
   rpforge_pair ABCD-2345
   ```

3. The companion exchanges the code for a long-lived **deploy token**, caches it
   locally (in the gitignored `.rpforge_token`), and prints the `server.cfg` line.

Your server now appears under Paired servers with a last-seen indicator.

## Commands (console only)

| Command | Description |
| --- | --- |
| `rpforge_pair <code>` | First-time pairing with a code from the web UI. |
| `rpforge_deploy` | Check for pending deployments immediately (don't wait for the poll). |

## Deploying

After a generation, click **Deploy to Server**, pick the target server, and the
companion (on its next poll, ≤ the poll interval) writes the files and starts the
resource. Watch the web UI for `queued → installing → installed` (or `failed`
with the exact error).

## Security model

Every payload from the API is treated as hostile:

- Files are only ever written under `resources/<slug>/`, where `<slug>` is
  validated to `[a-z0-9_-]` (a single path segment — no separators, no `..`).
- Filenames are rejected if they contain `..`, are absolute, use backslashes or a
  drive/colon, or have a non-whitelisted extension. Allowed: `.lua .html .css .js
  .json .md .sql .cfg`.
- Any single file over **1 MB**, or a deployment over **10 MB** total, is refused.
- A resource folder this companion **did not create** is never overwritten — it
  keeps an `installed_manifest.json` and refuses (reporting a conflict) if the
  target exists and isn't in it.
- The deploy token lives in a convar or the gitignored cache file — never in a
  committed file.
- **SQL is never executed.** `.sql` files are written to disk and the console/log
  tells you to import `schema.sql` manually. The companion never touches a
  database.
- Every deployment is logged to `deploy_log.txt` (what was written, when, from
  which deployment/generation id).

## Revoking

Revoke a server from the web UI (**Settings → Paired servers → Revoke**). The
deploy token stops working on the companion's very next request. To fully
disconnect, also remove `set rpforge_deploy_token` and delete `.rpforge_token`.

## Runtime files (gitignored)

`.rpforge_token`, `.rpforge_server_id`, `installed_manifest.json`,
`deploy_log.txt` — all generated at runtime, never committed.

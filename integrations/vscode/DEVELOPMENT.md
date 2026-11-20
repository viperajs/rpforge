# Working on the extension

Not part of the published package (`.vscodeignore` keeps only `dist/extension.js`, the icon, `package.json`, the README, the changelog and the license).

## Build and test

From `integrations/` (an npm workspace with `checker-client` and `mcp`):

```bash
npm ci
npm run typecheck              # every workspace, this one included
npm run test:unit -w vscode    # node --test: line mapping, status words, notice, notification text, copy
npm run test:smoke -w vscode   # the development build in VS Code 1.90 against a mocked API
npm run test:installed -w vscode   # packages the .vsix, installs it with code --install-extension, same scenario
```

The editor tests download VS Code into `vscode/.vscode-test/` the first time (about 130 MB). `VSCODE_TEST_VERSION=stable` runs them on the newest release instead of 1.90, the lowest version `engines.vscode` allows. To run the installed test in another VS Code-based editor, point `RPFORGE_EDITOR` at its executable and `RPFORGE_EDITOR_CLI` at its command-line tool, e.g. on macOS `…/Contents/MacOS/<App>` and `…/Contents/Resources/app/bin/<cli>`; it installs into a throwaway profile and never touches your own.

From a shell that an editor's extension host started (an assistant's terminal, for one), unset `ELECTRON_RUN_AS_NODE` first — `env -u ELECTRON_RUN_AS_NODE npm run test:smoke -w vscode`. With it set, the downloaded editor starts as plain Node.js and the run ends with `Cannot find module '…/workspace'`.

Every notification's text goes through `plainText` (`src/notify.ts`): the editor turns `[label](command:…)` in a notification into a link that runs the command, and the messages carry file names. `test/unit/notify.test.ts` fails on a `show*Message` call that does not, and the smoke test reads the three messages a hostile file name reaches (the installed test cannot: an installed extension has a `vscode` object of its own).

Against a real checker on this machine (a backend started from this repo, `uvicorn main:app --port 8000`):

```bash
RPFORGE_LIVE_API_URL=http://127.0.0.1:8000 npm run test:live -w vscode
```

To try it by hand, install the package: `npm run package -w vscode`, then `code --install-extension vscode/rpforge-script-checker-<version>.vsix`.

## Publish (by hand, never from CI)

Before the first release:

1. The checker API (`/api/v1`) is live where `rpforge.apiUrl` points (`https://rpforge.onrender.com`).
2. `media/icon.png` is the final icon (a PNG, at least 128 × 128), and the README's GIF placeholder is replaced by an image at an `https://` address — the Marketplace does not show images from a private repository, and it links `repository` from the listing.

VS Code Marketplace, once:

1. Sign in to <https://dev.azure.com> with a Microsoft account and create an organization (any name).
2. In it, User settings → Personal access tokens → New token: Organization **All accessible organizations**, Scopes **Custom defined → Marketplace → Manage**. Copy the token.
3. Create the publisher at <https://marketplace.visualstudio.com/manage/createpublisher> with the ID **`rpforge`** (it must equal `publisher` in `package.json`; if the ID is taken, change `package.json`, `test/unit/copy.test.ts` and the docs to the one you get) and the name **RPForge**.
4. Optional: in the publisher's settings, add rpforge.co as its domain (a DNS TXT record), so the listing shows it.

Open VSX, once:

1. Sign in at <https://open-vsx.org> with GitHub.
2. Create an Eclipse account at <https://accounts.eclipse.org> with the same GitHub username, then on your open-vsx.org profile log in with Eclipse and sign the Publisher Agreement.
3. Create an access token at <https://open-vsx.org/user-settings/tokens>.
4. Create the namespace: `OVSX_PAT=<token> npx ovsx create-namespace rpforge` (from `integrations/vscode`).
5. Optional: ask for the namespace to be marked as yours with the "Claim namespace ownership" issue template at <https://github.com/EclipseFdn/open-vsx.org/issues>.

Each release:

```bash
cd integrations && npm ci && cd vscode
# version in package.json, an entry in CHANGELOG.md
npm run package                                   # rpforge-script-checker-<version>.vsix
code --install-extension rpforge-script-checker-<version>.vsix   # try it
VSCE_PAT=<marketplace token> npm run publish:vsce
OVSX_PAT=<open vsx token> npm run publish:ovsx
```

The tokens are read only from those environment variables; never put one in a file in the repository.

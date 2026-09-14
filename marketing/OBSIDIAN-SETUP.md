---
tags: [setup]
summary: How this vault syncs between Obsidian and the overnight sessions.
updated: 2026-09-14
---

# Obsidian setup

This vault is a git repository. You edit in Obsidian; the overnight sessions
commit into the same repo. Git is what makes it two-way — and it's not
optional, because the session container is wiped between runs, so anything not
pushed is gone.

## One-time setup

**1. Clone it**

```bash
git clone https://github.com/viperajs/rpforge-marketing.git
```

Put it wherever you keep vaults.

**2. Open it in Obsidian**

Obsidian → *Open folder as vault* → pick the cloned folder.

Or, to keep it inside an existing vault, clone it into a subfolder of that
vault instead. Both work; a standalone vault is cleaner.

**3. Install the Obsidian Git plugin**

Settings → Community plugins → Browse → **Obsidian Git** → Install → Enable.

**4. Configure it**

In the plugin's settings:

| Setting | Suggested | Why |
|---|---|---|
| Auto pull interval | `10` minutes | Picks up overnight work without you thinking about it |
| Pull on startup | on | Opening Obsidian gets you the latest |
| Auto commit-and-sync interval | `10` minutes | Your edits get pushed back so the next session sees them |
| Commit message | leave default | Fine as is |

That's the whole setup. From then on you open Obsidian and the work is there.

## How the two sides avoid fighting

Sessions commit and push at the end of each shift. The plugin pulls on an
interval. If you happen to edit the same file at the same moment a session
does, git will flag a conflict in the plugin's sidebar and you resolve it like
any other — it's rare, because the sessions run overnight while you're asleep.

**If you make a decision in a note, just write it there.** The next session
reads [[LOG]] and [[BACKLOG]] first, so a line you add is a line it acts on.

## Using it as an Obsidian vault, not just a folder

- **Graph view** works — every note links from [[HOME]].
- **Tags** are in each note's frontmatter: `#playbook`, `#research`,
  `#content`, `#audit`. The tag pane gives you a quick filter.
- **Properties** — each note has a `summary` line, so hovering a link shows
  what it is.
- **Search** across the vault is the fastest way to find a claim before you
  reuse it.

## What is not in this vault

The **video and image assets** stay in the product repo, under `promo/` —
they're binaries, and git-syncing 20+ mp4 files into a notes vault would make
Obsidian slow and your clone large. [[youtube-updated]] refers to them by
filename.

## If the sync ever breaks

Everything is in git history. `git log` in the vault folder shows every
session's work. Nothing here is only in one place.

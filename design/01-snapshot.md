# 01 — Snapshot

Status: approach, for the owner's review · Covers: architecture section 2, "Snapshot" · No code in this document

## What it does

Snapshot gives the rest of codebreeze the files of one commit: which files there are, their sizes, and the text of any of them. It reads them straight from git's own store, so the working copy (its uncommitted changes, its checked-out branch) never matters and is never touched. Every map is pinned to a commit, and this is where the pinning happens.

It also says which commit it is: the full id for links, and the commit's date for the page's header.

## How it will be built

- **A snapshot is opened for a repository folder and a commit** (an id, a branch or a tag). It resolves that to the commit's full id once, so everything after it refers to one fixed commit even if the branch moves meanwhile.
- **Listing:** one `git ls-tree` call over the whole commit gives every file's path and size. The list is kept in memory, sorted by path, so every run lists files in the same order.
- **Reading:** one long-running `git cat-file --batch` process answers requests for file contents one at a time. Only the files a parser asks for are read; nothing is extracted to disk, so there are no temporary folders to clean up. The process ends when the snapshot is closed.
- **What it lists:** regular files only. Submodules (another repository pinned inside this one) and symbolic links are left out. A submodule is that other repository's business, as `kiosk_app`'s simulator submodule is.
- **Text:** files are decoded as UTF-8. A file that isn't valid UTF-8 is reported as not text, and the caller skips it.
- **State:** one snapshot owns its commit id, its file list and its git process. Nothing is shared between snapshots, so a PR run can hold the base, the head and `main` open together.
- **Libraries:** none beyond Python's standard library and the `git` command.

## Failure cases

Snapshot doesn't touch money or security, so it fails simply and clearly. Each failure is a fixed reason (an enum), with the detail for the log:

- **Not a git repository:** the folder named isn't one.
- **Commit not found:** the id, branch or tag isn't in this clone. This is the common one, because agent sessions clone with little history. The message names the commit, and getting it is left to the caller (see question 2).
- **Git missing:** checked once when a snapshot is opened.
- **A file that isn't text:** not an error; it is reported as not text and skipped.
- **The git process dies mid-read:** the snapshot is unusable and says so; the run fails rather than drawing a map with files missing.

## Assumptions

- `git` 2.0 or newer is on the path; both commands used are much older. The dev container has 2.43.
- The repository is a local clone, and the commits a run needs are present in it.
- Only regular files matter. Submodules and symbolic links are never drawn.
- Source files are UTF-8.
- Files are listed whatever their size; skipping large or generated files is the configuration's job, not this module's.

## What it reuses

Nothing: the skeleton's `snapshot.py` is empty, and no other module exists yet. The prototype extracted each commit with `git archive` into a temporary folder. This design reads from git directly instead, so nothing is written to disk and only the files that are parsed are read.

## Why this is the simplest design

Two git commands do all of it, with no copies on disk and nothing to clean up. Extracting the whole commit to disk (as the prototype did) is no simpler, and reads every file, including images and other non-code files.

## Suggestions and alternatives

- **`git archive` into a temporary folder,** as the prototype did: one command, but it writes the whole commit to disk, reads every file and must be cleaned up afterwards.
- **`git worktree`:** a real checkout of the commit. It's heavier still and leaves state in the repository to undo.

## Open questions

1. **Nothing in the architecture runs the engine.** The module map has no part that takes the command line and calls the modules in order: open snapshots, parse, build, write the output. I'd add a small **Run** module (the `codebreeze` command) to the architecture's module map. Should that be its own small PR to the architecture doc first, or a line in this PR's "Spec changes needed"?
2. **Who fetches missing commits.** I'd have Run fetch what a run needs (the commit, and for a PR its head and enough history to find where it left `main`), with a bounded depth, before any snapshot opens. Snapshot itself never touches the network.

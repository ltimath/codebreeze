---
name: codebreeze
description: Draw a code map of a repository, or of a pull request laid over it, with codebreeze, and publish it as a page. Use when the user asks for a code map, a map of a PR ("map PR 274"), or a top-down view of how a code base is organised (modules, their architecture, dependencies, every type and function linked to its line).
---

# codebreeze

codebreeze draws a commit's modules, their dependencies and every public name, linked to their lines on GitHub. With `--pr N` it lays each PR's changes over the map, with a summary and next / previous change. Run it when asked; nothing here runs on its own.

## 1. Install

Python 3.11 or newer; `gh` (signed in) for PRs.

```
pip install "git+https://github.com/ltimath/codebreeze"
```

## 2. The implied layer: the architecture from the project's docs

Without it, the map shows folders and code comments only. With it, each track gets its architecture in prose and named layers, and each module a name, a description, what it owns, what it must never do, and where it is specified. Draft it from the docs; never invent what they don't say.

1. **Reuse the last one if the docs haven't changed.** If this repository already has a published map (a page titled `<owner>/<repo> code map`), read the files under `implied/` from it, including `implied/sources.txt`. That file lists each doc used and its blob id. If every blob id still matches (`git rev-parse <commit>:<path>`), reuse the folder as it is and go to step 3.
2. **Otherwise, draft it:**
   - Run once without a layer (step 3, no `--implied`), and take the module ids from `data.json` (`modules[].id`).
   - Read the project's `CLAUDE.md`, `README.md` and architecture and design docs.
   - Write a folder:
     - `config.toml`, only if the docs describe modules that aren't one folder each:
       ```toml
       [[module]]
       id = "server/api/promptpay"
       files = ["server/packages/api/src/promptpay*.ts"]   # * within a folder, ** across folders
       ```
     - one Markdown file per track:
       ```
       # Track: <track id, the top-level folder>
       Name: Machine
       Columns: Screens | Orchestration | Drivers and storage | Pure rules

       How the track is built, in a few sentences, from the docs.

       ## Module: <module id>
       Label: Sale controller
       Column: Orchestration
       Owns: What it owns, from the docs
       Never: What it must never do, from the docs
       See: design/11-sale-controller.md; build spec 3

       What the module does, from the docs.
       ```
     - `sources.txt`, one line per doc read: `<path> <blob id>`.
   - Fields are the `Key: value` lines right under a heading, ended by a blank line. Leave out any field the docs don't support. A Mermaid diagram in an `*architecture*.md` is drawn automatically.

## 3. Run

```
codebreeze --repo <repo> --out <out> --implied <layer folder> [--pr N ...]
```

- With no `--ref`, it draws the remote's default branch. It fetches whatever the clone lacks, so a shallow clone is enough.
- **Warnings** name what the layer states that the map lacks (a module id, a column). Fix the layer and run again.

## 4. Publish

Publish every file in `<out>` (`index.html`, `data.json`, `pr-*.json`, `implied/*`) as one page.
- **If the repository already has a page,** republish to it.
- **Otherwise,** create one titled `<owner>/<repo> code map`.

Give the user the link: `#p<N>` opens a PR's summary, and `#t-<track>` a track. The page reads its data with `fetch`, so it needs a web server; locally, `python -m http.server -d <out>`.

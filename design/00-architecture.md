# 00 — Architecture

Status: draft for the owner's review · Covers: the whole tool · No code in this document

`codebreeze` draws a code base as a map of modules, their dependencies and their public names, each linked to its line on GitHub. On a pull request, it marks what the PR changes on that same full map. It is a review aid: the reviewer runs it when a PR is ready for the owner's review, not on every push.

It must drop into a new project with little effort. With no configuration it still draws a useful map; each project then adds as much description as it wants.

---

## 1. The tool in one page

A run takes a repository, one commit (normally `main`) and any number of PRs. It writes a static site: one page and its data files. Everything on the map is read from that commit, so the map is pinned to a commit. Moving to a newer commit gives a newer map; nothing needs to be kept in step by hand.

What it knows about a project comes in three layers. A later layer overrides an earlier one, field by field:

1. **Default:** worked out from the code alone: folders, imports, file comments, READMEs. Always there.
1. **Implied:** drawn from the project's own docs (`CLAUDE.md`, an architecture doc, design docs) by an agent that reads them. Examples: the tracks and their folders, the job of each module, link patterns such as `design/NN-*.md`.
2. **Explicit:** written by people in the project's `codebreeze/` folder. Always wins.

The page shows where each description came from (code, docs or stated), so a reviewer knows how far to trust it.

Three rules:

- **The engine is deterministic.** The same commit and the same configuration always give the same map. The only judgement is in the implied layer. That layer is produced by an agent, stored, and reused for as long as the docs it came from are unchanged.
- **The engine knows nothing about any one project.** Everything specific to a project lives in that project's `codebreeze/` folder. The engine's repo is public, so it holds no project's descriptions.
- **Languages are plug-ins.** Adding a language means adding one parser and nothing else. Parsers use tree-sitter, so a new language is a grammar plus a list of what to extract.

```
 repo @ commit ──► snapshot ──► language parsers ──► files, names, imports
                                                         │
          defaults ─┐                                    ▼
 docs ─► implied ───┼─► configuration ─────────► module builder ──► modules, dependencies
     codebreeze/ ──────┘   (with provenance)                │
                                                         ▼
 PR head + merge base ──────────────────────────► change set ──► checks ──► site
```

---

## 2. Module map

| Module | Job | Owns | Must never |
|---|---|---|---|
| **Run** | The `codebreeze` command, which the agent skill calls. It takes the repository, the commit, any PR numbers, the output folder and the publishing destination. It fetches what the run needs that the clone lacks (the commit, each PR's head, and enough history to find where each PR left `main`, with a bounded depth), then calls the other modules in order and reports what went wrong in plain words. | The order of the steps; fetching | Hold a rule of its own: each step is one call to the module that owns it |
| **Snapshot** | Gives the rest of the tool the files of one commit, read from git without touching the working copy. | The open commit and its file list | Read the working copy; touch the network; depend on a host (GitHub or another) |
| **Language parsers** | One per language. Turns one file into its facts: its opening comment, its public names (kind, name, owner, line, signature, first sentence of the doc comment), its imports, and every place it uses a name (the line, and the declaration the use sits in). Says how an import becomes a file or package, how a used name becomes the declaration it names, and which files are tests by default. Built on tree-sitter; Kotlin and TypeScript first. | Each language's rules | Know about modules, tracks or projects; read other files than the one given, except to resolve imports |
| **Configuration** | Merges the three layers into one configuration, recording for each value which layer it came from. Checks the explicit layer's files and reports mistakes by file and line. | The layer order; the file formats | Run an agent; change the project's files |
| **Defaults** | Works out the default layer from the code: one track per top-level code folder, one module per folder or package, columns by dependency order (modules nothing depends on to the left, the pure ones to the right), descriptions from a folder's README or its main file's opening comment. | The default rules | Guess beyond what the code shows |
| **Module builder** | Puts every file in a module (by the configured rules, else the default), resolves imports into dependencies between modules, and counts each one. Modules of another track that a track imports are shown on that track as outside modules. | The module graph | Parse files itself |
| **Links** | Resolves every use of a name into a link between two declarations: which name uses which, from which file and line (section 5, "Where and how a name links"). Module dependencies are these links counted by module. | The name graph | Guess: a use it can't resolve is left out and counted, never pointed at a likely target |
| **Change set** | For a PR: compares the PR's head with where it left `main` (the merge base). It lists files added, changed, removed or renamed, and public names new, changed (signature, doc, or a changed line in their body) or removed, each marked as a change to **code** or to **comments only**. It also lists dependencies added or removed. | The diff rules | Compare with today's `main` instead of the merge base; fetch more than the PR's own commits |
| **Checks** | Code smells and map gaps a reviewer should see (section 6): cycles between modules, the same public name in two places, a project's own rules broken, code the parser couldn't read, modules with no description, descriptions whose module is gone or older than their code. On a PR, each is marked new, fixed or already there. | The list of smells; the project rules' format | Block anything; it reports, the reviewer decides |
| **Site** | Writes the output: a plain static folder holding the page and its data, the whole map at the commit and one change set per PR laid over it, plus the stored implied layer. On a PR, the page leads the reviewer through what it touches (section 6). One generic page; every word specific to the project comes from the data. | The output's structure | Contain any project's text; call the network from the page; know where it will be published |
| **Publisher** | Puts the output folder where people read it, and reads the stored implied layer back from the last output. The claude.ai page first; other destinations (a static host, a local folder) can be added later and chosen in the configuration. | The destination | Change the output; be needed to build it (the engine runs without publishing) |
| **Host adapter** | Everything that depends on where the repo is hosted: PR details, links to a line or a commit, a link to a file's diff. GitHub first, through `gh`. | Host URLs and API calls | Be called by the parsers or the builder |
| **Review notes** | Reads a PR's review notes, written by an agent: why each file changed, and where useful why each name changed, plus an overall summary. Says which notes were written for an older head and describe files that have changed since. | The notes' format | Write notes itself: the engine only reads them |
| **Agent skill** | The part an agent runs: refresh the implied layer when its source docs changed, run the engine, hand the output to the publisher, and hand back the link. Shipped in the repo so any project's reviewer session can use it. | The prompts for the implied layer; publishing | Write to the project's repo; hide which layer a description came from |

---

## 3. The three layers in more detail

**Default (from code).** Enough for a first look at a new project: folders as modules, arrows from imports, the first line of each file's comment and each public name's doc comment. How informative it is depends on how well the code is documented.

**Implied (from docs).** An agent reads the documents the project names (by default `CLAUDE.md`, `README.md` and any `architecture` doc) and writes what they say in the explicit layer's format:
- tracks and their folders and branch prefixes;
- each module's job, what it owns and what it must never do;
- the order modules are read in;
- link patterns, such as design doc numbers and spec section names.

The result is stored in the output, together with the commit and a fingerprint of each source document, and read back through the publisher on the next run: for now, from the claude.ai page itself. It is reused until one of them changes, so two runs on the same docs give the same map. If it is missing, the next run makes it again. It is never committed to the project's repo by the tool.

**Explicit (stated).** The project's `codebreeze/` folder:
- `codebreeze/config.toml`: tracks, how files become modules (ordered folder patterns), test file patterns, link patterns, which docs feed the implied layer. TOML, because Python reads it with no extra dependency;
- **the system diagram:** a Mermaid diagram, drawn on the overview. By default it is the one in the project's architecture doc, so the doc and the map share one diagram; `codebreeze/` can name another. Its boxes can link to a track or module by naming it. A hand-drawn SVG override may come later;
- any number of Markdown files, laid out as the project likes (one per top-level code folder, per track or per module). The engine reads every `.md` file in the folder and finds each module by the path in its section heading. A section holds the module's job, what it owns, what it must never do and its references. Markdown, so it reads as a document and diffs cleanly.

Any field left out falls back to the implied layer, then the default.

---

## 4. Main flows

**Dropping into a new project.** Run it with no `codebreeze/` folder: you get the default map. Then run the agent skill: the implied layer fills in from the project's docs. Add `codebreeze/` only to correct or add to what the docs say.

**A PR ready for the owner's review.** The reviewer session runs the skill with the PR number. The skill refreshes the implied layer if the docs changed at the PR's head, runs the engine (Run fetches the PR's commits if the clone lacks them) on `main` and the PR, publishes the output (for now as a claude.ai page), and puts the link in its review. The page opens on the PR's summary.

**Moving to a newer commit.** Run again on the new commit. Descriptions come from that commit's `codebreeze/` folder and docs. The checks show any module the newer code added without a description, and any description left behind by a move.

**A module renamed or moved in a PR.** The change set shows the rename. The checks show the description that no longer matches a module and the module that now has none, so the reviewer can ask for the description to move in the same PR.

---

## 5. Where and how a name links

codebreeze is for understanding code top-down and out of order: from the overview to a track, a module, a file and a name, and from any name sideways to what it touches. To review a function, a reviewer needs to know where it is used and what it uses, wherever that is. Asked for by the owner (15 Dec).

- **Links between names:**
  - every use of a public name is linked to its declaration: which declaration uses it (the function, class or value the use sits in), from which file and line;
  - the map holds both directions for every name: **used by** (who depends on it) and **uses** (what it depends on).
- **What is found, by name:**
  - names brought in by an import (`import a.b.Wallet`, `import { orderPage } from "./queries.ts"`, aliases included);
  - names declared in the same file;
  - names of the same namespace used without an import (a Kotlin package);
  - members reached through a type's name (`Wallet.empty()`, `Mark.NEW`).
- **What is not:** a member reached through a value (`wallet.credit()`) needs the value's type, which a parser doesn't know. Such a use is linked to the type when the type is imported or declared in the file, and the page says links are found by name. Uses that resolve to nothing in the project (libraries) are left out.
- **On the page:**
  - every name shows "used by N · uses M", opening to the list (module, file, line, the declaration it sits in), each a link to its place on the map and on GitHub, so a reviewer can walk the code along its links;
  - a module's "uses" and "used by" open to the names behind each count.
- **On a PR, the reach of a change:**
  - every changed or removed name lists who uses it;
  - uses in files the PR didn't touch are flagged ("check these");
  - a removed name that is still used elsewhere is flagged as a likely break;
  - the PR's summary counts the names outside the PR that use what it changed.

## 6. What the reviewer sees on a PR

Two things make a PR quick to review on the map: the smells it adds stand out, and its changes can be walked through in order. Asked for by the owner (14 Dec).

### Code smells

The checks run on the whole commit. On a PR they run on both sides (where it left `main`, and its head), so each smell is marked **new** (the PR adds it), **fixed** (the PR removes it) or **already there**. The PR's summary lists new smells first. A touched module shows its smells in its panel, and the map marks a module with a new smell.

Found in any project, from the graph and the parsed files:
- **Cycles:** modules that import each other, directly or through others. Each group of modules caught in a cycle is listed once, with the imports that close it. Two-way dependencies are the shortest case.
- **The same name twice:** the same public name declared in two modules of one track, such as two `machineExists`, which usually means two helpers doing one job.
- **Code the parser couldn't read:** a file with syntax errors, whose names may be incomplete.
- **Map gaps:** a module with no description, a description whose module is gone, and a description older than its code.

Stated by the project, in its explicit layer, and drafted by the implied layer from the project's own rules (for example a `CLAUDE.md` list of anti-patterns):
- **Forbidden dependencies:** one group of modules must never import another (for example "core never imports app"). Allowed directions can also follow the column order.
- **Names that must exist once:** a helper, table or rule that the project says has one home.

Anti-patterns that need reading the code (a rule written in two places, a comment that restates the spec) can't be found from the graph. They stay with the reviewer; the map only helps by showing where things live.

### Getting around a PR's changes

- **The PR's summary** is the starting page:
  - its stats and new smells;
  - every touched module, each listing its changed files, and each file its new, changed and removed names;
  - every entry links to its place on the map.
- **On the map:** touched modules are outlined with their `+/−` lines, and untouched ones fade. New dependencies are drawn in the change colour, removed ones dashed.
- **File by file, then name by name** (owner, 16 Dec): the step bar moves through the PR's changed files in reading order (track, module, file), with next and previous file (`n` / `p`). Inside a file it moves through its changed names, with next and previous change (`j` / `k`), which runs on into the next file. Each step opens the module and the file, and shows where you are ("file 3 of 9 · change 1 of 2 in `Plc.kt`").
- **Code or comments only** (owner, 16 Dec): every changed file and changed name says whether its code changed or only its comments (doc comments included) and blank lines, so a reviewer can skim the comment-only ones.
- **Review notes** (owner, 16 Dec): an agent, the coding agent or the reviewer, writes why each file changed and, where useful, why each name changed, with an overall summary. The page shows the overall note on the PR's summary, a file's note under the file, and a name's note under the name. Notes are kept with the page like the implied layer. A note written for an older head says so on each file that changed since.
- **In a module's panel,** "only this PR's changes" is on by default. Each changed file links to its diff on GitHub, and each name to its line at the PR's head.

## 7. Build order

1. Snapshot, Run, Kotlin and TypeScript parsers, defaults, module builder, site: a zero-config map of any repo. Tested on small made-up repos in the engine's own tests, then on a second real project.
2. Change set, host adapter and the PR overlay, with the summary and next / previous change of section 6 (done); then the **architecture layer**: configuration, the explicit layer and the implied layer drafted from the project's docs, so each track shows its architecture in prose, named layers, modules named by concept with what they own and must never do, and the system diagram (section 3); then file-by-file review with code / comment marks and review notes (section 6); then links between names and the reach of a change (section 5); then code smells.
3. Publisher (the claude.ai page) and the agent skill; the reviewer session uses it.
4. `kiosk_app`'s `codebreeze/` folder, so its map matches today's hand-made one. Done when it does.

---

## 8. Decisions

Owner, 12 Dec (in chat, recorded on PR #1):

- **Name:** codebreeze, in a public repo of its own. Nothing specific to any one project goes in it.
- **Explicit descriptions live in one dedicated, non-code folder** at the project's root (`codebreeze/`), not spread through the code folders. Pinning the map to a commit keeps descriptions and code from different times apart. The checks in section 2 catch the drift left inside one commit: modules without a description, descriptions without a module, and descriptions older than their code.
- **Any layout inside that folder.** Only the output's structure is fixed.
- **The reviewer session runs it,** once a PR is ready for the owner's review after the back-and-forth with the reviewer, not on every push.
- **Layers:** default (from code), implied (from the project's docs, such as `CLAUDE.md`), explicit (stated), as in section 3.
- **Languages are split by parser,** one per language, built on tree-sitter.
- **Engine in Python,** needing git, `gh` and tree-sitter. The page is plain HTML and JavaScript, and its text is in English for now.
- **Published as a claude.ai page for now,** with the implied layer stored in the same place. The destination sits behind the publisher, so it can be made configurable later.
- **GitHub is the only code host for now,** behind the host adapter.
- **Code smells and PR navigation** (owner, 14 Dec): cycles and other anti-patterns show as smells, marked new, fixed or already there on a PR, and the page leads the reviewer through a PR's changes (section 6).
- **Links between names come first** (owner, 15 Dec): the tool is for top-down, non-linear understanding and review, and reviewing any code needs where and how it links (section 5). Built before code smells.
- **File-by-file review** (owner, 16 Dec): a PR is stepped through file by file, then name by name; every change is marked as code or comments only; and agents' review notes explain each file's change and, where useful, each name's. Built before links between names.
- **The architecture layer comes before links** (owner, 15 Dec): the map must show the architecture of the modules, as the first hand-made demo did: each track in prose, named layers, modules named by concept with what they own and must never do, and the system diagram. Without it the map is only folders.
- **The system diagram is Mermaid** (owner, 15 Dec): one home with the architecture doc, readable as text in review, kept current by anyone or the agent. Its automatic layout is less deliberate than a hand drawing; an SVG override can be added later if a project needs one. Settings are TOML rather than YAML, to need no extra dependency.

- **A Run module** takes the command line and calls the other modules in order, and fetches the commits a run needs; Snapshot never touches the network (owner, 12 Dec, PR #4).

No open questions remain.

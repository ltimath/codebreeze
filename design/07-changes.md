# 07 — Change set

Status: built · Covers: architecture section 2, "Change set" · Code: `src/codebreeze/changes.py`, tests in `tests/test_changes.py`

## What it does

`change_set(repo, base, head, base_graph, head_graph)` says what a PR changes between its base (where it left the main branch) and its head:
- every source file it touches: added, changed, removed or renamed (with the old path), its lines added and removed, and its module;
- in each changed file, the public names it adds (**new**), changes (**changed**) and removes (**removed**), plus how many changed lines lie outside every public name (private code, imports, comments);
- every other file it touches (docs, tests, config), with the module a test file counts for;
- the dependencies between modules it adds and removes, and the modules it adds and removes.

It feeds the PR's overlay on the page, the PR's summary, and next / previous change (architecture section 5).

## How it's built

- **git, three times:** `diff --name-status -M` for what happened to each file, renames included; `diff --numstat` for line counts (binary files count 0); and `diff -U0` per changed source file for the head's changed line numbers.
- **Each side's graph** (from the builder) gives each file's module and parsed names, so nothing is parsed twice.
- **New, changed, removed:**
  - Names are matched by owner, name and kind, numbered in order when a file declares the same one twice (overloads).
  - A name is changed when its signature or doc summary differs, or a changed line falls in its **own lines**: its declaration from first to last line, annotations and body included, minus the lines of its members. A changed method marks the method, not its class.
  - A pure deletion marks the lines on both sides of where it was.
- **Lines outside the names:** a file's changed lines that fall in no public name's declaration. On the first real project's #264, all the changes in one query file were in private helpers between two public functions, and this is how the page can say so without blaming the public functions next to them. The prototype did blame them.
- **Parsers** now record each name's first and last line (tree-sitter knows them exactly).

## Failure cases

- **Both commits must be in the clone.** Fetching the PR's head and enough history for its base is Run's job.
- **An unknown git status letter** counts as a change; a diff between two commits doesn't produce one.

## Assumptions

- **The base:** for an open PR, the merge base of the main branch and its head. For a merged PR, the main branch already holds the head, so the base is the merge base of the PR's recorded base commit and its head. Run asks the host for that record.
- **A change to a doc comment** beyond its summary, with nothing else changed, doesn't mark the name: the doc's lines sit above the declaration.

## Checked on a real project

On a merged PR of the first real project (#264: 23 files, +155 −64):
- 13 source files, with the same new and removed names as the prototype;
- 10 other files (tests);
- no dependency or module added or removed.

## Why this is the simplest design

Three git commands and the two graphs the run already has. The rest is comparing two lists of names.

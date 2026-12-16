# 12 — File-by-file review: code or comments, review notes

Status: built · Covers: architecture section 6, "Getting around a PR's changes" (owner, 16 Dec) · Code: `parsers/facts.py` (quiet lines), `changes.py` (change kinds), `notes.py`, `run.py` (`--notes`), `site.py`, the page, the skill; tests in `tests/test_changes.py`, `tests/test_notes.py`

## What it does

- **Code or comments only:** every changed file and every changed name is marked as a change to code or to comments only, so a reviewer can skim the comment-only ones.
- **File by file, then name by name:** the step bar moves through the PR's changed files in review order with `n` / `p`, and through each file's changed names with `j` / `k`. Past a file's last change, `j` stops on the next file itself, so its note is read before its details. The bar shows "file 5 of 9 · `Plc.kt` · code" and "change 2 of 2 in this file".
- **Review notes:** an agent writes why each file changed and, where useful, why each name changed, with an overall note. The page shows:
  - the overall note on the PR's summary, and the first sentence of each file's note in "Files, in review order";
  - the full note under each file and name.

## Order, and the path on the map

Owner, 16 Dec, after trying it.
- **Order toggle** in the step bar, remembered in the browser:
  - **top-down**, callers first: by track, then column left to right (the track's layers), then row, then path;
  - **bottom-up**, definitions first: the columns right to left;
  - **as the notes tell it**, only when the PR has notes: in the order the notes list the files, with files they skip after, top-down.
- **The path of the changes on the map:** in a PR view the only lines drawn are the PR's own:
  - the imports between touched modules, bold in the change colour, under the boxes;
  - new dependencies, and removed ones dashed.

  Each touched module is tinted and carries its number in the review order. The module of the current step is filled. Untouched modules fade further, and a touched one never fades. A selected module's uses and used-by still show as outlines.

## How it's built

- **Quiet lines:** each parser records the lines holding nothing but comments or whitespace, from tree-sitter's comment nodes. A line with code and a trailing comment is code.
- **The kind of a change:** a name's change is code when its signature differs, or a changed line of its own (on either side of the diff) isn't quiet; otherwise only its comments changed, its doc comment included. A file's change is code when any changed line on either side isn't quiet. Replacing code with a comment is code, because the base side lost code. A pure rename has no kind; a new or removed file or name is code.
- **Notes format** (`notes/pr-<N>.md`): an optional `Head: <commit>` line, the overall note, then `## File: <path>` sections, each with `### <name>` sections. A member is named `Owner.name`, or by its bare name. Paragraphs are kept.
- **Out-of-date notes:** Run compares the notes' head with the PR's head (`git diff --name-only`), fetching the old head if the clone lacks it. Notes of files changed since are marked "written for an earlier head". Notes without a head, or for a head that can't be found, are marked on every file.
- **Kept with the page:** Run copies `--notes` into the output (`notes/`), like the implied layer, so the next run starts from them.
- **The skill** gains the notes step: reuse the last notes, and rewrite only those of files changed since their head.

## Failure cases

Warnings, not failures: a note about a file the PR doesn't touch, or a name it doesn't change.

## Checked on a real project

#276 of the first real project (9 source files, 21 others), with notes written by a reviewing agent:
- `Commands.kt` and `PowerRules.kt` are **comments only**, and the other 7 are code;
- the steps go through 9 files and 14 changes;
- every note shows in place, with no warnings.

## Why this is the simplest design

Quiet lines come from the syntax tree the parsers already build. The kind of a change reuses the change set's own line sets. Notes are one Markdown file per PR, read the same way the layers are.

# 04 — Default layer and configuration types

Status: built · Covers: architecture sections 2 ("Defaults", "Configuration") and 3 ("Default") · Code: `src/codebreeze/defaults.py`, `src/codebreeze/config.py`, tests in `tests/test_defaults.py`

## What it does

From the graph of one commit, the default layer works out everything the page needs, from the code alone:
- the tracks;
- each module's track, short label, column, position in the column, and description.

The configuration types (`config.py`) hold that, and every value carries where it came from: its layer, and the file it was read from. The implied and explicit layers will fill the same types and override fields one by one.

## How it's built

- **Tracks:** one per top-level folder; files at the root form the track `(root)`. A track's introduction is the first paragraph of the folder's `README.md`.
- **Labels:** a module's path within its track, without layout segments (`src`, `main`, `kotlin`, `java`, `lib`). It is shown as its first folder (a sub-project) and the shortest end of the rest that tells it apart within that sub-project:
  - `m/core/src/main/kotlin/app/x/core/sale` → `core/sale`;
  - a sub-project with one module is just its name (`serial`);
  - labels that would still look alike fall back to the path within the track.
- **Columns:** dependency order within the track.
  - Modules that depend on nothing in the track go to the rightmost column, and each other module one column left of the deepest module it depends on. Pure code ends up on the right, entry points towards the left.
  - Modules that import each other (a cycle) share a column.
  - At most 6 columns (`MAX_COLUMNS`); deeper orders are squeezed in proportionally.
  - Within a column, modules are sorted by label.
- **Descriptions,** in order:
  - the first paragraph of the module folder's `README.md`;
  - else its main file's description (`index`, `main`, `mod`, `__init__`, or a file named like the folder, such as `sale/Sale.kt`);
  - else the description of its largest file that has one.
- **Where it came from:** every description and introduction records its layer (`CODE` here) and its file, so the page can show it.
- **`Mirror`** (the test-file rule's result type) moved into the builder, which uses it, so `defaults` imports from `builder` and not the other way round.

## Failure cases

Nothing here can fail on its own: a module without a README or any described file gets an empty description, and a track without a README an empty introduction.

## Checked on a real project

On the first real project's `main`:
- **Tracks and labels:** three tracks, with labels such as `core/sale`, `core/profile`, `packages/shared`, `api`, `screens`.
- **Columns:** pure modules (JSON, money rules, PLC codec) land rightmost.
- **Where defaults run out:**
  - Server modules that import each other share one column, so the server track is two columns wide.
  - Some descriptions come from a file's first type rather than the module's purpose.

  Both are what the implied and explicit layers are for.

## Why this is the simplest design

Every rule is a short function over the graph. The only algorithm is the cycle grouping (strongly connected components), which the column order needs so that cycles don't break it.

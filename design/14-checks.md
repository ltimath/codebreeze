# 14 — Code smells

Status: built · Covers: architecture sections 2 ("Checks") and 6 ("Code smells") · Code: `checks.py`, `config.py` (`[[forbid]]`), `run.py`, `site.py`, the page; tests in `tests/test_checks.py`

## What it does

The smells of a commit, from its graph and configuration:

| Kind | What |
|---|---|
| **Cycle** | A group of modules that import each other, directly or through others, with the imports that close it. |
| **Forbidden dependency** | An import a project's own rule forbids. |
| **The same name twice** | A top-level public name declared in two or more modules of one track: often two helpers for one job. |
| **Unreadable file** | The parser met syntax errors, so the file's names may be incomplete. |
| **No description** | Nothing describes the module. |

On a PR, the smells of its base and its head are compared by a key, so each is **new**, **fixed** or **already there**. The PR's summary leads with the new ones, then the fixed ones, then the rest folded away. The overview lists every smell by kind, and a module's panel lists its own.

## How it's built

- **Cycles:** the strongly connected groups of the module graph (the same function the columns use, now public in `defaults`). What makes a cycle actionable is where it closes:
  - imports **against the track's layers** (into a column further left, or into another track);
  - for a two-way pair within one column, its weaker side;
  - failing both, the group's weakest import.

  A cycle's key is its set of modules, so a PR that grows or shrinks a cycle shows the old one fixed and the new one new.
- **Forbidden dependencies:** `[[forbid]]` in a layer's `config.toml`, with `from`, `to` (module-id patterns) and `why`. A pattern ending in `/**` matches the folder itself too, for module rules as well.

  ```toml
  [[forbid]]
  from = "machine/core/**"
  to = "machine/app/**"
  why = "core never imports app"
  ```
- **The page** says what can't be found from code, such as a rule written in two places or a comment restating the spec. Those stay with the reviewer.

## Checked on a real project

The first real project's `main`, with its implied layer: 4 cycles, 4 names declared twice, 2 unreadable files.
- **The core cycle** of 7 modules closes through exactly two imports, `SaleMachine` → the config model and `SaleMachine` → records and events.
- **The same name twice** finds two `Row`s and two `Command`s.
- **#274 and #276** add no smell.

## Why this is the simplest design

Each kind is one small function over the graph and configuration; a PR compares two lists by key. No new parsing, and no rules invented on the project's behalf.

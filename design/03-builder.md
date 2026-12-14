# 03 — Module builder

Status: built · Covers: architecture section 2, "Module builder", and the first default rule of "Defaults" · Code: `src/codebreeze/builder.py`, `src/codebreeze/defaults.py`, tests in `tests/test_builder.py`

## What it does

The builder turns one commit into a **graph**: its modules, each with its parsed files, and the dependencies between modules, each with how many imports it stands for. Which module a file belongs to is a rule passed in. For now that is the default rule, a file's folder; the explicit layer's rules come later.

## How it's built

- **One pass over the snapshot:** every file a parser reads is parsed, except test files (each language says which), files the module rule leaves out, and files that aren't text.
- **Resolving imports:** one resolver per language, built once from that language's parsed files. Each import becomes the project files it names, then their modules.
- **Counting:** one per importing file, import line and target module. An import into the importer's own module, or into no project file (a library), counts for nothing.
- **Output:** plain frozen data, sorted (modules by id, dependencies by source then target), so the same commit and rule always give the same graph.
- **The default rule** (`defaults.module_of`): a file's folder is its module, so a Kotlin package is a module. Files at the repository's root form the module `.`. Folders named `node_modules`, `build`, `dist`, `out` or `.gradle` are left out: they hold installed packages or build output, not the project's code.

## Failure cases

- **A file that isn't text** is left out.
- **A file with syntax errors** is kept with what its parser found (design/02).
- **An import that resolves to a file the rule left out** counts for nothing, like a library.

## Assumptions

- Test files are left out of the map for now. How tests are counted per module is decided with the default layer's next PR.
- A dependency is counted from imports only (design/02's assumptions apply).

## Checked on a real project

On the first real project's `main` (Kotlin and TypeScript, 591 files), the default rule gives 54 modules over the same 320 source files as the hand-made map, with 285 dependencies standing for 1,530 imports, in under a second.

## Why this is the simplest design

One pass, one resolver per language, and the module rule as a plain function, so the explicit layer can replace it without touching the builder.

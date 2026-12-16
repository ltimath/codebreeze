# 13 — Links between names

Status: built · Covers: architecture section 5, "Where and how a name links" · Code: `parsers/` (uses, bindings, typed values, linkers), `links.py`, `run.py`, `site.py`, the page; tests in `tests/test_links.py`

## What it does

Every use of a public name is linked to the name it names, so each name on the map has **used by** (who depends on it) and **uses** (what it depends on). Each entry gives the name it sits in (or "code outside its public names"), its module, and its file and line, and opens its place on the map or on GitHub.

On a PR, every changed or removed name lists its users:
- uses in files the PR doesn't touch are marked "not in this PR";
- a removed name still used where the PR didn't touch is a **likely break**;
- the PR's summary opens with **Reach**: how many changed names are used elsewhere, and which are used in files the PR didn't touch.

## How it's built

- **The parsers record three more things per file:**
  - **uses:** every identifier that isn't the name being declared (or a named argument), with what it's reached through: `Mark` in `Mark.NEW`, `w` in `w.credit()`, the field in TypeScript's `this.api.get()`;
  - **bindings:** what each import brings in, aliases included, and in TypeScript what each `export … from` sends on;
  - **typed values:** parameters, properties and fields written with their type (`plc: Plc`, `api: ApiClient`).
- **One linker per language,** by name:
  - **Kotlin:** a member of the enclosing type, the file's own names, explicit imports (aliases too), whole-package imports, then the package's names. `Type.member` links to the member, or to the type when the member isn't a listed name (an enum entry, a property). A value written with its type stands for the type, so `plc.force()` links to `Plc.force`. Through any other value, only a top-level function in scope (an extension function) links.
  - **TypeScript:** the file's exported names and its imports (named, aliased, default by the importing name, `* as ns` with `ns.name`), followed through re-exports. `name.member` and `value.member` link to the name or the value's written type, since class members aren't listed.
- **Links** (`links.py`) puts each use in the innermost public name holding its line (none: code outside every name), drops a name's use of itself, and keeps one link per file, source and target, with its lines.
- **On a PR,** a changed name's users come from the head's links, and a removed name's from the base's.
- **Data:** every file and name gets a number. `data.json` holds `name_links` as `[file, source or -1, target, first line, uses]`, which adds about a fifth to its size on the first real project. A PR's changed names carry their users.

## Limits

Links are found by name, as the architecture says, so:
- a call through a value whose type isn't written (`val x = make(); x.go()`), or through a function passed as a value (`saleController::forcePower`), isn't linked;
- names in libraries aren't linked;
- overloads share one name.

A broad type (`Setting`, `ServiceText`) has many users, so a PR that only adds an entry shows many "not in this PR" uses. The page says "may need a look", not "affected".

## Checked on a real project

On the first real project's `main`: 8,445 links standing for 15,311 uses, about 4 seconds.
- In #276, `WriteKind` is used by `KioskApp.onCreate`, `PowerActivity.tick` and `MoneySession`, outside the PR.
- `ServiceActions.power`'s users, `MachineCommands` and `PowerModel.run`, are both in the PR.

The page, driven in a browser with no errors, shows a name's links, jumps to a user, and #276's Reach: 12 changed names used elsewhere, 7 of them in files outside the PR.

## Why this is the simplest design

Each language says how its own names are reached, and one module puts the uses together. No compiler or type checker is needed: written types cover the common call through a value.

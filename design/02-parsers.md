# 02 — Language parsers

Status: built · Covers: architecture section 2, "Language parsers" · Code: `src/codebreeze/parsers/`, tests in `tests/test_parsers_*.py`

## What it does

A parser turns one file into its **facts**:
- a one-line description of the file;
- its public names, each with its kind, the line of its name, the type it belongs to, its declaration up to its body, and the first sentences of its doc comment;
- its imports as written, and the namespace it declares (a Kotlin package);
- whether the file had syntax errors.

Each language also says which files are tests by default, and turns its imports into project files (its **resolver**). Kotlin and TypeScript come first. Adding a language means one module, listed in `LANGUAGES`.

## How it's built

- **tree-sitter** (pinned): one grammar package per language, Kotlin 1.1.0 and TypeScript 0.23.2. A parser walks the file's syntax tree; nothing else reads the source.
- **One set of kinds for every language** (`DeclKind`): class, data class, sealed class or interface, enum, interface, object, type alias, function, value, variable. Each kind knows whether it names a type, for the page's "Types only" filter.
- **Shared rules** (`facts.py`):
  - The doc is the `/**` comment right before a declaration, cut to its first sentences (at least 90 characters, at most 260).
  - The signature is the declaration's source up to its body, on one line (at most 160 characters).
  - A file's description is its leading comment. If there is none, it is the doc of the name the file is named after, else the doc of its first type.
- **Kotlin:**
  - Public top-level names (not `private` or `internal`), plus the public functions and types of top-level types, with the type as their owner.
  - Left out: member properties and constructor fields (too many to be useful), `companion object` members, and members of nested types.
  - Test files: under `src/test…` or `src/androidTest…`.
  - Resolving an import: an index of every package and top-level name in the project. `a.b.Type.Nested` names the file of `Type`; `a.b.*` names every file of the package.
- **TypeScript:**
  - Exported names only, members of classes left out. A `const` holding a function counts as a function. `.tsx` uses the TSX grammar.
  - Imports include `import type` and re-exports.
  - Test files: `*.test.ts`, `*.spec.ts`, and anything under `test`, `tests` or `__tests__`.
  - Resolving a relative import: the file beside the importer, trying the usual extensions, `index` files, and `.js` names standing for `.ts`.
  - Resolving a bare import: a workspace package (any `package.json` with a name, outside `node_modules`), through its `exports`, `types`, `main`, or `src/index.ts`. Anything else is a library and resolves to nothing.
- **What a resolver reads** of the project besides the parsed files: every path, and any file's text (`Project`). A `Snapshot` provides both.

## Failure cases

- **Syntax errors:** tree-sitter still returns a tree. Names before the error are kept; names after it in the same block may be lost. The file is flagged (`has_errors`) so the page can say its list may be incomplete. On `kiosk_app`, 2 of 591 files have errors, and neither loses a name.
- **Kotlin one-line class bodies** (`class C { fun a() = 1 }`) can trip the grammar. That is the usual cause of the errors above.
- **Files that aren't text** never reach a parser: Snapshot reports them as not text.

## Assumptions

- Kotlin code in the same package uses names without importing them, so those links are not seen. Only imports make dependencies.
- TypeScript path aliases in `tsconfig.json` (`paths`) are not resolved: an aliased import counts as a library. They can be added when a project needs them.
- `export { a, b }` lists of names declared earlier aren't seen as exports; only `export` on the declaration is.

## What it reuses

Nothing earlier in the repo. It replaces the prototype's pattern matching. Checked against the prototype on `kiosk_app`, tree-sitter finds about 400 fewer names, and every difference is a prototype mistake: it counted data-class constructor fields as top-level values, and listed members of `private` and `internal` types as public.

## Why this is the simplest design

One small module per language over a grammar someone else maintains, with the rules every language shares written once. A resolver is one function per language, built once per run.

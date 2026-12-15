# 10 — The architecture layer

Status: built · Covers: architecture sections 2 ("Configuration") and 3 (the implied and explicit layers), and the system diagram · Code: `config.py`, `defaults.py` (the diagram), `run.py` (`--implied`), the page; tests in `tests/test_layers.py`

## What it does

A project states its architecture, and the map shows it, as the first hand-made demo did (owner, 15 Dec):
- **each track** in prose, with named layers ("Screens and Android | Orchestration | … | core: pure Kotlin") as its columns;
- **modules named by concept**, placed in a layer, with their description, what they **own**, what they must **never** do, and where they are specified (**See**: design docs, spec sections), linked when they name a project file;
- **modules that are a concept rather than a folder** ("these files are PromptPay");
- **the system diagram**, Mermaid, drawn on the overview. Its boxes open the track or module they name.

Anything not stated falls back to the default layer, and the page says where each piece came from: stated, from the project's docs, or from the code.

## The format

A layer is a folder: the project's `codebreeze/` (the explicit layer, read from the commit being drawn), or a folder given with `--implied` (the implied layer, drafted from the docs by the agent skill).

- **`config.toml`:**
  - **module rules,** `[[module]]` with `id = "…"` and `files = ["…"]`. In a pattern, `*` and `?` match within one folder and `**` across folders. The first rule that matches a file wins, explicit before implied, else the file's folder.
  - **The diagram's file:** `diagram = "design/00-architecture.md"`, a Markdown file's first Mermaid block or a `.mmd` file. Without one, the default layer takes the first Mermaid block in any `*architecture*.md`, else the root README.
- **Markdown files, any layout:**

  ```
  # Track: machine
  Name: Machine
  Columns: Screens and Android | Orchestration | Drivers and storage | core: pure Kotlin

  One Gradle build. core holds every rule that matters…

  ## Module: machine/app/src/main/kotlin/app/x/sale
  Label: Sale controller
  Column: Orchestration
  Owns: The live session
  Never: Decide anything itself
  See: design/11-sale-controller.md; build spec 3 and 9

  The one place sales happen…
  ```

  Fields are the `Key: value` lines right under a heading, and the first blank line ends them. The known keys are Name, Columns, Label, Column (a name or a number from 1), Track, Owns, Never and See (split at `;` or `,`). The prose after them is the track's introduction or the module's description.

## How it's built

- **Order:** defaults, then implied, then explicit, field by field. Each stated value records its layer and file. Implied text carries no link, because its files aren't in the project.
- **Rows:** modules a layer places in a column come first in it, in the order the layer lists them.
- **Columns:** a module past its track's last named column is brought into it.
- **Each commit is drawn with its own layers,** so a PR that edits `codebreeze/` is drawn with its edits at the head.
- **On the page:**
  - the overview opens with "The system": the Mermaid diagram, drawn by Mermaid 12.3.0 loaded from jsDelivr only when there is a diagram;
  - module panels show Owns, Must never and See.

## Failure cases

- **What the map has no place for** is reported as a warning line, and the run goes on: a module or column that doesn't exist, a track with no modules, an unknown field, bad TOML, a named diagram file without a diagram.
- **A diagram Mermaid can't draw,** or a library that can't load, shows a sentence in its place.

## Checked on a real project

I wrote the first real project's implied layer from its architecture and design docs: the first demo's 56 descriptions, track introductions, named layers, and rules for the server's and service app's loose files. Drawn from a one-commit clone with three PRs:
- the map has the demo's 56 modules, with no warnings;
- the overview draws the project's own Mermaid diagram from `design/00-architecture.md`, and 7 of its boxes open their modules;
- every module panel shows Owns, Must never and See, with design docs linked.

## Why this is the simplest design

One reader for both layers (they share a format), one merge applied twice, and module rules as a plain function in front of the folder rule. Mermaid draws the diagram, so there is no layout code here.

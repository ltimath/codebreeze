# Instructions for agents working in this repo

codebreeze is a public, generic tool. The owner reviews as a chief engineer: he approves the shape of the work before the details.

## Before anything

Read `design/00-architecture.md`. Build in the order of its section 5.

## How work is done

codebreeze is a helper tool, not production software, so the process is light (owner, 12 Dec):

- **One PR per module, design and implementation together** (`[<module>]`). It adds a short `design/<nn>-<module>.md` in plain English: what the module does, how it is built, its failure cases and assumptions, and any questions. It also adds the code and its tests. A question about the shape of the whole tool, or a change to the architecture, goes to the owner first, in a small PR to the architecture doc.
- **Prefer one open PR at a time;** a small architecture PR alongside is fine. Changes asked for in review go into the open PR as new commits.
- **Never merge your own PRs, and never push to `main`.** The owner merges.
- **Feedback given in chat** that decides something is recorded on the PR in one short comment, "Feedback from chat, <date>".
- **Every PR description** ends with **Spec changes needed**: decisions to fold back into the architecture doc, one line each, or "None".

## Always

- **Nothing specific to one project goes in this repo:** no project's descriptions, folder rules or code. Test fixtures are small, made-up repositories.
- **The engine is deterministic:** the same commit and configuration give the same output.
- **Closed sets are enums,** mapped from strings in one place at the boundary.
- **One home for each rule and constant.** Comments say what the code does now, never what a later PR will add.
- **No dead code,** no placeholder in place of a real input, and no swallowed exception.
- **Tests:** `pip install -e '.[dev]'`, then `pytest`. All green before every push, with the results in the PR description.
- **Pinned versions:** every dependency at an exact version.

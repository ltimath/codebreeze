# Instructions for agents working in this repo

codebreeze is a public, generic tool. The owner reviews as a chief engineer: he approves the shape of the work before the details.

## Before anything

Read `design/00-architecture.md`. Build in the order of its section 5.

## How work is done

- **One module at a time, two PRs each.**
  - **Design PR** (`[design] <module>`): first `design/<nn>-<module>.md` in plain English, about one page and with no code. It covers what the module does, how it will be built, the failure cases, its assumptions, why it is the simplest design, and open questions. Once the owner agrees the approach, stubs that import and named, skipped tests are added to the same PR.
  - **Implementation PR** (`[impl] <module>`): only after its design PR is merged. It builds what the design said and nothing more. A surprise is raised in the PR description in plain English before it is built around.
- **One open PR at a time.** Changes asked for in review go into the open PR as new commits, listed at the top of its description.
- **Never merge your own PRs, and never push to `main`.** The owner merges.
- **Feedback given in chat** is recorded on the PR first: one comment titled "Feedback from chat, <date>" summarising each point and the decision. After pushing, reply to it with the commit for each point.
- **Every PR description** ends with **Spec changes needed**: decisions to fold back into the architecture doc, one line each, or "None".

## Always

- **Nothing specific to one project goes in this repo:** no project's descriptions, folder rules or code. Test fixtures are small, made-up repositories.
- **The engine is deterministic:** the same commit and configuration give the same output.
- **Closed sets are enums,** mapped from strings in one place at the boundary.
- **One home for each rule and constant.** Comments say what the code does now, never what a later PR will add.
- **No dead code,** no placeholder in place of a real input, and no swallowed exception.
- **Tests:** `pip install -e '.[dev]'`, then `pytest`. All green before every push, with the results in the PR description.
- **Pinned versions:** every dependency at an exact version.

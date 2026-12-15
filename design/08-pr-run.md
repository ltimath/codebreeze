# 08 — Drawing PRs: host lookup, fetching, PR data

Status: built · Covers: architecture section 2, "Host adapter" (PR details), "Run" (fetching a PR), "Site" (a PR's data) · Code: `host.py`, `run.py`, `site.py`, tests in `tests/test_run_pr.py`

## What it does

`codebreeze --out DIR --pr N [--pr M …]` draws the main map as before, and beside it one data file per PR (`pr-N.json`), the overlay the page's PR view will draw. `data.json` lists the PRs that have one.

## How it's built

- **Host:** `pull_request(links, n)` reads the PR through `gh api`:
  - title, page, state (open, merged, closed), draft;
  - the ref its head can be fetched by (`refs/pull/N/head`) and the head commit, and its branch;
  - the base commit GitHub recorded for it.
- **Where the PR left the main branch:** the merge base of its head and its recorded base commit. That works for an open PR, and for a merged one, whose head the main branch already holds.
- **Fetching:** the head and the base, 50 commits deep, if the clone lacks them. Then, until the merge base is found, deeper by 50, 500 and 5,000 commits (`HISTORY_STEPS`). A one-commit clone works.
- **The PR's map:** both sides are built with the default rules, then the change set (design/07) and the head's default layer, for modules the PR adds.
- **The PR's data** (format 1, like `data.json`):
  - the PR and its base and head commits;
  - each touched source file as it is at the head (at the base when removed), with every name marked `new`, `changed` or `removed` (unmarked when untouched), plus its status, lines and lines outside names;
  - the other files, the dependencies added and removed, and the modules and tracks the head has that the map lacks.
- **Page addresses:** keys are made over the main map's and every PR's modules together, so a module has one address in every view.

## Failure cases

Each is one plain line and exit code 1, and nothing is written:
- the repository's host isn't GitHub;
- `gh` isn't installed, or GitHub refused (no access, no such PR);
- a fetch failed;
- no common history within 5,000 commits.

## Checked on a real project

From a fresh one-commit clone of the first real project, one merged PR and two open ones in 14.5 seconds, most of it fetching:

```
codebreeze: #264: 13 source files, 21 public names changed, 10 other files
codebreeze: #274: 19 source files, 37 public names changed, 13 other files
codebreeze: #267: 13 source files, 47 public names changed, 11 other files
```

## Why this is the simplest design

One `gh` call per PR, plain `git fetch` and `merge-base`, and the modules already built. The PR's data repeats only the files it touches.

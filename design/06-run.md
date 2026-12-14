# 06 — Run

Status: built · Covers: architecture section 2, "Run" · Code: `src/codebreeze/run.py`, tests in `tests/test_run.py`

## What it does

`codebreeze --out DIR [--repo PATH] [--ref REF] [--remote NAME]` draws the map of one commit into a folder. It is the command the agent skill will call, and anyone can run it by hand. It completes build step 1: a map of any repository with no configuration.

## How it's built

- **Which commit:** `--ref`, or by default the remote's default branch as the clone knows it (`origin/main`), or the checked-out commit when the clone has no remote.
- **Finding it:**
  1. the ref as given;
  2. else the remote's branch of that name (`feature` → `origin/feature`);
  3. else a fetch of that one ref from the remote, one commit deep (`FETCH_DEPTH`), and the fetched commit.

  That last step is how an agent session's shallow, single-branch clone can draw any branch. Fetching a PR's base comes with the change set.
- **Then, in order:** snapshot, builder with the default module and test rules, default layer, the remote's links, and `site.write`. One line reports the commit, modules, files and dependencies, and where the page is.
- **Installed** as the `codebreeze` command (`pyproject.toml`, `[project.scripts]`).

## Failure cases

Each is one plain line on standard error and exit code 1 (`Exit.FAILED`), and nothing is written:
- the folder isn't a repository;
- the ref is nowhere: not in the clone, and the fetch failed, with git's reason;
- git isn't installed.

## Checked on a real project

On a fresh shallow clone of the first real project (`main` only, one commit deep):
- the default branch draws in under 2 seconds;
- a branch the clone didn't have was fetched and drawn;
- a branch deleted on the remote failed with git's reason.

## Why this is the simplest design

One function per step, each calling one module, and the fetch fallback in one place.

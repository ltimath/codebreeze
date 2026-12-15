# 09 — The page's PR view

Status: built · Covers: architecture section 5, "Getting around a PR's changes" · Code: `src/codebreeze/page/index.html`

## What it does

When the output holds PRs (`codebreeze --pr N`), the page offers them in a picker and on the overview. Picking one lays it over the map:
- **The PR's summary** (`#p<N>`):
  - its state, branch, head and base, and a link to the diff;
  - modules touched, source files, lines, and names new / changed / removed;
  - each touched module by track, with its files, its changed names, and its lines outside public names;
  - new and removed dependencies;
  - the tests (with the module each tests), docs and other files it changes.
- **On the map:** touched modules have an orange outline and their `+/−` lines, and the others fade. New dependencies are drawn in orange, removed ones dashed. The header turns orange, so it is plain which view is showing.
- **A module's panel:** says what the PR changes in it. "Only this PR's changes" is on by default. Each changed file shows its status (new, changed, removed, renamed from…), lines, lines outside public names, and a "see the diff" link straight to that file in the PR's diff. Each name carries its mark, and a removed name is struck through and links to its line at the base.
- **Next / previous change:**
  - a bar under the header, with buttons and the `j` / `k` keys, steps through every change in reading order: track, module (by column), file, then each marked name, or the file itself when no public name changed;
  - each step opens the module and the file, and highlights the name: "change 5 of 22";
  - the summary has "Start at the first change".

## The overview graph

The overview opens with a graph of the tracks (owner, 15 Dec: the hand-made demo opened with one). Each track is a box with its modules, files, lines and introduction, opening its map. Tracks are placed left to right by who imports whom, like module columns, and arrows show the imports between tracks with their count. Tracks that talk over a network don't import each other and show no arrow. A hand-drawn system diagram, like the demo's, comes with the explicit layer.

## How it's built

- **One view object** is built from `data.json` alone, or with one PR's data laid over it. Each touched file replaces its main version, new modules and tracks are added, and dependencies are marked new or removed. The map, panels, search and steps all read that view, so the main map and a PR's map share one drawing code.
- **Addresses:** `#p<N>` for the summary, `#p<N>-t-<track>` and `#p<N>-m-<module>` inside the PR, and the old addresses without a PR. The picker keeps the place when switching.
- **Links:** a changed file links at the PR's head, a removed name at the base, and anything else at the map's commit.
- **The diff link** uses GitHub's anchor for a file in a PR's diff (`#diff-` and the SHA-256 of its path), computed in the browser.

## Checked on a real project

The first real project with one merged and two open PRs, driven in a browser with no console errors:
- #264's summary lists 6 touched modules, 13 source files and 10 tests;
- "Start at the first change" and `j` × 4 reach change 5 of 22 (`orderTotals` in `figures.ts`), highlighted and scrolled to, and `k` goes back;
- switching to "No PR" drops the overlay.

## Why this is the simplest design

The PR view is the main view built from a slightly different list of modules, files and dependencies, so there is one map, one panel and one search.

# 05 — Site, and the host's links

Status: built · Covers: architecture section 2, "Site", and the links part of "Host adapter" · Code: `src/codebreeze/site.py`, `src/codebreeze/page/index.html`, `src/codebreeze/host.py`, tests in `tests/test_site.py`

## What it does

`site.write` puts the map of one commit in an output folder: the page (`index.html`, the same for every project) and its data (`data.json`). The page reads the data and draws:
- **an overview** of the tracks, each with its size and introduction;
- **one map per track:** its modules in their columns, the modules it imports from other tracks in a last column, and the dependencies;
- **a panel per module:**
  - its description and where it came from;
  - its folder, size and test files;
  - what it uses and what uses it;
  - its files, each with its names linked to their lines, a filter and "types only";
- **search** over every name and file of every track.

`host.links_for` turns the repository's remote into the link patterns the page fills in. For now GitHub over HTTPS or SSH; any other host gives a page with paths and no links.

## How it's built

- **The data** is one JSON object with a format number (`DATA_FORMAT`). The page refuses data of another format, so an old page never misreads new data. It holds the repository's name and home, the link patterns, the commit, the tracks, the modules (with files, names, tests and descriptions, each with its source), and the dependencies.
- **Addresses:** every track and module gets a short key in letters, digits and hyphens (`#t-<key>`, `#m-<key>`), with a number added when two would be alike. That is all claude.ai pages allow in an address.
- **The page** is plain HTML and JavaScript with no libraries, shipped inside the package. Every word specific to the project comes from the data, and is escaped before it is shown. It follows the viewer's light or dark theme and works on a phone.
- **What the page doesn't do yet:** the PR overlay, code smells and next / previous change (architecture section 5). They come with the change set and checks.

## Failure cases

- **No data, or data of another format:** the page says so in place of the map.
- **A host it doesn't know:** names and files show as plain text without links.
- **A file with syntax errors** is marked "parsed with errors: its list of names may be incomplete".

## Checked on a real project

The default layer of the first real project's `main` renders with no errors in the browser:
- three tracks;
- the service app's map shows the server's shared package in its "from other tracks" column;
- search jumps to a name and highlights it in its file.

## Why this is the simplest design

One static page and one data file, written by a few lines of Python. Nothing runs on a server, so the same folder works on a claude.ai page or any static host.

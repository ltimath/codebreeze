# codebreeze

A coding and review aid for quickly understanding complex code bases, and for reviewing agentic coding done on several parallel tracks.

codebreeze draws a code base as a map of modules, their dependencies and their public names, each linked to its line on GitHub, pinned to one commit. On a pull request it marks what the PR changes on that same full map. It works with no configuration, and a project can add descriptions of its modules from its own docs or in a `codebreeze/` folder.

Status: being built. See `design/00-architecture.md`. It draws a map of a commit with no configuration; descriptions from docs and the explicit layer, and pull request overlays, come next.

## Use

Python 3.11 or newer.

```
pip install git+https://github.com/ltimath/codebreeze
codebreeze --repo path/to/repo --out map        # the remote's default branch
codebreeze --repo path/to/repo --ref feature --out map
```

Then serve the `map` folder (`python -m http.server -d map`) and open it in a browser. The page reads its data with `fetch`, so it needs a web server, not a file opened from disk.

## Development

```
pip install -e '.[dev]'
pytest
```

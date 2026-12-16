# codebreeze

A coding and review aid for quickly understanding complex code bases, and for reviewing agentic coding done on several parallel tracks.

codebreeze draws a code base as a map of modules, their dependencies and their public names, each linked to its line on GitHub, pinned to one commit. On a pull request it marks what the PR changes on that same full map. It works with no configuration, and a project can add descriptions of its modules from its own docs or in a `codebreeze/` folder.

Status: v1. See `design/00-architecture.md`. It draws a commit's map, with pull requests laid over it and the architecture stated in a project's docs or `codebreeze/` folder. Links between names (used by / uses, and the reach of a PR's change) and code smells come next.

v1's limits: Kotlin and TypeScript only; GitHub only; links between names are found by name and written types, so calls through an untyped value or a function passed as a value are missed; the page needs a web server.

## Use

Python 3.11 or newer.

```
pip install "git+https://github.com/ltimath/codebreeze@v1.0.0"
codebreeze --repo path/to/repo --out map        # the remote's default branch
codebreeze --repo path/to/repo --ref feature --out map
codebreeze --repo path/to/repo --out map --pr 12 --pr 15   # PRs laid over the map; needs gh
codebreeze --repo path/to/repo --out map --implied layer  # an architecture layer drafted from the docs
```

A project can state its architecture in a `codebreeze/` folder at its root (`design/10-layers.md`).

Then serve the `map` folder (`python -m http.server -d map`) and open it in a browser. The page reads its data with `fetch`, so it needs a web server, not a file opened from disk.

## Development

```
pip install -e '.[dev]'
pytest
```

## For agents

`skill/codebreeze/SKILL.md` is a skill for Claude Code and other agents: install, draft the architecture layer from the project's docs, run, publish. Copy the `skill/codebreeze` folder into a project's `.claude/skills/` (or `~/.claude/skills/`) to use it.

# codebreeze

A coding and review aid for quickly understanding complex code bases, and for reviewing agentic coding done on several parallel tracks.

codebreeze draws a code base as a map of modules, their dependencies and their public names, each linked to its line on GitHub, pinned to one commit. On a pull request it marks what the PR changes on that same full map. It works with no configuration, and a project can add descriptions of its modules from its own docs or in a `codebreeze/` folder.

Status: being designed. See `design/00-architecture.md`.

## Development

Python 3.11 or newer.

```
pip install -e '.[dev]'
pytest
```

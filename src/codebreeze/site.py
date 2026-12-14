"""Site: writes the output folder, the page and its data (architecture, section 2; design/05)."""

from __future__ import annotations

import json
import re
import shutil
from importlib import resources
from pathlib import Path

from .builder import Graph
from .config import MapConfig, Text
from .host import Links
from .snapshot import Commit

# The data file's format; the page refuses data of another format.
DATA_FORMAT = 1
PAGE = "index.html"
DATA = "data.json"


def write(out: Path, commit: Commit, graph: Graph, config: MapConfig, links: Links | None, name: str) -> None:
    """Writes the page and its data for one commit into `out`, creating it, and replacing an earlier page there."""
    out.mkdir(parents=True, exist_ok=True)
    with resources.as_file(resources.files("codebreeze") / "page" / PAGE) as page:
        shutil.copyfile(page, out / PAGE)
    data = page_data(commit, graph, config, links, name)
    (out / DATA).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def page_data(commit: Commit, graph: Graph, config: MapConfig, links: Links | None, name: str) -> dict:
    """What the page reads (`DATA_FORMAT`): the repository, the commit, the tracks, the modules with their files and
    names, and the dependencies."""
    keys = _keys(list(graph.modules))
    track_keys = _keys([t.id for t in config.tracks])
    return {
        "format": DATA_FORMAT,
        "repo": {"name": links.name if links else name, "home": links.home if links else ""},
        "links": None if links is None else {"file": links.file, "line": links.line, "folder": links.folder},
        "commit": {"id": commit.id, "date": commit.date.date().isoformat()},
        "tracks": [
            {"id": t.id, "key": track_keys[t.id], "name": t.name, "intro": _text(t.intro), "columns": list(t.columns)}
            for t in config.tracks
        ],
        "modules": [
            {
                "id": m.id, "key": keys[m.id], "track": info.track, "label": info.label, "column": info.column,
                "row": info.row, "description": _text(info.description), "tests": list(m.tests),
                "files": [
                    {
                        "path": f.path, "lines": f.facts.lines, "header": f.facts.header, "errors": f.facts.has_errors,
                        "decls": [
                            {"name": d.name, "kind": d.kind.value, "type": d.kind.is_type, "line": d.line,
                             "owner": d.owner, "signature": d.signature, "doc": d.doc}
                            for d in f.facts.decls
                        ],
                    }
                    for f in m.files
                ],
            }
            for m in graph.modules.values()
            for info in [config.modules[m.id]]
        ],
        "dependencies": [[d.source, d.target, d.imports] for d in graph.dependencies],
    }


def _text(text: Text) -> dict:
    return {"text": text.value, "source": text.source.name.lower(), "origin": text.origin}


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()


def _keys(ids: list[str]) -> dict[str, str]:
    """A short key per id for the page's addresses (`#t-<key>`, `#m-<key>`): the id in letters, digits and hyphens,
    with a number added when two ids come out alike."""
    keys: dict[str, str] = {}
    used: set[str] = set()
    for module in sorted(ids):
        base = _slug(module) or "root"
        key, n = base, 2
        while key in used:
            key, n = f"{base}-{n}", n + 1
        used.add(key)
        keys[module] = key
    return keys

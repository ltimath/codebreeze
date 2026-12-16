"""Site: writes the output folder, the page and its data (architecture, section 2; design/05, design/08)."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from collections.abc import Mapping

from .builder import Graph
from .changes import ChangeSet, FileStatus, Mark, NameChange
from .checks import Smell, Status
from .config import MapConfig, ModuleInfo, Text, Track
from .host import Links, PullRequest
from .links import Link
from .notes import ReviewNotes
from .parsers import Decl, FileFacts, NameRef
from .snapshot import Commit

# The data files' format; the page refuses data of another format.
DATA_FORMAT = 1
PAGE = "index.html"
DATA = "data.json"


def pr_data_file(number: int) -> str:
    """The name of PR `number`'s data file, beside the main one."""
    return f"pr-{number}.json"


@dataclass(frozen=True)
class PullRequestMap:
    """What a PR's overlay is drawn from: the PR, its change set, its head's configuration, its review notes (None when
    there are none), the files whose notes may be out of date, each changed or removed name's users (at the head;
    at the base for a removed name), and the smells of its base and head with their status."""

    pr: PullRequest
    changes: ChangeSet
    config: MapConfig
    notes: ReviewNotes | None
    stale_notes: frozenset[str]
    reach: Mapping[NameRef, tuple[Link, ...]]
    smells: tuple[tuple[Smell, Status], ...]


def write(out: Path, commit: Commit, graph: Graph, config: MapConfig, name_links: tuple[Link, ...],
          found: tuple[Smell, ...], links: Links | None, name: str, prs: tuple[PullRequestMap, ...]) -> None:
    """Writes the page, the data of one commit (with the links between its names) and one data file per PR into
    `out`, creating it, and replacing an earlier page there."""
    out.mkdir(parents=True, exist_ok=True)
    with resources.as_file(resources.files("codebreeze") / "page" / PAGE) as page:
        shutil.copyfile(page, out / PAGE)
    module_keys = _keys([*graph.modules, *(m for p in prs for m in p.config.modules)])
    track_keys = _keys([*(t.id for t in config.tracks), *(t.id for p in prs for t in p.config.tracks)])
    _dump(out / DATA, page_data(commit, graph, config, name_links, found, links, name, prs, module_keys, track_keys))
    for p in prs:
        _dump(out / pr_data_file(p.pr.number), pr_data(p, graph, config, module_keys, track_keys))


def page_data(commit: Commit, graph: Graph, config: MapConfig, name_links: tuple[Link, ...], found: tuple[Smell, ...],
              links: Links | None, name: str, prs: tuple[PullRequestMap, ...], module_keys: dict[str, str],
              track_keys: dict[str, str]) -> dict:
    """What the page reads first (`DATA_FORMAT`): the repository, the commit, the tracks, the modules with their files
    and names, the dependencies, the links between names, and the PRs that have their own data file. Every file and
    name gets a number (`fid`, `id`), and a link is `[file, source name or -1 for code outside every name, target
    name, first line, number of uses]`."""
    file_ids: dict[str, int] = {}
    name_ids: dict[NameRef, int] = {}
    for m in graph.modules.values():
        for f in m.files:
            file_ids[f.path] = len(file_ids)
            for d in f.facts.decls:
                name_ids.setdefault(NameRef(f.path, d.owner, d.name), len(name_ids))
    modules = []
    for m_id, m in graph.modules.items():
        files = []
        for f in m.files:
            entry = _file(f.path, f.facts)
            entry["fid"] = file_ids[f.path]
            for d, out in zip(f.facts.decls, entry["decls"]):
                out["id"] = name_ids[NameRef(f.path, d.owner, d.name)]
            files.append(entry)
        modules.append({**_module(m_id, config.modules[m_id], module_keys), "tests": list(m.tests), "files": files})
    return {
        "format": DATA_FORMAT,
        "repo": {"name": links.name if links else name, "home": links.home if links else ""},
        "links": None if links is None else {"file": links.file, "line": links.line, "folder": links.folder},
        "commit": _commit(commit),
        "diagram": _text(config.diagram),
        "tracks": [_track(t, track_keys) for t in config.tracks],
        "modules": modules,
        "dependencies": [[d.source, d.target, d.imports] for d in graph.dependencies],
        "smells": [_smell(s) for s in found],
        "name_links": [
            [file_ids[link.path], name_ids[link.source] if link.source else -1, name_ids[link.target], link.lines[0],
             len(link.lines)]
            for link in name_links if link.path in file_ids and link.target in name_ids
            and (link.source is None or link.source in name_ids)
        ],
        "prs": [
            {"number": p.pr.number, "title": p.pr.title, "state": p.pr.state.value, "file": pr_data_file(p.pr.number)}
            for p in prs
        ],
    }


def pr_data(p: PullRequestMap, graph: Graph, config: MapConfig, module_keys: dict[str, str],
            track_keys: dict[str, str]) -> dict:
    """One PR's overlay (`DATA_FORMAT`): the PR, its base and head, each touched source file at the head (at the base
    when removed) with every name marked new, changed or removed, the other files, the dependencies added and removed,
    and the modules and tracks the head has that the map lacks."""
    cs, pr = p.changes, p.pr
    touched = {f.path for f in cs.files} | {o.path for o in cs.others}

    def users(f_path: str, d: Decl) -> list[dict]:
        """Who uses a changed name, and whether the PR touched their file: one it didn't may need a look."""
        return [{"path": link.path, "owner": link.source.owner if link.source else None,
                 "name": link.source.name if link.source else None, "line": link.lines[0], "count": len(link.lines),
                 "touched": link.path in touched}
                for link in p.reach.get(NameRef(f_path, d.owner, d.name), ())]

    files = []
    for f in cs.files:
        changed = {n.decl: n for n in f.names if n.mark is not Mark.REMOVED}
        removed = [n for n in f.names if n.mark is Mark.REMOVED]
        kept = () if f.status is FileStatus.REMOVED else f.facts.decls
        entry = _file(f.path, f.facts)
        entry["decls"] = [_decl(d, changed.get(d)) for d in kept] + [_decl(n.decl, n) for n in removed]
        for d, out in zip([*kept, *(n.decl for n in removed)], entry["decls"]):
            if "mark" in out:
                out["users"] = users(f.old_path or f.path if out["mark"] == Mark.REMOVED.value else f.path, d)
        entry.update({"old_path": f.old_path, "status": f.status.value, "added": f.added, "removed": f.removed,
                      "module": f.module, "lines_outside_names": f.lines_outside_names,
                      "change": f.kind.value if f.kind else None})
        files.append(entry)
    new_modules = [m for m in p.config.modules if m not in graph.modules]
    known_tracks = {t.id for t in config.tracks}
    return {
        "format": DATA_FORMAT,
        "pr": {"number": pr.number, "title": pr.title, "url": pr.url, "state": pr.state.value, "draft": pr.draft,
               "branch": pr.branch},
        "base": _commit(cs.base),
        "head": _commit(cs.head),
        "files": files,
        "others": [
            {"path": o.path, "old_path": o.old_path, "status": o.status.value, "added": o.added, "removed": o.removed,
             "tests_module": o.tests_module}
            for o in cs.others
        ],
        "dependencies": [[d.source, d.target, d.imports, d.mark.value] for d in cs.dependencies],
        "smells": [{**_smell(s), "status": status.value} for s, status in p.smells],
        "modules_added": list(cs.modules_added),
        "modules_removed": list(cs.modules_removed),
        "new_modules": [_module(m, p.config.modules[m], module_keys) for m in new_modules],
        "new_tracks": [_track(t, track_keys) for t in p.config.tracks if t.id not in known_tracks],
        "notes": None if p.notes is None else {
            "head": p.notes.head, "summary": p.notes.summary,
            "files": {path: {"text": n.text, "names": dict(n.names), "stale": path in p.stale_notes}
                      for path, n in p.notes.files.items()},
        },
    }


def _smell(s: Smell) -> dict:
    return {"kind": s.kind.value, "key": s.key, "modules": list(s.modules), "paths": list(s.paths), "name": s.name,
            "imports": [list(i) for i in s.imports], "why": s.why}


def _commit(commit: Commit) -> dict:
    return {"id": commit.id, "date": commit.date.date().isoformat()}


def _track(t: Track, track_keys: dict[str, str]) -> dict:
    return {"id": t.id, "key": track_keys[t.id], "name": t.name, "intro": _text(t.intro), "columns": list(t.columns)}


def _module(module: str, info: ModuleInfo, module_keys: dict[str, str]) -> dict:
    return {"id": module, "key": module_keys[module], "track": info.track, "label": info.label, "column": info.column,
            "row": info.row, "description": _text(info.description), "owns": _text(info.owns),
            "never": _text(info.never), "references": [{"text": r.text, "path": r.path} for r in info.references]}


def _file(path: str, facts: FileFacts) -> dict:
    return {"path": path, "lines": facts.lines, "header": facts.header, "errors": facts.has_errors,
            "decls": [_decl(d) for d in facts.decls]}


def _decl(d: Decl, change: NameChange | None = None) -> dict:
    out = {"name": d.name, "kind": d.kind.value, "type": d.kind.is_type, "line": d.line, "owner": d.owner,
           "signature": d.signature, "doc": d.doc}
    if change is not None:
        out["mark"] = change.mark.value
        out["change"] = change.kind.value
    return out


def _text(text: Text) -> dict:
    return {"text": text.value, "source": text.source.name.lower(), "origin": text.origin}


def _dump(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()


def _keys(ids: list[str]) -> dict[str, str]:
    """A short key per id for the page's addresses (`#t-<key>`, `#m-<key>`): the id in letters, digits and hyphens,
    with a number added when two ids come out alike."""
    keys: dict[str, str] = {}
    used: set[str] = set()
    for item in sorted(set(ids)):
        base = _slug(item) or "root"
        key, n = base, 2
        while key in used:
            key, n = f"{base}-{n}", n + 1
        used.add(key)
        keys[item] = key
    return keys

"""Defaults: the default layer, worked out from the code alone (architecture, sections 2 and 3; design/03)."""

from __future__ import annotations

import posixpath
import re

from .builder import Dependency, Graph, Mirror, Module
from .config import NO_TEXT, MapConfig, ModuleInfo, Source, Text, Track, mermaid_in
from .parsers.facts import summary
from .snapshot import Snapshot

# Folders whose files are never the project's own code: installed packages and build output.
IGNORED_FOLDERS = frozenset({"node_modules", "build", "dist", "out", ".gradle"})


def module_of(path: str) -> str | None:
    """The default module of a file: its folder, so one module per folder (a Kotlin package, as a rule). Files in an
    ignored folder (`IGNORED_FOLDERS`) are left out; files at the repository's root form the module ``"."``."""
    folder = posixpath.dirname(path)
    if any(part in IGNORED_FOLDERS for part in folder.split("/")):
        return None
    return folder or "."


# Test folder names: a `test` or `tests` folder stands beside `src`; a `__tests__` folder sits inside the folder it tests.
_BESIDE_SRC = frozenset({"test", "tests"})
_INSIDE = "__tests__"


def mirror_of(test_path: str) -> Mirror:
    """`src/test…/` becomes `src/main/` (precise), a `test` or `tests` folder becomes `src` (not precise), a `__tests__`
    folder is dropped (precise), and a test already beside its code stays (precise)."""
    parts = test_path.split("/")
    for i, part in enumerate(parts[:-1]):
        if i > 0 and parts[i - 1] == "src" and part.startswith(("test", "androidTest")):
            return Mirror("/".join(parts[:i] + ["main"] + parts[i + 1:]), True)
        if part in _BESIDE_SRC:
            return Mirror("/".join(parts[:i] + ["src"] + parts[i + 1:]), False)
        if part == _INSIDE:
            return Mirror("/".join(parts[:i] + parts[i + 1:]), True)
    return Mirror(test_path, True)


# Path segments that only say how a build is laid out, left out of a module's label.
_LAYOUT_SEGMENTS = frozenset({"src", "main", "kotlin", "java", "lib"})
# A track has at most this many columns; deeper dependency orders are squeezed into them.
MAX_COLUMNS = 6
# Names a folder's main file goes by, besides the folder's own name.
_MAIN_STEMS = frozenset({"index", "main", "mod", "__init__"})
_README = frozenset({"readme.md", "readme"})
ROOT_TRACK = "."


def default_config(graph: Graph, snapshot: Snapshot) -> MapConfig:
    """The default layer (design/04): one track per top-level folder, columns in dependency order, short labels, and
    descriptions from each folder's README or its main file's opening comment."""
    by_track: dict[str, list[str]] = {}
    for module in graph.modules:
        by_track.setdefault(_track_of(module), []).append(module)
    tracks = []
    modules: dict[str, ModuleInfo] = {}
    for track, members in sorted(by_track.items()):
        tracks.append(Track(track, "(root)" if track == ROOT_TRACK else track, _readme(snapshot, track), ()))
        labels = _labels(track, members)
        columns = _columns(members, graph.dependencies)
        for column in sorted(set(columns.values())):
            in_column = sorted((m for m in members if columns[m] == column), key=lambda m: labels[m])
            for row, module in enumerate(in_column):
                modules[module] = ModuleInfo(track, labels[module], column, row,
                                             _description(snapshot, graph.modules[module]))
    return MapConfig(tuple(tracks), dict(sorted(modules.items())), default_diagram(snapshot))


def _track_of(module: str) -> str:
    return module.split("/")[0] if module != "." else ROOT_TRACK


def _labels(track: str, members: list[str]) -> dict[str, str]:
    """Each module's label: its path in the track without layout segments (`src`, `main`, `kotlin`…), shown as its
    first folder (a sub-project) and the shortest end of the rest that tells it apart within that sub-project. Labels
    that would still be alike show the path within the track instead."""
    segments = {}
    for m in members:
        rest = [] if m in (track, ".") else m.split("/")[1:]
        segments[m] = [s for s in rest if s not in _LAYOUT_SEGMENTS]
    groups: dict[str, list[str]] = {}
    for m, segs in segments.items():
        groups.setdefault(segs[0] if segs else "", []).append(m)
    labels = {}
    for sub, group in groups.items():
        for m in group:
            rest = segments[m][1:]
            if not sub:
                labels[m] = track if track != ROOT_TRACK else "(root)"
            elif len(group) == 1 or not rest:
                labels[m] = sub
            else:
                end = _shortest_distinct_end(rest, [segments[o][1:] for o in group if o != m])
                labels[m] = "/".join([sub, *end])
    taken: dict[str, int] = {}
    for label in labels.values():
        taken[label] = taken.get(label, 0) + 1
    for m, label in labels.items():
        if taken[label] > 1 and m not in (track, "."):
            labels[m] = m[len(track) + 1:]  # two modules would look alike: show the path within the track
    return labels


def _shortest_distinct_end(rest: list[str], others: list[list[str]]) -> list[str]:
    """The fewest last segments of `rest` that no other path ends with; all of `rest` when none are."""
    for n in range(1, len(rest) + 1):
        if all(o[-n:] != rest[-n:] for o in others):
            return rest[-n:]
    return rest


def _columns(members: list[str], dependencies: tuple[Dependency, ...]) -> dict[str, int]:
    """Columns by dependency order within the track: modules that depend on nothing in the track go to the rightmost
    column, and each other module one column left of the deepest module it depends on. Modules that depend on each
    other share a column. More than `MAX_COLUMNS` columns are squeezed in proportionally."""
    inside = set(members)
    edges = {m: set() for m in members}
    for d in dependencies:
        if d.source in inside and d.target in inside:
            edges[d.source].add(d.target)
    component = _components(members, edges)
    comp_edges: dict[int, set[int]] = {c: set() for c in set(component.values())}
    for s, targets in edges.items():
        for t in targets:
            if component[s] != component[t]:
                comp_edges[component[s]].add(component[t])
    height: dict[int, int] = {}

    def height_of(c: int) -> int:
        if c not in height:
            height[c] = 1 + max((height_of(t) for t in comp_edges[c]), default=-1)
        return height[c]

    top = max((height_of(c) for c in comp_edges), default=0)
    columns = {m: top - height_of(component[m]) for m in members}
    if top + 1 > MAX_COLUMNS:
        columns = {m: round(c * (MAX_COLUMNS - 1) / top) for m, c in columns.items()}
    return columns


def _components(members: list[str], edges: dict[str, set[str]]) -> dict[str, int]:
    """Strongly connected components (Kosaraju): modules that reach each other get the same number."""
    order: list[str] = []
    seen: set[str] = set()
    for start in sorted(members):
        if start in seen:
            continue
        seen.add(start)
        stack = [(start, iter(sorted(edges[start])))]
        while stack:
            node, it = stack[-1]
            nxt = next((t for t in it if t not in seen), None)
            if nxt is None:
                stack.pop()
                order.append(node)
            else:
                seen.add(nxt)
                stack.append((nxt, iter(sorted(edges[nxt]))))
    reverse: dict[str, set[str]] = {m: set() for m in members}
    for s, targets in edges.items():
        for t in targets:
            reverse[t].add(s)
    component: dict[str, int] = {}
    for start in reversed(order):
        if start in component:
            continue
        number = len(set(component.values()))
        todo = [start]
        component[start] = number
        while todo:
            node = todo.pop()
            for s in reverse[node]:
                if s not in component:
                    component[s] = number
                    todo.append(s)
    return component


def _readme(snapshot: Snapshot, folder: str) -> Text:
    """The first paragraph of the folder's README, or no text."""
    for path in sorted(snapshot.paths):
        if posixpath.dirname(path) == ("" if folder == "." else folder) and posixpath.basename(path).lower() in _README:
            words = _first_paragraph(snapshot.text(path) or "")
            if words:
                return Text(summary(words), Source.CODE, path)
    return Text("", Source.CODE, "")


def _first_paragraph(markdown: str) -> str:
    lines: list[str] = []
    for line in markdown.splitlines():
        stripped = line.strip()
        if not stripped:
            if lines:
                break
            continue
        if stripped.startswith(("#", "![", "[![", "<", "---", "```")):
            if lines:
                break
            continue
        lines.append(stripped)
    return " ".join(lines)


def _description(snapshot: Snapshot, module: Module) -> Text:
    """The module's README; else its main file's description (`index`, `main`, or named like its folder); else the
    description of its largest file that has one."""
    readme = _readme(snapshot, module.id)
    if readme.value:
        return readme
    folder = posixpath.basename(module.id).lower()
    described = [f for f in module.files if f.facts.header]
    main = [f for f in described if posixpath.basename(f.path).split(".")[0].lower() in _MAIN_STEMS | {folder}]
    if main:
        return Text(main[0].facts.header, Source.CODE, main[0].path)
    if described:
        sizes = {e.path: e.size for e in snapshot.files}
        largest = max(described, key=lambda f: (sizes[f.path], f.path))
        return Text(largest.facts.header, Source.CODE, largest.path)
    return Text("", Source.CODE, "")


# Where a project keeps its system diagram, by file name: architecture docs first, then the root README.
_ARCHITECTURE_DOC = re.compile(r"(^|/)[^/]*architecture[^/]*\.md$", re.I)


def default_diagram(snapshot: Snapshot) -> Text:
    """The project's system diagram: the first Mermaid diagram in an architecture doc (any Markdown file with
    "architecture" in its name, by path), else in the root README; no text when there is none."""
    candidates = sorted(p for p in snapshot.paths if _ARCHITECTURE_DOC.search(p))
    candidates += [p for p in ("README.md", "readme.md") if p in snapshot.paths]
    for path in candidates:
        found = mermaid_in(snapshot.text(path) or "", Source.DOCS, path)
        if found.value:
            return found
    return NO_TEXT

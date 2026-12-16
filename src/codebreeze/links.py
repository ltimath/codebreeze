"""Links: every use of a public name resolved to the name it names, so each name has its "used by" and "uses"
(architecture, section 5; design/13)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .builder import Graph
from .parsers import LANGUAGES, FileFacts, NameRef
from .parsers.facts import enclosing
from .parsers.project import Project


@dataclass(frozen=True)
class Link:
    """`source` (a public name, or None for code in `path` outside every public name) uses `target`, on `lines` of
    `path`."""

    path: str
    source: NameRef | None
    target: NameRef
    lines: tuple[int, ...]


def name_links(graph: Graph, project: Project) -> tuple[Link, ...]:
    """Every link between the graph's public names, found by name (each language's linker), sorted by file, then by
    source and target. A name's use of itself (a recursive call, its own type in its signature) isn't a link."""
    by_language: dict = defaultdict(dict)
    for module in graph.modules.values():
        for f in module.files:
            by_language[f.language][f.path] = f.facts
    found: dict[tuple[str, NameRef | None, NameRef], set[int]] = defaultdict(set)
    for language in LANGUAGES:
        facts: dict[str, FileFacts] = by_language.get(language.name, {})
        if not facts:
            continue
        link = language.linker(facts, project)
        for path, f in facts.items():
            for use in f.uses:
                target = link(path, use)
                if target is None:
                    continue
                source = enclosing(f.decls, use.line, path)
                if source != target:
                    found[(path, source, target)].add(use.line)

    def order(key: tuple[str, NameRef | None, NameRef]) -> tuple:
        path, source, target = key
        return (path, (source.owner or "", source.name) if source else ("", ""), target.path, target.owner or "",
                target.name)

    return tuple(Link(p, s, t, tuple(sorted(found[(p, s, t)]))) for p, s, t in sorted(found, key=order))

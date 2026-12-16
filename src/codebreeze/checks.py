"""Checks: the code smells and map gaps a reviewer should see, and on a PR which ones it adds, fixes or leaves
(architecture, sections 2 and 6; design/14)."""

from __future__ import annotations

import enum
from collections import defaultdict
from dataclasses import dataclass

from .builder import Graph
from .config import MapConfig
from .defaults import components


class SmellKind(enum.Enum):
    """What kind of smell."""

    CYCLE = "cycle"
    SAME_NAME = "same name twice"
    UNREADABLE = "unreadable file"
    NO_DESCRIPTION = "no description"
    FORBIDDEN = "forbidden dependency"


class Status(enum.Enum):
    """A smell on a PR: the PR adds it, removes it, or it was there before."""

    NEW = "new"
    FIXED = "fixed"
    EXISTING = "already there"


@dataclass(frozen=True)
class Smell:
    """One smell: its kind; a key that names it the same way on both sides of a PR; the modules it involves; the files
    (an unreadable file, the files declaring a name twice); the name it is about (same name twice); the imports that
    make it, as (importer, imported, imports) (a cycle's closing imports, a forbidden import); and why (a project
    rule's reason)."""

    kind: SmellKind
    key: str
    modules: tuple[str, ...]
    paths: tuple[str, ...] = ()
    name: str = ""
    imports: tuple[tuple[str, str, int], ...] = ()
    why: str = ""


def smells(graph: Graph, config: MapConfig) -> tuple[Smell, ...]:
    """Every smell of one commit, by kind then key."""
    found = [*_cycles(graph, config), *_same_names(graph, config), *_unreadable(graph), *_undescribed(config),
             *_forbidden(graph, config)]
    return tuple(sorted(found, key=lambda s: (list(SmellKind).index(s.kind), s.key)))


def compared(base: tuple[Smell, ...], head: tuple[Smell, ...]) -> tuple[tuple[Smell, Status], ...]:
    """Each smell of a PR's base or head with its status: new at the head, fixed (only at the base), or already there.
    New ones first, then fixed, then the rest."""
    before = {s.key for s in base}
    after = {s.key for s in head}
    out = [(s, Status.NEW if s.key not in before else Status.EXISTING) for s in head]
    out += [(s, Status.FIXED) for s in base if s.key not in after]
    order = [Status.NEW, Status.FIXED, Status.EXISTING]
    return tuple(sorted(out, key=lambda x: order.index(x[1])))


def _cycles(graph: Graph, config: MapConfig) -> list[Smell]:
    """Each group of modules that import each other, directly or through others, with the imports that close it: those
    going against the track's layers (into a column further left, or into another track); for a two-way pair within
    one column, its weaker side; and when neither finds one, the group's weakest import."""
    modules = list(graph.modules)
    edges: dict[str, set[str]] = {m: set() for m in modules}
    counts: dict[tuple[str, str], int] = {}
    for d in graph.dependencies:
        edges[d.source].add(d.target)
        counts[(d.source, d.target)] = d.imports
    groups: dict[int, list[str]] = defaultdict(list)
    for module, number in components(modules, edges).items():
        groups[number].append(module)

    def weaker(x: tuple[str, str, int], y: tuple[str, str, int]) -> tuple[str, str, int]:
        return min(x, y, key=lambda e: (e[2], e[0], e[1]))

    out = []
    for members in groups.values():
        if len(members) < 2:
            continue
        inside = set(members)
        within = [(s, t, n) for (s, t), n in counts.items() if s in inside and t in inside]
        closing = set()
        for s, t, n in within:
            a, b = config.modules[s], config.modules[t]
            if a.track != b.track or b.column < a.column:
                closing.add((s, t, n))
            elif b.column == a.column and (t, s) in counts:
                closing.add(weaker((s, t, n), (t, s, counts[(t, s)])))
        if not closing:
            closing.add(min(within, key=lambda e: (e[2], e[0], e[1])))
        members.sort()
        out.append(Smell(SmellKind.CYCLE, "cycle:" + "|".join(members), tuple(members),
                         imports=tuple(sorted(closing))))
    return out


def _same_names(graph: Graph, config: MapConfig) -> list[Smell]:
    """A top-level public name declared in two or more modules of one track: often two helpers doing one job."""
    where: dict[tuple[str, str], dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for module in graph.modules.values():
        track = config.modules[module.id].track
        for f in module.files:
            for d in f.facts.decls:
                if d.owner is None:
                    where[(track, d.name)][module.id].append(f.path)
    return [Smell(SmellKind.SAME_NAME, f"name:{track}:{name}", tuple(sorted(by)),
                  tuple(sorted(p for ps in by.values() for p in ps)), name)
            for (track, name), by in where.items() if len(by) > 1]


def _unreadable(graph: Graph) -> list[Smell]:
    """A file the parser met syntax errors in: its list of names may be incomplete."""
    return [Smell(SmellKind.UNREADABLE, f"file:{f.path}", (m.id,), (f.path,))
            for m in graph.modules.values() for f in m.files if f.facts.has_errors]


def _undescribed(config: MapConfig) -> list[Smell]:
    """A module nothing describes: no README, no file comment, no stated or drafted description."""
    return [Smell(SmellKind.NO_DESCRIPTION, f"undescribed:{m}", (m,))
            for m, info in config.modules.items() if not info.description.value]


def _forbidden(graph: Graph, config: MapConfig) -> list[Smell]:
    """An import a project rule forbids (`[[forbid]]` in `config.toml`)."""
    return [Smell(SmellKind.FORBIDDEN, f"forbid:{d.source}>{d.target}", (d.source, d.target),
                  imports=((d.source, d.target, d.imports),), why=rule.why)
            for d in graph.dependencies for rule in config.forbidden if rule.forbids(d.source, d.target)]

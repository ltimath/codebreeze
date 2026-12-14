"""Module builder: files into modules, imports into dependencies between modules (architecture, section 2; design/03)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from .parsers import FileFacts, LanguageName, LanguageParser, language_for
from .snapshot import Snapshot

ModuleOf = Callable[[str], str | None]
"""The module a source file belongs to, by its path; None leaves the file out of the map."""


@dataclass(frozen=True)
class SourceFile:
    """One parsed source file of a module."""

    path: str
    language: LanguageName
    facts: FileFacts


@dataclass(frozen=True)
class Module:
    """A module: its id (the rule that grouped its files chose it) and its files, sorted by path."""

    id: str
    files: tuple[SourceFile, ...]


@dataclass(frozen=True)
class Dependency:
    """`source` imports from `target`: how many imports, one per importing file and import line."""

    source: str
    target: str
    imports: int


@dataclass(frozen=True)
class Graph:
    """The modules of one commit, sorted by id, and the dependencies between them, sorted by source then target."""

    modules: Mapping[str, Module]
    dependencies: tuple[Dependency, ...]


def build(snapshot: Snapshot, module_of: ModuleOf) -> Graph:
    """Parses every source file a parser reads, leaving out test files and files `module_of` leaves out, groups them
    into modules, and counts the imports from each module into each other module. An import that names no project
    file (a library) or a file of the same module counts for nothing."""
    parsed: dict[str, tuple[LanguageParser, str, FileFacts]] = {}
    for entry in snapshot.files:
        language = language_for(entry.path)
        if language is None or language.is_test(entry.path):
            continue
        module = module_of(entry.path)
        if module is None:
            continue
        text = snapshot.text(entry.path)
        if text is None:
            continue
        parsed[entry.path] = (language, module, language.parse(entry.path, text))

    resolvers = {}
    for language in {lang for lang, _, _ in parsed.values()}:
        facts = {path: f for path, (lang, _, f) in parsed.items() if lang is language}
        resolvers[language.name] = language.resolver(facts, snapshot)

    counts: Counter[tuple[str, str]] = Counter()
    for path, (language, module, facts) in parsed.items():
        resolve = resolvers[language.name]
        for imported in facts.imports:
            targets = {parsed[t][1] for t in resolve(imported, path) if t in parsed}
            for target in targets - {module}:
                counts[(module, target)] += 1

    files: dict[str, list[SourceFile]] = {}
    for path, (language, module, facts) in sorted(parsed.items()):
        files.setdefault(module, []).append(SourceFile(path, language.name, facts))
    modules = {m: Module(m, tuple(fs)) for m, fs in sorted(files.items())}
    deps = tuple(Dependency(s, t, n) for (s, t), n in sorted(counts.items()))
    return Graph(modules, deps)

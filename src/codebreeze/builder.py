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
class Mirror:
    """Where a test file would sit beside the code it tests, and whether that place is precise. Gradle's `src/test`,
    a `__tests__` folder and a test beside its code mirror their code's folders exactly; a `test` or `tests` folder
    often doesn't, so what the test imports says more."""

    path: str
    precise: bool


MirrorOf = Callable[[str], Mirror]
"""Where a test file would sit beside the code it tests, and whether that place is precise."""


@dataclass(frozen=True)
class SourceFile:
    """One parsed source file of a module."""

    path: str
    language: LanguageName
    facts: FileFacts


@dataclass(frozen=True)
class Module:
    """A module: its id (the rule that grouped its files chose it), its files, and its test files, each sorted by path."""

    id: str
    files: tuple[SourceFile, ...]
    tests: tuple[str, ...]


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


def build(snapshot: Snapshot, module_of: ModuleOf, mirror_of: MirrorOf) -> Graph:
    """Parses every source file a parser reads, leaving out files `module_of` leaves out, groups them into modules, and
    counts the imports from each module into each other module. An import that names no project file (a library) or a
    file of the same module counts for nothing.

    Test files are not part of the map. Each is counted for one module: the module of its mirrored path when the mirror
    is precise; else the module it imports from most (ties go to the first by id); else the module of its mirrored
    path; else none."""
    parsed: dict[str, tuple[LanguageParser, str, FileFacts]] = {}
    tests: dict[str, tuple[LanguageParser, FileFacts]] = {}
    for entry in snapshot.files:
        language = language_for(entry.path)
        if language is None or module_of(entry.path) is None:
            continue
        text = snapshot.text(entry.path)
        if text is None:
            continue
        facts = language.parse(entry.path, text)
        if language.is_test(entry.path):
            tests[entry.path] = (language, facts)
        else:
            parsed[entry.path] = (language, module_of(entry.path), facts)

    resolvers = {}
    for language in {lang for lang, _, _ in parsed.values()}:
        facts = {path: f for path, (lang, _, f) in parsed.items() if lang is language}
        resolvers[language.name] = language.resolver(facts, snapshot)

    def imported_modules(path: str, language: LanguageParser, facts: FileFacts) -> Counter[str]:
        """How many of `path`'s import lines name each module."""
        resolve = resolvers.get(language.name)
        found: Counter[str] = Counter()
        if resolve is None:
            return found
        for imported in facts.imports:
            found.update({parsed[t][1] for t in resolve(imported, path) if t in parsed})
        return found

    counts: Counter[tuple[str, str]] = Counter()
    for path, (language, module, facts) in parsed.items():
        for target, n in imported_modules(path, language, facts).items():
            if target != module:
                counts[(module, target)] += n

    modules_found = {m for _, m, _ in parsed.values()}
    test_files: dict[str, list[str]] = {}
    for path, (language, facts) in sorted(tests.items()):
        mirror = mirror_of(path)
        mirrored = module_of(mirror.path)
        imported = imported_modules(path, language, facts)
        if mirror.precise and mirrored in modules_found:
            home = mirrored
        elif imported:
            home = min(imported, key=lambda m: (-imported[m], m))
        elif mirrored in modules_found:
            home = mirrored
        else:
            home = None
        if home is not None:
            test_files.setdefault(home, []).append(path)

    files: dict[str, list[SourceFile]] = {}
    for path, (language, module, facts) in sorted(parsed.items()):
        files.setdefault(module, []).append(SourceFile(path, language.name, facts))
    modules = {m: Module(m, tuple(fs), tuple(test_files.get(m, ()))) for m, fs in sorted(files.items())}
    deps = tuple(Dependency(s, t, n) for (s, t), n in sorted(counts.items()))
    return Graph(modules, deps)

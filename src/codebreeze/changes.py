"""Change set: what a pull request changes, against where it left the main branch (architecture, section 2;
design/07)."""

from __future__ import annotations

import enum
import re
import subprocess
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .builder import Graph
from .parsers import Decl, FileFacts
from .snapshot import Commit


class FileStatus(enum.Enum):
    """What happened to a file."""

    ADDED = "added"
    CHANGED = "changed"
    REMOVED = "removed"
    RENAMED = "renamed"


class ChangeKind(enum.Enum):
    """Whether a change touches code, or only comments (doc comments included) and blank lines."""

    CODE = "code"
    COMMENTS = "comments only"


class Mark(enum.Enum):
    """What happened to a public name, or a dependency."""

    NEW = "new"
    CHANGED = "changed"
    REMOVED = "removed"


@dataclass(frozen=True)
class NameChange:
    """A public name the PR adds, changes or removes: as it is at the head (at the base when removed), and whether its
    code changed or only its comments."""

    decl: Decl
    mark: Mark
    kind: ChangeKind


@dataclass(frozen=True)
class FileChange:
    """A source file the PR touches: its path (at the head; at the base when removed), its old path when renamed, the
    lines added and removed, its module, its facts (at the head; at the base when removed), its changed names, how
    many of its changed lines lie outside every public name (private code, imports, comments), and whether its code
    changed or only its comments (None when only its path changed)."""

    path: str
    old_path: str | None
    status: FileStatus
    added: int
    removed: int
    module: str
    facts: FileFacts
    names: tuple[NameChange, ...]
    lines_outside_names: int
    kind: ChangeKind | None


@dataclass(frozen=True)
class OtherChange:
    """Any other file the PR touches (docs, tests, config): its path, old path, lines, and the module it tests, if it
    is a test file the map counts."""

    path: str
    old_path: str | None
    status: FileStatus
    added: int
    removed: int
    tests_module: str | None


@dataclass(frozen=True)
class DependencyChange:
    """A dependency between modules that the PR adds (counted at the head) or removes (counted at the base)."""

    source: str
    target: str
    imports: int
    mark: Mark


@dataclass(frozen=True)
class ChangeSet:
    """Everything a PR changes, between its base (where it left the main branch) and its head."""

    base: Commit
    head: Commit
    files: tuple[FileChange, ...]
    others: tuple[OtherChange, ...]
    dependencies: tuple[DependencyChange, ...]
    modules_added: tuple[str, ...]
    modules_removed: tuple[str, ...]


# git's status letters: added, copied (a new file), modified, type changed (a change), deleted, renamed. Any other
# letter (git keeps a few for states a diff between two commits doesn't produce) counts as a change.
_STATUS = {"A": FileStatus.ADDED, "C": FileStatus.ADDED, "M": FileStatus.CHANGED, "T": FileStatus.CHANGED,
           "D": FileStatus.REMOVED, "R": FileStatus.RENAMED}
_TWO_PATHS = frozenset({"R", "C"})
_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)


@dataclass(frozen=True)
class _Hunks:
    """A file's changed lines: at the head, at the base, and the head lines on both sides of a pure deletion."""

    head: frozenset[int]
    base: frozenset[int]
    near: frozenset[int]


@dataclass(frozen=True)
class _Touched:
    path: str
    old_path: str | None
    status: FileStatus


def change_set(repo: Path, base: Commit, head: Commit, base_graph: Graph, head_graph: Graph) -> ChangeSet:
    """What changes from `base` to `head`, given each side's graph. Both commits must be in the clone."""
    touched = _touched(repo, base.id, head.id)
    lines = _line_counts(repo, base.id, head.id)
    head_files = {f.path: (m.id, f) for m in head_graph.modules.values() for f in m.files}
    base_files = {f.path: (m.id, f) for m in base_graph.modules.values() for f in m.files}
    head_tests = {t: m.id for m in head_graph.modules.values() for t in m.tests}
    base_tests = {t: m.id for m in base_graph.modules.values() for t in m.tests}

    files, others = [], []
    for t in touched:
        added, removed = lines.get(t.path, (0, 0))
        at_head = head_files.get(t.path) if t.status is not FileStatus.REMOVED else None
        at_base = base_files.get(t.old_path or t.path) if t.status is not FileStatus.ADDED else None
        if at_head is None and at_base is None:
            tested = head_tests.get(t.path) or base_tests.get(t.old_path or t.path)
            others.append(OtherChange(t.path, t.old_path, t.status, added, removed, tested))
            continue
        module, source = at_head or at_base
        if at_head is not None and at_base is not None:
            after, before = at_head[1].facts, at_base[1].facts
            hunks = _changed_lines(repo, base.id, head.id, t)
            names = _compared(before, after, hunks)
            covered = set().union(*(_lines(d) for d in after.decls))
            outside = len((hunks.head | hunks.near) - covered)
            code = (hunks.head - after.quiet_lines) or (hunks.base - before.quiet_lines)
            kind = ChangeKind.CODE if code else ChangeKind.COMMENTS if hunks.head or hunks.base else None
        else:
            mark = Mark.NEW if at_head is not None else Mark.REMOVED
            names = tuple(NameChange(d, mark, ChangeKind.CODE) for d in source.facts.decls)
            outside = 0
            whole = set(range(1, source.facts.lines + 1))
            kind = ChangeKind.CODE if whole - source.facts.quiet_lines else ChangeKind.COMMENTS
        files.append(FileChange(t.path, t.old_path, t.status, added, removed, module, source.facts, names, outside,
                                kind))

    def deps(graph: Graph) -> dict[tuple[str, str], int]:
        return {(d.source, d.target): d.imports for d in graph.dependencies}

    head_deps, base_deps = deps(head_graph), deps(base_graph)
    dependencies = [DependencyChange(s, t, n, Mark.NEW) for (s, t), n in head_deps.items() if (s, t) not in base_deps]
    dependencies += [DependencyChange(s, t, n, Mark.REMOVED) for (s, t), n in base_deps.items()
                     if (s, t) not in head_deps]
    return ChangeSet(
        base, head, tuple(files), tuple(others),
        tuple(sorted(dependencies, key=lambda d: (d.source, d.target))),
        tuple(sorted(set(head_graph.modules) - set(base_graph.modules))),
        tuple(sorted(set(base_graph.modules) - set(head_graph.modules))),
    )


def _compared(before_facts: FileFacts, after_facts: FileFacts, hunks: _Hunks) -> tuple[NameChange, ...]:
    """The names a file's change adds, changes or removes. A name is changed when its signature or doc summary differs,
    or a changed line falls in its own lines (its declaration without the lines of its members), on either side. Its
    code changed when its signature differs or a changed line of its own isn't a quiet line (design/12); otherwise
    only its comments changed."""
    before, after = _keyed(before_facts.decls), _keyed(after_facts.decls)
    out = []
    for key, decl in after.items():
        old = before.get(key)
        if old is None:
            out.append(NameChange(decl, Mark.NEW, ChangeKind.CODE))
            continue
        own_after, own_before = _own_lines(decl, after_facts.decls), _own_lines(old, before_facts.decls)
        touched = (hunks.head | hunks.near) & own_after or hunks.base & own_before
        if old.signature == decl.signature and old.doc == decl.doc and not touched:
            continue
        code = (old.signature != decl.signature or (hunks.head & own_after) - after_facts.quiet_lines
                or (hunks.base & own_before) - before_facts.quiet_lines)
        out.append(NameChange(decl, Mark.CHANGED, ChangeKind.CODE if code else ChangeKind.COMMENTS))
    out += [NameChange(d, Mark.REMOVED, ChangeKind.CODE) for key, d in before.items() if key not in after]
    return tuple(out)


def _keyed(decls: tuple[Decl, ...]) -> dict[tuple, Decl]:
    """Names keyed by owner, name and kind, numbered in order when a file declares the same one twice (overloads)."""
    seen: Counter[tuple] = Counter()
    out = {}
    for d in decls:
        key = (d.owner, d.name, d.kind)
        seen[key] += 1
        out[key + (seen[key],)] = d
    return out


def _lines(decl: Decl) -> set[int]:
    return set(range(decl.first_line, decl.last_line + 1))


def _own_lines(decl: Decl, decls: tuple[Decl, ...]) -> set[int]:
    lines = _lines(decl)
    if decl.owner is None:
        for member in decls:
            if member.owner == decl.name:
                lines -= _lines(member)
    return lines


def _changed_lines(repo: Path, base: str, head: str, t: _Touched) -> _Hunks:
    """A file's changed lines on each side, and the head lines on both sides of where a pure deletion was."""
    paths = [t.old_path, t.path] if t.old_path else [t.path]
    out = _git(repo, "diff", "-U0", "--no-color", "-M", base, head, "--", *paths)
    head_lines: set[int] = set()
    base_lines: set[int] = set()
    near: set[int] = set()
    for m in _HUNK.finditer(out):
        old_start, old_count = int(m.group(1)), int(m.group(2) or 1)
        start, count = int(m.group(3)), int(m.group(4) or 1)
        base_lines.update(range(old_start, old_start + old_count))
        if count:
            head_lines.update(range(start, start + count))
        else:
            near.update((start, start + 1))
    return _Hunks(frozenset(head_lines), frozenset(base_lines), frozenset(near))


def _touched(repo: Path, base: str, head: str) -> list[_Touched]:
    fields = _git(repo, "diff", "--name-status", "-z", "-M", base, head).split("\0")
    out, i = [], 0
    while i < len(fields) - 1:
        letter = fields[i][0]
        status = _STATUS.get(letter, FileStatus.CHANGED)
        if letter in _TWO_PATHS:
            out.append(_Touched(fields[i + 2], fields[i + 1] if status is FileStatus.RENAMED else None, status))
            i += 3
        else:
            out.append(_Touched(fields[i + 1], None, status))
            i += 2
    return sorted(out, key=lambda t: t.path)


def _line_counts(repo: Path, base: str, head: str) -> dict[str, tuple[int, int]]:
    """Lines added and removed per path (at the head); binary files count 0."""
    fields = _git(repo, "diff", "--numstat", "-z", "-M", base, head).split("\0")
    out, i = {}, 0
    while i < len(fields) - 1:
        added, removed, path = fields[i].split("\t", 2)
        if path:
            i += 1
        else:  # a rename: the old and new paths follow
            path = fields[i + 2]
            i += 3
        out[path] = (int(added) if added != "-" else 0, int(removed) if removed != "-" else 0)
    return out


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True,
                          encoding="utf-8", errors="surrogateescape").stdout

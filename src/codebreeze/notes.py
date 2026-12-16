"""Review notes: why a PR changes each file and, where useful, each name, written by an agent (architecture, section
2, "Review notes"; design/12)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from .changes import ChangeSet

_HEAD = re.compile(r"^Head:\s*([0-9a-f]{7,40})\s*$", re.I)
_FILE = re.compile(r"^##\s+File:\s*(.+?)\s*$")
_NAME = re.compile(r"^###\s+(.+?)\s*$")


def notes_file(number: int) -> str:
    """The name of PR `number`'s notes file in a notes folder."""
    return f"pr-{number}.md"


@dataclass(frozen=True)
class FileNote:
    """Why a file changed, and why some of its names did, by name (`Owner.name` for a member)."""

    text: str
    names: Mapping[str, str]


@dataclass(frozen=True)
class ReviewNotes:
    """A PR's notes: the head they were written for (None when not given), the overall note, and the files'."""

    head: str | None
    summary: str
    files: Mapping[str, FileNote]


def read_notes(text: str) -> ReviewNotes:
    """Notes from their Markdown: an optional `Head: <commit>` line, the overall note, then `## File: <path>` sections,
    each with its note and `### <name>` sections. Paragraphs are kept, separated by a blank line."""
    head = None
    summary: list[str] = []
    files: dict[str, tuple[list[str], dict[str, list[str]]]] = {}
    current_file: str | None = None
    current_name: str | None = None
    for line in text.splitlines():
        if current_file is None and head is None and _HEAD.match(line):
            head = _HEAD.match(line).group(1)
            continue
        if m := _FILE.match(line):
            current_file, current_name = m.group(1), None
            files.setdefault(current_file, ([], {}))
            continue
        if current_file is not None and (m := _NAME.match(line)):
            current_name = m.group(1)
            files[current_file][1].setdefault(current_name, [])
            continue
        if current_file is None:
            summary.append(line)
        elif current_name is None:
            files[current_file][0].append(line)
        else:
            files[current_file][1][current_name].append(line)
    return ReviewNotes(head, _paragraphs(summary), {
        path: FileNote(_paragraphs(text_lines), {n: _paragraphs(ls) for n, ls in names.items()})
        for path, (text_lines, names) in files.items()
    })


def name_key(owner: str | None, name: str) -> str:
    """How notes name a public name: `Owner.name` for a member, else the name. A member's bare name works too."""
    return f"{owner}.{name}" if owner else name


def _paragraphs(lines: list[str]) -> str:
    """Lines joined into paragraphs: a blank line separates them, other line breaks become spaces."""
    paragraphs, current = [], []
    for line in lines:
        if line.strip():
            current.append(line.strip())
        elif current:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return "\n\n".join(paragraphs)


def checked(notes: ReviewNotes, changes: ChangeSet) -> list[str]:
    """What the notes describe that the PR doesn't change: a file it doesn't touch, or a name it doesn't change."""
    problems = []
    touched = {f.path: f for f in changes.files} | {o.path: None for o in changes.others}
    for path, note in notes.files.items():
        if path not in touched:
            problems.append(f"notes: the PR doesn't touch {path}")
            continue
        changed = touched[path]
        names = [n.decl for n in changed.names] if changed else []
        known = {name_key(d.owner, d.name) for d in names} | {d.name for d in names}
        for name in note.names:
            if name not in known:
                problems.append(f"notes: {path}: the PR doesn't change a name {name!r}")
    return problems

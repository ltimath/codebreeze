"""Configuration: what codebreeze knows about a project's tracks and modules, and where each value came from
(architecture, sections 2 and 3; design/04). The default layer fills every field; the implied and explicit layers
override fields one by one."""

from __future__ import annotations

import enum
from collections.abc import Mapping
from dataclasses import dataclass


class Source(enum.Enum):
    """Which layer a value came from, so the page can say how far to trust it."""

    CODE = "from the code"
    DOCS = "from the project's docs"
    STATED = "stated"


@dataclass(frozen=True)
class Text:
    """A piece of text and where it came from: its layer, and the file it was read from ("" when none)."""

    value: str
    source: Source
    origin: str


@dataclass(frozen=True)
class Track:
    """A part of the project drawn as one map: its id, its name, its introduction, and its column headings from left
    to right (empty when the columns have no names)."""

    id: str
    name: str
    intro: Text
    columns: tuple[str, ...]


@dataclass(frozen=True)
class ModuleInfo:
    """What the map shows about one module: its track, its short label, its column (0 is the leftmost), its position
    in that column, and its description."""

    track: str
    label: str
    column: int
    row: int
    description: Text


@dataclass(frozen=True)
class MapConfig:
    """The tracks in drawing order, and every module's information."""

    tracks: tuple[Track, ...]
    modules: Mapping[str, ModuleInfo]

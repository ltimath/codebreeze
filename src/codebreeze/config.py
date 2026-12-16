"""Configuration: what codebreeze knows about a project's tracks and modules, and where each value came from
(architecture, sections 2 and 3; design/04). The default layer fills every field; the implied and explicit layers
override fields one by one."""

from __future__ import annotations

import enum
import re
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace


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
class Reference:
    """A pointer from a module to where it is specified ("design/11-sale.md", "build spec 3"), and the project file it
    names, when it names one."""

    text: str
    path: str | None


NO_TEXT = Text("", Source.CODE, "")


@dataclass(frozen=True)
class ModuleInfo:
    """What the map shows about one module: its track, its short label, its column (0 is the leftmost), its position
    in that column, its description, what it owns and must never do, and where it is specified."""

    track: str
    label: str
    column: int
    row: int
    description: Text
    owns: Text = NO_TEXT
    never: Text = NO_TEXT
    references: tuple[Reference, ...] = ()


@dataclass(frozen=True)
class Forbid:
    """A project's rule: modules matching `source` must never import modules matching `target` (module-id patterns:
    `*` within a folder, `**` across folders), and why."""

    source: str
    target: str
    why: str

    def forbids(self, importer: str, imported: str) -> bool:
        return bool(_glob(self.source).match(importer)) and bool(_glob(self.target).match(imported))


@dataclass(frozen=True)
class MapConfig:
    """The tracks in drawing order, every module's information, the system diagram (Mermaid; empty when none), and the
    project's forbidden dependencies."""

    tracks: tuple[Track, ...]
    modules: Mapping[str, ModuleInfo]
    diagram: Text = NO_TEXT
    forbidden: tuple[Forbid, ...] = ()


# ---- a layer's files (design/10) ----

LAYER_FOLDER = "codebreeze"
SETTINGS = "config.toml"
_HEADING = re.compile(r"^(#{1,3})\s+(Track|Module):\s*(.+?)\s*$")
_FIELD_LINE = re.compile(r"^([A-Za-z][A-Za-z ]*):\s*(.*)$")
_MERMAID = re.compile(r"```mermaid[^\n]*\n(.*?)```", re.S)


class Key(enum.Enum):
    """The fields a track or module section can state, by the word written before the colon."""

    NAME = "name"
    COLUMNS = "columns"
    LABEL = "label"
    COLUMN = "column"
    TRACK = "track"
    OWNS = "owns"
    NEVER = "never"
    SEE = "see"


class Subject(enum.Enum):
    """What a section of a layer's Markdown describes."""

    TRACK = "track"
    MODULE = "module"


@dataclass(frozen=True)
class Section:
    """One `# Track: <id>` or `## Module: <id>` section: its fields, its prose on one line, and the file and line it
    starts at."""

    subject: Subject
    id: str
    fields: Mapping[Key, str]
    prose: str
    path: str
    line: int

    @property
    def where(self) -> str:
        return f"{self.path}:{self.line}"


def _glob(pattern: str) -> re.Pattern:
    """A path pattern as a regular expression: `**` matches across folders, `*` and `?` within one folder. A pattern
    ending in `/**` matches the folder itself too (`m/core/**` matches the module `m/core`)."""
    out, tail = "", ""
    if pattern.endswith("/**"):
        pattern, tail = pattern[:-3], "(?:/.*)?"
    for part in re.split(r"(\*\*/?|\*|\?)", pattern):
        if part.startswith("**"):
            out += "(?:.*/)?" if part.endswith("/") else ".*"
        elif part == "*":
            out += "[^/]*"
        elif part == "?":
            out += "[^/]"
        else:
            out += re.escape(part)
    return re.compile(out + tail + r"\Z")


@dataclass(frozen=True)
class ModuleRule:
    """Files that form one module, by its id and the path patterns its files match (`*` and `?` within one folder,
    `**` across folders)."""

    id: str
    patterns: tuple[str, ...]

    def matches(self, path: str) -> bool:
        return any(_glob(p).match(path) for p in self.patterns)


@dataclass(frozen=True)
class Layer:
    """One layer read from its files: which layer it is, its module rules in order, its sections, the Mermaid
    diagram it names, its forbidden dependencies, and what in its files couldn't be understood."""

    source: Source
    rules: tuple[ModuleRule, ...]
    sections: tuple[Section, ...]
    diagram: Text
    forbidden: tuple[Forbid, ...] = ()
    problems: tuple[str, ...] = field(default=())


def read_layer(files: Mapping[str, str], source: Source, project_text: Callable[[str], str | None]) -> Layer:
    """A layer from its files, by path: `config.toml` (module rules, forbidden dependencies, and the project file
    holding the diagram, read through `project_text`) and every Markdown file."""
    problems: list[str] = []
    rules: list[ModuleRule] = []
    forbidden: list[Forbid] = []
    diagram = NO_TEXT
    settings_path = next((p for p in files if p.endswith(SETTINGS)), None)
    if settings_path is not None:
        try:
            settings = tomllib.loads(files[settings_path])
        except tomllib.TOMLDecodeError as e:
            settings = {}
            problems.append(f"{settings_path}: {e}")
        for entry in settings.get("forbid", []):
            if isinstance(entry, dict) and all(isinstance(entry.get(k), str) for k in ("from", "to")):
                forbidden.append(Forbid(entry["from"], entry["to"], str(entry.get("why", ""))))
            else:
                problems.append(f"{settings_path}: a [[forbid]] needs a from and a to")
        for entry in settings.get("module", []):
            if isinstance(entry, dict) and isinstance(entry.get("id"), str) and isinstance(entry.get("files"), list):
                rules.append(ModuleRule(entry["id"], tuple(str(p) for p in entry["files"])))
            else:
                problems.append(f"{settings_path}: a [[module]] needs an id and a list of files")
        diagram_file = settings.get("diagram")
        if isinstance(diagram_file, str):
            diagram = mermaid_in(project_text(diagram_file) or "", source, diagram_file)
            if not diagram.value:
                problems.append(f"{settings_path}: no Mermaid diagram in {diagram_file}")
    sections: list[Section] = []
    for path in sorted(files):
        if path.endswith(".md"):
            found, trouble = _sections(path, files[path])
            sections += found
            problems += trouble
    return Layer(source, tuple(rules), tuple(sections), diagram, tuple(forbidden), tuple(problems))


def mermaid_in(text: str, source: Source, origin: str) -> Text:
    """The first Mermaid diagram in a Markdown file (or the whole file when it is Mermaid alone), or no text."""
    m = _MERMAID.search(text)
    if m:
        return Text(m.group(1).strip(), source, origin)
    if origin.endswith((".mmd", ".mermaid")) and text.strip():
        return Text(text.strip(), source, origin)
    return NO_TEXT


def _sections(path: str, text: str) -> tuple[list[Section], list[str]]:
    sections, problems = [], []
    current: dict | None = None
    in_fields = False
    keys = {k.value: k for k in Key}

    def close():
        if current is not None:
            sections.append(Section(current["subject"], current["id"], current["fields"],
                                    " ".join(" ".join(current["prose"]).split()), current["path"], current["line"]))

    for number, line in enumerate(text.splitlines(), 1):
        heading = _HEADING.match(line)
        if heading:
            close()
            current = {"subject": Subject(heading.group(2).lower()), "id": heading.group(3), "fields": {},
                       "prose": [], "path": path, "line": number}
            in_fields = True
            continue
        if current is None:
            continue
        # Fields are the `Key: value` lines right under the heading; the first blank line ends them.
        stated = _FIELD_LINE.match(line) if in_fields else None
        if stated and stated.group(1).strip().lower() in keys:
            current["fields"][keys[stated.group(1).strip().lower()]] = stated.group(2).strip()
            continue
        if stated:
            problems.append(f"{path}:{number}: unknown field {stated.group(1).strip()!r}")
            continue
        in_fields = False
        current["prose"].append(line)
    close()
    return sections, problems


def module_rule(layers: tuple[Layer, ...], fallback: Callable[[str], str | None]) -> Callable[[str], str | None]:
    """The module a file belongs to: the first rule that matches it, explicit layer first, else `fallback`."""
    rules = [r for layer in sorted(layers, key=lambda l: l.source is not Source.STATED) for r in layer.rules]

    def module_of(path: str) -> str | None:
        found = fallback(path)
        if found is None:
            return None  # left out by the fallback (build output, installed packages): no rule brings it back
        return next((r.id for r in rules if r.matches(path)), found)

    return module_of


@dataclass(frozen=True)
class Applied:
    """A configuration with a layer laid over it, and what the layer stated that the map has no place for."""

    config: MapConfig
    problems: tuple[str, ...]


def apply(config: MapConfig, layer: Layer, paths: frozenset[str]) -> Applied:
    """`layer` laid over `config`, field by field: every value it states replaces the one below and records the
    layer and the file. Modules it places in a column are drawn first in that column, in the order it lists them."""
    problems = list(layer.problems)

    def text(value: str, sec: Section) -> Text:
        # Stated text links to the line in the project's own file; the implied layer's files aren't in the project.
        return Text(value, layer.source, sec.path if layer.source is Source.STATED else "")

    tracks = {t.id: t for t in config.tracks}
    order = [t.id for t in config.tracks]
    stated_order: list[str] = []
    for sec in (s for s in layer.sections if s.subject is Subject.TRACK):
        t = tracks.get(sec.id) or Track(sec.id, sec.id, NO_TEXT, ())
        columns = tuple(c.strip() for c in sec.fields[Key.COLUMNS].split("|")) if Key.COLUMNS in sec.fields else t.columns
        intro = text(sec.prose, sec) if sec.prose else t.intro
        tracks[sec.id] = Track(sec.id, sec.fields.get(Key.NAME, t.name), intro, columns)
        stated_order.append(sec.id)
    modules = dict(config.modules)
    placed: dict[str, int] = {}
    for n, sec in enumerate(s for s in layer.sections if s.subject is Subject.MODULE):
        info = modules.get(sec.id)
        if info is None:
            problems.append(f"{sec.where}: there is no module {sec.id!r} on the map")
            continue
        f = sec.fields
        track = f.get(Key.TRACK, info.track)
        column = info.column
        if Key.COLUMN in f:
            column = _column(f[Key.COLUMN], tracks.get(track))
            if column is None:
                problems.append(f"{sec.where}: no column {f[Key.COLUMN]!r} in track {track!r}")
                column = info.column
            else:
                placed[sec.id] = n
        modules[sec.id] = replace(
            info, track=track, label=f.get(Key.LABEL, info.label), column=column,
            description=text(sec.prose, sec) if sec.prose else info.description,
            owns=text(f[Key.OWNS], sec) if Key.OWNS in f else info.owns,
            never=text(f[Key.NEVER], sec) if Key.NEVER in f else info.never,
            references=_references(f[Key.SEE], paths) if Key.SEE in f else info.references,
        )
        if track not in tracks:
            tracks[track] = Track(track, track, NO_TEXT, ())
    for module, info in modules.items():
        width = len(tracks[info.track].columns)
        if width and info.column >= width:
            modules[module] = replace(info, column=width - 1)
    used = {i.track for i in modules.values()}
    for t in stated_order:
        if t not in used:
            problems.append(f"track {t!r} has no modules")
    ordered = [t for t in dict.fromkeys([*stated_order, *order, *tracks]) if t in used]
    rows: dict[tuple[str, int], list[str]] = {}
    for module, info in modules.items():
        rows.setdefault((info.track, info.column), []).append(module)
    for members in rows.values():
        members.sort(key=lambda m: (placed.get(m, len(placed) + 1), modules[m].row, modules[m].label))
        for row, module in enumerate(members):
            modules[module] = replace(modules[module], row=row)
    diagram = layer.diagram if layer.diagram.value else config.diagram
    return Applied(MapConfig(tuple(tracks[t] for t in ordered), dict(sorted(modules.items())), diagram,
                             config.forbidden + layer.forbidden), tuple(problems))


def _column(value: str, track: Track | None) -> int | None:
    """A stated column: one of the track's column names (any case), or its number counting from 1."""
    if value.isdigit():
        return int(value) - 1 if int(value) >= 1 else None
    names = [c.lower() for c in track.columns] if track else []
    return names.index(value.lower()) if value.lower() in names else None


def _references(value: str, paths: frozenset[str]) -> tuple[Reference, ...]:
    """A `See:` list, split at commas or semicolons; an item that is a project file's path links to it."""
    items = [i.strip() for i in re.split(r"[;,]", value) if i.strip()]
    return tuple(Reference(i, i if i in paths else None) for i in items)

"""What every language parser gives back for one file, and the doc-comment helpers they share (design/02)."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from tree_sitter import Node

# The longest doc summary and signature kept, in characters (design/02, "Facts").
SUMMARY_MAX = 260
SIGNATURE_MAX = 160
# A summary keeps adding sentences until it is at least this long.
SUMMARY_MIN = 90


class DeclKind(enum.Enum):
    """The kind of a public name, the same set for every language."""

    CLASS = "class"
    DATA_CLASS = "data class"
    SEALED_CLASS = "sealed class"
    SEALED_INTERFACE = "sealed interface"
    ENUM = "enum"
    INTERFACE = "interface"
    OBJECT = "object"
    TYPE_ALIAS = "type"
    FUNCTION = "function"
    VALUE = "value"
    VARIABLE = "variable"

    @property
    def is_type(self) -> bool:
        """Whether it names a type (the page's "Types only" filter)."""
        match self:
            case (DeclKind.CLASS | DeclKind.DATA_CLASS | DeclKind.SEALED_CLASS | DeclKind.SEALED_INTERFACE
                  | DeclKind.ENUM | DeclKind.INTERFACE | DeclKind.OBJECT | DeclKind.TYPE_ALIAS):
                return True
            case DeclKind.FUNCTION | DeclKind.VALUE | DeclKind.VARIABLE:
                return False


@dataclass(frozen=True)
class Decl:
    """One public name: its kind, the line of its name, the type it belongs to (None at the top level), its
    declaration up to its body, the first sentences of its doc comment, and the first and last lines of its
    declaration (annotations and body included, doc comment left out)."""

    name: str
    kind: DeclKind
    line: int
    owner: str | None
    signature: str
    doc: str
    first_line: int
    last_line: int


# A use through something that isn't a plain name (`a.b().c`, `items[0].c`): its qualifier can't name a type.
UNKNOWN_QUALIFIER = "?"


@dataclass(frozen=True)
class Use:
    """A place the file uses a name: the name, what it is reached through (`Mark` in `Mark.NEW`; None for a plain
    name; `UNKNOWN_QUALIFIER` for anything but a plain name), and its line."""

    name: str
    qualifier: str | None
    line: int


@dataclass(frozen=True)
class Binding:
    """A name an import brings in (or a re-export sends out): the name used in the file, the name it has where it
    comes from (`*` for a whole module or package, `default` for a default export), and where it comes from as the
    language writes it (a Kotlin package or qualified name, a TypeScript module specifier)."""

    local: str
    imported: str
    source: str


@dataclass(frozen=True)
class Typed:
    """A value whose type the code writes down (`plc: Plc`): its name, and the type's name without its arguments or
    `?` (`List` for `List<Int>`)."""

    name: str
    type: str


@dataclass(frozen=True)
class NameRef:
    """A public name of the project: its file, the type it belongs to (None at the top level), and its name."""

    path: str
    owner: str | None
    name: str


def enclosing(decls: tuple[Decl, ...], line: int, path: str) -> NameRef | None:
    """The innermost public name whose declaration holds `line`; None when the line is in none (imports, private code
    at the top level)."""
    holding = [d for d in decls if d.first_line <= line <= d.last_line]
    if not holding:
        return None
    inner = min(holding, key=lambda d: (d.last_line - d.first_line, d.owner is None))
    return NameRef(path, inner.owner, inner.name)


@dataclass(frozen=True)
class FileFacts:
    """One parsed file: its description, its public names in line order, its imports as written, the namespace it
    declares (a Kotlin package; None where the language has none), whether the parser met syntax errors, its
    number of lines, its quiet lines (holding nothing but comments or whitespace), the names its imports bring in, the
    names it re-exports (TypeScript), every use of a name, and the values whose type it writes down."""

    header: str
    decls: tuple[Decl, ...]
    imports: tuple[str, ...]
    namespace: str | None
    has_errors: bool
    lines: int
    quiet_lines: frozenset[int]
    bindings: tuple[Binding, ...]
    reexports: tuple[Binding, ...]
    uses: tuple[Use, ...]
    typed: tuple[Typed, ...]


def text_of(node: Node) -> str:
    return node.text.decode("utf-8", errors="replace")


def doc_text(comment: str) -> str:
    """A comment's words without its markers: `/** */`, leading `*`, `//`, and link brackets such as `[Name]`."""
    lines = []
    for raw in comment.splitlines():
        line = raw.strip()
        line = re.sub(r"^/\*\*?", "", line)
        line = re.sub(r"\*/$", "", line)
        line = re.sub(r"^\*\s?", "", line)
        line = re.sub(r"^//+\s?", "", line)
        lines.append(line.strip())
    words = " ".join(x for x in lines if x)
    words = re.sub(r"\{@link\s+([^}]+)\}", r"\1", words)
    return re.sub(r"\[([\w.]+)\]", r"\1", words).strip()


def summary(words: str, limit: int = SUMMARY_MAX) -> str:
    """The first sentences of a doc, until they reach `SUMMARY_MIN` characters, cut at `limit`."""
    words = re.sub(r"@(param|return|throws)\b.*$", "", words).strip()
    out = ""
    for sentence in re.finditer(r".+?(?:\.(?=\s|$)|$)", words):
        out += sentence.group(0)
        if len(out) >= SUMMARY_MIN and not out.rstrip().endswith(":"):
            break
    out = out.strip()
    return out[:limit].rsplit(" ", 1)[0] + "…" if len(out) > limit else out


def doc_before(node: Node) -> str:
    """The summary of the `/**` comment right before `node`, or "" when there is none."""
    prev = node.prev_sibling
    if prev is not None and "comment" in prev.type and text_of(prev).startswith("/**"):
        return summary(doc_text(text_of(prev)))
    return ""


def signature(node: Node, body: Node | None) -> str:
    """The declaration's source from its start to its body, on one line, cut at `SIGNATURE_MAX`."""
    end = body.start_byte if body is not None else node.end_byte
    src = node.text[: end - node.start_byte].decode("utf-8", errors="replace")
    sig = re.sub(r"\s+", " ", src).strip().rstrip("={").strip()
    return sig[:SIGNATURE_MAX] + "…" if len(sig) > SIGNATURE_MAX else sig


def quiet_lines(root: Node, source: bytes) -> frozenset[int]:
    """The lines (from 1) holding nothing but comments or whitespace: a change to them changes no code."""
    spans: dict[int, list[tuple[int, int]]] = {}
    stack = [root]
    while stack:
        node = stack.pop()
        if "comment" in node.type:
            (r1, c1), (r2, c2) = node.start_point, node.end_point
            for row in range(r1, r2 + 1):
                spans.setdefault(row, []).append((c1 if row == r1 else 0, c2 if row == r2 else 1 << 30))
        else:
            stack.extend(node.children)
    quiet = set()
    for row, line in enumerate(source.split(b"\n")):
        rest = bytearray(line)
        for start, end in spans.get(row, ()):
            rest[start:end] = b" " * (min(end, len(rest)) - start)
        if not rest.strip():
            quiet.add(row + 1)
    return frozenset(quiet)


def leading_comment(root: Node) -> str:
    """The comments at the very top of a file, before any code, as one description. A `/**` comment directly above
    the first declaration is that declaration's doc, not the file's."""
    comments = []
    for child in root.children:
        if "comment" not in child.type:
            break
        comments.append(child)
    if comments and text_of(comments[-1]).startswith("/**"):
        nxt = comments[-1].next_sibling
        if nxt is not None and nxt.start_point.row - comments[-1].end_point.row <= 1:
            comments.pop()
    return doc_text("\n".join(text_of(c) for c in comments))


def file_header(leading: str, decls: tuple[Decl, ...], stem: str) -> str:
    """A file's description: its leading comment; else the doc of the top-level name the file is named after; else the
    doc of its first top-level type."""
    if leading:
        return summary(leading, 320)
    named = next((d.doc for d in decls if d.owner is None and d.name == stem and d.doc), "")
    if named:
        return named
    return next((d.doc for d in decls if d.owner is None and d.kind.is_type and d.doc), "")

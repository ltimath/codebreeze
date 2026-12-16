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


@dataclass(frozen=True)
class FileFacts:
    """One parsed file: its description, its public names in line order, its imports as written, the namespace it
    declares (a Kotlin package; None where the language has none), whether the parser met syntax errors, its
    number of lines, and its quiet lines: those holding nothing but comments or whitespace."""

    header: str
    decls: tuple[Decl, ...]
    imports: tuple[str, ...]
    namespace: str | None
    has_errors: bool
    lines: int
    quiet_lines: frozenset[int]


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

"""The Kotlin parser (architecture, section 2, Language parsers; design/02)."""

from __future__ import annotations

import posixpath
from collections.abc import Callable, Mapping

import tree_sitter_kotlin
from tree_sitter import Language, Node, Parser

from .facts import Decl, DeclKind, FileFacts, doc_before, file_header, leading_comment, quiet_lines, signature, text_of
from .project import Project

_LANGUAGE = Language(tree_sitter_kotlin.language())
_HIDDEN = frozenset({"private", "internal", "protected"})
_NAMES = frozenset({"identifier", "simple_identifier", "type_identifier"})
_BODIES = frozenset({"class_body", "enum_class_body", "function_body"})
_TYPES = frozenset({"class_declaration", "object_declaration"})

EXTENSIONS = (".kt",)


def is_test(path: str) -> bool:
    """Gradle's test source sets: anything under `src/test…` or `src/androidTest…`."""
    parts = path.split("/")
    return any(p == "src" and parts[i + 1].startswith(("test", "androidTest")) for i, p in enumerate(parts[:-1]))


def parse(path: str, text: str) -> FileFacts:
    """The facts of one Kotlin file: public top-level names, and the public functions and types of top-level types."""
    encoded = text.encode("utf-8")
    root = Parser(_LANGUAGE).parse(encoded).root_node
    namespace = None
    imports: list[str] = []
    decls: list[Decl] = []
    for node in root.children:
        match node.type:
            case "package_header":
                namespace = _qualified(node)
            case "import":
                imports.append(_import(node))
            case _:
                decl = _decl(node, None)
                if decl is None:
                    continue
                decls.append(decl)
                if node.type in _TYPES:
                    decls.extend(_members(node, decl.name))
    stem = posixpath.splitext(posixpath.basename(path))[0]
    ordered = tuple(decls)
    return FileFacts(file_header(leading_comment(root), ordered, stem), ordered, tuple(imports), namespace,
                     root.has_error, len(text.splitlines()), quiet_lines(root, encoded))


def _members(node: Node, owner: str) -> list[Decl]:
    body = next((c for c in node.children if c.type in ("class_body", "enum_class_body")), None)
    if body is None:
        return []
    out = []
    for child in body.children:
        if child.type in ("function_declaration", "class_declaration", "object_declaration"):
            decl = _decl(child, owner)
            if decl is not None:
                out.append(decl)
    return out


def _decl(node: Node, owner: str | None) -> Decl | None:
    """The public name `node` declares, or None when it declares none, or a hidden one."""
    if _visibility(node) in _HIDDEN:
        return None
    match node.type:
        case "class_declaration":
            kind = _class_kind(node)
        case "object_declaration":
            kind = DeclKind.OBJECT
        case "function_declaration":
            kind = DeclKind.FUNCTION
        case "property_declaration" if owner is None:
            kind = DeclKind.VARIABLE if any(c.type == "var" for c in node.children) else DeclKind.VALUE
        case "type_alias":
            kind = DeclKind.TYPE_ALIAS
        case _:
            return None
    name = _name(node)
    if name is None:
        return None
    body = next((c for c in node.children if c.type in _BODIES or c.type == "="), None)
    return Decl(text_of(name), kind, name.start_point.row + 1, owner, signature(node, body), doc_before(node),
                node.start_point.row + 1, node.end_point.row + 1)


def _name(node: Node) -> Node | None:
    if node.type == "property_declaration":
        var = next((c for c in node.children if c.type == "variable_declaration"), None)
        return next((c for c in var.children if c.type in _NAMES), None) if var is not None else None
    if node.type == "function_declaration":
        # An extension function names its receiver first (`fun Foo.bar()`): its own name is the last before the
        # parameters.
        names = []
        for c in node.children:
            if c.type == "function_value_parameters":
                break
            if c.type in _NAMES:
                names.append(c)
        return names[-1] if names else None
    return next((c for c in node.children if c.type in _NAMES), None)


def _modifiers(node: Node) -> list[Node]:
    mods = next((c for c in node.children if c.type == "modifiers"), None)
    return [m for m in mods.children if m.type != "annotation"] if mods is not None else []


def _visibility(node: Node) -> str:
    return next((text_of(m) for m in _modifiers(node) if m.type == "visibility_modifier"), "")


def _class_kind(node: Node) -> DeclKind:
    words = {text_of(m) for m in _modifiers(node)}
    is_interface = any(c.type == "interface" for c in node.children)
    if "enum" in words:
        return DeclKind.ENUM
    if "sealed" in words:
        return DeclKind.SEALED_INTERFACE if is_interface else DeclKind.SEALED_CLASS
    if is_interface:
        return DeclKind.INTERFACE
    if "data" in words:
        return DeclKind.DATA_CLASS
    return DeclKind.CLASS


def _qualified(node: Node) -> str:
    q = next((c for c in node.children if c.type in ("qualified_identifier", "identifier")), None)
    return text_of(q) if q is not None else ""


def _import(node: Node) -> str:
    """The imported name as written, with `.*` kept for a whole-package import and an `as` alias dropped."""
    name = _qualified(node)
    return name + ".*" if any(c.type == "*" for c in node.children) else name


def resolver(facts: Mapping[str, FileFacts], _project: Project) -> Callable[[str, str], frozenset[str]]:
    """Turns a Kotlin import into the files it names, from the packages and top-level names in `facts` (the project's
    Kotlin files). A whole-package import names every file of the package; an import nothing here declares (a library)
    names nothing."""
    by_name: dict[str, str] = {}
    by_package: dict[str, set[str]] = {}
    for path, f in facts.items():
        if f.namespace is None:
            continue
        by_package.setdefault(f.namespace, set()).add(path)
        for d in f.decls:
            if d.owner is None:
                by_name[f"{f.namespace}.{d.name}"] = path

    def resolve(imported: str, _from_path: str) -> frozenset[str]:
        if imported.endswith(".*"):
            imported = imported[:-2]
            if imported in by_package:
                return frozenset(by_package[imported])
        parts = imported.split(".")
        # The longest prefix that names a top-level declaration: `a.b.Type.Nested` and `a.b.Type.member` name Type.
        for i in range(len(parts), 0, -1):
            path = by_name.get(".".join(parts[:i]))
            if path is not None:
                return frozenset({path})
        return frozenset()

    return resolve

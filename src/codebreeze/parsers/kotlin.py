"""The Kotlin parser (architecture, section 2, Language parsers; design/02)."""

from __future__ import annotations

import posixpath
from collections.abc import Callable, Mapping

import tree_sitter_kotlin
from tree_sitter import Language, Node, Parser

from .facts import (UNKNOWN_QUALIFIER, Binding, Decl, DeclKind, FileFacts, NameRef, Typed, Use, doc_before, file_header,
                    leading_comment,
                    quiet_lines, signature, text_of)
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
    bindings: list[Binding] = []
    decls: list[Decl] = []
    for node in root.children:
        match node.type:
            case "package_header":
                namespace = _qualified(node)
            case "import":
                imports.append(_import(node))
                bindings.append(_binding(node))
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
                     root.has_error, len(text.splitlines()), quiet_lines(root, encoded), tuple(bindings), (),
                     tuple(_uses(root)), tuple(_typed(root)))


_TYPED = frozenset({"class_parameter", "parameter", "variable_declaration"})


def _typed(root: Node) -> list[Typed]:
    """Parameters, constructor properties and properties written with their type."""
    out = []
    stack = [root]
    while stack:
        node = stack.pop()
        stack.extend(node.children)
        if node.type not in _TYPED:
            continue
        name = next((c for c in node.children if c.type == "identifier"), None)
        kind = next((c for c in node.children if c.type in ("user_type", "nullable_type")), None)
        if kind is not None and kind.type == "nullable_type":
            kind = next((c for c in kind.children if c.type == "user_type"), None)
        names = [c for c in kind.children if c.type == "identifier"] if kind is not None else []
        if name is not None and names:
            out.append(Typed(text_of(name), text_of(names[-1])))
    return out


# Nodes whose direct identifier child is the name they declare, not a use.
_DECLARING = frozenset({"class_declaration", "object_declaration", "function_declaration", "type_alias",
                        "variable_declaration", "parameter", "class_parameter", "enum_entry", "type_parameter"})
_NOT_CODE = frozenset({"package_header", "import"})


def _uses(root: Node) -> list[Use]:
    """Every use of a name outside the package and import lines: identifiers that aren't the name being declared or
    a named argument's name. A name after a dot is qualified by what's before it."""
    out = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in _NOT_CODE:
            continue
        stack.extend(node.children)
        if node.type != "identifier":
            continue
        parent = node.parent
        if parent is None or (parent.type in _DECLARING and node.parent == parent):
            continue
        nxt = node.next_sibling
        if parent.type == "value_argument" and nxt is not None and nxt.type == "=":
            continue  # `name = value`: the parameter's name
        qualifier = None
        prev = node.prev_sibling
        if parent.type == "navigation_expression" and prev is not None and prev.type == ".":
            left = parent.children[0]
            qualifier = text_of(left) if left.type in ("identifier", "this_expression") else UNKNOWN_QUALIFIER
        out.append(Use(text_of(node), qualifier, node.start_point.row + 1))
    return sorted(out, key=lambda u: (u.line, u.name))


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


def _binding(node: Node) -> Binding:
    """The name an import brings in: `import a.b.C` binds C; `import a.b.C as D` binds D to C; `import a.b.*` binds
    every top-level name of package a.b."""
    name = _qualified(node)
    if any(c.type == "*" for c in node.children):
        return Binding("*", "*", name)
    alias = next((c for c in node.children if c.type == "identifier"), None)
    last = name.rsplit(".", 1)[-1]
    return Binding(text_of(alias) if alias is not None else last, last, name)


def _import(node: Node) -> str:
    """The imported name as written, with `.*` kept for a whole-package import and an `as` alias dropped."""
    name = _qualified(node)
    return name + ".*" if any(c.type == "*" for c in node.children) else name


def linker(facts: Mapping[str, FileFacts], _project: Project) -> Callable[[str, Use], NameRef | None]:
    """Turns a use of a name in a Kotlin file into the public name it names, by name (design/13): a member of the
    enclosing type; the file's own top-level names; its imports (aliases and whole packages); its package's names; and
    `Type.member` for a member of a project type (the type itself when the member isn't a listed name). A name
    reached through a value (`wallet.credit()`) is only linked when it is a top-level function in scope (an extension
    function); otherwise it names nothing, as does a library's name."""
    by_package: dict[str, dict[str, NameRef]] = {}
    qualified: dict[str, NameRef] = {}
    members: dict[tuple[str, str], set[str]] = {}
    kinds: dict[NameRef, DeclKind] = {}
    for path, f in facts.items():
        for d in f.decls:
            ref = NameRef(path, d.owner, d.name)
            kinds.setdefault(ref, d.kind)
            if d.owner is None:
                by_package.setdefault(f.namespace or "", {}).setdefault(d.name, ref)
                qualified.setdefault(f"{f.namespace}.{d.name}" if f.namespace else d.name, ref)
            else:
                members.setdefault((path, d.owner), set()).add(d.name)
    scopes: dict[str, dict[str, NameRef]] = {}
    typed_names: dict[str, dict[str, str]] = {}

    def types(path: str) -> dict[str, str]:
        """The file's values by name, to the name of the type the code writes for them."""
        if path not in typed_names:
            typed_names[path] = {t.name: t.type for t in facts[path].typed}
        return typed_names[path]

    def scope(path: str) -> dict[str, NameRef]:
        if path not in scopes:
            f = facts[path]
            names = dict(by_package.get(f.namespace or "", {}))
            for b in f.bindings:
                if b.local == "*":
                    names.update(by_package.get(b.source, {}))
            for b in f.bindings:
                if b.local != "*" and b.source in qualified:
                    names[b.local] = qualified[b.source]
            names.update({d.name: NameRef(path, None, d.name) for d in f.decls if d.owner is None})
            scopes[path] = names
        return scopes[path]

    def link(path: str, use: Use) -> NameRef | None:
        names = scope(path)
        if use.qualifier is None:
            owner = next((d.name for d in facts[path].decls if d.owner is None and d.kind.is_type
                          and d.first_line <= use.line <= d.last_line), None)
            if owner is not None and use.name in members.get((path, owner), ()):
                return NameRef(path, owner, use.name)
            return names.get(use.name)
        typed = types(path)
        qualifier = typed.get(use.qualifier, use.qualifier)  # a value written with its type stands for the type
        owner_ref = names.get(qualifier) if qualifier != UNKNOWN_QUALIFIER else None
        if owner_ref is not None and owner_ref.owner is None:
            if use.name in members.get((owner_ref.path, owner_ref.name), ()):
                return NameRef(owner_ref.path, owner_ref.name, use.name)
            return owner_ref
        found = names.get(use.name)
        return found if found is not None and kinds.get(found) is DeclKind.FUNCTION else None

    return link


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

"""The TypeScript parser (architecture, section 2, Language parsers; design/02)."""

from __future__ import annotations

import json
import posixpath
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass

import tree_sitter_typescript
from tree_sitter import Language, Node, Parser

from .facts import (UNKNOWN_QUALIFIER, Binding, Decl, DeclKind, FileFacts, NameRef, Typed, Use, doc_before, file_header,
                    leading_comment,
                    quiet_lines, signature, text_of)
from .project import Project

_TS = Language(tree_sitter_typescript.language_typescript())
_TSX = Language(tree_sitter_typescript.language_tsx())

EXTENSIONS = (".ts", ".tsx", ".mts", ".cts")
# Tried in this order when an import leaves out the extension, or names the `.js` file TypeScript compiles to.
_SOURCE_EXTENSIONS = (".ts", ".tsx", ".mts", ".cts", ".d.ts")
_COMPILED = {".js": (".ts", ".tsx"), ".jsx": (".tsx",), ".mjs": (".mts",), ".cjs": (".cts",)}
_TEST_FILE = re.compile(r"\.(test|spec)\.[cm]?tsx?$")
_TEST_FOLDERS = frozenset({"test", "tests", "__tests__"})

_KINDS = {
    "function_declaration": DeclKind.FUNCTION,
    "generator_function_declaration": DeclKind.FUNCTION,
    "class_declaration": DeclKind.CLASS,
    "abstract_class_declaration": DeclKind.CLASS,
    "interface_declaration": DeclKind.INTERFACE,
    "type_alias_declaration": DeclKind.TYPE_ALIAS,
    "enum_declaration": DeclKind.ENUM,
}
_FUNCTION_VALUES = frozenset({"arrow_function", "function_expression", "function"})


def is_test(path: str) -> bool:
    """`*.test.ts`, `*.spec.ts`, and anything under a `test`, `tests` or `__tests__` folder."""
    return bool(_TEST_FILE.search(path)) or any(p in _TEST_FOLDERS for p in path.split("/")[:-1])


def parse(path: str, text: str) -> FileFacts:
    """The facts of one TypeScript file: its exported names (members of classes are left out) and its imports,
    re-exports included. Declaration files (`.d.ts`) are parsed like any other."""
    language = _TSX if path.endswith(".tsx") else _TS
    encoded = text.encode("utf-8")
    root = Parser(language).parse(encoded).root_node
    imports: list[str] = []
    bindings: list[Binding] = []
    reexports: list[Binding] = []
    decls: list[Decl] = []
    for node in root.children:
        source = node.child_by_field_name("source")
        if node.type == "import_statement" and source is not None:
            imports.append(_string(source))
            bindings += _import_bindings(node, _string(source))
        elif node.type == "export_statement":
            if source is not None:
                imports.append(_string(source))
                reexports += _reexports(node, _string(source))
            declaration = node.child_by_field_name("declaration")
            if declaration is not None:
                decls.extend(_decls(declaration, doc_before(node)))
    stem = posixpath.basename(path).split(".")[0]
    ordered = tuple(decls)
    return FileFacts(file_header(leading_comment(root), ordered, stem), ordered, tuple(imports), None, root.has_error,
                     len(text.splitlines()), quiet_lines(root, encoded), tuple(bindings), tuple(reexports),
                     tuple(_uses(root)), tuple(_typed(root)))


_TYPED = frozenset({"required_parameter", "optional_parameter", "public_field_definition", "variable_declarator"})


def _typed(root: Node) -> list[Typed]:
    """Parameters, fields and variables written with their type."""
    out = []
    stack = [root]
    while stack:
        node = stack.pop()
        stack.extend(node.children)
        if node.type not in _TYPED:
            continue
        name = node.child_by_field_name("pattern") or node.child_by_field_name("name")
        annotation = node.child_by_field_name("type")
        kind = _type_name(annotation.children[-1]) if annotation is not None and annotation.children else None
        if name is not None and name.type in ("identifier", "property_identifier") and kind is not None:
            out.append(Typed(text_of(name), kind))
    return out


def _type_name(node: Node) -> str | None:
    """A written type's name: `ApiClient`, `Map` for `Map<K, V>`, `Shape` for `ns.Shape`; None for anything else."""
    match node.type:
        case "type_identifier":
            return text_of(node)
        case "generic_type":
            name = node.child_by_field_name("name")
            return _type_name(name) if name is not None else None
        case "nested_type_identifier":
            return text_of(node.children[-1])
        case _:
            return None


def _import_bindings(node: Node, source: str) -> list[Binding]:
    """What an import binds: `{ a, b as c }`, `* as ns` (the whole module) and a default import."""
    out = []
    clause = next((c for c in node.children if c.type == "import_clause"), None)
    if clause is None:
        return out
    for part in clause.children:
        match part.type:
            case "identifier":
                out.append(Binding(text_of(part), "default", source))
            case "namespace_import":
                name = next((c for c in part.children if c.type == "identifier"), None)
                if name is not None:
                    out.append(Binding(text_of(name), "*", source))
            case "named_imports":
                for spec in part.children:
                    if spec.type == "import_specifier":
                        name, alias = spec.child_by_field_name("name"), spec.child_by_field_name("alias")
                        out.append(Binding(text_of(alias or name), text_of(name), source))
    return out


def _reexports(node: Node, source: str) -> list[Binding]:
    """What `export … from` sends on: `*` (everything), or `{ a, b as c }` (c names b of the source)."""
    clause = next((c for c in node.children if c.type == "export_clause"), None)
    if clause is None:
        return [Binding("*", "*", source)]
    out = []
    for spec in clause.children:
        if spec.type == "export_specifier":
            name, alias = spec.child_by_field_name("name"), spec.child_by_field_name("alias")
            out.append(Binding(text_of(alias or name), text_of(name), source))
    return out


_NAMES = frozenset({"identifier", "type_identifier", "shorthand_property_identifier"})


def _qualifier(obj: Node | None) -> str:
    """What a property is reached through: a plain name, `this`, or `this.<field>` (the field's name)."""
    if obj is None:
        return UNKNOWN_QUALIFIER
    if obj.type in ("identifier", "this"):
        return text_of(obj)
    if obj.type == "member_expression":
        inner, prop = obj.child_by_field_name("object"), obj.child_by_field_name("property")
        if inner is not None and inner.type == "this" and prop is not None:
            return text_of(prop)
    return UNKNOWN_QUALIFIER
_NOT_CODE = frozenset({"import_statement", "export_clause", "comment"})


def _uses(root: Node) -> list[Use]:
    """Every use of a name outside imports and re-exports: identifiers and type names that aren't what a declaration,
    parameter or binding names, and properties reached through a dot, qualified by what's before it."""
    out = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in _NOT_CODE:
            continue
        stack.extend(node.children)
        parent = node.parent
        if parent is None:
            continue
        if node.type == "property_identifier":
            if parent.type == "member_expression" and parent.child_by_field_name("property") == node:
                obj = parent.child_by_field_name("object")
                qualifier = _qualifier(obj)
                out.append(Use(text_of(node), qualifier, node.start_point.row + 1))
            continue
        if node.type not in _NAMES:
            continue
        if parent.type == "nested_type_identifier" and node.prev_sibling is not None:
            out.append(Use(text_of(node), text_of(parent.children[0]), node.start_point.row + 1))
            continue
        if parent.child_by_field_name("name") == node or parent.child_by_field_name("pattern") == node:
            continue  # the name a declaration, parameter or binding introduces
        out.append(Use(text_of(node), None, node.start_point.row + 1))
    return sorted(out, key=lambda u: (u.line, u.name))


def _decls(node: Node, doc: str) -> list[Decl]:
    kind = _KINDS.get(node.type)
    if kind is not None:
        name = node.child_by_field_name("name")
        if name is None:
            return []
        body = node.child_by_field_name("body") or node.child_by_field_name("value")
        return [Decl(text_of(name), kind, name.start_point.row + 1, None, signature(node, body), doc,
                     node.start_point.row + 1, node.end_point.row + 1)]
    if node.type in ("lexical_declaration", "variable_declaration"):
        constant = text_of(node.children[0]) == "const"
        out = []
        for declarator in node.children:
            name = declarator.child_by_field_name("name") if declarator.type == "variable_declarator" else None
            if name is None or name.type != "identifier":
                continue  # a destructured export names no single thing
            value = declarator.child_by_field_name("value")
            if value is not None and value.type in _FUNCTION_VALUES:
                kind = DeclKind.FUNCTION
            else:
                kind = DeclKind.VALUE if constant else DeclKind.VARIABLE
            prefix = "const" if constant else text_of(node.children[0])
            sig = signature(declarator, value if kind is not DeclKind.FUNCTION else value.child_by_field_name("body"))
            out.append(Decl(text_of(name), kind, name.start_point.row + 1, None, f"{prefix} {sig}", doc,
                            declarator.start_point.row + 1, declarator.end_point.row + 1))
        return out
    return []


def _string(node: Node) -> str:
    return "".join(text_of(c) for c in node.children if c.type == "string_fragment")


@dataclass(frozen=True)
class _Package:
    """A workspace package: its folder, and the file a bare import of it names (None when it has none)."""

    folder: str
    entry: str | None


def linker(facts: Mapping[str, FileFacts], project: Project) -> Callable[[str, Use], NameRef | None]:
    """Turns a use of a name in a TypeScript file into the exported name it names, by name (design/13): the file's own
    exported names; its imports (named, aliased, default by the importing name, and `* as ns` with `ns.name`),
    followed through re-exports (`export * from`, `export { a as b } from`); and `name.member` for a project name (the
    name itself, as class and enum members aren't listed). Anything else, a library's name included, names nothing."""
    resolve = resolver(facts, project)
    exported = {path: {d.name for d in f.decls} for path, f in facts.items()}

    def find(path: str, name: str, seen: frozenset[tuple[str, str]] = frozenset()) -> NameRef | None:
        """`name` as exported by `path`, through its re-exports."""
        if (path, name) in seen or path not in facts:
            return None
        if name in exported[path]:
            return NameRef(path, None, name)
        seen = seen | {(path, name)}
        for b in facts[path].reexports:
            if b.local in (name, "*"):
                for target in sorted(resolve(b.source, path)):
                    found = find(target, name if b.local == "*" else b.imported, seen)
                    if found is not None:
                        return found
        return None

    scopes: dict[str, tuple[dict[str, NameRef], dict[str, str]]] = {}
    typed_names: dict[str, dict[str, str]] = {}

    def types(path: str) -> dict[str, str]:
        """The file's values by name, to the name of the type the code writes for them."""
        if path not in typed_names:
            typed_names[path] = {t.name: t.type for t in facts[path].typed}
        return typed_names[path]

    def scope(path: str) -> tuple[dict[str, NameRef], dict[str, str]]:
        """The names a file can use, and its namespace imports (`* as ns`) by name, each to its module's file."""
        if path not in scopes:
            names: dict[str, NameRef] = {}
            modules: dict[str, str] = {}
            for b in facts[path].bindings:
                targets = sorted(resolve(b.source, path))
                if not targets:
                    continue
                if b.imported == "*":
                    modules[b.local] = targets[0]
                else:
                    found = find(targets[0], b.local if b.imported == "default" else b.imported)
                    if found is not None:
                        names[b.local] = found
            names.update({d.name: NameRef(path, None, d.name) for d in facts[path].decls})
            scopes[path] = (names, modules)
        return scopes[path]

    def link(path: str, use: Use) -> NameRef | None:
        names, modules = scope(path)
        if use.qualifier is None:
            return names.get(use.name)
        if use.qualifier in modules:
            return find(modules[use.qualifier], use.name)
        typed = types(path)
        # A value written with its type stands for the type: class members aren't listed, so the type is the link.
        return names.get(typed.get(use.qualifier, use.qualifier)) if use.qualifier != UNKNOWN_QUALIFIER else None

    return link


def resolver(_facts: Mapping[str, FileFacts], project: Project) -> Callable[[str, str], frozenset[str]]:
    """Turns a TypeScript import into the file it names. A relative import is found beside the importing file. A bare
    import is found in the workspace packages (each `package.json` with a name in the project); any other bare import
    is a library and names nothing."""
    paths = project.paths
    packages: dict[str, _Package] = {}
    for path in paths:
        if posixpath.basename(path) != "package.json" or "node_modules/" in path:
            continue
        folder = posixpath.dirname(path)
        try:
            manifest = json.loads(project.text(path) or "")
        except json.JSONDecodeError:
            continue
        if isinstance(manifest, dict) and isinstance(manifest.get("name"), str):
            packages[manifest["name"]] = _Package(folder, _entry(manifest, folder, paths))

    def find(base: str) -> str | None:
        stem, ext = posixpath.splitext(base)
        candidates = [base] if ext in _SOURCE_EXTENSIONS else []
        candidates += [stem + e for e in _COMPILED.get(ext, ())]
        candidates += [base + e for e in _SOURCE_EXTENSIONS]
        candidates += [posixpath.join(base, "index" + e) for e in _SOURCE_EXTENSIONS]
        return next((c for c in candidates if c in paths), None)

    def resolve(imported: str, from_path: str) -> frozenset[str]:
        if imported.startswith("."):
            found = find(posixpath.normpath(posixpath.join(posixpath.dirname(from_path), imported)))
            return frozenset({found}) if found else frozenset()
        name = max((n for n in packages if imported == n or imported.startswith(n + "/")), key=len, default=None)
        if name is None:
            return frozenset()
        package = packages[name]
        if imported == name:
            return frozenset({package.entry}) if package.entry else frozenset()
        sub = imported[len(name) + 1:]
        found = find(posixpath.join(package.folder, sub)) or find(posixpath.join(package.folder, "src", sub))
        return frozenset({found}) if found else frozenset()

    return resolve


def _entry(manifest: dict, folder: str, paths: frozenset[str]) -> str | None:
    """The file a bare import of the package names: its `exports["."]`, `types` or `main`, else `src/index.ts` or
    `index.ts`."""
    named = []
    exports = manifest.get("exports")
    dot = exports.get(".") if isinstance(exports, dict) else exports
    if isinstance(dot, dict):
        dot = dot.get("types") or dot.get("import") or dot.get("default")
    named += [dot, manifest.get("types"), manifest.get("main")]
    for target in named + ["src/index.ts", "index.ts"]:
        if isinstance(target, str):
            path = posixpath.normpath(posixpath.join(folder, target))
            if path in paths:
                return path
    return None

"""The TypeScript parser (architecture, section 2, Language parsers; design/02)."""

from __future__ import annotations

import json
import posixpath
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass

import tree_sitter_typescript
from tree_sitter import Language, Node, Parser

from .facts import Decl, DeclKind, FileFacts, doc_before, file_header, leading_comment, quiet_lines, signature, text_of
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
    decls: list[Decl] = []
    for node in root.children:
        source = node.child_by_field_name("source")
        if node.type == "import_statement" and source is not None:
            imports.append(_string(source))
        elif node.type == "export_statement":
            if source is not None:
                imports.append(_string(source))
            declaration = node.child_by_field_name("declaration")
            if declaration is not None:
                decls.extend(_decls(declaration, doc_before(node)))
    stem = posixpath.basename(path).split(".")[0]
    ordered = tuple(decls)
    return FileFacts(file_header(leading_comment(root), ordered, stem), ordered, tuple(imports), None, root.has_error,
                     len(text.splitlines()), quiet_lines(root, encoded))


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

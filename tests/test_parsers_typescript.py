"""The TypeScript parser (design/02)."""

import json

from codebreeze.parsers import DeclKind, LanguageName, language_for, typescript


def parse(text, path="src/file.ts"):
    return typescript.parse(path, text)


def names(facts):
    return [(d.name, d.kind) for d in facts.decls]


def test_every_kind_of_exported_name():
    f = parse("""
export function f(x: number): number { return x; }
export function* g() {}
export class C {}
export abstract class A {}
export interface I { x: number }
export type T = "a" | "b";
export enum E { A }
export const k = 1, j = 2;
export const arrow = async (x: string) => x;
export const fn = function () {};
export let v = 3;
export default function main() {}
const hidden = 1;
function alsoHidden() {}
export const { a, b } = obj;
""")
    assert names(f) == [
        ("f", DeclKind.FUNCTION), ("g", DeclKind.FUNCTION), ("C", DeclKind.CLASS), ("A", DeclKind.CLASS),
        ("I", DeclKind.INTERFACE), ("T", DeclKind.TYPE_ALIAS), ("E", DeclKind.ENUM), ("k", DeclKind.VALUE),
        ("j", DeclKind.VALUE), ("arrow", DeclKind.FUNCTION), ("fn", DeclKind.FUNCTION), ("v", DeclKind.VARIABLE),
        ("main", DeclKind.FUNCTION),
    ]


def test_line_signature_and_doc():
    f = parse("""
/** Adds one. Used by everything that counts, which is most of the app, so it lives here, once and for all time. */
export function addOne(
  x: number,
): number {
  return x + 1;
}
/** The schema. */
export const thing = z.object({ a: z.string() });
export const arrow = (x: number): number => x;
""")
    add, thing, arrow = f.decls
    assert (add.line, add.signature) == (3, "function addOne( x: number, ): number")
    assert add.doc.startswith("Adds one. Used by everything")
    assert (thing.signature, thing.doc) == ("const thing", "The schema.")
    assert arrow.signature == "const arrow = (x: number): number =>"


def test_imports_include_type_imports_and_re_exports():
    f = parse("""
import { a } from "./a.ts";
import type { B } from "@x/shared";
import "./side-effect.ts";
export { z } from "./z.ts";
export * from "./w.ts";
""")
    assert f.imports == ("./a.ts", "@x/shared", "./side-effect.ts", "./z.ts", "./w.ts")
    assert f.namespace is None


def test_header_is_the_leading_line_comments_not_the_first_declarations_doc():
    assert parse("// The file's job.\n// More.\nimport x from 'y';\n").header == "The file's job. More."
    f = parse("/** Doc of f. */\nexport function f() {}\n")
    assert f.header == ""
    assert f.decls[0].doc == "Doc of f."
    assert parse("/** The file. */\n\nexport function f() {}\n").header == "The file."


def test_header_falls_back_to_the_name_the_file_is_named_after():
    f = parse("/** Other. */\nexport const other = 1;\n/** The client. */\nexport class Client {}\n",
              path="src/Client.ts")
    assert f.header == "The client."


def test_tsx_parses_jsx():
    f = parse("export function View() { return <div className=\"a\">{x}</div>; }\n", path="src/view.tsx")
    assert names(f) == [("View", DeclKind.FUNCTION)]
    assert not f.has_errors


def test_test_files():
    for p in ("src/a.test.ts", "src/a.spec.tsx", "test/a.ts", "pkg/tests/a.ts", "src/__tests__/a.ts"):
        assert typescript.is_test(p), p
    assert not typescript.is_test("src/testing.ts")


class FakeProject:
    def __init__(self, files):
        self._files = files
        self.paths = frozenset(files)

    def text(self, path):
        return self._files[path]


def test_resolver():
    project = FakeProject({
        "app/src/main.ts": "", "app/src/util.ts": "", "app/src/view.tsx": "", "app/src/lib/index.ts": "",
        "app/src/compiled.ts": "",
        "shared/package.json": json.dumps({"name": "@x/shared", "exports": {".": {"types": "./src/index.ts"}}}),
        "shared/src/index.ts": "", "shared/src/service.ts": "",
        "plain/package.json": json.dumps({"name": "plain", "main": "lib.ts"}), "plain/lib.ts": "",
        "bare/package.json": json.dumps({"name": "bare"}), "bare/src/index.ts": "",
        "app/node_modules/zod/package.json": json.dumps({"name": "zod"}),
    })
    resolve = typescript.resolver({}, project)
    assert resolve("./util.ts", "app/src/main.ts") == {"app/src/util.ts"}
    assert resolve("./util", "app/src/main.ts") == {"app/src/util.ts"}
    assert resolve("./view.js", "app/src/main.ts") == {"app/src/view.tsx"}
    assert resolve("./compiled.js", "app/src/main.ts") == {"app/src/compiled.ts"}
    assert resolve("./lib", "app/src/main.ts") == {"app/src/lib/index.ts"}
    assert resolve("../src/util.ts", "app/src/main.ts") == {"app/src/util.ts"}
    assert resolve("./missing.ts", "app/src/main.ts") == frozenset()
    assert resolve("@x/shared", "app/src/main.ts") == {"shared/src/index.ts"}
    assert resolve("@x/shared/service.ts", "app/src/main.ts") == {"shared/src/service.ts"}
    assert resolve("plain", "app/src/main.ts") == {"plain/lib.ts"}
    assert resolve("bare", "app/src/main.ts") == {"bare/src/index.ts"}
    assert resolve("zod", "app/src/main.ts") == frozenset()
    assert resolve("preact/hooks", "app/src/main.ts") == frozenset()


def test_language_for():
    assert language_for("a/b.ts").name is LanguageName.TYPESCRIPT
    assert language_for("a/b.tsx").name is LanguageName.TYPESCRIPT
    assert language_for("a/B.kt").name is LanguageName.KOTLIN
    assert language_for("a/build.gradle.kts") is None
    assert language_for("a/b.py") is None

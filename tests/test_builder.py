"""The module builder and the default module rule (design/03)."""

import json

from codebreeze.builder import Dependency, build
from codebreeze.defaults import Mirror, mirror_of, module_of
from codebreeze.parsers import LanguageName
from codebreeze.snapshot import Snapshot


def graph(repo, files, module_rule=module_of):
    repo.commit(files)
    with Snapshot.open(repo.path, "main") as snap:
        return build(snap, module_rule, mirror_of)


def test_typescript_modules_and_dependencies(repo):
    g = graph(repo, {
        "app/src/main.ts": 'import { a } from "./util/a.ts";\nimport { b } from "./util/b";\nimport { s } from "@x/shared";\n'
                           'import { z } from "zod";\nexport function main() {}\n',
        "app/src/util/a.ts": 'import { b } from "./b.ts";\nexport const a = 1;\n',
        "app/src/util/b.ts": "export const b = 2;\n",
        "shared/package.json": json.dumps({"name": "@x/shared"}),
        "shared/src/index.ts": "export const s = 3;\n",
    })
    assert list(g.modules) == ["app/src", "app/src/util", "shared/src"]
    assert [f.path for f in g.modules["app/src/util"].files] == ["app/src/util/a.ts", "app/src/util/b.ts"]
    assert g.modules["app/src"].files[0].language is LanguageName.TYPESCRIPT
    assert [d.name for d in g.modules["app/src"].files[0].facts.decls] == ["main"]
    # Two imports from app/src into util (a and b); the import inside util and the library import count for nothing.
    assert g.dependencies == (
        Dependency("app/src", "app/src/util", 2),
        Dependency("app/src", "shared/src", 1),
    )


def test_kotlin_modules_and_dependencies(repo):
    g = graph(repo, {
        "m/src/main/kotlin/p/sale/Sale.kt": "package p.sale\nimport p.money.Wallet\nimport p.money.*\n"
                                            "import kotlinx.coroutines.flow.Flow\nclass Sale\n",
        "m/src/main/kotlin/p/money/Wallet.kt": "package p.money\nclass Wallet\n",
        "m/src/main/kotlin/p/money/Coins.kt": "package p.money\nobject Coins\n",
    })
    assert list(g.modules) == ["m/src/main/kotlin/p/money", "m/src/main/kotlin/p/sale"]
    # One file, two import lines into money: counted once per line.
    assert g.dependencies == (Dependency("m/src/main/kotlin/p/sale", "m/src/main/kotlin/p/money", 2),)


def test_tests_non_code_and_ignored_folders_are_left_out(repo):
    g = graph(repo, {
        "src/a.ts": "export const a = 1;\n",
        "src/a.test.ts": 'import { a } from "./a.ts";\n',
        "m/src/test/kotlin/p/ATest.kt": "package p\nclass ATest\n",
        "web/node_modules/lib/index.ts": "export const x = 1;\n",
        "dist/bundle.ts": "export const y = 1;\n",
        "README.md": "# Hi\n",
        "logo.png": b"\x89PNG\xff",
        "tool.py": "print(1)\n",
    })
    assert list(g.modules) == ["src"]


def test_files_at_the_root_form_the_dot_module(repo):
    g = graph(repo, {"index.ts": 'import { a } from "./lib/a.ts";\n', "lib/a.ts": "export const a = 1;\n"})
    assert list(g.modules) == [".", "lib"]
    assert g.dependencies == (Dependency(".", "lib", 1),)


def test_a_rule_can_group_folders_and_leave_files_out(repo):
    def rule(path):
        if path.startswith("skip/"):
            return None
        return path.split("/")[0]

    g = graph(repo, {
        "core/a/x.ts": 'import { y } from "../b/y.ts";\nimport { s } from "../../skip/s.ts";\n',
        "core/b/y.ts": "export const y = 1;\n",
        "ui/v.ts": 'import { y } from "../core/b/y.ts";\n',
        "skip/s.ts": "export const s = 1;\n",
    }, rule)
    assert list(g.modules) == ["core", "ui"]
    assert g.dependencies == (Dependency("ui", "core", 1),)


def test_the_default_module_rule():
    assert module_of("a/b/c.ts") == "a/b"
    assert module_of("c.ts") == "."
    assert module_of("web/node_modules/x/i.ts") is None
    assert module_of("app/build/generated/G.kt") is None


def test_tests_count_for_their_mirrored_module(repo):
    g = graph(repo, {
        "m/src/main/kotlin/p/sale/Sale.kt": "package p.sale\nclass Sale\n",
        "m/src/test/kotlin/p/sale/SaleTest.kt": "package p.sale\nclass SaleTest\n",
        "m/src/test/kotlin/p/sale/MoreTest.kt": "package p.sale\nclass MoreTest\n",
        "web/src/a.ts": "export const a = 1;\n",
        "web/src/a.test.ts": 'import { a } from "./a.ts";\n',
        "web/src/ui/__tests__/v.test.tsx": 'import { a } from "../../a.ts";\n',
        "web/src/ui/v.tsx": "export const v = 1;\n",
    })
    assert g.modules["m/src/main/kotlin/p/sale"].tests == (
        "m/src/test/kotlin/p/sale/MoreTest.kt", "m/src/test/kotlin/p/sale/SaleTest.kt",
    )
    assert g.modules["web/src"].tests == ("web/src/a.test.ts",)
    assert g.modules["web/src/ui"].tests == ("web/src/ui/__tests__/v.test.tsx",)


def test_a_test_in_a_test_folder_counts_for_the_module_it_imports_most_else_its_mirror(repo):
    g = graph(repo, {
        "api/src/figures.ts": "export const f = 1;\n",
        "api/src/db/queries.ts": "export const q = 1;\n",
        "api/test/figures.test.ts": 'import { f } from "../src/figures.ts";\nimport { q } from "../src/db/queries.ts";\n'
                                    'import { f as g } from "../src/figures.ts";\n',
        "api/test/queries.test.ts": 'import { q } from "../src/db/queries.ts";\n',
        "api/test/helpers/fixtures.ts": 'import { q } from "../../src/db/queries.ts";\n',
        "api/test/nothing.test.ts": 'import { describe } from "vitest";\n',
    })
    assert g.modules["api/src"].tests == ("api/test/figures.test.ts", "api/test/nothing.test.ts")
    assert g.modules["api/src/db"].tests == ("api/test/helpers/fixtures.ts", "api/test/queries.test.ts")
    # A test file imports never count as dependencies.
    assert g.dependencies == ()


def test_mirror_of():
    assert mirror_of("m/src/test/kotlin/p/ATest.kt") == Mirror("m/src/main/kotlin/p/ATest.kt", True)
    assert mirror_of("m/src/androidTest/kotlin/p/ATest.kt") == Mirror("m/src/main/kotlin/p/ATest.kt", True)
    assert mirror_of("api/test/a.test.ts") == Mirror("api/src/a.test.ts", False)
    assert mirror_of("tests/a.test.ts") == Mirror("src/a.test.ts", False)
    assert mirror_of("src/ui/__tests__/v.test.tsx") == Mirror("src/ui/v.test.tsx", True)
    assert mirror_of("src/a.test.ts") == Mirror("src/a.test.ts", True)

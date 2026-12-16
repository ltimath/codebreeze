"""Links between names (design/13)."""

import json

from codebreeze import run, site
from codebreeze.builder import build
from codebreeze.defaults import mirror_of, module_of
from codebreeze.host import PullRequest, PullRequestState
from codebreeze.links import Link, name_links
from codebreeze.parsers import NameRef, kotlin, typescript
from codebreeze.parsers.facts import Use
from codebreeze.run import Exit, main
from codebreeze.snapshot import Snapshot


def links_of(repo, files):
    repo.commit(files)
    with Snapshot.open(repo.path, "main") as snap:
        return name_links(build(snap, module_of, mirror_of), snap)


def pairs(links):
    def show(ref):
        return f"{ref.owner}.{ref.name}" if ref and ref.owner else (ref.name if ref else "(file)")
    return {(show(l.source), show(l.target)) for l in links}


def test_kotlin_uses():
    f = kotlin.parse("a/F.kt", "package a\nimport x.Wallet as W\nfun f(w: W) = helper(w.credit(), Mark.NEW, name = 1)\n")
    assert [b.local for b in f.bindings] == ["W"]
    names = {(u.name, u.qualifier) for u in f.uses}
    assert {("W", None), ("helper", None), ("credit", "w"), ("NEW", "Mark"), ("Mark", None)} <= names
    assert ("name", None) not in names and ("f", None) not in names and ("w", None) in names


def test_kotlin_links(repo):
    k = "m/src/main/kotlin"
    links = links_of(repo, {
        f"{k}/p/plc/Plc.kt": "package p.plc\nclass Plc {\n    fun force(on: Boolean) {}\n}\nenum class Kind { A, B }\nfun ext(x: Int) = x\n",
        f"{k}/p/sale/Sale.kt": "package p.sale\nimport p.plc.Plc\nimport p.plc.Kind as K\nimport p.plc.*\n"
                               "class Sale(private val plc: Plc) {\n    fun run() {\n        plc.force(true)\n"
                               "        val k = K.A\n        helper()\n        3.ext(1)\n    }\n    fun helper() = Same()\n}\n"
                               "class Same\n",
        f"{k}/p/sale/Other.kt": "package p.sale\nfun other() = Same()\n",
    })
    assert pairs(links) == {
        ("Sale", "Plc"),            # the constructor's parameter type
        ("Sale.run", "Plc.force"),   # through a value written with its type
        ("Sale.run", "Kind"),        # an alias, and K.A where A isn't a listed name: the type
        ("Sale.run", "Sale.helper"), # a member of the enclosing type
        ("Sale.run", "ext"),         # an extension function, through a whole-package import
        ("Sale.helper", "Same"),     # the same file
        ("other", "Same"),           # the same package, no import
    }


def test_typescript_uses_bindings_and_typed():
    f = typescript.parse("a.ts", 'import { a, b as c } from "./x";\nimport * as ns from "./y";\nexport * from "./w";\n'
                                 "export function f(p: ApiClient) { return c(ns.t, p.get(), this.api.go()); }\n")
    assert [(b.local, b.imported) for b in f.bindings] == [("a", "a"), ("c", "b"), ("ns", "*")]
    assert [(b.local, b.source) for b in f.reexports] == [("*", "./w")]
    assert [(t.name, t.type) for t in f.typed] == [("p", "ApiClient")]
    names = {(u.name, u.qualifier) for u in f.uses}
    assert {("c", None), ("t", "ns"), ("get", "p"), ("go", "api"), ("ApiClient", None)} <= names


def test_typescript_links(repo):
    links = links_of(repo, {
        "shared/package.json": json.dumps({"name": "@x/shared"}),
        "shared/src/index.ts": 'export * from "./records.ts";\nexport { thing as renamed } from "./things.ts";\n',
        "shared/src/records.ts": "export interface Order { id: string }\nexport const ORDER_KINDS = [1];\n",
        "shared/src/things.ts": "export function thing() {}\n",
        "app/src/client.ts": "export class ApiClient { get() {} }\nexport function make(): ApiClient { return new ApiClient(); }\n",
        "app/src/screen.ts": 'import type { Order } from "@x/shared";\nimport { renamed } from "@x/shared";\n'
                             'import * as client from "./client.ts";\nimport { ApiClient } from "./client.ts";\n'
                             "export function show(o: Order, api: ApiClient) {\n  renamed();\n  client.make();\n"
                             "  api.get();\n  return local();\n}\nexport function local() {}\n",
    })
    assert pairs(links) == {
        ("make", "ApiClient"),
        ("show", "Order"),       # through `export *` in the package's index
        ("show", "thing"),       # through `export { thing as renamed }`
        ("show", "make"),        # `* as client`, then client.make
        ("show", "ApiClient"),   # the type, and api.get through it (members of classes aren't listed)
        ("show", "local"),       # the same file
    }


def test_a_recursive_use_is_no_link_and_code_outside_names_counts_for_the_file(repo):
    links = links_of(repo, {"a/x.ts": "export function f(n: number): number { return f(n - 1); }\nconst y = f(1);\n"})
    assert links == (Link("a/x.ts", None, NameRef("a/x.ts", None, "f"), (2,)),)


def test_the_page_data_numbers_names_and_lists_links(repo, tmp_path):
    repo.commit({"a/x.ts": "export function f() {}\n", "a/y.ts": 'import { f } from "./x.ts";\nexport function g() { f(); f(); }\n'})
    assert main(["--repo", str(repo.path), "--out", str(tmp_path / "out")]) == Exit.OK
    data = json.loads((tmp_path / "out" / site.DATA).read_text())
    ids = {d["name"]: d["id"] for m in data["modules"] for f in m["files"] for d in f["decls"]}
    fids = {f["path"]: f["fid"] for m in data["modules"] for f in m["files"]}
    assert data["name_links"] == [[fids["a/y.ts"], ids["g"], ids["f"], 2, 1]]


def test_a_pr_lists_who_uses_each_changed_name(repo, tmp_path, monkeypatch):
    base = repo.commit({"t/a/a.ts": "export function a() {}\nexport function gone() {}\n",
                        "t/b/b.ts": 'import { a, gone } from "../a/a.ts";\nexport function b() { a(); gone(); }\n',
                        "t/c/c.ts": 'import { a } from "../a/a.ts";\nexport function c() { a(); }\n'})
    repo.git("checkout", "-q", "-b", "feature")
    head = repo.commit({"t/a/a.ts": "export function a(x = 1) {}\n",
                        "t/c/c.ts": 'import { a } from "../a/a.ts";\nexport function c() { a(2); }\n'})
    repo.git("checkout", "-q", "main")
    repo.git("update-ref", "refs/pull/5/head", head)
    pr = PullRequest(5, "Change a", "u", PullRequestState.OPEN, False, "refs/pull/5/head", head, "feature", base)
    monkeypatch.setattr(run, "pull_request", lambda _links, n: pr)
    assert main(["--repo", str(repo.path), "--ref", "main", "--out", str(tmp_path / "out"), "--pr", "5"]) == Exit.OK
    overlay = json.loads((tmp_path / "out" / site.pr_data_file(5)).read_text())
    decls = {d["name"]: d for f in overlay["files"] for d in f["decls"] if d.get("mark")}
    users = {name: {(u["name"], u["touched"]) for u in d["users"]} for name, d in decls.items()}
    assert users["a"] == {("b", False), ("c", True)}   # b.ts isn't in the PR: may need a look
    assert users["gone"] == {("b", False)}             # removed, still used where the PR didn't look: a likely break

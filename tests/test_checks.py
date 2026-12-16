"""Code smells (design/14)."""

import json

from codebreeze import run, site
from codebreeze.builder import build
from codebreeze.checks import SmellKind, Status, compared, smells
from codebreeze.config import Source, apply, read_layer
from codebreeze.defaults import default_config, mirror_of, module_of
from codebreeze.host import PullRequest, PullRequestState
from codebreeze.run import Exit, main
from codebreeze.snapshot import Snapshot


def found(repo, files, layer=None):
    repo.commit(files)
    with Snapshot.open(repo.path, "main") as snap:
        graph = build(snap, module_of, mirror_of)
        config = default_config(graph, snap)
        if layer:
            config = apply(config, read_layer(layer, Source.STATED, snap.text), snap.paths).config
        return smells(graph, config)


def ts(*imports, decl="x"):
    return f"// {decl}\n" + "".join(f'import {{ v }} from "{i}";\n' for i in imports) + f"export const {decl} = 1;\n"


def test_a_cycle_closes_through_the_import_against_the_layers(repo):
    layer = {"t.md": "# Track: t\nColumns: Top | Middle | Bottom\n\n## Module: t/top\nColumn: Top\n\n"
                     "## Module: t/mid\nColumn: Middle\n\n## Module: t/low\nColumn: Bottom\n"}
    out = found(repo, {"t/top/a.ts": ts("../mid/b.ts", decl="a"), "t/mid/b.ts": ts("../low/c.ts", decl="b"),
                       "t/low/c.ts": ts("../top/a.ts", decl="c")}, layer)
    [cycle] = [s for s in out if s.kind is SmellKind.CYCLE]
    assert cycle.modules == ("t/low", "t/mid", "t/top")
    assert cycle.imports == (("t/low", "t/top", 1),)  # bottom importing top: against the layers


def test_a_two_way_pair_in_one_column_closes_on_its_weaker_side(repo):
    out = found(repo, {"t/a/a.ts": ts("../b/b.ts", "../b/b.ts", decl="a"), "t/b/b.ts": ts("../a/a.ts", decl="b")},
                {"t.md": "## Module: t/a\nColumn: 1\n\n## Module: t/b\nColumn: 1\n"})
    [cycle] = [s for s in out if s.kind is SmellKind.CYCLE]
    assert cycle.imports == (("t/b", "t/a", 1),)


def test_the_same_name_twice_unreadable_files_and_no_description(repo):
    out = found(repo, {"t/a/x.ts": "export function machineExists() {}\n",
                       "t/b/y.ts": "export function machineExists() {}\n",
                       "t/c/z.kt": "package c\nclass Broken {\n    fun (\n}\n",
                       "u/a/x.ts": "export function machineExists() {}\n"})
    kinds = {(s.kind, s.key) for s in out}
    assert (SmellKind.SAME_NAME, "name:t:machineExists") in kinds  # u is another track: not counted with t
    same = next(s for s in out if s.kind is SmellKind.SAME_NAME)
    assert same.modules == ("t/a", "t/b") and same.paths == ("t/a/x.ts", "t/b/y.ts")
    assert (SmellKind.UNREADABLE, "file:t/c/z.kt") in kinds
    assert {k for k, key in kinds if key.startswith("undescribed:")} == {SmellKind.NO_DESCRIPTION}


def test_a_forbidden_dependency(repo):
    out = found(repo, {"m/core/a.ts": ts("../app/b.ts", decl="a"), "m/app/b.ts": ts(decl="b")},
                {"config.toml": '[[forbid]]\nfrom = "m/core/**"\nto = "m/app"\nwhy = "core never imports app"\n'})
    [rule] = [s for s in out if s.kind is SmellKind.FORBIDDEN]
    assert (rule.modules, rule.why) == (("m/core", "m/app"), "core never imports app")


def test_compared_marks_new_fixed_and_existing(repo):
    a = found(repo, {"t/a/x.ts": "export const dup = 1;\n", "t/b/y.ts": "export const dup = 1;\n",
                     "t/c/z.ts": "export const other = 1;\n", "t/d/w.ts": "export const other = 1;\n"})
    b = tuple(s for s in a if s.key != "name:t:dup")
    statuses = {s.key: st for s, st in compared(b, a)}
    assert statuses["name:t:dup"] is Status.NEW and statuses["name:t:other"] is Status.EXISTING
    statuses = {s.key: st for s, st in compared(a, b)}
    assert statuses["name:t:dup"] is Status.FIXED
    assert list(statuses.values())[0] is Status.FIXED  # fixed comes before the ones already there


def test_a_pr_that_adds_a_cycle_and_a_forbidden_import(repo, tmp_path, monkeypatch):
    base = repo.commit({"m/core/a.ts": ts(decl="a"), "m/app/b.ts": ts("../core/a.ts", decl="b"),
                        "codebreeze/config.toml": '[[forbid]]\nfrom = "m/core"\nto = "m/app"\nwhy = "core stays pure"\n'})
    repo.git("checkout", "-q", "-b", "feature")
    head = repo.commit({"m/core/a.ts": ts("../app/b.ts", decl="a")})
    repo.git("checkout", "-q", "main")
    repo.git("update-ref", "refs/pull/3/head", head)
    pr = PullRequest(3, "Loop", "u", PullRequestState.OPEN, False, "refs/pull/3/head", head, "feature", base)
    monkeypatch.setattr(run, "pull_request", lambda _links, n: pr)
    assert main(["--repo", str(repo.path), "--ref", "main", "--out", str(tmp_path / "out"), "--pr", "3"]) == Exit.OK
    overlay = json.loads((tmp_path / "out" / site.pr_data_file(3)).read_text())
    new = {(s["kind"], s["status"]) for s in overlay["smells"] if s["status"] == "new"}
    assert new == {("cycle", "new"), ("forbidden dependency", "new")}

"""The site and the host links (design/05)."""

import json

from codebreeze import site
from codebreeze.builder import build
from codebreeze.defaults import default_config, mirror_of, module_of
from codebreeze.host import Links, links_for
from codebreeze.links import name_links
from codebreeze.snapshot import Snapshot


def test_links_for_github_remotes():
    expected = Links("o/r", "https://github.com/o/r", "https://github.com/o/r/blob/{commit}/{path}",
                     "https://github.com/o/r/blob/{commit}/{path}#L{line}", "https://github.com/o/r/tree/{commit}/{path}")
    for remote in ("https://github.com/o/r", "https://github.com/o/r.git", "git@github.com:o/r.git",
                   "ssh://git@github.com/o/r.git", "https://token@github.com/o/r/\n"):
        assert links_for(remote) == expected, remote
    assert links_for("https://gitlab.com/o/r.git") is None


def written(repo, tmp_path, files, links=None):
    repo.commit(files)
    with Snapshot.open(repo.path, "main") as snap:
        graph = build(snap, module_of, mirror_of)
        site.write(tmp_path / "out", snap.commit, graph, default_config(graph, snap), name_links(graph, snap), (), links,
                   "repo", ())
    return json.loads((tmp_path / "out" / site.DATA).read_text())


def test_writes_the_page_and_its_data(repo, tmp_path):
    data = written(repo, tmp_path, {
        "web/a.ts": '// The a module.\nimport { b } from "./lib/b.ts";\nexport const a = 1;\n',
        "web/lib/b.ts": "/** B. */\nexport function b() {}\n",
        "web/lib/b.test.ts": 'import { b } from "./b.ts";\n',
    }, links_for("https://github.com/o/r"))
    page = (tmp_path / "out" / site.PAGE).read_text()
    assert "data.json" in page and "DATA_FORMAT = 1" in page
    assert data["format"] == site.DATA_FORMAT
    assert data["repo"] == {"name": "o/r", "home": "https://github.com/o/r"}
    assert data["links"]["line"] == "https://github.com/o/r/blob/{commit}/{path}#L{line}"
    assert len(data["commit"]["id"]) == 40
    assert [(t["id"], t["key"]) for t in data["tracks"]] == [("web", "web")]
    lib = next(m for m in data["modules"] if m["id"] == "web/lib")
    assert lib["key"] == "web-lib" and lib["tests"] == ["web/lib/b.test.ts"]
    [b] = lib["files"][0]["decls"]
    assert {k: v for k, v in b.items() if k != "id"} == {"name": "b", "kind": "function", "type": False, "line": 2,
                                                          "owner": None, "signature": "function b()", "doc": "B."}
    # web/a.ts imports b and uses it nowhere but the import: no link. Its file has a number.
    assert data["name_links"] == []
    assert isinstance(lib["files"][0]["fid"], int)
    assert lib["files"][0]["lines"] == 2 and lib["files"][0]["errors"] is False
    web = next(m for m in data["modules"] if m["id"] == "web")
    assert web["description"] == {"text": "The a module.", "source": "code", "origin": "web/a.ts"}
    assert data["dependencies"] == [["web", "web/lib", 1]]


def test_keys_are_safe_and_distinct(repo, tmp_path):
    data = written(repo, tmp_path, {"a.b/x.ts": "export const x = 1;\n", "a-b/y.ts": "export const y = 1;\n",
                                    "root.ts": "export const r = 1;\n"})
    assert {m["id"]: m["key"] for m in data["modules"]} == {".": "root", "a-b": "a-b", "a.b": "a-b-2"}
    assert {t["id"]: t["key"] for t in data["tracks"]} == {".": "root", "a-b": "a-b", "a.b": "a-b-2"}
    assert data["links"] is None and data["repo"] == {"name": "repo", "home": ""}
    assert data["prs"] == []

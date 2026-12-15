"""Run: the `codebreeze` command (design/06)."""

import json

from codebreeze import site
from codebreeze.run import Exit, main

from conftest import Repo


def test_draws_the_checked_out_commit_when_there_is_no_remote(repo, tmp_path, capsys):
    repo.commit({"web/a.ts": "export const a = 1;\n"})
    assert main(["--repo", str(repo.path), "--out", str(tmp_path / "out")]) == Exit.OK
    data = json.loads((tmp_path / "out" / site.DATA).read_text())
    assert [m["id"] for m in data["modules"]] == ["web"]
    assert data["repo"]["name"] == "repo"
    assert "1 modules, 1 files, 0 dependencies" in capsys.readouterr().out


def clone(upstream: Repo, tmp_path, *args):
    target = tmp_path / "clone"
    upstream.git("clone", "--quiet", *args, f"file://{upstream.path}", str(target))
    return target


def test_draws_the_remote_default_branch_and_links_to_github(repo, tmp_path):
    repo.commit({"web/a.ts": "export const a = 1;\n"})
    path = clone(repo, tmp_path)
    repo.git("-C", str(path), "remote", "set-url", "origin", "https://github.com/o/r.git")
    assert main(["--repo", str(path), "--out", str(tmp_path / "out")]) == Exit.OK
    data = json.loads((tmp_path / "out" / site.DATA).read_text())
    assert data["repo"]["name"] == "o/r"
    assert data["commit"]["id"] == repo.git("rev-parse", "HEAD").strip()


def test_finds_the_remote_branch_of_a_name(repo, tmp_path):
    repo.commit({"a.ts": "export const a = 1;\n"})
    repo.git("checkout", "-q", "-b", "feature")
    feature = repo.commit({"b.ts": "export const b = 1;\n"})
    repo.git("checkout", "-q", "main")
    path = clone(repo, tmp_path)
    assert main(["--repo", str(path), "--ref", "feature", "--out", str(tmp_path / "out")]) == Exit.OK
    assert json.loads((tmp_path / "out" / site.DATA).read_text())["commit"]["id"] == feature


def test_fetches_a_branch_the_clone_lacks(repo, tmp_path):
    repo.commit({"a.ts": "export const a = 1;\n"})
    repo.git("checkout", "-q", "-b", "feature")
    feature = repo.commit({"b.ts": "export const b = 1;\n"})
    repo.git("checkout", "-q", "main")
    path = clone(repo, tmp_path, "--depth", "1", "--single-branch", "--branch", "main")
    assert main(["--repo", str(path), "--ref", "feature", "--out", str(tmp_path / "out")]) == Exit.OK
    assert json.loads((tmp_path / "out" / site.DATA).read_text())["commit"]["id"] == feature


def test_a_ref_nowhere_fails_with_a_reason(repo, tmp_path, capsys):
    repo.commit({"a.ts": "export const a = 1;\n"})
    path = clone(repo, tmp_path)
    assert main(["--repo", str(path), "--ref", "nowhere", "--out", str(tmp_path / "out")]) == Exit.FAILED
    assert "the commit is not in this clone" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_not_a_repository_fails_with_a_reason(tmp_path, capsys):
    assert main(["--repo", str(tmp_path), "--out", str(tmp_path / "out")]) == Exit.FAILED
    assert "not a git repository" in capsys.readouterr().err

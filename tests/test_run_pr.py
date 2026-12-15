"""Run with PRs, and the host's PR lookup (design/08)."""

import json
import subprocess

import pytest

from codebreeze import host, run, site
from codebreeze.host import HostError, HostFailure, PullRequest, PullRequestState, links_for
from codebreeze.run import Exit, main


def github_answer(monkeypatch, payload, returncode=0):
    def fake(args, **_kwargs):
        assert args[:2] == ["gh", "api"]
        return subprocess.CompletedProcess(args, returncode, json.dumps(payload), "Not Found" if returncode else "")
    monkeypatch.setattr(host.subprocess, "run", fake)


def api_pr(merged_at=None, state="open"):
    return {"title": "Add c", "html_url": "https://github.com/o/r/pull/7", "state": state, "merged_at": merged_at,
            "draft": False, "head": {"sha": "h" * 40, "ref": "feature"}, "base": {"sha": "b" * 40}}


def test_pull_request_states(monkeypatch):
    links = links_for("https://github.com/o/r")
    github_answer(monkeypatch, api_pr())
    pr = host.pull_request(links, 7)
    assert pr == PullRequest(7, "Add c", "https://github.com/o/r/pull/7", PullRequestState.OPEN, False,
                             "refs/pull/7/head", "h" * 40, "feature", "b" * 40)
    github_answer(monkeypatch, api_pr(merged_at="2026-12-01T00:00:00Z", state="closed"))
    assert host.pull_request(links, 7).state is PullRequestState.MERGED
    github_answer(monkeypatch, api_pr(state="closed"))
    assert host.pull_request(links, 7).state is PullRequestState.CLOSED


def test_pull_request_failures(monkeypatch):
    with pytest.raises(HostError) as e:
        host.pull_request(None, 7)
    assert e.value.reason is HostFailure.NO_HOST
    github_answer(monkeypatch, {}, returncode=1)
    with pytest.raises(HostError) as e:
        host.pull_request(links_for("https://github.com/o/r"), 7)
    assert e.value.reason is HostFailure.REFUSED


def test_draws_a_pr_from_a_shallow_clone(repo, tmp_path, monkeypatch):
    # main: a, then the PR branches off and adds c (importing a), then main moves on with b.
    base = repo.commit({"t/a/a.ts": "export const a = 1;\n"})
    repo.git("checkout", "-q", "-b", "feature")
    head = repo.commit({"t/c/c.ts": 'import { a } from "../a/a.ts";\n/** C. */\nexport const c = a;\n'})
    repo.git("checkout", "-q", "main")
    for i in range(3):
        repo.commit({"t/b/b.ts": f"export const b = {i};\n"})
    repo.git("update-ref", "refs/pull/7/head", head)
    clone = tmp_path / "clone"
    repo.git("clone", "-q", "--depth", "1", "--single-branch", "--branch", "main", f"file://{repo.path}", str(clone))
    pr = PullRequest(7, "Add c", "https://example.com/pull/7", PullRequestState.OPEN, False, "refs/pull/7/head",
                     head, "feature", repo.git("rev-parse", "main").strip())
    monkeypatch.setattr(run, "pull_request", lambda _links, n: pr)

    assert main(["--repo", str(clone), "--out", str(tmp_path / "out"), "--pr", "7"]) == Exit.OK
    data = json.loads((tmp_path / "out" / site.DATA).read_text())
    assert data["prs"] == [{"number": 7, "title": "Add c", "state": "open", "file": "pr-7.json"}]
    overlay = json.loads((tmp_path / "out" / site.pr_data_file(7)).read_text())
    assert overlay["base"]["id"] == base and overlay["head"]["id"] == head
    [f] = overlay["files"]
    assert (f["path"], f["status"], f["module"]) == ("t/c/c.ts", "added", "t/c")
    assert [(d["name"], d["mark"]) for d in f["decls"]] == [("c", "new")]
    assert overlay["dependencies"] == [["t/c", "t/a", 1, "new"]]
    assert overlay["modules_added"] == ["t/c"]
    assert [m["id"] for m in overlay["new_modules"]] == ["t/c"]
    # main's b is not part of the PR: it changed on main after the PR left it.
    assert not any(o["path"].startswith("t/b") for o in overlay["others"])


def test_a_merged_pr_is_compared_from_its_recorded_base(repo, tmp_path, monkeypatch):
    base = repo.commit({"t/a/a.ts": "export const a = 1;\n"})
    repo.git("checkout", "-q", "-b", "feature")
    head = repo.commit({"t/a/a.ts": "/** A. */\nexport const a = 2;\n"})
    repo.git("checkout", "-q", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "merge", "feature")
    repo.git("update-ref", "refs/pull/8/head", head)
    pr = PullRequest(8, "Change a", "u", PullRequestState.MERGED, False, "refs/pull/8/head", head, "feature", base)
    monkeypatch.setattr(run, "pull_request", lambda _links, n: pr)
    assert main(["--repo", str(repo.path), "--ref", "main", "--out", str(tmp_path / "out"), "--pr", "8"]) == Exit.OK
    overlay = json.loads((tmp_path / "out" / site.pr_data_file(8)).read_text())
    assert overlay["base"]["id"] == base
    assert [(d["name"], d["mark"]) for d in overlay["files"][0]["decls"]] == [("a", "changed")]


def test_a_host_failure_fails_with_a_reason(repo, tmp_path, capsys):
    repo.commit({"a.ts": "export const a = 1;\n"})
    assert main(["--repo", str(repo.path), "--out", str(tmp_path / "out"), "--pr", "7"]) == Exit.FAILED
    assert "doesn't know this repository's host" in capsys.readouterr().err

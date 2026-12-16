"""Review notes (design/12)."""

import json

from codebreeze import run, site
from codebreeze.host import PullRequest, PullRequestState
from codebreeze.notes import read_notes
from codebreeze.run import Exit, main

NOTES = """Head: abc1234

Adds c, which reads a.

It replaces the old b.

## File: t/c/c.ts
The new module.
Two lines.

### c
The value.

## File: t/missing.ts
Nothing.

### gone
"""


def test_reading_notes():
    n = read_notes(NOTES)
    assert n.head == "abc1234"
    assert n.summary == "Adds c, which reads a.\n\nIt replaces the old b."
    assert n.files["t/c/c.ts"].text == "The new module. Two lines."
    assert n.files["t/c/c.ts"].names == {"c": "The value."}
    assert n.files["t/missing.ts"].names == {"gone": ""}


def test_notes_without_a_head():
    n = read_notes("Just a summary.\n")
    assert (n.head, n.summary, dict(n.files)) == (None, "Just a summary.", {})


def pr_repo(repo):
    base = repo.commit({"t/a/a.ts": "export const a = 1;\n"})
    repo.git("checkout", "-q", "-b", "feature")
    first = repo.commit({"t/c/c.ts": 'import { a } from "../a/a.ts";\nexport const c = a;\n'})
    head = repo.commit({"t/a/a.ts": "// a\nexport const a = 1;\n", "t/c/d.ts": "export const d = 1;\n"})
    repo.git("checkout", "-q", "main")
    repo.git("update-ref", "refs/pull/9/head", head)
    return PullRequest(9, "Add c", "u", PullRequestState.OPEN, False, "refs/pull/9/head", head, "feature", base), first


def test_run_lays_notes_over_the_pr(repo, tmp_path, monkeypatch, capsys):
    pr, first = pr_repo(repo)
    monkeypatch.setattr(run, "pull_request", lambda _links, n: pr)
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "pr-9.md").write_text(
        f"Head: {first}\n\nAdds c.\n\n## File: t/c/c.ts\nWhy c.\n\n### c\nThe value.\n\n### nope\nNo.\n\n"
        "## File: t/a/a.ts\nA comment.\n\n## File: t/zz.ts\nNot here.\n")
    assert main(["--repo", str(repo.path), "--ref", "main", "--out", str(tmp_path / "out"), "--pr", "9",
                 "--notes", str(notes)]) == Exit.OK
    err = capsys.readouterr().err
    assert "the PR doesn't touch t/zz.ts" in err and "the PR doesn't change a name 'nope'" in err
    overlay = json.loads((tmp_path / "out" / site.pr_data_file(9)).read_text())
    assert overlay["notes"]["summary"] == "Adds c."
    files = overlay["notes"]["files"]
    # c.ts didn't change after the head the notes describe; a.ts did, so its note may be out of date.
    assert (files["t/c/c.ts"]["stale"], files["t/a/a.ts"]["stale"]) == (False, True)
    assert files["t/c/c.ts"]["names"] == {"c": "The value.", "nope": "No."}
    by_path = {f["path"]: f for f in overlay["files"]}
    assert by_path["t/a/a.ts"]["change"] == "comments only"
    assert by_path["t/c/c.ts"]["change"] == "code"
    assert [(d["name"], d["mark"], d["change"]) for d in by_path["t/c/c.ts"]["decls"]] == [("c", "new", "code")]
    assert (tmp_path / "out" / "notes" / "pr-9.md").is_file()


def test_notes_without_a_head_are_all_out_of_date(repo, tmp_path, monkeypatch):
    pr, _ = pr_repo(repo)
    monkeypatch.setattr(run, "pull_request", lambda _links, n: pr)
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "pr-9.md").write_text("## File: t/c/c.ts\nWhy c.\n")
    assert main(["--repo", str(repo.path), "--ref", "main", "--out", str(tmp_path / "out"), "--pr", "9",
                 "--notes", str(notes)]) == Exit.OK
    overlay = json.loads((tmp_path / "out" / site.pr_data_file(9)).read_text())
    assert overlay["notes"]["files"]["t/c/c.ts"]["stale"] is True

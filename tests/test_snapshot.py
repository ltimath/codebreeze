"""Snapshot (design/01)."""

import os

import pytest

from codebreeze.snapshot import FileEntry, Snapshot, SnapshotError, SnapshotFailure


def test_lists_regular_files_sorted_with_sizes(repo):
    repo.commit({"src/b.kt": "fun b() {}\n", "a.ts": "export const a = 1;\n", "src/z/y.kt": ""})
    with Snapshot.open(repo.path, "main") as snap:
        assert snap.files == (
            FileEntry("a.ts", 20),
            FileEntry("src/b.kt", 11),
            FileEntry("src/z/y.kt", 0),
        )


def test_reads_text(repo):
    repo.commit({"a.kt": "fun a() = \"สวัสดี\"\n"})
    with Snapshot.open(repo.path, "main") as snap:
        assert snap.text("a.kt") == "fun a() = \"สวัสดี\"\n"


def test_reads_many_files_through_one_process(repo):
    repo.commit({f"f{i}.ts": f"export const x{i} = {i};\n" for i in range(50)})
    with Snapshot.open(repo.path, "main") as snap:
        assert [snap.text(f.path) for f in snap.files] == [f"export const x{i} = {i};\n" for i in sorted(range(50), key=lambda i: f"f{i}.ts")]


def test_a_file_that_is_not_text_reads_as_none(repo):
    repo.commit({"logo.png": b"\x89PNG\r\n\x1a\n\xff\xfe"})
    with Snapshot.open(repo.path, "main") as snap:
        assert snap.text("logo.png") is None


def test_leaves_out_symbolic_links_and_submodules(repo):
    repo.commit({"a.kt": "x"})
    os.symlink("a.kt", repo.path / "link.kt")
    other = repo.git("rev-parse", "HEAD").strip()
    repo.git("update-index", "--add", "--cacheinfo", f"160000,{other},vendored")
    repo.git("add", "link.kt")
    repo.git("commit", "-q", "-m", "link and submodule")
    with Snapshot.open(repo.path, "main") as snap:
        assert [f.path for f in snap.files] == ["a.kt"]


def test_pins_the_commit_the_branch_named_when_opened(repo):
    first = repo.commit({"a.kt": "one"})
    with Snapshot.open(repo.path, "main") as snap:
        repo.commit({"a.kt": "two"})
        assert snap.commit.id == first
        assert snap.text("a.kt") == "one"


def test_ignores_the_working_copy(repo):
    repo.commit({"a.kt": "committed"})
    repo.write({"a.kt": "edited", "new.kt": "untracked"})
    with Snapshot.open(repo.path, "main") as snap:
        assert [f.path for f in snap.files] == ["a.kt"]
        assert snap.text("a.kt") == "committed"


def test_opens_by_full_id_and_reports_the_date(repo):
    first = repo.commit({"a.kt": "one"})
    repo.commit({"a.kt": "two"})
    with Snapshot.open(repo.path, first) as snap:
        assert snap.commit.id == first
        assert snap.text("a.kt") == "one"
        assert snap.commit.date.tzinfo is not None


def test_a_path_not_in_the_snapshot_raises_key_error(repo):
    repo.commit({"a.kt": "x"})
    with Snapshot.open(repo.path, "main") as snap, pytest.raises(KeyError):
        snap.text("missing.kt")


def test_commit_not_found(repo):
    repo.commit({"a.kt": "x"})
    with pytest.raises(SnapshotError) as e:
        Snapshot.open(repo.path, "no-such-branch")
    assert e.value.reason is SnapshotFailure.COMMIT_NOT_FOUND


def test_not_a_repository(tmp_path):
    with pytest.raises(SnapshotError) as e:
        Snapshot.open(tmp_path, "main")
    assert e.value.reason is SnapshotFailure.NOT_A_REPOSITORY


def test_git_missing(repo, monkeypatch):
    repo.commit({"a.kt": "x"})
    monkeypatch.setenv("PATH", "")
    with pytest.raises(SnapshotError) as e:
        Snapshot.open(repo.path, "main")
    assert e.value.reason is SnapshotFailure.GIT_MISSING


def test_close_ends_the_reader_and_a_later_read_starts_a_new_one(repo):
    repo.commit({"a.kt": "x"})
    snap = Snapshot.open(repo.path, "main")
    assert snap.text("a.kt") == "x"
    snap.close()
    assert snap.text("a.kt") == "x"
    snap.close()

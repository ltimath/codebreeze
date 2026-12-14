"""Snapshot: the files of one commit, read from git without touching the working copy (architecture, section 2; design/01)."""

from __future__ import annotations

import enum
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

# ls-tree's modes for regular files: plain and executable. Symbolic links and submodules have other modes.
_REGULAR_FILE_MODES = frozenset({"100644", "100755"})


class SnapshotFailure(enum.Enum):
    """Why a snapshot could not be opened or read (design/01, "Failure cases")."""

    NOT_A_REPOSITORY = "the folder is not a git repository"
    COMMIT_NOT_FOUND = "the commit is not in this clone"
    GIT_MISSING = "git is not installed"
    GIT_FAILED = "git stopped answering"


class SnapshotError(Exception):
    """A snapshot failure: its fixed reason, and the detail for the log."""

    def __init__(self, reason: SnapshotFailure, detail: str):
        super().__init__(f"{reason.value}: {detail}")
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class Commit:
    """The commit a snapshot is pinned to: its full id and its committer date."""

    id: str
    date: datetime


@dataclass(frozen=True)
class FileEntry:
    """One regular file of the commit: its path and its size in bytes."""

    path: str
    size: int


class Snapshot:
    """The files of one commit (design/01). Open it with `Snapshot.open`, then close it, or use it in a `with` block."""

    def __init__(self, repo: Path, commit: Commit, objects: dict[str, tuple[FileEntry, str]]):
        self._repo = repo
        self._objects = objects
        self._reader: subprocess.Popen[bytes] | None = None
        self.commit = commit
        self.files: tuple[FileEntry, ...] = tuple(entry for entry, _ in objects.values())
        self.paths: frozenset[str] = frozenset(objects)

    @classmethod
    def open(cls, repo: Path, ref: str) -> Snapshot:
        """Opens the commit `ref` (an id, a branch or a tag) names now; a branch that moves later doesn't change it."""
        try:
            _git(repo, "rev-parse", "--git-dir")
        except subprocess.CalledProcessError as e:
            raise SnapshotError(SnapshotFailure.NOT_A_REPOSITORY, f"{repo}: {e.stderr.strip()}") from e
        try:
            commit_id = _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").strip()
        except subprocess.CalledProcessError as e:
            raise SnapshotError(SnapshotFailure.COMMIT_NOT_FOUND, f"{ref!r} in {repo}") from e
        date = datetime.fromisoformat(_git(repo, "show", "-s", "--format=%cI", commit_id).strip())
        objects: dict[str, tuple[FileEntry, str]] = {}
        for record in _git(repo, "ls-tree", "-r", "-l", "-z", commit_id).split("\0"):
            if not record:
                continue
            meta, path = record.split("\t", 1)
            mode, _kind, object_id, size = meta.split()
            if mode in _REGULAR_FILE_MODES:
                objects[path] = (FileEntry(path, int(size)), object_id)
        return cls(repo, Commit(commit_id, date), dict(sorted(objects.items())))

    def text(self, path: str) -> str | None:
        """The file's text as UTF-8, or None when it isn't text. A path not in the snapshot raises KeyError."""
        _, object_id = self._objects[path]
        try:
            return self._read(object_id).decode("utf-8")
        except UnicodeDecodeError:
            return None

    def close(self) -> None:
        """Ends the git process that reads file contents, if one was started."""
        if self._reader is not None:
            self._reader.stdin.close()
            self._reader.wait()
            self._reader = None

    def __enter__(self) -> Snapshot:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _read(self, object_id: str) -> bytes:
        if self._reader is None:
            self._reader = subprocess.Popen(
                ["git", "-C", str(self._repo), "cat-file", "--batch"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            )
        reader = self._reader
        try:
            reader.stdin.write(object_id.encode() + b"\n")
            reader.stdin.flush()
            header = reader.stdout.readline().split()
            if len(header) != 3:
                raise SnapshotError(SnapshotFailure.GIT_FAILED, f"no contents for {object_id}: {header!r}")
            size = int(header[2])
            data = reader.stdout.read(size)
            reader.stdout.read(1)  # the newline after the contents
        except (BrokenPipeError, OSError) as e:
            raise SnapshotError(SnapshotFailure.GIT_FAILED, f"reading {object_id}: {e}") from e
        if len(data) != size:
            raise SnapshotError(SnapshotFailure.GIT_FAILED, f"{object_id}: {len(data)} of {size} bytes")
        return data


def _git(repo: Path, *args: str) -> str:
    """Runs one git command in `repo` and returns its output; raises CalledProcessError when git refuses."""
    try:
        return subprocess.run(
            ["git", "-C", str(repo), *args],
            check=True, capture_output=True, text=True, encoding="utf-8", errors="surrogateescape",
        ).stdout
    except FileNotFoundError as e:
        raise SnapshotError(SnapshotFailure.GIT_MISSING, str(e)) from e

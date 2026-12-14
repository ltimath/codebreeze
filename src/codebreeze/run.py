"""Run: the `codebreeze` command. It finds the commit, fetching it when the clone lacks it, and calls the other
modules in order (architecture, section 2; design/06)."""

from __future__ import annotations

import argparse
import enum
import subprocess
import sys
from pathlib import Path

from . import site
from .builder import build
from .defaults import default_config, mirror_of, module_of
from .host import links_for
from .snapshot import Snapshot, SnapshotError, SnapshotFailure

# How much history a fetch brings: one commit is enough to draw it.
FETCH_DEPTH = 1


class Exit(enum.IntEnum):
    """The command's exit codes."""

    OK = 0
    FAILED = 1


def main(argv: list[str] | None = None) -> int:
    """`codebreeze --out DIR [--repo PATH] [--ref REF] [--remote NAME]`: draws the map of one commit into DIR."""
    parser = argparse.ArgumentParser(prog="codebreeze", description="Draw a code map of one commit.")
    parser.add_argument("--out", type=Path, required=True, help="the folder to write the page and its data into")
    parser.add_argument("--repo", type=Path, default=Path("."), help="the repository's folder (default: here)")
    parser.add_argument("--ref", help="the commit, branch or tag to draw (default: the remote's default branch)")
    parser.add_argument("--remote", default="origin", help="the remote to fetch from and link to (default: origin)")
    args = parser.parse_args(argv)
    try:
        snapshot = open_commit(args.repo, args.ref or default_ref(args.repo, args.remote), args.remote)
    except SnapshotError as e:
        print(f"codebreeze: {e}", file=sys.stderr)
        return Exit.FAILED
    with snapshot:
        graph = build(snapshot, module_of, mirror_of)
        config = default_config(graph, snapshot)
        links = links_for(_git(args.repo, "remote", "get-url", args.remote) or "")
        site.write(args.out, snapshot.commit, graph, config, links, args.repo.resolve().name)
    files = sum(len(m.files) for m in graph.modules.values())
    print(f"codebreeze: {snapshot.commit.id[:7]}: {len(graph.modules)} modules, {files} files, "
          f"{len(graph.dependencies)} dependencies → {args.out / site.PAGE}")
    return Exit.OK


def default_ref(repo: Path, remote: str) -> str:
    """The remote's default branch as this clone knows it (`origin/main`), else the checked-out commit."""
    head = _git(repo, "symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD")
    return head.strip() if head else "HEAD"


def open_commit(repo: Path, ref: str, remote: str) -> Snapshot:
    """Opens `ref`; else the remote's branch of that name; else fetches `ref` from the remote (`FETCH_DEPTH`) and opens
    what was fetched."""
    for candidate in (ref, f"{remote}/{ref}"):
        try:
            return Snapshot.open(repo, candidate)
        except SnapshotError as e:
            if e.reason is not SnapshotFailure.COMMIT_NOT_FOUND:
                raise
    name = ref.removeprefix(f"{remote}/")
    try:
        subprocess.run(["git", "-C", str(repo), "fetch", "--quiet", f"--depth={FETCH_DEPTH}", remote, name],
                       check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as e:
        raise SnapshotError(SnapshotFailure.COMMIT_NOT_FOUND,
                            f"{ref!r} is not in this clone, and fetching it from {remote} failed: {e.stderr.strip()}") from e
    return Snapshot.open(repo, "FETCH_HEAD")


def _git(repo: Path, *args: str) -> str | None:
    """One git command's output, or None when git refuses or isn't installed (opening the snapshot then says which)."""
    try:
        result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return result.stdout if result.returncode == 0 else None


if __name__ == "__main__":
    sys.exit(main())

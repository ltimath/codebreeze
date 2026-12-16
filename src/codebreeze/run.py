"""Run: the `codebreeze` command. It finds the commit, fetching it when the clone lacks it, and calls the other
modules in order (architecture, section 2; design/06)."""

from __future__ import annotations

import argparse
import enum
import shutil
import subprocess
import sys
from pathlib import Path

from dataclasses import dataclass

from . import site
from .builder import Graph, build
from .changes import change_set
from .config import LAYER_FOLDER, SETTINGS, Layer, MapConfig, Source, apply, module_rule, read_layer
from .defaults import default_config, mirror_of, module_of
from .host import HostError, PullRequest, links_for, pull_request
from .snapshot import Snapshot, SnapshotError, SnapshotFailure

# Where the implied layer is kept in the output.
IMPLIED_COPY = "implied"
# How much history a fetch brings: one commit is enough to draw it.
FETCH_DEPTH = 1
# How deep to fetch a PR's history, step by step, until where it left the main branch is found.
HISTORY_STEPS = (50, 500, 5000)


class Exit(enum.IntEnum):
    """The command's exit codes."""

    OK = 0
    FAILED = 1


def main(argv: list[str] | None = None) -> int:
    """`codebreeze --out DIR [--repo PATH] [--ref REF] [--remote NAME] [--pr N ...]`: draws the map of one commit into
    DIR, with each PR's changes laid over it."""
    parser = argparse.ArgumentParser(prog="codebreeze", description="Draw a code map of one commit.")
    parser.add_argument("--out", type=Path, required=True, help="the folder to write the page and its data into")
    parser.add_argument("--repo", type=Path, default=Path("."), help="the repository's folder (default: here)")
    parser.add_argument("--ref", help="the commit, branch or tag to draw (default: the remote's default branch)")
    parser.add_argument("--remote", default="origin", help="the remote to fetch from and link to (default: origin)")
    parser.add_argument("--pr", type=int, action="append", default=[], metavar="N",
                        help="a PR to lay over the map (repeat for more); needs the GitHub command line, gh")
    parser.add_argument("--implied", type=Path, metavar="DIR",
                        help="a folder holding the implied layer, drafted from the project's docs (design/10)")
    args = parser.parse_args(argv)
    links = links_for(_git(args.repo, "remote", "get-url", args.remote) or "")
    implied = _folder_files(args.implied) if args.implied else None
    try:
        snapshot = open_commit(args.repo, args.ref or default_ref(args.repo, args.remote), args.remote)
        prs = [pull_request(links, n) for n in args.pr]
        with snapshot:
            drawn = draw(snapshot, implied)
            pr_maps = [pr_map(args.repo, args.remote, pr, implied) for pr in prs]
    except (SnapshotError, HostError) as e:
        print(f"codebreeze: {e}", file=sys.stderr)
        return Exit.FAILED
    for problem in drawn.problems:
        print(f"codebreeze: warning: {problem}", file=sys.stderr)
    graph, config = drawn.graph, drawn.config
    site.write(args.out, snapshot.commit, graph, config, links, args.repo.resolve().name, tuple(pr_maps))
    if args.implied:
        # Kept with the page, so the next run can reuse it while the docs it came from are unchanged.
        shutil.copytree(args.implied, args.out / IMPLIED_COPY, dirs_exist_ok=True)
    files = sum(len(m.files) for m in graph.modules.values())
    print(f"codebreeze: {snapshot.commit.id[:7]}: {len(graph.modules)} modules, {files} files, "
          f"{len(graph.dependencies)} dependencies → {args.out / site.PAGE}")
    for m in pr_maps:
        names = sum(len(f.names) for f in m.changes.files)
        print(f"codebreeze: #{m.pr.number}: {len(m.changes.files)} source files, {names} public names changed, "
              f"{len(m.changes.others)} other files")
    return Exit.OK


@dataclass(frozen=True)
class Drawn:
    """One commit's map: its graph, its configuration with every layer laid over the defaults, and what a layer
    stated that the map had no place for."""

    graph: Graph
    config: MapConfig
    problems: tuple[str, ...]


def draw(snapshot: Snapshot, implied: dict[str, str] | None) -> Drawn:
    """A commit's map: its own `codebreeze/` folder is the explicit layer, `implied` (a folder's files) the implied
    one. Their module rules group the files; then defaults, implied and explicit are laid over each other in turn."""
    explicit_files = {p: snapshot.text(p) or "" for p in snapshot.paths if p.startswith(LAYER_FOLDER + "/")}
    layers: list[Layer] = []
    if implied is not None:
        layers.append(read_layer(implied, Source.DOCS, snapshot.text))
    if explicit_files:
        layers.append(read_layer(explicit_files, Source.STATED, snapshot.text))
    graph = build(snapshot, module_rule(tuple(layers), module_of), mirror_of)
    config, problems = default_config(graph, snapshot), []
    for layer in layers:
        applied = apply(config, layer, snapshot.paths)
        config, problems = applied.config, problems + list(applied.problems)
    return Drawn(graph, config, tuple(problems))


def pr_map(repo: Path, remote: str, pr: PullRequest, implied: dict[str, str] | None) -> site.PullRequestMap:
    """A PR's change set and its head's map, comparing its head with where it left the main branch. Each side is
    drawn with its own layers."""
    base_id = merge_base(repo, remote, pr)
    with Snapshot.open(repo, base_id) as base, Snapshot.open(repo, pr.head) as head:
        base_drawn, head_drawn = draw(base, implied), draw(head, implied)
        return site.PullRequestMap(pr, change_set(repo, base.commit, head.commit, base_drawn.graph, head_drawn.graph),
                                   head_drawn.config)


def _folder_files(folder: Path) -> dict[str, str]:
    """A layer folder's Markdown files and settings, by path within the folder."""
    return {str(p.relative_to(folder)): p.read_text(encoding="utf-8") for p in sorted(folder.rglob("*"))
            if p.is_file() and (p.suffix == ".md" or p.name == SETTINGS)}


def merge_base(repo: Path, remote: str, pr: PullRequest) -> str:
    """Where the PR left the main branch: the merge base of its head and the base commit the host recorded for it
    (for a merged PR, the main branch already holds the head). Fetches the head, the base and then more history,
    `HISTORY_STEPS` at a time, until the clone holds it."""
    for commit, ref in ((pr.head, pr.head_ref), (pr.base, pr.base)):
        if _git(repo, "cat-file", "-e", f"{commit}^{{commit}}") is None:
            _fetch(repo, remote, f"--depth={HISTORY_STEPS[0]}", ref)
    for depth in (0, *HISTORY_STEPS):
        if depth:
            _fetch(repo, remote, f"--deepen={depth}", pr.head_ref, pr.base)
        found = _git(repo, "merge-base", pr.base, pr.head)
        if found:
            return found.strip()
    raise SnapshotError(SnapshotFailure.COMMIT_NOT_FOUND,
                        f"where PR #{pr.number} left its base: no common history within {HISTORY_STEPS[-1]} commits")


def _fetch(repo: Path, remote: str, *args: str) -> None:
    """`git fetch` from the remote; a refusal is the commit not being found, with git's reason."""
    try:
        subprocess.run(["git", "-C", str(repo), "fetch", "--quiet", remote, *args], check=True, capture_output=True,
                       text=True)
    except subprocess.CalledProcessError as e:
        raise SnapshotError(SnapshotFailure.COMMIT_NOT_FOUND,
                            f"{args[-1]!r} is not in this clone, and fetching it from {remote} failed: "
                            f"{e.stderr.strip()}") from e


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
    _fetch(repo, remote, f"--depth={FETCH_DEPTH}", ref.removeprefix(f"{remote}/"))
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

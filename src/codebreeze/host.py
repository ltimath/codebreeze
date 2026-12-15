"""Host adapter: everything that depends on where the repository is hosted; GitHub first (architecture, section 2;
design/05, design/08): the links the page makes to files and lines, and a PR's details."""

from __future__ import annotations

import enum
import json
import re
import subprocess
from dataclasses import dataclass

# github.com remotes, over HTTPS (`https://github.com/owner/repo(.git)`) or SSH (`git@github.com:owner/repo.git`).
_GITHUB = re.compile(r"^(?:https?://(?:[^@/]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)"
                     r"(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+?)(?:\.git)?/?$")


@dataclass(frozen=True)
class Links:
    """Where the page links to: the repository's home, and patterns for a file, a line and a folder at one commit,
    with `{commit}`, `{path}` and `{line}` filled in by the page."""

    name: str
    home: str
    file: str
    line: str
    folder: str


def links_for(remote_url: str) -> Links | None:
    """The links for a repository by its remote's URL; None for a host codebreeze doesn't know, so the page shows
    paths without links."""
    m = _GITHUB.match(remote_url.strip())
    if m is None:
        return None
    home = f"https://github.com/{m['owner']}/{m['repo']}"
    return Links(f"{m['owner']}/{m['repo']}", home, home + "/blob/{commit}/{path}",
                 home + "/blob/{commit}/{path}#L{line}", home + "/tree/{commit}/{path}")


class PullRequestState(enum.Enum):
    """Where a PR stands."""

    OPEN = "open"
    MERGED = "merged"
    CLOSED = "closed"


@dataclass(frozen=True)
class PullRequest:
    """A PR as the host records it: its number, title, page and state; the ref its head can be fetched by and the head
    commit; its branch; and the base branch's commit the host recorded for it, which the PR is compared from."""

    number: int
    title: str
    url: str
    state: PullRequestState
    draft: bool
    head_ref: str
    head: str
    branch: str
    base: str


class HostFailure(enum.Enum):
    """Why the host couldn't answer."""

    NO_HOST = "codebreeze doesn't know this repository's host"
    GH_MISSING = "the GitHub command line (gh) is not installed"
    REFUSED = "GitHub refused the request"


class HostError(Exception):
    """A host failure: its fixed reason, and the detail for the log."""

    def __init__(self, reason: HostFailure, detail: str):
        super().__init__(f"{reason.value}: {detail}")
        self.reason = reason
        self.detail = detail


def pull_request(links: Links | None, number: int) -> PullRequest:
    """PR `number` of the repository `links` belongs to, read through `gh api`."""
    if links is None:
        raise HostError(HostFailure.NO_HOST, f"PR #{number}")
    try:
        result = subprocess.run(["gh", "api", f"repos/{links.name}/pulls/{number}"], capture_output=True, text=True)
    except FileNotFoundError as e:
        raise HostError(HostFailure.GH_MISSING, str(e)) from e
    if result.returncode != 0:
        raise HostError(HostFailure.REFUSED, f"PR #{number} of {links.name}: {result.stderr.strip()}")
    pr = json.loads(result.stdout)
    if pr["merged_at"]:
        state = PullRequestState.MERGED
    elif pr["state"] == "open":
        state = PullRequestState.OPEN
    else:
        state = PullRequestState.CLOSED
    return PullRequest(number, pr["title"], pr["html_url"], state, bool(pr["draft"]), f"refs/pull/{number}/head",
                       pr["head"]["sha"], pr["head"]["ref"], pr["base"]["sha"])

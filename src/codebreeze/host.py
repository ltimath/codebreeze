"""Host adapter: everything that depends on where the repository is hosted; GitHub first (architecture, section 2;
design/05). For now: the links the page makes to files and lines."""

from __future__ import annotations

import re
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

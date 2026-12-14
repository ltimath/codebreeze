"""What a resolver may read of the project besides the parsed files: every path, and any file's text (design/02).
A `Snapshot` is one."""

from __future__ import annotations

from typing import Protocol


class Project(Protocol):
    @property
    def paths(self) -> frozenset[str]:
        """Every file path of the commit."""

    def text(self, path: str) -> str | None:
        """A file's text, or None when it isn't text."""

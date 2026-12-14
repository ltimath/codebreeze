"""Defaults: the default layer, worked out from the code alone (architecture, sections 2 and 3; design/03)."""

from __future__ import annotations

import posixpath

# Folders whose files are never the project's own code: installed packages and build output.
IGNORED_FOLDERS = frozenset({"node_modules", "build", "dist", "out", ".gradle"})


def module_of(path: str) -> str | None:
    """The default module of a file: its folder, so one module per folder (a Kotlin package, as a rule). Files in an
    ignored folder (`IGNORED_FOLDERS`) are left out; files at the repository's root form the module ``"."``."""
    folder = posixpath.dirname(path)
    if any(part in IGNORED_FOLDERS for part in folder.split("/")):
        return None
    return folder or "."

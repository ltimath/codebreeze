"""Defaults: the default layer, worked out from the code alone (architecture, sections 2 and 3; design/03)."""

from __future__ import annotations

import posixpath
from dataclasses import dataclass

# Folders whose files are never the project's own code: installed packages and build output.
IGNORED_FOLDERS = frozenset({"node_modules", "build", "dist", "out", ".gradle"})


def module_of(path: str) -> str | None:
    """The default module of a file: its folder, so one module per folder (a Kotlin package, as a rule). Files in an
    ignored folder (`IGNORED_FOLDERS`) are left out; files at the repository's root form the module ``"."``."""
    folder = posixpath.dirname(path)
    if any(part in IGNORED_FOLDERS for part in folder.split("/")):
        return None
    return folder or "."


# Test folder names: a `test` or `tests` folder stands beside `src`; a `__tests__` folder sits inside the folder it tests.
_BESIDE_SRC = frozenset({"test", "tests"})
_INSIDE = "__tests__"


@dataclass(frozen=True)
class Mirror:
    """Where a test file would sit beside the code it tests, and whether that place is precise. Gradle's `src/test`,
    a `__tests__` folder and a test beside its code mirror their code's folders exactly; a `test` or `tests` folder
    often doesn't, so what the test imports says more."""

    path: str
    precise: bool


def mirror_of(test_path: str) -> Mirror:
    """`src/test…/` becomes `src/main/` (precise), a `test` or `tests` folder becomes `src` (not precise), a `__tests__`
    folder is dropped (precise), and a test already beside its code stays (precise)."""
    parts = test_path.split("/")
    for i, part in enumerate(parts[:-1]):
        if i > 0 and parts[i - 1] == "src" and part.startswith(("test", "androidTest")):
            return Mirror("/".join(parts[:i] + ["main"] + parts[i + 1:]), True)
        if part in _BESIDE_SRC:
            return Mirror("/".join(parts[:i] + ["src"] + parts[i + 1:]), False)
        if part == _INSIDE:
            return Mirror("/".join(parts[:i] + parts[i + 1:]), True)
    return Mirror(test_path, True)

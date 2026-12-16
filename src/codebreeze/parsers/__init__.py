"""Language parsers: one per language, each turning a file into its facts and its imports into files (architecture,
section 2; design/02). A language is added by writing its module and listing it in `LANGUAGES`."""

from __future__ import annotations

import enum
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from . import kotlin, typescript
from .facts import Decl, DeclKind, FileFacts, NameRef, Use
from .project import Project

Resolve = Callable[[str, str], frozenset[str]]
"""Turns an import, as written in the file at the second argument, into the project files it names."""

Link = Callable[[str, Use], NameRef | None]
"""Turns a use of a name in the file at the first argument into the project's public name it names, or None."""


class LanguageName(enum.Enum):
    KOTLIN = "Kotlin"
    TYPESCRIPT = "TypeScript"


@dataclass(frozen=True)
class LanguageParser:
    """One language: the file extensions it reads, how to parse a file, which files are tests by default, how to
    resolve its imports across the project, and how to link its uses of names to the names they name."""

    name: LanguageName
    extensions: tuple[str, ...]
    parse: Callable[[str, str], FileFacts]
    is_test: Callable[[str], bool]
    resolver: Callable[[Mapping[str, FileFacts], Project], Resolve]
    linker: Callable[[Mapping[str, FileFacts], Project], Link]


LANGUAGES = (
    LanguageParser(LanguageName.KOTLIN, kotlin.EXTENSIONS, kotlin.parse, kotlin.is_test, kotlin.resolver,
                   kotlin.linker),
    LanguageParser(LanguageName.TYPESCRIPT, typescript.EXTENSIONS, typescript.parse, typescript.is_test,
                   typescript.resolver, typescript.linker),
)


def language_for(path: str) -> LanguageParser | None:
    """The parser for a file, by its extension; None for a file no parser reads."""
    return next((lang for lang in LANGUAGES if path.endswith(lang.extensions)), None)


__all__ = ["Decl", "DeclKind", "FileFacts", "LANGUAGES", "Link", "NameRef", "Use", "LanguageName", "LanguageParser", "Project", "Resolve",
           "language_for"]

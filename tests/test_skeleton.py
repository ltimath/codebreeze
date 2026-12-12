"""Every module of the architecture exists and imports."""
import importlib

import pytest

MODULES = [
    "codebreeze",
    "codebreeze.snapshot",
    "codebreeze.parsers",
    "codebreeze.parsers.kotlin",
    "codebreeze.parsers.typescript",
    "codebreeze.config",
    "codebreeze.defaults",
    "codebreeze.builder",
    "codebreeze.changes",
    "codebreeze.checks",
    "codebreeze.site",
    "codebreeze.publisher",
    "codebreeze.host",
]


@pytest.mark.parametrize("name", MODULES)
def test_module_imports(name):
    importlib.import_module(name)

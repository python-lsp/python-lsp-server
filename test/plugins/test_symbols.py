# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import os
import sys

import pytest

from pylsp import hookimpl, uris
from pylsp.lsp import SymbolKind
from pylsp.plugins.symbols import pylsp_document_symbols
from pylsp.workspace import Document

PY2 = sys.version[0] == "2"
LINUX = sys.platform.startswith("linux")
CI = os.environ.get("CI")
DOC_URI = uris.from_fs_path(__file__)
DOC = """import sys

a = 'hello'

class B:
    def __init__(self):
        x = 2
        self.y = x

def main(x):
    y = 2 * x
    return y

"""

DOC_IMPORTS = """from . import something
from ..module import something
from module import (a, b)

def main():
    # import ignored
    print("from module import x")  # string with import
    return something

"""


def helper_check_symbols_all_scope(symbols):
    # All eight symbols (import sys, a, B, __init__, x, y, main, y)
    assert len(symbols) == 8

    def sym(name):
        return [s for s in symbols if s["name"] == name][0]

    # Check we have some sane mappings to VSCode constants
    assert sym("a")["kind"] == SymbolKind.Variable
    assert sym("B")["kind"] == SymbolKind.Class
    assert sym("__init__")["kind"] == SymbolKind.Method
    assert sym("main")["kind"] == SymbolKind.Function

    # Not going to get too in-depth here else we're just testing Jedi
    assert sym("a")["location"]["range"]["start"] == {"line": 2, "character": 0}


def test_symbols(config, workspace):
    doc = Document(DOC_URI, workspace, DOC)
    config.update({"plugins": {"jedi_symbols": {"all_scopes": False}}})
    symbols = pylsp_document_symbols(config, doc)

    # All four symbols (import sys, a, B, main)
    # y is not in the root scope, it shouldn't be returned
    assert len(symbols) == 5

    def sym(name):
        return [s for s in symbols if s["name"] == name][0]

    # Check we have some sane mappings to VSCode constants
    assert sym("a")["kind"] == SymbolKind.Variable
    assert sym("B")["kind"] == SymbolKind.Class
    assert sym("main")["kind"] == SymbolKind.Function

    # Not going to get too in-depth here else we're just testing Jedi
    assert sym("a")["location"]["range"]["start"] == {"line": 2, "character": 0}

    # Ensure that the symbol range spans the whole definition
    assert sym("main")["location"]["range"]["start"] == {"line": 9, "character": 0}
    assert sym("main")["location"]["range"]["end"] == {"line": 12, "character": 0}


def test_symbols_complex_imports(config, workspace):
    doc = Document(DOC_URI, workspace, DOC_IMPORTS)
    config.update({"plugins": {"jedi_symbols": {"all_scopes": False}}})
    symbols = pylsp_document_symbols(config, doc)

    import_symbols = [s for s in symbols if s["kind"] == SymbolKind.Module]

    assert len(import_symbols) == 4

    names = [s["name"] for s in import_symbols]
    assert "something" in names
    assert "a" in names or "b" in names

    assert any(
        s["name"] == "main" and s["kind"] == SymbolKind.Function for s in symbols
    )


def test_symbols_all_scopes(config, workspace) -> None:
    doc = Document(DOC_URI, workspace, DOC)
    symbols = pylsp_document_symbols(config, doc)
    helper_check_symbols_all_scope(symbols)


def test_symbols_non_existing_file(config, workspace, tmpdir) -> None:
    path = tmpdir.join("foo.py")
    # Check pre-condition: file must not exist
    assert not path.check(exists=1)

    doc = Document(uris.from_fs_path(str(path)), workspace, DOC)
    symbols = pylsp_document_symbols(config, doc)
    helper_check_symbols_all_scope(symbols)


@pytest.mark.skipif(
    PY2 or not LINUX or not CI, reason="tested on linux and python 3 only"
)
def test_symbols_all_scopes_with_jedi_environment(workspace) -> None:
    doc = Document(DOC_URI, workspace, DOC)

    # Update config extra environment
    env_path = "/tmp/pyenv/bin/python"
    settings = {"pylsp": {"plugins": {"jedi": {"environment": env_path}}}}
    doc.update_config(settings)
    symbols = pylsp_document_symbols(doc._config, doc)
    helper_check_symbols_all_scope(symbols)


DOC_HIERARCHICAL = """class Foo:
    def bar(self):
        def bar():
            c = 100
        a = 100
        song = "🎵"; title = 1
    def other(self):
        pass
"""


@pytest.mark.parametrize("hierarchical", [False, True])
def test_negotiates_document_symbol_shape(pylsp, monkeypatch, hierarchical):
    monkeypatch.setattr(
        pylsp.config,
        "_capabilities",
        {
            "textDocument": {
                "documentSymbol": {"hierarchicalDocumentSymbolSupport": hierarchical}
            }
        },
    )
    pylsp.workspace.put_document(DOC_URI, DOC_HIERARCHICAL)
    result = pylsp.m_text_document__document_symbol(textDocument={"uri": DOC_URI})
    if not hierarchical:
        assert all(
            "location" in symbol and "selectionRange" not in symbol for symbol in result
        )
        assert sum(symbol["name"] == "bar" for symbol in result) == 2
        return

    assert [symbol["name"] for symbol in result] == ["Foo"]
    foo = result[0]
    assert [symbol["name"] for symbol in foo["children"]] == ["bar", "other"]
    bar = foo["children"][0]
    assert [symbol["name"] for symbol in bar["children"]] == [
        "bar",
        "a",
        "song",
        "title",
    ]
    assert [symbol["name"] for symbol in bar["children"][0]["children"]] == ["c"]
    assert bar["kind"] == SymbolKind.Method
    assert bar["range"]["start"] == {"line": 1, "character": 4}
    assert bar["selectionRange"]["start"] == {"line": 1, "character": 8}
    assert bar["children"][-1]["selectionRange"]["start"] == {
        "line": 5,
        "character": 21,
    }
    assert "location" not in foo and "containerName" not in foo


def test_hierarchical_capability_with_legacy_symbol_plugin(pylsp, monkeypatch):
    monkeypatch.setattr(
        pylsp.config,
        "_capabilities",
        {
            "textDocument": {
                "documentSymbol": {"hierarchicalDocumentSymbolSupport": True}
            }
        },
    )
    pylsp.workspace.put_document(DOC_URI, DOC_HIERARCHICAL)
    extra = {
        "name": "plugin",
        "kind": SymbolKind.Variable,
        "location": {
            "uri": DOC_URI,
            "range": {
                "start": {"line": 0, "character": 0},
                "end": {"line": 0, "character": 1},
            },
        },
    }

    class ExtraSymbols:
        @hookimpl
        def pylsp_document_symbols(self, document):
            return [extra]

    pylsp.config.plugin_manager.register(ExtraSymbols(), "extra_symbols")
    result = pylsp.m_text_document__document_symbol(textDocument={"uri": DOC_URI})
    assert extra in result
    assert any(symbol["name"] == "Foo" for symbol in result)
    assert all(
        "location" in symbol and "selectionRange" not in symbol for symbol in result
    )

# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import os

import pytest

from pylsp import hookimpl, uris
from pylsp.plugins.jedi_rename import pylsp_rename
from pylsp.workspace import Document

DOC_NAME = "test1.py"
DOC = """class Test1():
    pass

class Test2(Test1):
    pass
"""

DOC_NAME_EXTRA = "test2.py"
DOC_EXTRA = """from test1 import Test1
x = Test1()
"""

DOC_NAME_SIMPLE = "test3.py"
DOC_SIMPLE = "foo = 12"


@pytest.fixture
def tmp_workspace(temp_workspace_factory):
    return temp_workspace_factory(
        {DOC_NAME: DOC, DOC_NAME_EXTRA: DOC_EXTRA, DOC_NAME_SIMPLE: DOC_SIMPLE}
    )


def test_prepare_rename_capability(pylsp) -> None:
    assert pylsp.capabilities()["renameProvider"] is True
    pylsp.config.capabilities["textDocument"] = {"rename": {"prepareSupport": True}}
    assert pylsp.capabilities()["renameProvider"] == {"prepareProvider": True}

    pylsp.config.update({"plugins": {"jedi_rename": {"enabled": False}}})
    assert pylsp.capabilities()["renameProvider"] is True


def test_prepare_rename_with_legacy_plugin(pylsp) -> None:
    class RenamePlugin:
        @hookimpl
        def pylsp_rename(self):
            return {"changes": {}}

    pylsp.config.plugin_manager.register(RenamePlugin(), name="legacy_rename")
    pylsp.config.capabilities["textDocument"] = {"rename": {"prepareSupport": True}}
    assert pylsp.capabilities()["renameProvider"] is True

    pylsp.config.update({"plugins": {"jedi_rename": {"enabled": False}}})
    uri = uris.from_fs_path(os.path.join(pylsp.workspace.root_path, DOC_NAME_SIMPLE))
    result = pylsp.m_text_document__rename(
        {"uri": uri}, {"line": 0, "character": 0}, "new_name"
    )
    assert result == {"changes": {}}


def test_prepare_rename_range(pylsp) -> None:
    uri = uris.from_fs_path(os.path.join(pylsp.workspace.root_path, "example.py"))
    source = 'x = 1\n"😀😀";x+11  # x\n'
    pylsp.workspace.put_document(uri, source)
    document = {"uri": uri}
    position = {"line": 1, "character": 7}

    assert pylsp.m_text_document__prepare_rename(document, position) == {
        "start": position,
        "end": {"line": 1, "character": 8},
    }
    for line, character in [(1, 3), (1, 15), (2, 0)]:
        assert (
            pylsp.m_text_document__prepare_rename(
                document, {"line": line, "character": character}
            )
            is None
        )

    changes = pylsp.m_text_document__rename(document, position, "y")["documentChanges"]
    assert changes[0]["edits"][0]["newText"] == 'y = 1\n"😀😀";y+11  # x\n'


def test_jedi_rename(tmp_workspace, config) -> None:
    # rename the `Test1` class
    position = {"line": 0, "character": 6}
    DOC_URI = uris.from_fs_path(os.path.join(tmp_workspace.root_path, DOC_NAME))
    doc = Document(DOC_URI, tmp_workspace)

    result = pylsp_rename(config, tmp_workspace, doc, position, "ShouldBeRenamed")
    assert len(result.keys()) == 1

    changes = result.get("documentChanges")
    assert len(changes) == 2

    assert changes[0]["textDocument"]["uri"] == doc.uri
    assert changes[0]["textDocument"]["version"] == doc.version
    assert changes[0].get("edits") == [
        {
            "range": {
                "start": {"line": 0, "character": 0},
                "end": {"line": 5, "character": 0},
            },
            "newText": "class ShouldBeRenamed():\n    pass\n\nclass Test2(ShouldBeRenamed):\n    pass\n",
        }
    ]

    path = os.path.join(tmp_workspace.root_path, DOC_NAME_EXTRA)
    uri_extra = uris.from_fs_path(path)
    assert changes[1]["textDocument"]["uri"] == uri_extra
    # This also checks whether documents not yet added via textDocument/didOpen
    # but that do need to be renamed in the project have a `null` version
    # number.
    assert changes[1]["textDocument"]["version"] is None

    expected = "from test1 import ShouldBeRenamed\nx = ShouldBeRenamed()\n"
    if os.name == "nt":
        # The .write method in the temp_workspace_factory functions writes
        # Windows-style line-endings.
        expected = expected.replace("\n", "\r\n")
    assert changes[1].get("edits") == [
        {
            "range": {
                "start": {"line": 0, "character": 0},
                "end": {"line": 2, "character": 0},
            },
            "newText": expected,
        }
    ]

    # Regression test for issue python-lsp/python-lsp-server#413
    # rename foo
    position = {"line": 0, "character": 0}
    DOC_URI = uris.from_fs_path(os.path.join(tmp_workspace.root_path, DOC_NAME_SIMPLE))
    doc = Document(DOC_URI, tmp_workspace)

    result = pylsp_rename(config, tmp_workspace, doc, position, "bar")
    assert len(result.keys()) == 1

    changes = result.get("documentChanges")
    assert len(changes) == 1

    assert changes[0]["textDocument"]["uri"] == doc.uri
    assert changes[0]["textDocument"]["version"] == doc.version
    assert changes[0].get("edits") == [
        {
            "range": {
                "start": {"line": 0, "character": 0},
                "end": {"line": 0, "character": 0},
            },
            "newText": "bar = 12",
        }
    ]

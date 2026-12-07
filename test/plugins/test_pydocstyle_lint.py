# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import os

import pytest

from pylsp import lsp, uris
from pylsp.plugins import pydocstyle_lint
from pylsp.workspace import Document

DOC_URI = uris.from_fs_path(os.path.join(os.path.dirname(__file__), "pydocstyle.py"))
TEST_DOC_URI = uris.from_fs_path(__file__)

DOC = """import sys

def hello():
\tpass

import json
"""


def test_pydocstyle(config, workspace) -> None:
    doc = Document(DOC_URI, workspace, DOC)
    diags = pydocstyle_lint.pylsp_lint(config, workspace, doc)

    assert all(d["source"] == "pydocstyle" for d in diags)

    # One we're expecting is:
    assert diags[0] == {
        "code": "D100",
        "message": "D100: Missing docstring in public module",
        "severity": lsp.DiagnosticSeverity.Warning,
        "range": {
            "start": {"line": 0, "character": 0},
            "end": {"line": 0, "character": 10},
        },
        "source": "pydocstyle",
    }


def test_pydocstyle_test_document(config, workspace) -> None:
    # The default --match argument excludes test_* documents.
    doc = Document(TEST_DOC_URI, workspace, "")
    diags = pydocstyle_lint.pylsp_lint(config, workspace, doc)
    assert not diags


def test_pydocstyle_empty_source(config, workspace) -> None:
    doc = Document(DOC_URI, workspace, "")
    diags = pydocstyle_lint.pylsp_lint(config, workspace, doc)
    assert diags[0]["message"] == "D100: Missing docstring in public module"
    assert len(diags) == 1


def test_pydocstyle_invalid_source(config, workspace) -> None:
    doc = Document(DOC_URI, workspace, "bad syntax")
    diags = pydocstyle_lint.pylsp_lint(config, workspace, doc)
    # We're unable to parse the file, so can't get any pydocstyle diagnostics
    assert not diags


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize(
    "source, code, line, start, end",
    [
        ('"""Module."""\n\ndef longer_name():\n    pass\n', "D103", 2, 0, 18),
        (
            '"""Module."""\n\nclass Example:\n    """Class."""\n\n    def method(self):\n        pass\n',
            "D102",
            5,
            4,
            21,
        ),
        ('"""Module."""\n\ndef \U00010400():\n    pass\n', "D103", 2, 0, 9),
    ],
)
def test_diagnostic_uses_definition_line(
    config, workspace, newline, source, code, line, start, end
):
    config.update({"plugins": {"pydocstyle": {"select": [code]}}})
    doc = Document(DOC_URI, workspace, source.replace("\n", newline))

    diagnostics = pydocstyle_lint.pylsp_lint(config, workspace, doc)

    assert len(diagnostics) == 1
    assert diagnostics[0]["code"] == code
    assert diagnostics[0]["range"] == {
        "start": {"line": line, "character": start},
        "end": {"line": line, "character": end},
    }

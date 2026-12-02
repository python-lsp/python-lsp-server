# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import sys

import pytest

from pylsp import lsp, uris
from pylsp.plugins import pyflakes_lint
from pylsp.workspace import Document

DOC_URI = uris.from_fs_path(__file__)
DOC = """import sys

def hello():
\tpass

import json
"""

DOC_SYNTAX_ERR = """def hello()
    pass
"""

DOC_UNDEFINED_NAME_ERR = "a = b"


DOC_ENCODING = """# encoding=utf-8
import sys
"""


def test_pyflakes(workspace) -> None:
    doc = Document(DOC_URI, workspace, DOC)
    diags = pyflakes_lint.pylsp_lint(workspace, doc)

    # One we're expecting is:
    msg = "'sys' imported but unused"
    unused_import = [d for d in diags if d["message"] == msg][0]

    assert unused_import["range"]["start"] == {"line": 0, "character": 0}
    assert unused_import["severity"] == lsp.DiagnosticSeverity.Warning


def test_syntax_error_pyflakes(workspace) -> None:
    doc = Document(DOC_URI, workspace, DOC_SYNTAX_ERR)
    diag = pyflakes_lint.pylsp_lint(workspace, doc)[0]

    if sys.version_info[:2] >= (3, 10):
        assert diag["message"] == "expected ':'"
    else:
        assert diag["message"] == "invalid syntax"
    assert diag["range"]["start"] == {"line": 0, "character": 12}
    assert diag["severity"] == lsp.DiagnosticSeverity.Error


def test_undefined_name_pyflakes(workspace) -> None:
    doc = Document(DOC_URI, workspace, DOC_UNDEFINED_NAME_ERR)
    diag = pyflakes_lint.pylsp_lint(workspace, doc)[0]

    assert diag["message"] == "undefined name 'b'"
    assert diag["range"]["start"] == {"line": 0, "character": 4}
    assert diag["severity"] == lsp.DiagnosticSeverity.Error


def test_unicode_encoding(workspace) -> None:
    doc = Document(DOC_URI, workspace, DOC_ENCODING)
    diags = pyflakes_lint.pylsp_lint(workspace, doc)

    assert len(diags) == 1
    assert diags[0]["message"] == "'sys' imported but unused"


@pytest.mark.parametrize(
    ("text", "start", "end"),
    [
        ('"x"; missing', 5, 12),
        ('"é"; missing', 5, 12),
        ('"中"; missing', 5, 12),
        ('"😀"; missing', 6, 13),
        ('"e\u0301"; missing', 6, 13),
        ('missing; "😀"', 0, 13),
    ],
)
@pytest.mark.parametrize("ending", ["", "\n", "\r\n"])
def test_undefined_name_range_uses_utf16(workspace, text, start, end, ending) -> None:
    doc = Document(DOC_URI, workspace, "pass\n" + text + ending)
    diag = pyflakes_lint.pylsp_lint(workspace, doc)[0]
    assert diag["message"] == "undefined name 'missing'"
    assert diag["range"] == {
        "start": {"line": 1, "character": start},
        "end": {"line": 1, "character": end},
    }


@pytest.mark.parametrize(
    ("source", "line", "start", "end"),
    [
        ('"start\u2028😀"\n1; missing\n', 1, 3, 10),
        ("\fmissing\n", 0, 1, 8),
        ("\ufeffé = 1; missing\n", 0, 8, 15),
        ("# coding: latin-1\ré = 1\rprint(é); missing\r", 2, 10, 17),
        ('# coding: cp932\n"¢"; missing\n', 1, 5, 12),
    ],
)
def test_undefined_name_in_editor_source(workspace, source, line, start, end) -> None:
    doc = Document(DOC_URI, workspace, source)
    (diag,) = pyflakes_lint.pylsp_lint(workspace, doc)
    assert diag["message"] == "undefined name 'missing'"
    assert diag["range"] == {
        "start": {"line": line, "character": start},
        "end": {"line": line, "character": end},
    }


@pytest.mark.parametrize(
    "source",
    [
        "#!/usr/bin/env python\r# coding: Native2Ascii\rx = 1\r",
        "# coding: rot13\nx = 1\n",
        "\ufeff# coding: latin-1\nx = 1\n",
    ],
)
def test_invalid_encoding_declaration(workspace, source) -> None:
    with pytest.raises(SyntaxError) as error:
        compile(source.encode("utf-8"), "<string>", "exec")
    doc = Document(DOC_URI, workspace, source)
    (diag,) = pyflakes_lint.pylsp_lint(workspace, doc)
    assert diag["message"] == error.value.msg
    assert diag["severity"] == lsp.DiagnosticSeverity.Error


def test_editor_text_outside_declared_encoding(workspace) -> None:
    source = '# coding: ascii\n"é"; missing\n'
    doc = Document(DOC_URI, workspace, source)
    (diag,) = pyflakes_lint.pylsp_lint(workspace, doc)
    assert "ascii" in diag["message"]
    assert diag["severity"] == lsp.DiagnosticSeverity.Error

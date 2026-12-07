# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import pytest

from pylsp import lsp, uris
from pylsp.plugins import mccabe_lint
from pylsp.workspace import Document

DOC_URI = uris.from_fs_path(__file__)
DOC = """def hello():
\tpass
"""

DOC_SYNTAX_ERR = """def hello()
\tpass"""


def test_mccabe(config, workspace) -> None:
    old_settings = config.settings
    try:
        config.update({"plugins": {"mccabe": {"threshold": 1}}})
        doc = Document(DOC_URI, workspace, DOC)
        diags = mccabe_lint.pylsp_lint(config, workspace, doc)

        assert all(d["source"] == "mccabe" for d in diags)

        # One we're expecting is:
        msg = "Cyclomatic complexity too high: 1 (threshold 1)"
        mod_import = [d for d in diags if d["message"] == msg][0]

        assert mod_import["severity"] == lsp.DiagnosticSeverity.Warning
        assert mod_import["range"]["start"] == {"line": 0, "character": 0}
        assert mod_import["range"]["end"] == {"line": 0, "character": 12}
    finally:
        config._settings = old_settings


def test_mccabe_syntax_error(config, workspace) -> None:
    doc = Document(DOC_URI, workspace, DOC_SYNTAX_ERR)
    assert mccabe_lint.pylsp_lint(config, workspace, doc) is None


@pytest.mark.parametrize("newline", ["", "\n", "\r\n"])
@pytest.mark.parametrize(
    "source, line, start, end",
    [
        ("def hello(): pass", 0, 0, 17),
        ("class Example:\n    def method(self): pass", 1, 4, 26),
        ("def \U00010400(): pass", 0, 0, 14),
    ],
)
def test_mccabe_definition_range(config, workspace, newline, source, line, start, end):
    config.update({"plugins": {"mccabe": {"threshold": 1}}})
    doc = Document(DOC_URI, workspace, source.replace("\n", newline or "\n") + newline)

    diagnostics = mccabe_lint.pylsp_lint(config, workspace, doc)

    assert len(diagnostics) == 1
    assert diagnostics[0]["range"] == {
        "start": {"line": line, "character": start},
        "end": {"line": line, "character": end},
    }

# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

from io import StringIO
from tokenize import detect_encoding

from pyflakes import api as pyflakes_api
from pyflakes import messages

from pylsp import hookimpl, lsp

# Pyflakes messages that should be reported as Errors instead of Warns
PYFLAKES_ERROR_MESSAGES = (
    messages.UndefinedName,
    messages.UndefinedExport,
    messages.UndefinedLocal,
    messages.DuplicateArgument,
    messages.FutureFeatureNotDefined,
    messages.ReturnOutsideFunction,
    messages.YieldOutsideFunction,
    messages.ContinueOutsideLoop,
    messages.BreakOutsideLoop,
    messages.TwoStarredExpressions,
)


@hookimpl
def pylsp_lint(workspace, document):
    with workspace.report_progress("lint: pyflakes"):
        source = document.source
        # Python only treats CR, LF and CRLF as physical line breaks.
        lines = StringIO(source, newline=None).readlines()
        reporter = PyflakesDiagnosticReport(lines)
        try:
            source = _source_for_pyflakes(source, lines)
        except UnicodeEncodeError as error:
            reporter.unexpectedError(document.path, str(error))
        else:
            pyflakes_api.check(source, document.path, reporter)
        return reporter.diagnostics


def _source_for_pyflakes(source, lines):
    header = (line.encode("utf-8") for line in lines[:2])
    try:
        encoding, _ = detect_encoding(header.__next__)
        if b"#\n".decode(encoding) == "#\n":
            # Validate the declaration, but lint the editor's original text.
            # Some encodings change characters on a round trip.
            if encoding not in ("utf-8", "utf-8-sig"):
                source.encode(encoding)
            return source.removeprefix("\ufeff")
    except (SyntaxError, LookupError, UnicodeDecodeError):
        pass
    # Let Python report invalid or conflicting encoding declarations.
    return source.encode("utf-8")


class PyflakesDiagnosticReport:
    def __init__(self, lines) -> None:
        self.lines = lines
        self.diagnostics = []

    def unexpectedError(self, _filename, msg) -> None:
        err_range = {
            "start": {"line": 0, "character": 0},
            "end": {"line": 0, "character": 0},
        }
        self.diagnostics.append(
            {
                "source": "pyflakes",
                "range": err_range,
                "message": msg,
                "severity": lsp.DiagnosticSeverity.Error,
            }
        )

    def syntaxError(self, _filename, msg, lineno, offset, text) -> None:
        # We've seen that lineno and offset can sometimes be None
        lineno = lineno or 1
        offset = offset or 0
        # could be None if the error is due to an invalid encoding
        # see e.g. https://github.com/python-lsp/python-lsp-server/issues/429
        text = text or ""

        err_range = {
            "start": {"line": lineno - 1, "character": offset},
            "end": {"line": lineno - 1, "character": offset + len(text)},
        }
        self.diagnostics.append(
            {
                "source": "pyflakes",
                "range": err_range,
                "message": msg,
                "severity": lsp.DiagnosticSeverity.Error,
            }
        )

    def flake(self, message) -> None:
        """Get message like <filename>:<lineno>: <msg>"""
        line_number = message.lineno - 1
        line = self.lines[line_number].rstrip("\r\n")
        # Pyflakes uses AST UTF-8 byte offsets. LSP positions count UTF-16 code units.
        if line.isascii():
            start, end = message.col, len(line)
        else:
            byte_column = message.col
            if line_number == 0 and line.startswith("\ufeff"):
                byte_column += 3
            prefix = line.encode("utf-8")[:byte_column].decode("utf-8")
            start = len(prefix.encode("utf-16-le")) // 2
            end = len(line.encode("utf-16-le")) // 2
        err_range = {
            "start": {"line": line_number, "character": start},
            "end": {"line": line_number, "character": end},
        }

        severity = lsp.DiagnosticSeverity.Warning
        for message_type in PYFLAKES_ERROR_MESSAGES:
            if isinstance(message, message_type):
                severity = lsp.DiagnosticSeverity.Error
                break

        self.diagnostics.append(
            {
                "source": "pyflakes",
                "range": err_range,
                "message": message.message % message.message_args,
                "severity": severity,
            }
        )

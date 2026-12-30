# Writing a lint plugin

Plugins are Python packages installed in the same environment as the language
server. They use [Pluggy](https://pluggy.readthedocs.io/en/stable/) hooks to
contribute results to the server. The available hooks are declared in
[`pylsp/hookspecs.py`](../pylsp/hookspecs.py).

## Hook inputs and results

For example, the `pylsp_lint` hook is called when linting open documents, after
changes and after saves. For a Python text document, it receives:

- `config`: a [`Config`](../pylsp/config/config.py) object. To read the
  plugin's settings for a document, call
  `config.plugin_settings("example_lint", document_path=document.path)`.
- `workspace`: a [`Workspace`](../pylsp/workspace.py) object representing the
  document's workspace.
- `document`: a [`Document`](../pylsp/workspace.py) object. Use
  `document.source` or `document.lines` for the current editor buffer, which
  may not match the contents on disk.
- `is_saved`: a boolean, true on opening or saving a file and false on an
  ordinary edit. Plugins can use it to skip expensive work while typing.

A hook implementation may declare only the arguments it uses, but the
argument names must match the hook specification. Return a list of
[LSP Diagnostic](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.17/specification/#diagnostic)
objects (Python dictionaries); return an empty list when there are no
diagnostics to publish. Report issues in the source as diagnostics rather than
raising exceptions, which the plugin manager logs as hook failures.

## Minimal example

The following plugin reports a warning for a line that starts with `# TODO`.

In `example_lint.py`:

```python
from pylsp import hookimpl, lsp


@hookimpl
def pylsp_lint(document):
    diagnostics = []
    for index, line in enumerate(document.lines):
        if line.startswith("# TODO"):
            diagnostics.append({
                "source": "example_lint",
                "message": "Unfinished TODO",
                "severity": lsp.DiagnosticSeverity.Warning,
                "range": {
                    "start": {"line": index, "character": 0},
                    "end": {"line": index, "character": 6},
                },
            })
    return diagnostics
```

LSP positions are zero-based; the end position is exclusive. This example
reports the six ASCII characters in the marker, not the remainder of the line.
For ranges containing non-ASCII text, follow the position encoding used by
the language server.

Register the implementation as an entry point in the plugin's
`pyproject.toml` (with the other package metadata):

```toml
[project.entry-points.pylsp]
example_lint = "example_lint"
```

Install the plugin into the language server's Python environment and restart
the server. Opening a file containing `# TODO` at the beginning of a line
should produce a diagnostic tagged with `example_lint`. Changing the line
to ordinary code should clear that diagnostic. The client can disable
the plugin by setting `pylsp.plugins.example_lint.enabled` to `false`.

See the built-in [Pyflakes plugin](../pylsp/plugins/pyflakes_lint.py) for
a real lint implementation using these hooks.

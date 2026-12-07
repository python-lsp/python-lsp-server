# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.

import pytest

from pylsp import uris
from pylsp.plugins import signature
from pylsp.workspace import Document

DOC_URI = uris.from_fs_path(__file__)
DOC = """import sys

def main(param1, param2):
    \"\"\" Main docstring

    Args:
        param1 (str): Docs for param1
    \"\"\"
    raise Exception()

main(
"""

MULTI_LINE_DOC = """import sys

def main(param1=None,
            param2=None,
            param3=None,
            param4=None,
            param5=None,
            param6=None,
            param7=None,
            param8=None):
    \"\"\" Main docstring

    Args:
        param1 (str): Docs for param1
    \"\"\"
    raise Exception()

main(
"""


def test_no_signature(workspace) -> None:
    # Over blank line
    sig_position = {"line": 9, "character": 0}
    doc = Document(DOC_URI, workspace, DOC)

    sigs = signature.pylsp_signature_help(doc._config, doc, sig_position)["signatures"]
    assert not sigs


def test_signature(workspace) -> None:
    # Over '( ' in main(
    sig_position = {"line": 10, "character": 5}
    doc = Document(DOC_URI, workspace, DOC)

    sig_info = signature.pylsp_signature_help(doc._config, doc, sig_position)

    sigs = sig_info["signatures"]
    assert len(sigs) == 1
    assert sigs[0]["label"] == "main(param1, param2)"
    assert sigs[0]["parameters"][0]["label"] == "param1"
    assert sigs[0]["parameters"][0]["documentation"] == {
        "kind": "markdown",
        "value": "Docs for param1",
    }

    assert sig_info["activeParameter"] == 0


def test_multi_line_signature(workspace) -> None:
    # Over '( ' in main(
    sig_position = {"line": 17, "character": 5}
    doc = Document(DOC_URI, workspace, MULTI_LINE_DOC)

    sig_info = signature.pylsp_signature_help(doc._config, doc, sig_position)

    sigs = sig_info["signatures"]
    assert len(sigs) == 1
    assert sigs[0]["label"] == (
        "main(param1=None, param2=None, param3=None, param4=None, "
        "param5=None, param6=None, param7=None, param8=None)"
    )
    assert sigs[0]["parameters"][0]["label"] == "param1"
    assert sigs[0]["parameters"][0]["documentation"] == {
        "kind": "markdown",
        "value": "Docs for param1",
    }

    assert sig_info["activeParameter"] == 0


@pytest.mark.parametrize(
    "regex,doc",
    [
        (signature.SPHINX, "    :param test: parameter docstring"),
        (signature.EPYDOC, "    @param test: parameter docstring"),
        (signature.GOOGLE, "    test (str): parameter docstring"),
    ],
)
def test_docstring_params(regex, doc) -> None:
    m = regex.match(doc)
    assert m.group("param") == "test"
    assert m.group("doc") == "parameter docstring"


def test_signature_without_docstring(
    workspace_with_signature_docstring_disabled,
) -> None:
    # Over '( ' in main(
    sig_position = {"line": 10, "character": 5}
    doc = Document(DOC_URI, workspace_with_signature_docstring_disabled, DOC)

    sig_info = signature.pylsp_signature_help(doc._config, doc, sig_position)

    sigs = sig_info["signatures"]
    assert len(sigs) == 1
    assert sigs[0]["documentation"] == {"kind": "markdown", "value": ""}


@pytest.mark.parametrize(
    "annotation, description",
    [
        ("", "Protocol: https://example.test:8080/path"),
        ("(str)", "Protocol: https://example.test:8080/path"),
        ("(:obj:`str`, optional)", "Protocol: https://example.test:8080/path"),
        ("(dict[str, str])", "Key: value"),
        ("", "Ordinary documentation"),
        ("(str)", "Ordinary documentation"),
        ("(tuple(int, str))", "Ordinary documentation"),
        (
            "(Callable[[tuple(int, str)], str])",
            "Protocol: https://example.test:8080/path",
        ),
        ("(str)", "Read (cached): value"),
    ],
)
def test_google_parameter_description_colons(workspace, annotation, description):
    source = (
        'def collect(value):\n    """Collect a value.\n\n    Args:\n'
        f'        value {annotation}: {description}\n    """\n    pass\n\ncollect('
    )
    doc = Document(DOC_URI, workspace, source)
    position = {"line": len(source.splitlines()) - 1, "character": len("collect(")}

    result = signature.pylsp_signature_help(doc._config, doc, position)

    assert result["signatures"][0]["parameters"][0]["documentation"] == {
        "kind": "markdown",
        "value": description,
    }


@pytest.mark.parametrize(
    "parameter_docs",
    [
        "    Args:\n        *args: Positional: values.\n        **kwargs: Keyword: values.",
        "    Args:\n        *args (tuple[int, ...]): Positional: values.\n"
        "        **kwargs (dict[str, str]): Keyword: values.",
        "    Args:\n        *args (tuple(int, str)): Positional: values.\n"
        "        **kwargs (:obj:`dict`, optional): Keyword: values.",
        "    :param *args: Positional: values.\n    :param **kwargs: Keyword: values.",
        "    @param *args: Positional: values.\n    @param **kwargs: Keyword: values.",
    ],
    ids=["google", "google-typed", "google-nested", "sphinx", "epydoc"],
)
def test_variadic_parameter_documentation(workspace, parameter_docs) -> None:
    source = (
        'def collect(*args, **kwargs):\n    """Collect values.\n\n'
        f'{parameter_docs}\n    """\n    pass\n\ncollect('
    )
    doc = Document(DOC_URI, workspace, source)
    position = {"line": len(source.splitlines()) - 1, "character": len("collect(")}

    result = signature.pylsp_signature_help(doc._config, doc, position)

    assert result["signatures"][0]["parameters"] == [
        {
            "label": "args",
            "documentation": {"kind": "markdown", "value": "Positional: values."},
        },
        {
            "label": "kwargs",
            "documentation": {"kind": "markdown", "value": "Keyword: values."},
        },
    ]

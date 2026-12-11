# Copyright 2017-2020 Palantir Technologies, Inc.
# Copyright 2021- Python Language Server Contributors.
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import jedi

from pylsp import _utils, hookimpl, uris

if TYPE_CHECKING:
    from jedi.api import Script
    from jedi.api.classes import Name

    from pylsp.config.config import Config
    from pylsp.workspace import Document

log = logging.getLogger(__name__)


MAX_JEDI_GOTO_HOPS = 100


def _resolve_definitions(
    candidates: list[Name], script: Script, settings: dict[str, Any]
) -> list[Name]:
    pending = list(reversed(candidates))
    visited = set()
    resolved = []
    hops = 0
    while pending:
        candidate = pending.pop()
        if candidate.is_definition():
            resolved.append(candidate)
            continue
        if (
            candidate.module_path != script.path
            or candidate.line is None
            or candidate.column is None
            or hops >= MAX_JEDI_GOTO_HOPS
        ):
            continue
        position = (candidate.line, candidate.column)
        if position in visited:
            continue
        visited.add(position)
        hops += 1
        pending.extend(
            reversed(
                script.goto(
                    follow_imports=settings.get("follow_imports", True),
                    follow_builtin_imports=settings.get("follow_builtin_imports", True),
                    line=candidate.line,
                    column=candidate.column,
                )
            )
        )
    return resolved


@hookimpl
def pylsp_definitions(
    config: Config, document: Document, position: dict[str, int]
) -> list[dict[str, Any]]:
    settings = config.plugin_settings("jedi_definition")
    code_position = _utils.position_to_jedi_linecolumn(document, position)
    script = document.jedi_script(use_document_path=True)
    auto_import_modules = jedi.settings.auto_import_modules

    try:
        jedi.settings.auto_import_modules = []
        definitions = script.goto(
            follow_imports=settings.get("follow_imports", True),
            follow_builtin_imports=settings.get("follow_builtin_imports", True),
            **code_position,
        )
        definitions = _resolve_definitions(definitions, script, settings)
    finally:
        jedi.settings.auto_import_modules = auto_import_modules

    follow_builtin_defns = settings.get("follow_builtin_definitions", True)
    locations = []
    seen = set()
    for definition in definitions:
        if definition.line is None or definition.column is None:
            continue
        if not follow_builtin_defns and not _not_internal_definition(definition):
            continue
        uri = uris.uri_with(document.uri, path=str(definition.module_path))
        line, column = definition.line - 1, definition.column
        end_column = column + len(definition.name)
        key = (uri, line, column, end_column)
        if key in seen:
            continue
        seen.add(key)
        locations.append(
            {
                "uri": uri,
                "range": {
                    "start": {"line": line, "character": column},
                    "end": {"line": line, "character": end_column},
                },
            }
        )
    return locations


def _not_internal_definition(definition: Name) -> bool:
    return (
        definition.line is not None
        and definition.column is not None
        and definition.module_path is not None
        and not definition.in_builtin_module()
    )

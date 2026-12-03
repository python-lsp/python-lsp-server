# Copyright 2021- Python Language Server Contributors.

from importlib.metadata import distribution
from unittest.mock import patch

import pytest

from pylsp import IS_WIN
from pylsp.config.config import Config
from test.test_notebook_document import wait_for_condition
from test.test_utils import send_initialize_request

INITIALIZATION_OPTIONS = {
    "pylsp": {
        "plugins": {
            "flake8": {"enabled": True},
            "pycodestyle": {"enabled": False},
            "pyflakes": {"enabled": False},
        },
    }
}


def test_disable_jedi_plugins(tmp_path) -> None:
    disabled = {
        "plugins": {"jedi": {"enabled": False}, "jedi_completion": {"enabled": True}}
    }
    config = Config(tmp_path.as_uri(), {"pylsp": disabled}, 0, {})
    manager = config.plugin_manager
    jedi_plugins = {
        manager.get_plugin(entry.name)
        for entry in distribution("python-lsp-server").entry_points
        if entry.group == "pylsp" and entry.name.startswith("jedi_")
    }
    assert None not in jedi_plugins
    assert manager.get_plugin("jedi_completion") in jedi_plugins
    assert jedi_plugins.issubset(config.disabled_plugins)
    assert manager.get_plugin("folding") not in config.disabled_plugins

    extra_plugin = object()
    manager.register(extra_plugin, "jedi_extra")
    config.update(disabled)
    assert extra_plugin not in config.disabled_plugins

    config.update(
        {"plugins": {"jedi": {"enabled": True}, "jedi_hover": {"enabled": False}}}
    )
    assert manager.get_plugin("jedi_hover") in config.disabled_plugins
    assert (jedi_plugins - {manager.get_plugin("jedi_hover")}).isdisjoint(
        config.disabled_plugins
    )


@pytest.mark.skipif(IS_WIN, reason="Flaky on Windows")
def test_set_flake8_using_init_opts(client_server_pair) -> None:
    client, server = client_server_pair
    send_initialize_request(client, INITIALIZATION_OPTIONS)
    for key, value in INITIALIZATION_OPTIONS["pylsp"]["plugins"].items():
        assert server.workspace._config.settings().get("plugins").get(key).get(
            "enabled"
        ) == value.get("enabled")


@pytest.mark.skipif(IS_WIN, reason="Flaky on Windows")
def test_set_flake8_using_workspace_did_change_configuration(
    client_server_pair,
) -> None:
    client, server = client_server_pair
    send_initialize_request(client, None)
    assert (
        server.workspace._config.settings().get("plugins").get("flake8").get("enabled")
        is False
    )

    with patch.object(server.workspace, "update_config") as mock_update_config:
        client._endpoint.notify(
            "workspace/didChangeConfiguration",
            {"settings": INITIALIZATION_OPTIONS},
        )
        wait_for_condition(lambda: mock_update_config.call_count >= 1)

        for key, value in INITIALIZATION_OPTIONS["pylsp"]["plugins"].items():
            assert server.workspace._config.settings().get("plugins").get(key).get(
                "enabled"
            ) == value.get("enabled")

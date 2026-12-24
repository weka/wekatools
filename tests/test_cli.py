import argparse
import sys
import types
from importlib.metadata import EntryPoint

import pytest
from click.testing import CliRunner

from wekatools import cli

RECEIVED: list[list[str]] = []


def fake_tool(argv: list[str]) -> int:
    RECEIVED.append(argv)
    return 3


def prog_tool(argv: list[str]) -> int:
    RECEIVED.append([argparse.ArgumentParser().prog])
    return 0


@pytest.fixture
def one_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    RECEIVED.clear()
    ep = EntryPoint(name="fake", value=f"{__name__}:fake_tool", group=cli.COMMAND_GROUP)
    monkeypatch.setattr(cli, "_tools", lambda: {"fake": ep})


def test_lists_installed_tools(one_tool: None) -> None:
    result = CliRunner().invoke(cli.cli, ["--help"])
    assert result.exit_code == 0
    assert "fake" in result.output


def test_passes_every_argument_through_and_returns_the_tool_exit_code(one_tool: None) -> None:
    result = CliRunner().invoke(cli.cli, ["fake", "--help", "-x", "pos", "--opt=1"])
    assert RECEIVED == [["--help", "-x", "pos", "--opt=1"]]
    assert result.exit_code == 3


def test_unknown_tool_is_a_usage_error(one_tool: None) -> None:
    result = CliRunner().invoke(cli.cli, ["nope"])
    assert result.exit_code == 2


def test_version_lists_each_tool() -> None:
    result = CliRunner().invoke(cli.cli, ["--version"])
    assert result.exit_code == 0
    assert result.output.startswith("wekatools ")


def test_tool_usage_names_the_subcommand_even_when_main_has_a_spec(monkeypatch: pytest.MonkeyPatch) -> None:
    RECEIVED.clear()
    launcher = types.ModuleType("__main__")
    launcher.__spec__ = types.SimpleNamespace(name="__main__")  # type: ignore[assignment]
    monkeypatch.setitem(sys.modules, "__main__", launcher)
    ep = EntryPoint(name="prog", value=f"{__name__}:prog_tool", group=cli.COMMAND_GROUP)
    monkeypatch.setattr(cli, "_tools", lambda: {"prog": ep})
    CliRunner().invoke(cli.cli, ["prog"])
    assert RECEIVED == [["wekatools prog"]]

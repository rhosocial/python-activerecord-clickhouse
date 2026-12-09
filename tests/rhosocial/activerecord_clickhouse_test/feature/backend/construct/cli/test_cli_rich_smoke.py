# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/cli/test_cli_rich_smoke.py
"""Style-only smoke tests for the rich renderers of the CLI commands.

This module is the small with-rich run. Every test here asserts only that a
rich render happened -- styled output, a table with rows, box-drawing
characters -- and nothing about what the render says. The content assertions
live on the no-rich side, where the commands print JSON and the text is
stable.

Only ``status`` renders rich output now that ``info`` is the shared plain-text
command; ``query`` and the other subcommands only serialize rows, so they have
no style to assert.
"""

import sys
import types

import pytest

from rhosocial.activerecord.backend.impl.clickhouse.cli import status as status_mod
from rhosocial.activerecord.backend.introspection.status import (
    ServerOverview,
    StatusCategory,
    StatusItem,
)
from support.rich_env import requires_rich


class _StyledTable:
    def __init__(self, *args, **kwargs):
        self.columns = []
        self.rows = []

    def add_column(self, *args, **kwargs):
        self.columns.append(args)

    def add_row(self, *args, **kwargs):
        self.rows.append(args)


class _TableConsole:
    tables = []

    def __init__(self, *args, **kwargs):
        pass

    def print(self, *items, **kwargs):
        _TableConsole.tables.extend(item for item in items if isinstance(item, _StyledTable))


@pytest.fixture
def table_console():
    console_mod = types.ModuleType("rich.console")
    console_mod.Console = _TableConsole
    table_mod = types.ModuleType("rich.table")
    table_mod.Table = _StyledTable
    rich_mod = types.ModuleType("rich")
    rich_mod.console = console_mod
    rich_mod.table = table_mod
    _TableConsole.tables = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(sys.modules, "rich", rich_mod)
        patch.setitem(sys.modules, "rich.console", console_mod)
        patch.setitem(sys.modules, "rich.table", table_mod)
        yield _TableConsole.tables


def _minimal_overview():
    return ServerOverview(
        server_version="26.7",
        server_vendor="ClickHouse",
        configuration=[
            StatusItem(name="max_threads", value=8, category=StatusCategory.CONFIGURATION)
        ],
    )


def test_status_reaches_the_console_as_a_table_with_rows(table_console):
    status_mod._display_status_rich(_minimal_overview())

    assert table_console
    assert table_console[0].columns
    assert table_console[0].rows


@requires_rich
def test_status_renders_box_borders_with_real_rich(capsys):
    status_mod._display_status_rich(_minimal_overview())

    out = capsys.readouterr().out
    assert out.strip()
    assert any(char in out for char in "┌│└")

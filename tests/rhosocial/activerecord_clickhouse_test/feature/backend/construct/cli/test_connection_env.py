# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/cli/test_connection_env.py
"""Environment-variable defaults for the ClickHouse CLI connection arguments.

The port is the only integer read from the environment. A shell that exports it
with an empty value (a recording script assigning an unset variable) must fall
back to the default instead of crashing the parser with ``int("")``.
"""

import argparse

import pytest

from rhosocial.activerecord.backend.impl.clickhouse.cli.connection import add_connection_args


def _port(monkeypatch, value):
    """Build the connection parser under one CLICKHOUSE_PORT value and read the port."""
    if value is None:
        monkeypatch.delenv("CLICKHOUSE_PORT", raising=False)
    else:
        monkeypatch.setenv("CLICKHOUSE_PORT", value)
    parser = argparse.ArgumentParser()
    add_connection_args(parser)
    return parser.parse_args([]).port


class TestPortEnv:
    @pytest.mark.parametrize("value", ["", "   ", "\t", "\n  \t"])
    def test_blank_falls_back_to_default(self, monkeypatch, value):
        assert _port(monkeypatch, value) == 8123

    def test_unset_falls_back_to_default(self, monkeypatch):
        assert _port(monkeypatch, None) == 8123

    @pytest.mark.parametrize("value,expected", [("9000", 9000), (" 8124 ", 8124)])
    def test_valid_number_is_used(self, monkeypatch, value, expected):
        assert _port(monkeypatch, value) == expected

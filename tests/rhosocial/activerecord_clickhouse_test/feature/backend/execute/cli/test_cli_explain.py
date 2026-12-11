# tests/rhosocial/activerecord_clickhouse_test/feature/backend/execute/cli/test_cli_explain.py
"""Offline contract for the ClickHouse ``explain`` CLI adapter.

The shared command and its input/exit-code contract are covered in core. This
module checks the half ClickHouse owns: the command is registered and dispatches
through ``get_handler``, the adapter supplies the ClickHouse connection flags and
builds an unconnected backend, and the generated EXPLAIN SQL goes through the
ClickHouse dialect. That dialect is narrower than PostgreSQL's -- only TEXT,
JSON and TREE formats, no VERBOSE/COSTS/BUFFERS/TIMING/SETTINGS/WAL, and
``ANALYZE`` is version-gated -- so the refusals are asserted here too.

No server is needed: a stub backend answers ``connect()`` and records the SQL it
would have run. The real dialect is kept, so the SQL and refusal messages are the
backend's own.
"""

import argparse
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace

import pytest

from rhosocial.activerecord.backend.cli import explain as explain_cli
from rhosocial.activerecord.backend.impl.clickhouse.__main__ import main
from rhosocial.activerecord.backend.impl.clickhouse.backend import ClickHouseBackend
from rhosocial.activerecord.backend.impl.clickhouse.cli import COMMAND_NAMES
from rhosocial.activerecord.backend.impl.clickhouse.cli import explain as explain_mod
from rhosocial.activerecord.backend.impl.clickhouse.cli import get_handler
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect
from rhosocial.activerecord.backend.schema import StatementType


class _FakeBackend:
    """A backend whose dialect is real and whose execution is recorded."""

    last = None

    def __init__(self, connection_config=None):
        self.connection_config = connection_config
        self.dialect = ClickHouseDialect()
        self._connection = None
        self.executed = []
        self.connected = False
        type(self).last = self

    def connect(self):
        self.connected = True
        self._connection = object()

    def introspect_and_adapt(self):
        """The unadapted dialect keeps no version, so version gates answer no."""

    def disconnect(self):
        self.connected = False
        self._connection = None

    def execute(self, sql, params, options=None):
        self.executed.append((sql, params, options))
        return SimpleNamespace(data=[{"explain": "plan"}], duration=0.01)


class _AdaptedBackend(_FakeBackend):
    """The same stub after a successful version probe."""

    def introspect_and_adapt(self):
        self.dialect.version = (26, 7, 0)


def run_cli(argv):
    """Run the CLI entry in-process and capture stdout, stderr and ``SystemExit``."""
    out, err = io.StringIO(), io.StringIO()
    exc = None
    with redirect_stdout(out), redirect_stderr(err):
        try:
            main(argv)
        except SystemExit as error:
            exc = error
    return out.getvalue(), err.getvalue(), exc


def build_parser():
    """Build the top-level parser with the real explain subparser."""
    top = argparse.ArgumentParser()
    subparsers = top.add_subparsers(dest="command")
    explain_mod.create_parser(subparsers)
    return top


def _subparser(root, name):
    for action in root._actions:
        if isinstance(action, argparse._SubParsersAction):
            return action.choices[name]
    raise AssertionError("no subparsers")


def _install_backend(monkeypatch, backend_class=_FakeBackend):
    """Install the stub class under the name the adapter looks up."""
    monkeypatch.setattr(explain_mod, "ClickHouseBackend", backend_class)
    return backend_class


CONNECTION = ["--database", "app"]


class TestRegistration:
    def test_explain_is_in_the_command_list(self):
        assert "explain" in COMMAND_NAMES

    def test_help_lists_explain(self):
        out, _, exc = run_cli(["--help"])
        assert exc is not None and exc.code == 0
        assert "explain" in out

    def test_get_handler_resolves_the_explain_module(self):
        assert get_handler("explain") is explain_mod.handle

    def test_the_shared_option_surface_and_connection_flags_are_offered(self):
        text = _subparser(build_parser(), "explain").format_help()
        for option in (
            "--analyze",
            "--verbose",
            "--costs",
            "--buffers",
            "--timing",
            "--settings",
            "--wal",
            "--plan-format",
            "--dry-run",
            "--force",
            "--param",
            "--named-query",
            "--output",
            "--file",
            "--log-level",
            "--rich-ascii",
            "--host",
            "--port",
            "--database",
            "--user",
            "--password",
            "--ssl",
            "--named-connection",
            "--conn-param",
        ):
            assert option in text, f"the explain parser omits {option}"
        # The driver is synchronous-only, so --async stays parseable but is
        # deliberately hidden from help.
        assert "--async" not in text


class TestAdapterFactories:
    def test_sync_factory_builds_an_unconnected_clickhouse_backend(self):
        args = build_parser().parse_args(
            [
                "explain",
                "--host",
                "ch.local",
                "--port",
                "8124",
                "--database",
                "app",
                "SELECT 1",
            ]
        )

        backend = explain_mod._ADAPTER.open_sync_backend(args)

        assert isinstance(backend, ClickHouseBackend)
        assert backend._connection is None
        assert backend.config.host == "ch.local"
        assert backend.config.port == 8124
        assert backend.config.database == "app"

    def test_async_factory_hits_the_sync_only_placeholder(self):
        """clickhouse-connect is synchronous-only, so the async class refuses."""
        args = build_parser().parse_args(["explain"] + CONNECTION + ["SELECT 1"])

        with pytest.raises(NotImplementedError, match="synchronous-only"):
            explain_mod._ADAPTER.open_async_backend(args)

    def test_async_is_refused_with_the_refused_exit_code(self):
        """The shared command never reaches the placeholder; it refuses first."""
        out, err, exc = run_cli(["explain", "--async"] + CONNECTION + ["SELECT 1"])

        assert exc is not None and exc.code == explain_cli.EXIT_REFUSED
        assert "--async is not supported by the ClickHouse backend" in err
        assert out == ""


class TestDispatch:
    def test_raw_sql_is_explained_and_executed(self, monkeypatch):
        _install_backend(monkeypatch)

        out, err, exc = run_cli(
            ["explain", "-o", "json"] + CONNECTION + ["SELECT 1"]
        )

        assert exc is None, f"stderr: {err}\nstdout: {out}"
        assert json.loads(out) == [{"explain": "plan"}]
        backend = _FakeBackend.last
        sql, params, options = backend.executed[0]
        assert sql == "EXPLAIN SELECT 1"
        assert options.stmt_type == StatementType.EXPLAIN
        assert backend.connected is False

    def test_dry_run_prints_the_statement_and_executes_nothing(self, monkeypatch):
        _install_backend(monkeypatch)

        out, err, exc = run_cli(
            ["explain", "--dry-run"] + CONNECTION + ["SELECT 1"]
        )

        assert exc is None, f"stderr: {err}"
        assert "EXPLAIN SELECT 1" in out
        assert _FakeBackend.last.executed == []

    def test_plan_format_is_rendered_by_the_clickhouse_dialect(self, monkeypatch):
        _install_backend(monkeypatch)

        out, err, exc = run_cli(
            ["explain", "--dry-run", "--plan-format", "json"]
            + CONNECTION
            + ["SELECT 1"]
        )

        assert exc is None, f"stderr: {err}"
        assert "json=1" in out


class TestDialectConcerns:
    def test_an_option_clickhouse_lacks_is_refused(self, monkeypatch):
        """ClickHouse EXPLAIN has no VERBOSE option; the dialect says so."""
        _install_backend(monkeypatch)

        _, err, exc = run_cli(
            ["explain", "--verbose"] + CONNECTION + ["SELECT 1"]
        )

        assert exc is not None and exc.code == explain_cli.EXIT_REFUSED
        assert "EXPLAIN VERBOSE" in err
        assert _FakeBackend.last.executed == []

    def test_analyze_is_refused_before_the_version_is_known(self, monkeypatch):
        """ANALYZE arrived in ClickHouse 26.7; an unadapted dialect says no."""
        _install_backend(monkeypatch)

        _, err, exc = run_cli(
            ["explain", "--analyze"] + CONNECTION + ["SELECT 1"]
        )

        assert exc is not None and exc.code == explain_cli.EXIT_REFUSED
        assert "EXPLAIN ANALYZE" in err
        assert _FakeBackend.last.executed == []

    def test_analyze_runs_once_the_adapted_version_allows_it(self, monkeypatch):
        _install_backend(monkeypatch, _AdaptedBackend)

        out, err, exc = run_cli(
            ["explain", "--analyze", "-o", "json"] + CONNECTION + ["SELECT 1"]
        )

        assert exc is None, f"stderr: {err}\nstdout: {out}"
        sql = _AdaptedBackend.last.executed[0][0]
        assert sql == "EXPLAIN ANALYZE SELECT 1"


class TestUsage:
    def test_multiple_statements_are_refused(self, monkeypatch):
        _install_backend(monkeypatch)

        _, _, exc = run_cli(
            ["explain"] + CONNECTION + ["SELECT 1; SELECT 2"]
        )

        assert exc is not None and exc.code == explain_cli.EXIT_USAGE
        assert _FakeBackend.last.executed == []

    def test_an_already_explain_statement_is_refused(self, monkeypatch):
        _install_backend(monkeypatch)

        _, err, exc = run_cli(
            ["explain"] + CONNECTION + ["EXPLAIN SELECT 1"]
        )

        assert exc is not None and exc.code == explain_cli.EXIT_USAGE
        assert "already an EXPLAIN" in err
        assert _FakeBackend.last.executed == []

    def test_no_sql_on_a_terminal_is_a_usage_error(self, monkeypatch):
        _install_backend(monkeypatch)

        class _Terminal:
            @staticmethod
            def isatty():
                return True

        monkeypatch.setattr(sys, "stdin", _Terminal())

        _, err, exc = run_cli(["explain"] + CONNECTION)

        assert exc is not None and exc.code == explain_cli.EXIT_USAGE
        assert "no SQL provided" in err
        assert _FakeBackend.last.executed == []

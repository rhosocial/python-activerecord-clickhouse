# tests/rhosocial/activerecord_clickhouse_test/feature/backend/execute/cli/test_partition_cli.py
"""Offline contract for the ClickHouse ``partition`` CLI command.

The shared runner is exercised through this backend's adapter with a fake
backend: the ClickHouse dialect is real, so the capability matrix and the
per-operation suggestion protocols answer exactly as they do in production,
but no server is contacted. The vendor-only verbs are driven through the
backend CLI's own dispatch.
"""

import argparse
import io
import json

import pytest
from rhosocial.activerecord.backend.cli import partition as shared

from rhosocial.activerecord.backend.impl.clickhouse.__main__ import parse_args
from rhosocial.activerecord.backend.impl.clickhouse.cli import partition as mod
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


class FakeIntrospector:
    """Answers the one catalogue question the shared runner asks."""

    def __init__(self, state=None):
        self.state = state
        self.calls = []

    def clear_cache(self):
        self.calls.append(("clear_cache",))

    def get_partition_state(self, table_name, schema=None, include_stats=False):
        self.calls.append(("get_partition_state", table_name, schema, include_stats))
        return self.state


class FakeBackend:
    """A ClickHouse backend whose dialect is real and whose I/O is recorded."""

    def __init__(self, state=None):
        self.dialect = ClickHouseDialect(version=(26, 7, 1))
        self.introspector = FakeIntrospector(state)
        self.executed = []
        self.disconnect_calls = 0

    def introspect_and_adapt(self):
        """The real backend learns the server version here; already adapted."""

    def execute(self, sql, params=()):
        self.executed.append((sql, tuple(params)))

    def disconnect(self):
        self.disconnect_calls += 1


@pytest.fixture
def backend(monkeypatch):
    """Install a fake backend behind the adapter's backend factory."""
    fake = FakeBackend()
    monkeypatch.setattr(mod, "create_backend", lambda args: fake)
    return fake


@pytest.fixture(autouse=True)
def _partition_suggestion_entry_point(monkeypatch):
    """Restore the entry point the shared runner still calls.

    This core lineage keeps ``partition_suggestion_outcome`` on
    ``_TableDeriver`` and no longer re-exports it from
    ``TableMigrationManager``, while the shared partition runner (and core's
    own partition tests) still call the latter. Drop this shim once core
    re-exports it again.
    """
    from rhosocial.activerecord.base.derivation import _TableDeriver
    from rhosocial.activerecord.migration.manager import TableMigrationManager

    monkeypatch.setattr(
        TableMigrationManager,
        "partition_suggestion_outcome",
        staticmethod(_TableDeriver.partition_suggestion_outcome),
        raising=False,
    )


def _parser():
    root = argparse.ArgumentParser(prog="clickhouse")
    subparsers = root.add_subparsers(dest="command", required=True)
    mod.create_parser(subparsers)
    return root


def _run(argv, backend):
    """Parse and run one shared verb, returning (exit code, output)."""
    args = _parser().parse_args(argv)
    out = io.StringIO()
    code = shared.run(args, mod.ADAPTER, out=out)
    return code, out.getvalue()


def _run_extension(argv, backend):
    """Parse and run one ClickHouse-only verb, returning (exit code, output)."""
    args = _parser().parse_args(argv)
    out = io.StringIO()
    code = mod._run_extension(args, out=out)
    return code, out.getvalue()


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def test_partition_is_registered_on_the_backend_cli():
    args = parse_args(["partition", "status"])
    assert args.command == "partition"
    assert args.partition_command == "status"


@pytest.mark.parametrize(
    "argv",
    [
        ["freeze", "--table", "events"],
        ["unfreeze", "--table", "events", "--backup-name", "bk"],
        ["clear-in-partition", "--table", "events", "--kind", "COLUMN", "--object", "payload"],
        ["optimize-final", "--table", "events"],
        ["replace", "--table", "events", "--name", "202601", "--source", "staging"],
    ],
)
def test_clickhouse_extension_verbs_are_registered(argv):
    args = parse_args(["partition"] + argv)
    assert args.partition_command == argv[0]


# ---------------------------------------------------------------------------
# Shared verbs
# ---------------------------------------------------------------------------


def test_status_lists_every_operation(backend):
    code, output = _run(["partition", "status"], backend)
    assert code == shared.EXIT_ACTION
    for operation in shared.PartitionOperation:
        assert operation.value in output


def test_status_json_names_the_dialect_and_every_operation(backend):
    code, output = _run(["partition", "status", "--format", "json"], backend)
    assert code == shared.EXIT_ACTION
    payload = json.loads(output)
    assert payload["dialect"] == "ClickHouse"
    assert {row["operation"] for row in payload["operations"]} == {
        operation.value for operation in shared.PartitionOperation
    }


def test_a_valued_plan_renders_the_partition_id_statement(backend):
    code, output = _run(
        [
            "partition",
            "plan",
            "--table",
            "events",
            "--op",
            "drop",
            "--strategy",
            "EXPRESSION",
            "--name",
            "202601",
        ],
        backend,
    )
    assert code == shared.EXIT_ACTION
    assert "drop: satisfied / valued" in output
    assert "ALTER TABLE `events` DROP PARTITION ID '202601'" in output


def test_a_structurally_absent_operation_is_not_a_refusal(backend):
    code, output = _run(
        [
            "partition",
            "plan",
            "--table",
            "events",
            "--op",
            "coalesce",
            "--strategy",
            "EXPRESSION",
        ],
        backend,
    )
    assert code == shared.EXIT_ABSENT
    assert "structurally absent" in output


def test_json_plan_keeps_the_common_envelope(backend):
    code, output = _run(
        [
            "partition",
            "plan",
            "--table",
            "events",
            "--op",
            "drop",
            "--strategy",
            "EXPRESSION",
            "--name",
            "202601",
            "--format",
            "json",
        ],
        backend,
    )
    assert code == shared.EXIT_ACTION
    payload = json.loads(output)
    assert payload["operation"] == "drop"
    assert payload["table"] == "events"
    assert payload["implemented"] is True
    assert payload["status"] == "satisfied"
    assert payload["state"] == "valued"
    assert payload["sql"] == [
        {"sql": "ALTER TABLE `events` DROP PARTITION ID '202601'", "params": []}
    ]


def test_apply_without_confirmation_executes_nothing(backend):
    code, output = _run(
        [
            "partition",
            "apply",
            "--table",
            "events",
            "--op",
            "drop",
            "--strategy",
            "EXPRESSION",
            "--name",
            "202601",
        ],
        backend,
    )
    assert code == shared.EXIT_USAGE
    assert "pass --yes" in output
    assert backend.executed == []


def test_retention_reads_bare_definitions_as_partition_ids(backend):
    code, output = _run(
        [
            "partition",
            "plan",
            "--table",
            "events",
            "--op",
            "retention",
            "--strategy",
            "EXPRESSION",
            "--definition",
            "202601",
            "--definition",
            "202602",
        ],
        backend,
    )
    assert code == shared.EXIT_ACTION
    assert output.count("DROP PARTITION ID") == 2


def test_a_schema_flag_is_refused_by_name(backend):
    with pytest.raises(SystemExit) as excinfo:
        mod.handle(
            _parser().parse_args(
                ["partition", "plan", "--table", "events", "--schema", "app", "--op", "drop"]
            )
        )
    assert excinfo.value.code == shared.EXIT_USAGE


# ---------------------------------------------------------------------------
# ClickHouse-only verbs
# ---------------------------------------------------------------------------


def test_a_vendor_verb_renders_and_waits_for_confirmation(backend):
    code, output = _run_extension(
        [
            "partition",
            "freeze",
            "--table",
            "events",
            "--name",
            "202601",
            "--backup-name",
            "before_migration",
        ],
        backend,
    )
    assert code == shared.EXIT_USAGE
    assert (
        "ALTER TABLE `events` FREEZE PARTITION ID '202601' "
        "WITH NAME 'before_migration'" in output
    )
    assert backend.executed == []


def test_a_vendor_verb_executes_with_yes(backend):
    code, _ = _run_extension(
        [
            "partition",
            "optimize-final",
            "--table",
            "events",
            "--name",
            "202601",
            "--yes",
        ],
        backend,
    )
    assert code == shared.EXIT_ACTION
    assert backend.executed == [("OPTIMIZE TABLE `events` PARTITION ID '202601' FINAL", ())]


def test_a_vendor_verb_json_envelope(backend):
    code, output = _run_extension(
        [
            "partition",
            "replace",
            "--table",
            "events",
            "--name",
            "202601",
            "--source",
            "staging",
            "--format",
            "json",
        ],
        backend,
    )
    assert code == shared.EXIT_USAGE
    payload = json.loads(output)
    assert payload["operation"] == "replace"
    assert payload["table"] == "events"
    assert payload["applied"] is False
    assert payload["sql"] == ("ALTER TABLE `events` REPLACE PARTITION ID '202601' FROM `staging`")

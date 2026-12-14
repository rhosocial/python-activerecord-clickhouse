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
from types import SimpleNamespace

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


# ---------------------------------------------------------------------------
# Every operation this backend's dialect implements a suggestion protocol for
# ---------------------------------------------------------------------------

#: One ``plan`` invocation per supported operation, with the structured answer
#: it must produce: (request flags, exit code, answer headline, rendered SQL).
#: The SQL is ``None`` when the answer carries no statement -- an absent
#: no-op or a refusal -- and the test then asserts no ``SQL:`` line is printed.
SUPPORTED_PLAN_CASES = [
    pytest.param(
        ["--op", "build", "--strategy", "EXPRESSION", "--key", "event_date"],
        shared.EXIT_ACTION,
        "build: satisfied / valued",
        "PARTITION BY `event_date`",
        id="build-valued",
    ),
    pytest.param(
        ["--op", "build", "--strategy", "EXPRESSION"],
        shared.EXIT_REFUSED,
        "build: refused / absent",
        None,
        id="build-refused",
    ),
    pytest.param(
        ["--op", "add", "--strategy", "EXPRESSION"],
        shared.EXIT_NO_ACTION,
        "add: satisfied / absent",
        None,
        id="add-absent",
    ),
    pytest.param(
        ["--op", "drop", "--strategy", "EXPRESSION", "--name", "202601"],
        shared.EXIT_ACTION,
        "drop: satisfied / valued",
        "ALTER TABLE `events` DROP PARTITION ID '202601'",
        id="drop-valued",
    ),
    pytest.param(
        ["--op", "drop", "--strategy", "EXPRESSION"],
        shared.EXIT_REFUSED,
        "drop: refused / absent",
        None,
        id="drop-refused",
    ),
    pytest.param(
        ["--op", "detach", "--strategy", "EXPRESSION", "--name", "202601"],
        shared.EXIT_ACTION,
        "detach: satisfied / valued",
        "ALTER TABLE `events` DETACH PARTITION ID '202601'",
        id="detach-valued",
    ),
    pytest.param(
        ["--op", "attach", "--strategy", "EXPRESSION", "--name", "202601"],
        shared.EXIT_ACTION,
        "attach: satisfied / valued",
        "ALTER TABLE `events` ATTACH PARTITION ID '202601'",
        id="attach-valued",
    ),
    pytest.param(
        ["--op", "split", "--strategy", "EXPRESSION", "--name", "202601"],
        shared.EXIT_REFUSED,
        "split: refused / absent",
        None,
        id="split-refused",
    ),
    pytest.param(
        ["--op", "merge", "--strategy", "EXPRESSION", "--name", "202601"],
        shared.EXIT_REFUSED,
        "merge: refused / absent",
        None,
        id="merge-refused",
    ),
    pytest.param(
        [
            "--op",
            "move",
            "--strategy",
            "EXPRESSION",
            "--name",
            "202601",
            "--destination",
            "cold",
            "--destination-kind",
            "volume",
        ],
        shared.EXIT_ACTION,
        "move: satisfied / valued",
        "ALTER TABLE `events` MOVE PARTITION ID '202601' TO VOLUME 'cold'",
        id="move-valued",
    ),
    pytest.param(
        ["--op", "move", "--strategy", "EXPRESSION", "--name", "202601"],
        shared.EXIT_REFUSED,
        "move: refused / absent",
        None,
        id="move-refused",
    ),
    pytest.param(
        ["--op", "remove_partitioning", "--strategy", "EXPRESSION"],
        shared.EXIT_REFUSED,
        "remove_partitioning: refused / absent",
        None,
        id="remove-partitioning-refused",
    ),
    pytest.param(
        ["--op", "retention", "--strategy", "EXPRESSION"],
        shared.EXIT_NO_ACTION,
        "retention: satisfied / absent",
        None,
        id="retention-absent",
    ),
    pytest.param(
        ["--op", "table_drop"],
        shared.EXIT_ACTION,
        "table_drop: satisfied / valued",
        "DROP TABLE `events`",
        id="table-drop-valued",
    ),
]


@pytest.mark.parametrize("flags, exit_code, headline, sql", SUPPORTED_PLAN_CASES)
def test_every_supported_operation_plans_through_the_cli(backend, flags, exit_code, headline, sql):
    code, output = _run(["partition", "plan", "--table", "events", *flags], backend)
    assert code == exit_code
    assert headline in output
    if sql is None:
        assert "SQL:" not in output
    else:
        assert f"SQL: {sql}" in output
    assert backend.executed == []


#: The valued subset of the matrix, replayed through the JSON envelope:
#: (operation, request flags, rendered SQL).
SUPPORTED_VALUED_JSON_CASES = [
    pytest.param(
        "build",
        ["--op", "build", "--strategy", "EXPRESSION", "--key", "event_date"],
        "PARTITION BY `event_date`",
        id="build",
    ),
    pytest.param(
        "drop",
        ["--op", "drop", "--strategy", "EXPRESSION", "--name", "202601"],
        "ALTER TABLE `events` DROP PARTITION ID '202601'",
        id="drop",
    ),
    pytest.param(
        "detach",
        ["--op", "detach", "--strategy", "EXPRESSION", "--name", "202601"],
        "ALTER TABLE `events` DETACH PARTITION ID '202601'",
        id="detach",
    ),
    pytest.param(
        "attach",
        ["--op", "attach", "--strategy", "EXPRESSION", "--name", "202601"],
        "ALTER TABLE `events` ATTACH PARTITION ID '202601'",
        id="attach",
    ),
    pytest.param(
        "move",
        [
            "--op",
            "move",
            "--strategy",
            "EXPRESSION",
            "--name",
            "202601",
            "--destination",
            "cold",
            "--destination-kind",
            "volume",
        ],
        "ALTER TABLE `events` MOVE PARTITION ID '202601' TO VOLUME 'cold'",
        id="move",
    ),
    pytest.param(
        "table_drop",
        ["--op", "table_drop"],
        "DROP TABLE `events`",
        id="table-drop",
    ),
]


@pytest.mark.parametrize("operation, flags, sql", SUPPORTED_VALUED_JSON_CASES)
def test_every_valued_operation_keeps_the_json_envelope(backend, operation, flags, sql):
    code, output = _run(
        ["partition", "plan", "--table", "events", *flags, "--format", "json"], backend
    )
    assert code == shared.EXIT_ACTION
    payload = json.loads(output)
    assert payload["operation"] == operation
    assert payload["table"] == "events"
    assert payload["implemented"] is True
    assert payload["status"] == "satisfied"
    assert payload["state"] == "valued"
    assert payload["sql"] == [{"sql": sql, "params": []}]
    assert backend.executed == []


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


def test_apply_yes_executes_the_valued_chain(backend):
    backend.introspector.state = SimpleNamespace(
        bounds=[SimpleNamespace(name="202601"), SimpleNamespace(name="202602")]
    )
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
            "--yes",
        ],
        backend,
    )
    assert code == shared.EXIT_ACTION
    assert backend.executed == [("ALTER TABLE `events` DROP PARTITION ID '202601'", ())]
    assert "applied: partitions before=['202601', '202602'] " "after=['202601', '202602']" in output


def test_apply_yes_does_not_execute_a_non_valued_answer(backend):
    code, output = _run(
        [
            "partition",
            "apply",
            "--table",
            "events",
            "--op",
            "add",
            "--strategy",
            "EXPRESSION",
            "--yes",
            "--format",
            "json",
        ],
        backend,
    )
    assert code == shared.EXIT_NO_ACTION
    payload = json.loads(output)
    assert payload["operation"] == "add"
    assert payload["state"] == "absent"
    assert "applied" not in payload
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

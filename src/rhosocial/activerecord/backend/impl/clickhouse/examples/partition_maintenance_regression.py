# src/rhosocial/activerecord/backend/impl/clickhouse/examples/partition_maintenance_regression.py
"""Live regression walkthrough for ClickHouse's partition-maintenance suggestions.

This example is also an operational check: it connects to a disposable
ClickHouse database, reads the live partition catalogue, asks every partition
suggestion ClickHouse implements, and shows the decision each one returns -- the
expression chain to run, the alternatives named by a refusal, or the structural
absence of a decision point.

Run it against a scratch database (the table below is created and always removed
by ``--apply``)::

    CLICKHOUSE_HOST=127.0.0.1 CLICKHOUSE_PORT=8123 CLICKHOUSE_DATABASE=ar_demo \
    CLICKHOUSE_USER=default CLICKHOUSE_PASSWORD=secret \
    python -m rhosocial.activerecord.backend.impl.clickhouse.examples.partition_maintenance_regression

The default is a dry run: it connects, reads the catalogue, prints each
suggestion's decision and SQL, and executes no DDL. Pass ``--apply`` to create
the scratch table, execute every valued chain the server supports, and read the
catalogue back after each step. The scratch table is dropped in either mode.
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Iterable, List, Optional, Protocol, Sequence, Tuple

from rhosocial.activerecord.backend.expression import Column
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    DropTableStatement,
    TableConstraint,
    TableForeignKeyConstraint,
)
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.suggestion import (
    CommentShape,
    ConstraintKind,
    ConstraintShape,
    CreateTableProperty,
    CreateTableRequest,
    DropTableProperty,
    DropTableRequest,
    GeneratedKeyPreference,
    GeneratedKeyRequest,
    IndexShape,
    PartitionMoveTarget,
    PartitionProperty,
    PartitionAddRequest,
    PartitionAttachRequest,
    PartitionBuildRequest,
    PartitionDetachRequest,
    PartitionDropRequest,
    PartitionMergeRequest,
    PartitionMoveRequest,
    PartitionRemovePartitioningRequest,
    PartitionRetentionRequest,
    PartitionSplitRequest,
    PartitionTableDropRequest,
    PartitionStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
)

from rhosocial.activerecord.backend.impl.clickhouse.backend import ClickHouseBackend
from rhosocial.activerecord.backend.impl.clickhouse.config import ClickHouseConnectionConfig
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect

#: The scratch table this walkthrough owns; it is dropped at the end.
SCRATCH_TABLE = "ar_partition_regression"
PARTITION_COLUMN = "created_at"

#: ClickHouse partitions by an expression; the request vocabulary says so.
STRATEGY = PartitionStrategy.EXPRESSION


@dataclass(frozen=True)
class _Operation:
    """One maintenance intent and the dialect callables that answer it.

    The method and probe are declared callables on :class:`ClickHouseDialect`
    rather than names looked up at run time: a rename then fails at import
    instead of silently turning into "structurally absent".
    """

    name: str
    method: Callable[..., Any]
    probe: Optional[Callable[..., bool]] = None


#: ClickHouse's maintenance operations, each with its suggestion method and
#: the capability probe that gates it (when one exists).
OPERATIONS: Tuple[_Operation, ...] = (
    _Operation("build", ClickHouseDialect.suggest_partition_build),
    _Operation(
        "add", ClickHouseDialect.suggest_partition_add, ClickHouseDialect.supports_add_partition
    ),
    _Operation(
        "detach",
        ClickHouseDialect.suggest_partition_detach,
        ClickHouseDialect.supports_detach_partition,
    ),
    _Operation(
        "attach",
        ClickHouseDialect.suggest_partition_attach,
        ClickHouseDialect.supports_attach_partition,
    ),
    _Operation(
        "move", ClickHouseDialect.suggest_partition_move, ClickHouseDialect.supports_move_partition
    ),
    _Operation(
        "drop", ClickHouseDialect.suggest_partition_drop, ClickHouseDialect.supports_drop_partition
    ),
    _Operation(
        "split",
        ClickHouseDialect.suggest_partition_split,
        ClickHouseDialect.supports_split_partition,
    ),
    _Operation(
        "merge",
        ClickHouseDialect.suggest_partition_merge,
        ClickHouseDialect.supports_merge_partition,
    ),
    _Operation("retention", ClickHouseDialect.suggest_partition_retention),
    _Operation(
        "remove_partitioning",
        ClickHouseDialect.suggest_partition_remove_partitioning,
        ClickHouseDialect.supports_remove_partitioning,
    ),
    _Operation("table_drop", ClickHouseDialect.suggest_partition_table_drop),
)

#: Scratch DDL, kept as readable SQL because it is the fixture, not the subject.
SETUP_SQL: Tuple[str, ...] = (
    f"CREATE TABLE {SCRATCH_TABLE} ("
    f" id Int64, {PARTITION_COLUMN} Date, payload String"
    f") ENGINE = MergeTree()"
    f" PARTITION BY toYYYYMM({PARTITION_COLUMN})"
    f" ORDER BY (id)",
    f"INSERT INTO {SCRATCH_TABLE} VALUES" f" (1, '2026-01-15', 'jan'), (2, '2026-02-15', 'feb')",
)


@dataclass
class Step:
    """One operation asked against the live scratch table."""

    operation: str
    method: Callable[..., Any]
    probe: Optional[Callable[..., bool]]
    request: Any
    executable: bool = True


@dataclass
class Summary:
    """What the walkthrough observed, one count per decision state."""

    valued: int = 0
    refused: int = 0
    absent: int = 0
    unimplemented: int = 0
    executed: int = 0
    skipped: int = 0
    failures: List[str] = field(default_factory=list)


def _live_names(backend, database: str) -> List[str]:
    """The scratch table's partition ids, read through the public catalogue."""
    backend.introspector.clear_cache()
    state = backend.introspector.get_partition_state(SCRATCH_TABLE, schema=database)
    return [bound.name for bound in state.bounds]


def _steps(dialect, table: Table, names: Sequence[str]) -> List[Step]:
    """Ask every maintenance intent once, using the live partition names."""
    first = names[0] if names else "202601"
    last = names[-1] if names else "202602"
    requests = {
        "build": PartitionBuildRequest(
            STRATEGY,
            keys=[Column(dialect, PARTITION_COLUMN)],
            requested=(
                PartitionProperty.STRATEGY,
                PartitionProperty.KEYS,
                PartitionProperty.DEFINITIONS,
            ),
        ),
        # A partition appears with its first row; there is no ADD PARTITION.
        "add": PartitionAddRequest(STRATEGY, table=table),
        "detach": PartitionDetachRequest(STRATEGY, table=table, names=(last,)),
        "attach": PartitionAttachRequest(STRATEGY, table=table, names=(last,)),
        "move": PartitionMoveRequest(
            STRATEGY,
            table=table,
            names=(first,),
            destination="default",
            destination_kind=PartitionMoveTarget.DISK,
        ),
        "drop": PartitionDropRequest(STRATEGY, table=table, names=(last,)),
        "split": PartitionSplitRequest(STRATEGY, table=table, source=last),
        "merge": PartitionMergeRequest(STRATEGY, table=table, names=(first, last)),
        "retention": PartitionRetentionRequest(
            STRATEGY, table=table, definitions=(first,), cutoff="2026-02-01"
        ),
        "remove_partitioning": PartitionRemovePartitioningRequest(STRATEGY, table=table),
        "table_drop": PartitionTableDropRequest(STRATEGY, table=table),
    }
    return [
        Step(
            operation=operation.name,
            method=operation.method,
            probe=operation.probe,
            request=requests[operation.name],
            # ``create`` answers a CREATE TABLE clause, not a standalone
            # statement; a MOVE target is deployment-specific (it needs a
            # second configured disk/volume), so it is shown, not applied.
            executable=operation.name not in ("build", "move"),
        )
        for operation in OPERATIONS
    ]


def _print_answer(step: Step, answer: Any) -> str:
    """Print one decision and return the state word for the summary."""
    state = answer.state.value
    print(f"\n[{step.operation}] {step.method.__name__} -> {answer.status.value} / {state}")
    if answer.operations:
        for operation in answer.operations:
            sql, params = operation.to_sql()
            print(f"    SQL: {sql}")
            if params:
                print(f"    params: {tuple(params)}")
    if answer.alternatives:
        print("    alternatives: " + ", ".join(item.value for item in answer.alternatives))
    for report in answer.property_reports:
        mark = "honoured" if report.honoured else "refused"
        reason = f" -- {report.reason}" if report.reason else ""
        print(f"    property {report.name.value}: {mark}{reason}")
    return state


def _apply(backend, step: Step, answer: Any, database: str, summary: Summary) -> None:
    """Execute a valued chain on the scratch table and read the catalogue back."""
    for operation in answer.operations:
        backend.execute(*operation.to_sql())
    summary.executed += 1
    if step.operation == "table_drop":
        print("    applied: scratch table dropped")
        return
    names = _live_names(backend, database)
    print(f"    applied; catalogue now: {names or '<no partitions>'}")


def _run(backend, dialect, steps: Iterable[Step], apply: bool, database: str) -> Summary:
    summary = Summary()
    for step in steps:
        capable = True
        if step.probe is not None:
            capable = bool(step.probe(dialect))
            print(f"\n[{step.operation}] probe {step.probe.__name__} -> {capable}")
        answer = step.method(dialect, step.request)
        state = _print_answer(step, answer)
        if state == SuggestionValueState.VALUED.value:
            summary.valued += 1
        elif answer.status is SuggestionAnswerStatus.REFUSED:
            summary.refused += 1
        else:
            summary.absent += 1
        if not apply or not step.executable or not capable:
            summary.skipped += 1
            continue
        if state != SuggestionValueState.VALUED.value:
            summary.skipped += 1
            continue
        try:
            _apply(backend, step, answer, database, summary)
        except Exception as error:  # noqa: BLE001 -- the walkthrough reports, not hides
            summary.failures.append(f"{step.operation}: {error}")
            print(f"    FAILED: {error}")
    return summary


def _describe_statement(statement: Any) -> str:
    """Describe one planned statement for a reader, or say who materialises it."""
    if statement is None:
        return "<statement created by the derivation layer>"
    try:
        sql, params = statement.to_sql()
    except Exception as error:  # noqa: BLE001 -- a plan step is reported, not hidden
        return f"<cannot be formatted: {str(error).splitlines()[0]}>"
    return f"{sql}  params={tuple(params)}" if params else sql


def _print_table_plan(label: str, answer: Any) -> None:
    """Print one CREATE/DROP TABLE answer: steps, policy, advisories, reports."""
    print(
        f"  {label} -> {answer.status.value} / {answer.state.value}"
        f" (inline={answer.inline}, transactional_ddl={answer.transactional_ddl})"
    )
    print(f"    failure policy: {answer.failure_policy.value}")
    print("    advisories: " + (", ".join(item.value for item in answer.advisories) or "<none>"))
    if not answer.steps:
        print("    steps: <none; the flat statement list is the whole answer>")
    for position, step in enumerate(answer.steps, start=1):
        target = f" target={step.target}" if step.target else ""
        print(f"    step {position}: {step.role.value}{target}")
        print(f"      {_describe_statement(step.statement)}")
    for report in answer.property_reports:
        mark = "honoured" if report.honoured else "refused"
        reason = f" -- {report.reason}" if report.reason else ""
        print(f"    property {report.name.value}: {mark}{reason}")
    alternatives = ", ".join(
        str(item.value) if isinstance(item, Enum) else str(item) for item in answer.alternatives
    )
    if alternatives:
        print(f"    alternatives: {alternatives}")
    if answer.reason:
        print(f"    reason: {answer.reason}")


def _print_generated_key(answer: Any, prelude_note: str) -> None:
    """Print the generated-key sub-answer and where its prelude step lands."""
    key = answer.generated_key
    if key is None:
        print("    generated key: <not asked>")
        return
    print(f"    generated key: {key.mechanism.value} / {key.origin.value}" f" / {key.action.value}")
    if key.clause is not None:
        print(f"      clause: {key.clause.to_sql()[0].strip()} (inline column property)")
    else:
        print("      clause: <none>")
    if key.storage_type is not None:
        print(f"      storage type: {key.storage_type.to_sql()[0]}")
    if key.sequence is not None:
        print(
            f"      sequence recipe: create={key.sequence.create}"
            f" name={key.sequence.name!r} owned_by={key.sequence.owned_by!r}"
        )
    prelude = [step for step in answer.steps if step.role.value == "generated_key_object"]
    print(
        "      prelude step: "
        + (_describe_statement(prelude[0].statement) if prelude else prelude_note)
    )


class _SequenceDispositionCarrier(Protocol):
    """An answer that reports what happens to each named sequence."""

    sequence_dispositions: Tuple[Tuple[str, Any], ...]


def _print_sequence_dispositions(answer: _SequenceDispositionCarrier) -> None:
    """Print what happens to each named sequence when the table is dropped."""
    dispositions = answer.sequence_dispositions
    if not dispositions:
        print("    sequence dispositions: <none>")
        return
    print(
        "    sequence dispositions: "
        + ", ".join(f"{name}={state.value}" for name, state in dispositions)
    )


def _run_table_lifecycle(backend, dialect, apply: bool) -> None:
    """Show the CREATE TABLE / DROP TABLE suggestion pair with its full plans.

    The answers are decisions, not DDL: nothing here is executed in either
    mode. ``--apply`` belongs to the partition-maintenance walkthrough below.
    """
    print("\n[table lifecycle]")
    table = Table(dialect, SCRATCH_TABLE)

    print("  baseline: a bare Table reference")
    created = dialect.suggest_create_table(
        CreateTableRequest(table=table, requested=(PartitionProperty.TABLE,))
    )
    print(
        f"    suggest_create_table -> {created.status.value} / {created.state.value}"
        f" (inline={created.inline}, transactional_ddl={created.transactional_ddl})"
    )
    dropped = dialect.suggest_drop_table(
        DropTableRequest(table=table, requested=(PartitionProperty.TABLE,))
    )
    statement = dropped.statements[0].to_sql()[0] if dropped.statements else "<none>"
    print(
        f"    suggest_drop_table -> {dropped.status.value} / {dropped.state.value}:" f" {statement}"
    )

    print("\n  CREATE TABLE plan: inline index, comment, PARTITION BY, client key")
    created = dialect.suggest_create_table(
        CreateTableRequest(
            table=table,
            indexes=(
                IndexShape(
                    name="ix_ar_partition_regression_created",
                    columns=(PARTITION_COLUMN,),
                ),
            ),
            comments=CommentShape(table=True, columns=(PARTITION_COLUMN,)),
            constraints=(
                ConstraintShape(
                    kind=ConstraintKind.FOREIGN_KEY,
                    name="fk_ar_partition_regression_user",
                    columns=("user_id",),
                    declaration=TableConstraint(
                        dialect,
                        branch=TableForeignKeyConstraint(
                            dialect,
                            columns=["user_id"],
                            references=(Table(dialect, "users"), ["id"]),
                        ),
                        name="fk_ar_partition_regression_user",
                    ),
                ),
            ),
            partition=PartitionBuildRequest(STRATEGY, keys=(PARTITION_COLUMN,)),
            generated_key=GeneratedKeyRequest(
                default_type=IntegerType(dialect),
                preference=GeneratedKeyPreference.ANY,
            ),
            requested=(
                PartitionProperty.TABLE,
                CreateTableProperty.INDEXES,
                CreateTableProperty.COMMENTS,
                CreateTableProperty.CONSTRAINTS,
                CreateTableProperty.PARTITION,
                CreateTableProperty.GENERATED_KEY,
                CreateTableProperty.TRANSACTIONAL,
            ),
        )
    )
    _print_table_plan("suggest_create_table", created)
    _print_generated_key(created, "none -- the client assigns the id; ClickHouse has no key object")
    print("    constraints: reported, never planned -- ClickHouse does not enforce them")
    print(
        "    partition: PARTITION BY is inline in the TABLE step,"
        " so there is no PARTITION_CHILD step"
    )

    print("\n  generated key refusal: a server-side mechanism is not ClickHouse's")
    refused = dialect.suggest_generated_key(
        GeneratedKeyRequest(
            default_type=IntegerType(dialect),
            preference=GeneratedKeyPreference.IDENTITY,
        )
    )
    print(
        f"    {refused.mechanism.value} / {refused.action.value}; alternatives: "
        + ", ".join(item.value for item in refused.alternatives)
    )
    print(f"    reason: {refused.reason}")

    print("\n  DROP TABLE plan: inbound dependent object, sequence dispositions")
    dropped = dialect.suggest_drop_table(
        DropTableRequest(
            table=table,
            inbound_foreign_keys=("mv_ar_partition_regression.order_id",),
            owned_sequences=("ar_partition_regression_id_seq",),
            external_sequences=("ar_partition_regression_audit_seq",),
            if_exists=True,
            requested=(
                PartitionProperty.TABLE,
                DropTableProperty.DEPENDENTS,
                DropTableProperty.SEQUENCE,
                DropTableProperty.IF_EXISTS,
            ),
        )
    )
    _print_table_plan("suggest_drop_table", dropped)
    _print_sequence_dispositions(dropped)
    print(
        "    sequences: dispositions only -- ClickHouse has no sequence object,"
        " so no DROP SEQUENCE step is planned"
    )
    print("    a non-transactional chain still runs: the advisory says it cannot" " be rolled back")


def _config_from_environment() -> ClickHouseConnectionConfig:
    return ClickHouseConnectionConfig(
        host=os.getenv("CLICKHOUSE_HOST", "127.0.0.1"),
        port=int(os.getenv("CLICKHOUSE_PORT", "8123")),
        database=os.getenv("CLICKHOUSE_DATABASE", "ar_partition_regression"),
        username=os.getenv("CLICKHOUSE_USER", "default"),
        password=os.getenv("CLICKHOUSE_PASSWORD", ""),
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--apply",
        action="store_true",
        help="create the scratch table and execute every valued, supported chain",
    )
    args = parser.parse_args(argv)

    config = _config_from_environment()
    backend = ClickHouseBackend(connection_config=config)
    try:
        backend.connect()
    except Exception as error:  # noqa: BLE001 -- a live database is required
        print(
            f"cannot connect to ClickHouse at {config.host}:{config.port}: {error}",
            file=sys.stderr,
        )
        print(
            "set CLICKHOUSE_HOST / CLICKHOUSE_PORT / CLICKHOUSE_DATABASE / "
            "CLICKHOUSE_USER / CLICKHOUSE_PASSWORD",
            file=sys.stderr,
        )
        return 2

    backend.introspect_and_adapt()
    dialect = backend.dialect
    database = config.database or "default"
    print(f"connected: {config.host}:{config.port} database={database}")
    print(f"dialect: {dialect.name} version={dialect.get_server_version()}")
    print(f"mode: {'apply' if args.apply else 'dry run'}")
    print(f"table partitioning: {dialect.supports_table_partitioning()}")

    try:
        if args.apply:
            backend.execute(
                *DropTableStatement(dialect, Table(dialect, SCRATCH_TABLE), if_exists=True).to_sql()
            )
            for statement in SETUP_SQL:
                backend.execute(statement)
            backend.introspector.clear_cache()
        else:
            print(
                "dry run: the scratch table is not created; suggestions are asked "
                "with the planned partition layout"
            )
        names = _live_names(backend, database) if args.apply else ["202601", "202602"]
        print(f"live partitions: {names or '<none>'}")
        table = Table(dialect, SCRATCH_TABLE)
        _run_table_lifecycle(backend, dialect, args.apply)
        summary = _run(backend, dialect, _steps(dialect, table, names), args.apply, database)
    finally:
        if args.apply:
            backend.execute(
                *DropTableStatement(dialect, Table(dialect, SCRATCH_TABLE), if_exists=True).to_sql()
            )
        backend.disconnect()

    print("\nsummary")
    print(f"  valued={summary.valued} refused={summary.refused} absent={summary.absent}")
    print(
        f"  executed={summary.executed} skipped={summary.skipped} "
        f"unimplemented={summary.unimplemented}"
    )
    for failure in summary.failures:
        print(f"  failure: {failure}")
    return 1 if summary.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

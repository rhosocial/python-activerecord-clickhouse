# tests/test_table_reshape_suggestion.py
"""ClickHouse's reshape, swap and copy answers, rendered offline.

A ``ClickHouseDialect`` renders expression nodes without a connection, so these
tests need no server.  They pin the shadow route, the exact ``RENAME TABLE``
chain (including its ``ON CLUSTER`` form), the copy routes, and the explicit
refusals ClickHouse must give rather than render grammar it cannot honour.
"""

from types import SimpleNamespace

import pytest

from rhosocial.activerecord.backend.expression.column_types.column import Column
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    ColumnConstraint,
    ColumnDefinition,
    ColumnPrimaryKeyConstraint,
    CreateTableStatement,
)
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect
from rhosocial.activerecord.backend.impl.clickhouse.expression import (
    ClickHouseCreateTableOptions,
    ClickHouseEngineSpec,
    ClickHouseInt64Type,
    ClickHouseStorageOptionKind,
    ClickHouseStringType,
    ClickHouseTableStorageOption,
)
from rhosocial.activerecord.backend.suggestion import (
    ChangePointFallback,
    DataCopyRequest,
    DataCopyRoute,
    ReshapeMode,
    ReshapeProperty,
    ReshapeRoute,
    ReshapeStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    SwapStrategy,
    TableReshapeRequest,
    TableSwapRequest,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    DataCopySuggestionSupport,
    TableReshapeSuggestionSupport,
    TableSwapSuggestionSupport,
)


def _dialect():
    return ClickHouseDialect((26, 7, 3))


def _table(dialect, name):
    return Table(dialect, name)


def _declaration(dialect, name, *, key=True, storage=True, on_cluster=None):
    """A full ClickHouse CREATE declaration, with or without a sort key."""
    constraints = (
        [ColumnConstraint(dialect, branch=ColumnPrimaryKeyConstraint(dialect))] if key else []
    )
    options = None
    if storage:
        options = ClickHouseCreateTableOptions(
            dialect,
            on_cluster=on_cluster,
            table_storage_options=(
                ClickHouseTableStorageOption(
                    dialect,
                    ClickHouseStorageOptionKind.ENGINE,
                    value=ClickHouseEngineSpec(dialect, "MergeTree"),
                ),
                ClickHouseTableStorageOption(
                    dialect,
                    ClickHouseStorageOptionKind.ORDER_BY,
                    value=(Column(dialect, "id"),),
                ),
            ),
        )
    return CreateTableStatement(
        dialect,
        _table(dialect, name),
        (
            ColumnDefinition(dialect, "id", ClickHouseInt64Type(dialect), constraints=constraints),
            ColumnDefinition(dialect, "code", ClickHouseStringType(dialect)),
        ),
        table_options=options,
    )


def _reshape(dialect, mode=ReshapeMode.RESHAPE, **kwargs):
    if mode is ReshapeMode.SPLIT:
        values = dict(
            target_declarations=(
                _declaration(dialect, "ta__staging"),
                _declaration(dialect, "tb__staging"),
            ),
            staging_names=("ta__staging", "tb__staging"),
            backup_names=("t__backup",),
            split_rules=("left", "right"),
        )
        values.update(kwargs)
        return TableReshapeRequest(
            mode, (_table(dialect, "t"),), (_table(dialect, "ta"), _table(dialect, "tb")), **values
        )
    if mode is ReshapeMode.MERGE:
        values = dict(
            target_declarations=(_declaration(dialect, "t__staging"),),
            staging_names=("t__staging",),
            backup_names=("ta__backup", "tb__backup"),
            merge_rules=("a", "b"),
        )
        values.update(kwargs)
        return TableReshapeRequest(
            mode,
            (_table(dialect, "ta"), _table(dialect, "tb")),
            (_table(dialect, "t"),),
            **values,
        )
    values = dict(
        target_declarations=(_declaration(dialect, "t__staging"),),
        staging_names=("t__staging",),
        backup_names=("t__backup",),
    )
    values.update(kwargs)
    return TableReshapeRequest(mode, (_table(dialect, "t"),), (_table(dialect, "t"),), **values)


def _sql(statements):
    return [statement.to_sql()[0] for statement in statements]


def test_shadow_reshape_creates_copies_and_swaps_its_rows():
    dialect = _dialect()
    answer = dialect.suggest_table_reshape(_reshape(dialect))

    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.is_actionable
    assert answer.route is ReshapeRoute.SHADOW
    assert len(answer.swaps) == 1
    assert len(answer.copies) == 1
    assert answer.requires_quiesce is True
    assert answer.requires_data is True
    assert _sql(answer.statements) == [
        "CREATE TABLE `t__staging` (`id` Int64 PRIMARY KEY, "
        "`code` Nullable(String)) ENGINE = MergeTree ORDER BY `id`",
        "RENAME TABLE `t` TO `t__backup`, `t__staging` TO `t`",
    ]
    assert _sql(answer.rollback_statements) == [
        "RENAME TABLE `t` TO `t__staging`, `t__backup` TO `t`",
    ]


def test_swap_reports_its_window_and_uses_one_rename_statement():
    dialect = _dialect()
    answer = dialect.suggest_table_reshape(_reshape(dialect))
    swap = answer.swaps[0]

    assert swap.is_actionable
    assert swap.strategy is SwapStrategy.SEQUENTIAL_WINDOW
    assert swap.atomic is False
    assert swap.window
    assert "old name gone" in swap.window
    assert _sql(swap.statements) == [
        "RENAME TABLE `t` TO `t__backup`, `t__staging` TO `t`",
    ]
    assert swap.steps[0].statement is not None


def test_swap_names_a_new_table_atomically():
    dialect = _dialect()
    answer = dialect.suggest_table_swap(
        TableSwapRequest(staging_name="branch__staging", final_name="branch")
    )

    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.strategy is SwapStrategy.ATOMIC_MULTI_RENAME
    assert answer.atomic is True
    assert _sql(answer.statements) == ["RENAME TABLE `branch__staging` TO `branch`"]
    assert _sql(answer.rollback_statements) == ["RENAME TABLE `branch` TO `branch__staging`"]


def test_swap_renders_the_on_cluster_form_when_the_dialect_names_a_cluster():
    dialect = _dialect()
    dialect.on_cluster = "main"
    answer = dialect.suggest_table_swap(TableSwapRequest(staging_name="s", final_name="t"))
    assert answer.is_actionable
    assert _sql(answer.statements) == ["RENAME TABLE `s` TO `t` ON CLUSTER `main`"]
    assert _sql(answer.rollback_statements) == ["RENAME TABLE `t` TO `s` ON CLUSTER `main`"]


def test_reshape_carries_the_declarations_on_cluster_into_create_and_rename():
    dialect = _dialect()
    answer = dialect.suggest_table_reshape(
        _reshape(
            dialect,
            target_declarations=(_declaration(dialect, "t__staging", on_cluster="main"),),
        )
    )
    assert _sql(answer.statements) == [
        "CREATE TABLE `t__staging` ON CLUSTER `main` (`id` Int64 PRIMARY KEY, "
        "`code` Nullable(String)) ENGINE = MergeTree ORDER BY `id`",
        "RENAME TABLE `t` TO `t__backup`, `t__staging` TO `t` ON CLUSTER `main`",
    ]


def test_copy_is_insert_select_with_the_declared_sort_key_as_chunk_key():
    dialect = _dialect()
    answer = dialect.suggest_data_copy(
        DataCopyRequest(
            source=_table(dialect, "t"),
            target=_table(dialect, "t__staging"),
            columns=(("id", "id"), ("code", "code")),
            chunk_key=("id",),
            batch_size=250,
        )
    )
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.route is DataCopyRoute.INSERT_SELECT
    assert answer.chunk_key == ("id",)
    assert answer.batch_limit == 250
    assert answer.copy_statements == ()
    # AR builds the INSERT ... SELECT batches; the backend only names the key.
    assert answer.is_actionable


def test_partition_target_attaches_with_a_concrete_statement():
    dialect = _dialect()
    answer = dialect.suggest_data_copy(
        DataCopyRequest(
            source=_table(dialect, "t"),
            target=_table(dialect, "t__staging"),
            target_partition="202601",
        )
    )
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.route is DataCopyRoute.PARTITION_ATTACH
    assert answer.requires_data is False
    assert _sql(answer.copy_statements) == ["ALTER TABLE `t__staging` ATTACH PARTITION ID '202601'"]


def test_reshape_target_partition_uses_attach_and_needs_no_chunk_key():
    dialect = _dialect()
    answer = dialect.suggest_table_reshape(
        _reshape(
            dialect,
            target_declarations=(_declaration(dialect, "t__staging", key=False, storage=False),),
            target_partition="202601",
        )
    )
    assert answer.route is ReshapeRoute.SHADOW
    assert answer.copies[0].route is DataCopyRoute.PARTITION_ATTACH
    assert answer.requires_data is False
    assert _sql(answer.copies[0].copy_statements) == [
        "ALTER TABLE `t__staging` ATTACH PARTITION ID '202601'"
    ]


def test_split_answer_has_one_copy_per_target():
    dialect = _dialect()
    answer = dialect.suggest_table_reshape(_reshape(dialect, ReshapeMode.SPLIT))

    assert answer.route is ReshapeRoute.SPLIT_MERGE
    assert len(answer.copies) == 2
    assert len(answer.swaps) == 2
    assert _sql(answer.swaps[0].statements) == [
        "RENAME TABLE `t` TO `t__backup`, `ta__staging` TO `ta`"
    ]
    assert _sql(answer.swaps[1].statements) == ["RENAME TABLE `tb__staging` TO `tb`"]


def test_merge_answer_has_one_copy_per_source_and_one_target():
    dialect = _dialect()
    answer = dialect.suggest_table_reshape(_reshape(dialect, ReshapeMode.MERGE))

    assert answer.route is ReshapeRoute.SPLIT_MERGE
    assert len(answer.copies) == 2
    assert _sql(answer.statements)[-1] == (
        "RENAME TABLE `ta` TO `ta__backup`, `tb` TO `tb__backup`, " "`t__staging` TO `t`"
    )


def test_native_reshape_modifies_the_declared_columns_in_place():
    dialect = _dialect()
    answer = dialect.suggest_table_reshape(
        TableReshapeRequest(
            ReshapeMode.RESHAPE,
            (_table(dialect, "t"),),
            (_table(dialect, "t"),),
            target_declarations=(
                CreateTableStatement(
                    dialect,
                    _table(dialect, "t"),
                    (
                        ColumnDefinition(dialect, "id", ClickHouseInt64Type(dialect)),
                        ColumnDefinition(dialect, "code", ClickHouseStringType(dialect)),
                    ),
                ),
            ),
            strategy=ReshapeStrategy.NATIVE,
        )
    )
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.route is ReshapeRoute.NATIVE
    assert answer.native is not None and answer.native.is_actionable
    assert answer.native.atomic is False
    assert answer.swaps == () and answer.copies == ()
    assert _sql(answer.statements) == [
        "ALTER TABLE `t` MODIFY COLUMN `id` Nullable(Int64)",
        "ALTER TABLE `t` MODIFY COLUMN `code` Nullable(String)",
    ]


def test_native_split_is_refused_with_the_shadow_route():
    dialect = _dialect()
    answer = dialect.suggest_table_reshape(
        _reshape(dialect, ReshapeMode.SPLIT, strategy=ReshapeStrategy.NATIVE)
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.route is ReshapeRoute.NATIVE
    assert ChangePointFallback.REBUILD in answer.alternatives
    assert not answer.is_actionable


def test_reshape_refuses_online_native_and_dependent_follows():
    dialect = _dialect()
    online = dialect.suggest_table_reshape(_reshape(dialect, online=True))
    assert online.status is SuggestionAnswerStatus.REFUSED
    assert ChangePointFallback.AUTHORISED_PLAN in online.alternatives

    dependents = dialect.suggest_table_reshape(_reshape(dialect, dependents=("view v_t",)))
    assert dependents.status is SuggestionAnswerStatus.REFUSED
    assert dependents.dependents_policy is not None
    assert dependents.dependents_policy.value == "block"


def test_reshape_refuses_missing_declarations_rules_and_chunk_key():
    dialect = _dialect()

    missing = dialect.suggest_table_reshape(
        TableReshapeRequest(
            ReshapeMode.RESHAPE,
            (_table(dialect, "t"),),
            (_table(dialect, "t"),),
            staging_names=("t__staging",),
            backup_names=("t__backup",),
        )
    )
    assert missing.status is SuggestionAnswerStatus.REFUSED
    assert ChangePointFallback.SUPPLY_DECLARATION in missing.alternatives

    no_rules = dialect.suggest_table_reshape(_reshape(dialect, ReshapeMode.SPLIT, split_rules=()))
    assert no_rules.status is SuggestionAnswerStatus.REFUSED
    assert "split" in no_rules.reason

    no_key = dialect.suggest_table_reshape(
        _reshape(
            dialect,
            target_declarations=(_declaration(dialect, "t__staging", key=False, storage=False),),
        )
    )
    assert no_key.status is SuggestionAnswerStatus.REFUSED
    assert "chunk key" in no_key.reason


def test_reshape_refuses_an_unaddressable_partition_target():
    dialect = _dialect()
    answer = dialect.suggest_table_reshape(
        _reshape(dialect, target_partition=SimpleNamespace(no_id="x"))
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert ChangePointFallback.SUPPLY_FIELD in answer.alternatives


def test_copy_refuses_online_and_a_partition_without_an_id():
    dialect = _dialect()
    online = dialect.suggest_data_copy(
        DataCopyRequest(
            source=_table(dialect, "t"),
            target=_table(dialect, "t__staging"),
            chunk_key=("id",),
            online=True,
        )
    )
    assert online.status is SuggestionAnswerStatus.REFUSED
    assert online.alternatives

    no_id = dialect.suggest_data_copy(
        DataCopyRequest(
            source=_table(dialect, "t"),
            target=_table(dialect, "t__staging"),
            target_partition=SimpleNamespace(no_id="x"),
        )
    )
    assert no_id.status is SuggestionAnswerStatus.REFUSED
    assert "partition id" in no_id.reason


def test_swap_refuses_colliding_names():
    dialect = _dialect()
    answer = dialect.suggest_table_swap(
        TableSwapRequest(
            staging_name="t__staging",
            table=_table(dialect, "t"),
            backup_name="t",
        )
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert ChangePointFallback.SUPPLY_FIELD in answer.alternatives


@pytest.mark.parametrize("mode", [ReshapeMode.RESHAPE, ReshapeMode.SPLIT, ReshapeMode.MERGE])
def test_every_valued_reshape_payload_is_executable(mode):
    dialect = _dialect()
    answer = dialect.suggest_table_reshape(_reshape(dialect, mode))
    assert answer.is_actionable
    assert answer.swaps and all(item.is_actionable for item in answer.swaps)
    assert answer.copies and all(item.is_actionable for item in answer.copies)
    assert answer.steps
    for step in answer.steps:
        assert step.statement is not None
    assert all(statement is not None for statement in answer.statements)


def test_dialect_satisfies_the_three_reshape_protocols():
    dialect = _dialect()
    assert isinstance(dialect, TableReshapeSuggestionSupport)
    assert isinstance(dialect, TableSwapSuggestionSupport)
    assert isinstance(dialect, DataCopySuggestionSupport)


def test_property_reports_cover_every_requested_name():
    dialect = _dialect()
    requested = (
        ReshapeProperty.ROUTE,
        ReshapeProperty.SWAP,
        ReshapeProperty.COPY,
        ReshapeProperty.NATIVE,
    )
    answer = dialect.suggest_table_reshape(_reshape(dialect, requested=requested))
    assert answer.reports_cover(requested)
    reports = {report.name: report for report in answer.property_reports}
    assert reports["route"].honoured is True
    assert reports["swap"].honoured is True
    assert reports["copy"].honoured is True
    assert reports["native"].honoured is False

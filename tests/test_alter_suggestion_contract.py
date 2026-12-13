# tests/test_alter_suggestion_contract.py
"""Contract for ClickHouse's per-operation ALTER backend suggestions.

One operation, one request class, one protocol, one method, one value class.
ClickHouse answers every operation: a native chain where it has the statement,
and an explicit refusal (typed alternative or fallback plus a reason) where it
does not.  There is no family method -- the aggregate ``suggest_alter_table``
is gone.
"""

import pytest
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    ColumnDefinition,
    IndexDefinition,
)
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.suggestion import (
    AlterAddColumnRequest,
    AlterAddConstraintRequest,
    AlterAddIndexRequest,
    AlterAddPrimaryKeyRequest,
    AlterAlterSequenceRequest,
    AlterCommentRequest,
    AlterCreateSequenceRequest,
    AlterDropColumnRequest,
    AlterDropConstraintRequest,
    AlterDropIndexRequest,
    AlterDropPrimaryKeyRequest,
    AlterDropSequenceRequest,
    AlterModifyColumnRequest,
    AlterPartitionRequest,
    AlterRenameColumnRequest,
    AlterRenameConstraintRequest,
    AlterRenameIndexRequest,
    AlterRenameTableRequest,
    AlterReorderColumnRequest,
    AlterTableOptionsRequest,
    PartitionBuildRequest,
    PartitionStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    definitions,
    protocols,
    resolve_alter_suggestion,
)

from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect

#: operation -> (request class, protocol, value class)
OPERATIONS = {
    "add_column": (
        AlterAddColumnRequest,
        protocols.AlterAddColumnSuggestionSupport,
        definitions.AlterAddColumnSuggestion,
    ),
    "drop_column": (
        AlterDropColumnRequest,
        protocols.AlterDropColumnSuggestionSupport,
        definitions.AlterDropColumnSuggestion,
    ),
    "rename_column": (
        AlterRenameColumnRequest,
        protocols.AlterRenameColumnSuggestionSupport,
        definitions.AlterRenameColumnSuggestion,
    ),
    "modify_column": (
        AlterModifyColumnRequest,
        protocols.AlterModifyColumnSuggestionSupport,
        definitions.AlterModifyColumnSuggestion,
    ),
    "reorder_column": (
        AlterReorderColumnRequest,
        protocols.AlterReorderColumnSuggestionSupport,
        definitions.AlterReorderColumnSuggestion,
    ),
    "add_index": (
        AlterAddIndexRequest,
        protocols.AlterAddIndexSuggestionSupport,
        definitions.AlterAddIndexSuggestion,
    ),
    "drop_index": (
        AlterDropIndexRequest,
        protocols.AlterDropIndexSuggestionSupport,
        definitions.AlterDropIndexSuggestion,
    ),
    "rename_index": (
        AlterRenameIndexRequest,
        protocols.AlterRenameIndexSuggestionSupport,
        definitions.AlterRenameIndexSuggestion,
    ),
    "add_constraint": (
        AlterAddConstraintRequest,
        protocols.AlterAddConstraintSuggestionSupport,
        definitions.AlterAddConstraintSuggestion,
    ),
    "drop_constraint": (
        AlterDropConstraintRequest,
        protocols.AlterDropConstraintSuggestionSupport,
        definitions.AlterDropConstraintSuggestion,
    ),
    "rename_constraint": (
        AlterRenameConstraintRequest,
        protocols.AlterRenameConstraintSuggestionSupport,
        definitions.AlterRenameConstraintSuggestion,
    ),
    "add_primary_key": (
        AlterAddPrimaryKeyRequest,
        protocols.AlterAddPrimaryKeySuggestionSupport,
        definitions.AlterAddPrimaryKeySuggestion,
    ),
    "drop_primary_key": (
        AlterDropPrimaryKeyRequest,
        protocols.AlterDropPrimaryKeySuggestionSupport,
        definitions.AlterDropPrimaryKeySuggestion,
    ),
    "comment": (
        AlterCommentRequest,
        protocols.AlterCommentSuggestionSupport,
        definitions.AlterCommentSuggestion,
    ),
    "create_sequence": (
        AlterCreateSequenceRequest,
        protocols.AlterCreateSequenceSuggestionSupport,
        definitions.AlterCreateSequenceSuggestion,
    ),
    "drop_sequence": (
        AlterDropSequenceRequest,
        protocols.AlterDropSequenceSuggestionSupport,
        definitions.AlterDropSequenceSuggestion,
    ),
    "alter_sequence": (
        AlterAlterSequenceRequest,
        protocols.AlterAlterSequenceSuggestionSupport,
        definitions.AlterAlterSequenceSuggestion,
    ),
    "partition": (
        AlterPartitionRequest,
        protocols.AlterPartitionSuggestionSupport,
        definitions.AlterPartitionSuggestion,
    ),
    "table_options": (
        AlterTableOptionsRequest,
        protocols.AlterTableOptionsSuggestionSupport,
        definitions.AlterTableOptionsSuggestion,
    ),
    "rename_table": (
        AlterRenameTableRequest,
        protocols.AlterRenameTableSuggestionSupport,
        definitions.AlterRenameTableSuggestion,
    ),
}

#: operation -> the minimum facts its request needs.
REQUIRED = {
    "drop_column": {"name": "legacy"},
    "rename_column": {"name": "legacy", "new_name": "current"},
    "modify_column": {"name": "amount"},
    "reorder_column": {"name": "amount"},
    "drop_index": {"name": "ix_amount"},
    "rename_index": {"name": "ix_amount", "new_name": "ix_value"},
    "rename_constraint": {"name": "uq_amount", "new_name": "uq_value"},
    "drop_sequence": {"name": "amount_seq"},
    "alter_sequence": {"name": "amount_seq"},
    "rename_table": {"new_name": "events_v2"},
}


@pytest.fixture
def dialect():
    return ClickHouseDialect(version=(26, 7, 1))


def _table(dialect):
    return Table(dialect, "events")


def _request(dialect, operation):
    request_class = OPERATIONS[operation][0]
    fields = dict(REQUIRED.get(operation, {}))
    if operation == "add_column":
        fields["declaration"] = ColumnDefinition(dialect, "code", IntegerType(dialect))
    if operation == "modify_column":
        fields["new_declaration"] = ColumnDefinition(dialect, "amount", IntegerType(dialect))
    if operation == "add_index":
        fields["declaration"] = IndexDefinition(
            dialect, name="ix_val", columns=["val"], type="minmax"
        )
    if operation == "partition":
        fields["change"] = PartitionBuildRequest(PartitionStrategy.EXPRESSION)
    return request_class(table=_table(dialect), **fields)


def test_no_family_protocol_or_method_exists(dialect):
    assert not hasattr(dialect, "suggest_alter_table")
    assert not isinstance(dialect, protocols.AlterTableSuggestionSupport)


@pytest.mark.parametrize("operation", list(OPERATIONS), ids=list(OPERATIONS))
def test_every_operation_has_its_protocol_and_value(dialect, operation):
    request_class, protocol, value_class = OPERATIONS[operation]
    assert isinstance(dialect, protocol), protocol.__name__
    resolution = resolve_alter_suggestion(dialect, _request(dialect, operation))
    assert resolution.implemented is True
    assert isinstance(resolution.answer, value_class)
    assert type(resolution.answer) is value_class
    assert request_class.OPERATION.value == operation


@pytest.mark.parametrize("operation", list(OPERATIONS), ids=list(OPERATIONS))
def test_every_answer_is_one_of_the_three_kinds(dialect, operation):
    request = _request(dialect, operation)
    answer = resolve_alter_suggestion(dialect, request).answer
    assert answer.reports_cover(request.requested)
    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.alternatives or answer.fallbacks
        assert answer.reason
        return
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    if answer.state is SuggestionValueState.VALUED:
        assert answer.steps
        assert all(step.statement is not None for step in answer.steps)
        assert answer.statements == tuple(
            step.statement for step in answer.steps if step.statement is not None
        )
    else:
        assert answer.statements == ()


def test_native_column_operations_render_their_chain(dialect):
    add = resolve_alter_suggestion(
        dialect,
        AlterAddColumnRequest(
            table=_table(dialect),
            declaration=ColumnDefinition(dialect, "code", IntegerType(dialect)),
        ),
    ).answer
    assert add.steps[0].statement.to_sql() == (
        "ALTER TABLE `events` ADD COLUMN `code` Int32",
        (),
    )

    drop = resolve_alter_suggestion(
        dialect,
        AlterDropColumnRequest(table=_table(dialect), name="legacy", if_exists=True),
    ).answer
    assert drop.steps[0].statement.to_sql() == (
        "ALTER TABLE `events` DROP COLUMN IF EXISTS `legacy`",
        (),
    )

    rename = resolve_alter_suggestion(
        dialect,
        AlterRenameColumnRequest(table=_table(dialect), name="a", new_name="b"),
    ).answer
    assert rename.steps[0].statement.to_sql() == (
        "ALTER TABLE `events` RENAME COLUMN `a` TO `b`",
        (),
    )


def test_modify_column_with_a_data_change_requires_data(dialect):
    answer = resolve_alter_suggestion(
        dialect,
        AlterModifyColumnRequest(
            table=_table(dialect),
            name="amount",
            new_declaration=ColumnDefinition(dialect, "amount", IntegerType(dialect)),
            needs_backfill=True,
        ),
    ).answer
    assert answer.requires_data is True
    assert answer.is_actionable
    assert answer.is_complete is False


def test_index_operations_and_the_rename_route(dialect):
    add = resolve_alter_suggestion(
        dialect,
        AlterAddIndexRequest(
            table=_table(dialect),
            declaration=IndexDefinition(dialect, name="ix_val", columns=["val"], type="minmax"),
        ),
    ).answer
    assert add.steps[0].statement.to_sql() == (
        "ALTER TABLE `events` ADD INDEX `ix_val` `val` TYPE minmax GRANULARITY 1",
        (),
    )

    drop = resolve_alter_suggestion(
        dialect, AlterDropIndexRequest(table=_table(dialect), name="ix_val")
    ).answer
    assert drop.steps[0].statement.to_sql() == (
        "ALTER TABLE `events` DROP INDEX `ix_val`",
        (),
    )

    rename = resolve_alter_suggestion(
        dialect,
        AlterRenameIndexRequest(table=_table(dialect), name="ix_old", new_name="ix_new"),
    ).answer
    assert rename.status is SuggestionAnswerStatus.REFUSED
    assert rename.alternatives == (
        definitions.AlterTableOperation.DROP_INDEX,
        definitions.AlterTableOperation.ADD_INDEX,
    )


def test_rename_table_is_native(dialect):
    answer = resolve_alter_suggestion(
        dialect,
        AlterRenameTableRequest(table=_table(dialect), new_name="events_v2"),
    ).answer
    assert answer.steps[0].statement.to_sql() == (
        "ALTER TABLE `events` RENAME TO `events_v2`",
        (),
    )


@pytest.mark.parametrize(
    "operation",
    [
        "add_constraint",
        "drop_constraint",
        "rename_constraint",
        "add_primary_key",
        "drop_primary_key",
        "comment",
        "create_sequence",
        "drop_sequence",
        "alter_sequence",
        "partition",
        "table_options",
        "reorder_column",
    ],
)
def test_unsupported_mechanisms_are_refused_with_a_route(dialect, operation):
    answer = resolve_alter_suggestion(dialect, _request(dialect, operation)).answer
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives or answer.fallbacks
    assert answer.reason


def test_a_missing_table_is_refused_not_crashed(dialect):
    for operation, (request_class, _protocol, _value) in OPERATIONS.items():
        answer = resolve_alter_suggestion(
            dialect, request_class(**REQUIRED.get(operation, {}))
        ).answer
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert answer.fallbacks

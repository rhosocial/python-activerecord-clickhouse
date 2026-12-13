# tests/test_partition_suggestion_contract.py
"""Contract for ClickHouse's partition-lifecycle backend suggestions.

ClickHouse declares partitioning inline as ``PARTITION BY <expr>`` and addresses
existing partitions by server-assigned id. This module checks that the dialect
satisfies the per-operation suggestion protocols it implements, answers each
decision point honestly when there is no usable plan, and emits *real*
expression nodes (never SQL text) when the plan does carry one. No live server
is needed.

A refusal is ``refused`` + ``absent`` + a non-empty tuple of
``PartitionOperation`` alternatives; an operation with nothing to do is
``satisfied`` + ``absent`` with no operations; an operation whose protocol the
dialect does not implement resolves to ``implemented=False``.
"""

import pytest
from rhosocial.activerecord.backend.expression import Column
from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.suggestion import (
    CreateTableRequest,
    DropTableRequest,
    PartitionAddRequest,
    PartitionAttachRequest,
    PartitionBuildRequest,
    PartitionCoalesceRequest,
    PartitionDetachRequest,
    PartitionDropRequest,
    PartitionExchangeRequest,
    PartitionMergeRequest,
    PartitionMoveRequest,
    PartitionMoveTarget,
    PartitionOperation,
    PartitionProperty,
    PartitionRemovePartitioningRequest,
    PartitionRetentionRequest,
    PartitionSplitRequest,
    PartitionStrategy,
    PartitionSubAddRequest,
    PartitionTableDropRequest,
    PartitionTruncateRequest,
    resolve_partition_suggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    CreateTableSuggestionSupport,
    DropTableSuggestionSupport,
    PartitionAddSuggestionSupport,
    PartitionAttachSuggestionSupport,
    PartitionBuildSuggestionSupport,
    PartitionDetachSuggestionSupport,
    PartitionDropSuggestionSupport,
    PartitionMergeSuggestionSupport,
    PartitionMoveSuggestionSupport,
    PartitionRemovePartitioningSuggestionSupport,
    PartitionRetentionSuggestionSupport,
    PartitionSplitSuggestionSupport,
    PartitionTableDropSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect
from rhosocial.activerecord.backend.impl.clickhouse.expression import (
    ClickHouseDropPartitionStatement,
    ClickHouseStorageOptionKind,
    ClickHouseTableStorageOption,
)


#: ClickHouse has no declarative strategy to choose from: a partition is an
#: inline ``PARTITION BY <expr>`` clause, which is what ``EXPRESSION`` says.
STRATEGY = PartitionStrategy.EXPRESSION

#: The operations ClickHouse answers: its protocol and method are present.
CASES = [
    ("build", PartitionBuildRequest, PartitionBuildSuggestionSupport, "suggest_partition_build"),
    (
        "table_drop",
        PartitionTableDropRequest,
        PartitionTableDropSuggestionSupport,
        "suggest_partition_table_drop",
    ),
    (
        "remove_partitioning",
        PartitionRemovePartitioningRequest,
        PartitionRemovePartitioningSuggestionSupport,
        "suggest_partition_remove_partitioning",
    ),
    ("add", PartitionAddRequest, PartitionAddSuggestionSupport, "suggest_partition_add"),
    ("drop", PartitionDropRequest, PartitionDropSuggestionSupport, "suggest_partition_drop"),
    ("attach", PartitionAttachRequest, PartitionAttachSuggestionSupport, "suggest_partition_attach"),
    ("detach", PartitionDetachRequest, PartitionDetachSuggestionSupport, "suggest_partition_detach"),
    ("move", PartitionMoveRequest, PartitionMoveSuggestionSupport, "suggest_partition_move"),
    ("split", PartitionSplitRequest, PartitionSplitSuggestionSupport, "suggest_partition_split"),
    ("merge", PartitionMergeRequest, PartitionMergeSuggestionSupport, "suggest_partition_merge"),
    (
        "retention",
        PartitionRetentionRequest,
        PartitionRetentionSuggestionSupport,
        "suggest_partition_retention",
    ),
]

#: Operations ClickHouse does not implement: structural skips, never absent values.
SKIPPED = [
    ("truncate", PartitionTruncateRequest(STRATEGY)),
    ("exchange", PartitionExchangeRequest(STRATEGY)),
    ("coalesce", PartitionCoalesceRequest(STRATEGY)),
    ("sub_add", PartitionSubAddRequest(STRATEGY)),
]

#: Each lifecycle point asks only about the properties this backend reads.
REQUESTED_PROPERTIES = {
    "build": (
        PartitionProperty.STRATEGY,
        PartitionProperty.KEYS,
        PartitionProperty.DEFINITIONS,
    ),
    "add": (PartitionProperty.STRATEGY, PartitionProperty.TABLE),
    "drop": (PartitionProperty.TABLE, PartitionProperty.NAMES),
    "attach": (PartitionProperty.TABLE, PartitionProperty.NAMES),
    "detach": (PartitionProperty.TABLE, PartitionProperty.NAMES),
    "move": (
        PartitionProperty.TABLE,
        PartitionProperty.NAMES,
        PartitionProperty.DESTINATION,
    ),
    "split": (
        PartitionProperty.TABLE,
        PartitionProperty.SOURCE,
        PartitionProperty.TARGET,
    ),
    "merge": (PartitionProperty.STRATEGY,),
    "retention": (
        PartitionProperty.STRATEGY,
        PartitionProperty.CUTOFF,
        PartitionProperty.TABLE,
    ),
    "remove_partitioning": (PartitionProperty.TABLE, PartitionProperty.STRATEGY),
    "table_drop": (PartitionProperty.TABLE,),
}


def _request(name, *, requested=None, **fields):
    """Build the explicit request for one lifecycle point."""
    if requested is None:
        requested = REQUESTED_PROPERTIES[name]
    request_class = dict((case[0], case[1]) for case in CASES)[name]
    if name == "table_drop" and "table" in fields and isinstance(fields["table"], str):
        fields["table"] = Table(ClickHouseDialect(), fields["table"])
    return request_class(STRATEGY, requested=requested, **fields)


@pytest.fixture
def dialect():
    return ClickHouseDialect()


def test_dialect_satisfies_every_implemented_protocol(dialect):
    for _name, _request_class, protocol, _method in CASES:
        assert isinstance(dialect, protocol), protocol.__name__
    assert isinstance(dialect, CreateTableSuggestionSupport)
    assert isinstance(dialect, DropTableSuggestionSupport)


def test_create_and_drop_table_answer_the_table_lifecycle(dialect):
    created = dialect.suggest_create_table(
        CreateTableRequest(table=Table(dialect, "visits"), requested=(PartitionProperty.TABLE,))
    )
    assert created.status is SuggestionAnswerStatus.SATISFIED
    assert created.state is SuggestionValueState.ABSORBED
    dropped = dialect.suggest_drop_table(
        DropTableRequest(table=Table(dialect, "visits"), requested=(PartitionProperty.TABLE,))
    )
    assert dropped.state is SuggestionValueState.VALUED
    assert dropped.statements[0].to_sql()[0] == "DROP TABLE `visits`"


@pytest.mark.parametrize("name,request_class,protocol,method", CASES, ids=[c[0] for c in CASES])
def test_no_plan_is_never_silent(dialect, name, request_class, protocol, method):
    suggestion = getattr(dialect, method)(_request(name))
    assert suggestion.state is not None
    if suggestion.status is SuggestionAnswerStatus.REFUSED:
        assert suggestion.state is SuggestionValueState.ABSENT
        assert suggestion.alternatives
        assert all(
            isinstance(item, PartitionOperation) for item in suggestion.alternatives
        )


@pytest.mark.parametrize("name,partition_request", SKIPPED, ids=[c[0] for c in SKIPPED])
def test_unimplemented_operations_are_structural_skips(dialect, name, partition_request):
    resolution = resolve_partition_suggestion(dialect, partition_request)
    assert resolution.implemented is False
    assert resolution.answer is None
    assert not hasattr(dialect, f"suggest_partition_{name}")


@pytest.mark.parametrize("name,request_class,protocol,method", CASES, ids=[c[0] for c in CASES])
def test_implemented_operations_resolve_to_their_value_class(
    dialect, name, request_class, protocol, method
):
    resolution = resolve_partition_suggestion(dialect, _request(name))
    assert resolution.implemented is True
    assert resolution.answer is not None
    expected = "Partition" + "".join(part.title() for part in name.split("_")) + "Suggestion"
    assert type(resolution.answer).__name__ == expected


def test_no_family_maintenance_method_exists(dialect):
    assert not hasattr(dialect, "suggest_partition_maintenance")


def test_build_returns_real_partition_by_storage_option(dialect):
    key = Column(dialect, "created_at")
    suggestion = dialect.suggest_partition_build(_request("build", keys=[key]))
    operations = suggestion.operations
    assert suggestion.state is SuggestionValueState.VALUED
    assert isinstance(operations, tuple) and len(operations) == 1
    clause = operations[0]
    assert isinstance(clause, ClickHouseTableStorageOption)
    assert isinstance(clause, BaseExpression)
    assert clause.option is ClickHouseStorageOptionKind.PARTITION_BY
    assert clause.value == (key,)


def test_build_refuses_a_plan_without_expression_nodes(dialect):
    suggestion = dialect.suggest_partition_build(_request("build"))
    assert suggestion.status is SuggestionAnswerStatus.REFUSED
    assert suggestion.alternatives == (PartitionOperation.ADD,)
    bad = ["toYYYYMM(created_at)"]  # SQL text is not an expression node
    assert (
        dialect.suggest_partition_build(_request("build", keys=bad)).state
        is SuggestionValueState.ABSENT
    )


def test_table_drop_returns_real_drop_table_statement(dialect):
    suggestion = dialect.suggest_partition_table_drop(
        _request("table_drop", table="visits")
    )
    operations = suggestion.operations
    assert isinstance(operations, tuple) and len(operations) == 1
    drop = operations[0]
    assert isinstance(drop, BaseExpression)
    assert drop.table.name == "visits"


def test_drop_returns_real_partition_id_statement(dialect):
    suggestion = dialect.suggest_partition_drop(
        _request("drop", table="visits", names=["202601"])
    )
    operations = suggestion.operations
    assert isinstance(operations, tuple) and len(operations) == 1
    drop = operations[0]
    assert isinstance(drop, ClickHouseDropPartitionStatement)
    assert isinstance(drop, BaseExpression)
    assert drop.table == "visits"
    assert drop.partition_id == "202601"


def test_drop_refuses_a_plan_without_a_partition_id(dialect):
    suggestion = dialect.suggest_partition_drop(_request("drop", table="visits"))
    assert suggestion.status is SuggestionAnswerStatus.REFUSED
    assert suggestion.alternatives == (PartitionOperation.DROP,)


def test_retention_returns_ordered_drop_chain_for_explicit_ids(dialect):
    suggestion = dialect.suggest_partition_retention(
        _request(
            "retention",
            table="visits",
            definitions=["202601", "202602"],
        )
    )
    operations = suggestion.operations
    assert isinstance(operations, tuple) and len(operations) == 2
    assert all(isinstance(op, ClickHouseDropPartitionStatement) for op in operations)
    assert [op.partition_id for op in operations] == ["202601", "202602"]


def test_retention_is_conservative_without_explicit_ids(dialect):
    no_ids = dialect.suggest_partition_retention(_request("retention", table="visits"))
    assert no_ids.status is SuggestionAnswerStatus.SATISFIED
    assert no_ids.state is SuggestionValueState.ABSENT
    no_table = dialect.suggest_partition_retention(
        _request("retention", definitions=["202601"])
    )
    assert no_table.status is SuggestionAnswerStatus.REFUSED


@pytest.mark.parametrize("name,request_class,protocol,method", CASES, ids=[c[0] for c in CASES])
def test_reports_cover_exactly_the_requested_properties(
    dialect, name, request_class, protocol, method
):
    request = _request(name)
    suggestion = getattr(dialect, method)(request)
    names = [report.name for report in suggestion.property_reports]
    assert names == list(REQUESTED_PROPERTIES[name])
    assert all(report.reason for report in suggestion.property_reports if not report.honoured)


def test_add_stays_a_no_op_and_explains_first_row_creation(dialect):
    suggestion = dialect.suggest_partition_add(
        _request(
            "add",
            table="visits",
            requested=(
                PartitionProperty.STRATEGY,
                PartitionProperty.TABLE,
                PartitionProperty.DEFINITIONS,
            ),
        )
    )
    assert suggestion.status is SuggestionAnswerStatus.SATISFIED
    assert suggestion.state is SuggestionValueState.ABSENT
    report = {
        item.name: item for item in suggestion.property_reports
    }[PartitionProperty.DEFINITIONS]
    assert "first row" in report.reason


def test_split_and_merge_refuse_toward_build(dialect):
    split = dialect.suggest_partition_split(_request("split", table="visits"))
    assert split.status is SuggestionAnswerStatus.REFUSED
    assert split.alternatives == (PartitionOperation.BUILD,)
    merge = dialect.suggest_partition_merge(_request("merge", table="visits"))
    assert merge.status is SuggestionAnswerStatus.REFUSED
    assert merge.alternatives == (PartitionOperation.BUILD,)


def test_remove_partitioning_refuses_toward_rebuild(dialect):
    suggestion = dialect.suggest_partition_remove_partitioning(
        _request("remove_partitioning", table="visits")
    )
    assert suggestion.status is SuggestionAnswerStatus.REFUSED
    assert suggestion.alternatives == (PartitionOperation.REBUILD,)


def test_supported_answers_honour_the_properties_they_consume(dialect):
    key = Column(dialect, "created_at")
    build = dialect.suggest_partition_build(_request("build", keys=[key]))
    honoured = {report.name for report in build.property_reports if report.honoured}
    assert honoured == {"strategy", "keys"}
    # A plan-supplied boundary definition is not invented as honoured.
    assert "definitions" not in honoured

    drop = dialect.suggest_partition_drop(
        _request("drop", table="visits", names=["202601"])
    )
    assert {report.name for report in drop.property_reports if report.honoured} == {
        "table",
        "names",
    }

    retention = dialect.suggest_partition_retention(
        _request("retention", table="visits", definitions=["202601"])
    )
    assert [report.name for report in retention.property_reports if report.honoured] == [
        "table"
    ]


def test_a_declined_property_report_names_what_was_missing(dialect):
    drop = dialect.suggest_partition_drop(_request("drop", table="visits"))
    table, names = drop.property_reports
    assert table.name == "table" and names.name == "names"
    assert names.honoured is False
    assert "partition id" in names.reason


def test_no_report_for_an_unrequested_property(dialect):
    merge = dialect.suggest_partition_merge(_request("merge", table="visits"))
    assert [report.name for report in merge.property_reports] == ["strategy"]
    assert "table" not in [report.name for report in merge.property_reports]


def test_reports_follow_the_requested_set_on_a_default_request(dialect):
    request = PartitionMergeRequest(STRATEGY, table="visits")
    suggestion = dialect.suggest_partition_merge(request)
    assert [report.name for report in suggestion.property_reports] == list(request.requested)
    assert request.requested == ("strategy", "table", "source", "target")


def test_detach_attach_and_move_render_real_statements(dialect):
    table = Table(dialect, "visits")
    detach = dialect.suggest_partition_detach(
        PartitionDetachRequest(STRATEGY, table=table, names=("202601",))
    )
    assert detach.operations[0].to_sql()[0] == (
        "ALTER TABLE `visits` DETACH PARTITION ID '202601'"
    )
    attach = dialect.suggest_partition_attach(
        PartitionAttachRequest(STRATEGY, table=table, names=("202601",))
    )
    assert attach.operations[0].to_sql()[0] == (
        "ALTER TABLE `visits` ATTACH PARTITION ID '202601'"
    )
    move = dialect.suggest_partition_move(
        PartitionMoveRequest(
            STRATEGY,
            table=table,
            names=("202601",),
            destination="default",
            destination_kind=PartitionMoveTarget.DISK,
        )
    )
    assert move.operations[0].to_sql()[0] == (
        "ALTER TABLE `visits` MOVE PARTITION ID '202601' TO DISK 'default'"
    )

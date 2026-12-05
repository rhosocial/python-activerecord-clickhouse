# tests/test_partition_suggestion_contract.py
"""Contract for ClickHouse's eight partition-lifecycle backend suggestions.

ClickHouse declares partitioning inline as ``PARTITION BY <expr>`` and addresses
existing partitions by server-assigned id. This module checks that the dialect
satisfies all eight suggestion protocols, answers the tri-state honestly when
there is no usable plan, and emits *real* expression nodes (never SQL text) when
the plan does carry one. No live server is needed, so it runs under
``--noconftest`` when the root conftest lacks configuration.
"""

import pytest
from rhosocial.activerecord.backend.expression import Column, DropTableStatement
from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression
from rhosocial.activerecord.backend.suggestion import (
    PartitionProperty,
    PartitionRequest,
    PartitionStrategy,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    PartitionAddSuggestionSupport,
    PartitionBuildSuggestionSupport,
    PartitionDropSuggestionSupport,
    PartitionMergeSuggestionSupport,
    PartitionRetentionSuggestionSupport,
    PartitionSplitSuggestionSupport,
    PartitionTableAlterSuggestionSupport,
    PartitionTableDropSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect
from rhosocial.activerecord.backend.impl.clickhouse.expression import (
    ClickHouseDropPartitionStatement,
    ClickHouseStorageOptionKind,
    ClickHouseTableStorageOption,
)
from rhosocial.activerecord.backend.impl.clickhouse.suggestion import (
    ClickHousePartitionAddSuggestionMixin,
    ClickHousePartitionBuildSuggestionMixin,
    ClickHousePartitionDropSuggestionMixin,
    ClickHousePartitionMergeSuggestionMixin,
    ClickHousePartitionRetentionSuggestionMixin,
    ClickHousePartitionSplitSuggestionMixin,
    ClickHousePartitionTableAlterSuggestionMixin,
    ClickHousePartitionTableDropSuggestionMixin,
)


#: ClickHouse has no declarative strategy to choose from: a partition is an
#: inline ``PARTITION BY <expr>`` clause, which is what ``EXPRESSION`` says.
STRATEGY = PartitionStrategy.EXPRESSION


CASES = [
    ("build", PartitionBuildSuggestionSupport, "suggest_partition_build"),
    ("table_drop", PartitionTableDropSuggestionSupport, "suggest_partition_table_drop"),
    ("table_alter", PartitionTableAlterSuggestionSupport, "suggest_partition_table_alter"),
    ("add", PartitionAddSuggestionSupport, "suggest_partition_add"),
    ("drop", PartitionDropSuggestionSupport, "suggest_partition_drop"),
    ("split", PartitionSplitSuggestionSupport, "suggest_partition_split"),
    ("merge", PartitionMergeSuggestionSupport, "suggest_partition_merge"),
    ("retention", PartitionRetentionSuggestionSupport, "suggest_partition_retention"),
]

# Honest answer with no plan at all: a real-chain point declines (False), ADD is
# a genuine no-op (None), and retention has no explicit id set to act on (None).
NO_PLAN_EXPECTED = {
    "build": False,
    "table_drop": False,
    "table_alter": False,
    "add": None,
    "drop": False,
    "split": False,
    "merge": False,
    "retention": None,
}


@pytest.fixture
def dialect():
    return ClickHouseDialect()


PARTITION_SUGGESTION_MIXINS = [
    ClickHousePartitionBuildSuggestionMixin,
    ClickHousePartitionTableDropSuggestionMixin,
    ClickHousePartitionTableAlterSuggestionMixin,
    ClickHousePartitionAddSuggestionMixin,
    ClickHousePartitionDropSuggestionMixin,
    ClickHousePartitionSplitSuggestionMixin,
    ClickHousePartitionMergeSuggestionMixin,
    ClickHousePartitionRetentionSuggestionMixin,
]


# Each lifecycle point asks only about the properties this backend actually
# reads; a caller may narrow ``requested``, so the contract tests keep the
# same request set the pre-request API reported.
REQUESTED_PROPERTIES = {
    "build": (
        PartitionProperty.STRATEGY,
        PartitionProperty.KEYS,
        PartitionProperty.DEFINITIONS,
    ),
    "add": (PartitionProperty.STRATEGY, PartitionProperty.TABLE),
    "drop": (PartitionProperty.TABLE, PartitionProperty.NAMES),
    "split": (
        PartitionProperty.TABLE,
        PartitionProperty.SOURCE,
        PartitionProperty.TARGET,
    ),
    "retention": (
        PartitionProperty.STRATEGY,
        PartitionProperty.CUTOFF,
        PartitionProperty.TABLE,
    ),
    "table_alter": (PartitionProperty.TABLE, PartitionProperty.STRATEGY),
    "table_drop": (PartitionProperty.TABLE,),
    "merge": (PartitionProperty.STRATEGY,),
}

REQUEST_FACTORIES = {
    "build": PartitionRequest.for_build,
    "add": PartitionRequest.for_add,
    "drop": PartitionRequest.for_drop,
    "split": PartitionRequest.for_split,
    "merge": PartitionRequest.for_merge,
    "retention": PartitionRequest.for_retention,
    "table_alter": PartitionRequest.for_table_alter,
    "table_drop": PartitionRequest.for_table_drop,
}


def _request(name, dialect, *, requested=None, **fields):
    """Build the explicit request for one lifecycle point."""
    if requested is None:
        requested = REQUESTED_PROPERTIES[name]
    return REQUEST_FACTORIES[name](STRATEGY, requested=requested, **fields)


TRISTATE_CASES = [(name, method) for name, _protocol, method in CASES]


def test_dialect_carries_the_mixins():
    for mixin in PARTITION_SUGGESTION_MIXINS:
        assert issubclass(ClickHouseDialect, mixin), mixin.__name__


def test_dialect_satisfies_all_eight_protocols(dialect):
    for _name, protocol, _method in CASES:
        assert isinstance(dialect, protocol), protocol.__name__


@pytest.mark.parametrize("name,method", TRISTATE_CASES, ids=[c[0] for c in CASES])
def test_no_plan_tristate(dialect, name, method):
    suggestion = getattr(dialect, method)(_request(name, dialect))
    assert suggestion.operations is NO_PLAN_EXPECTED[name]


def test_build_returns_real_partition_by_storage_option(dialect):
    key = Column(dialect, "created_at")
    suggestion = dialect.suggest_partition_build(_request("build", dialect, keys=[key]))
    operations = suggestion.operations
    assert isinstance(operations, tuple) and len(operations) == 1
    clause = operations[0]
    assert isinstance(clause, ClickHouseTableStorageOption)
    assert isinstance(clause, BaseExpression)
    assert clause.option is ClickHouseStorageOptionKind.PARTITION_BY
    assert clause.value == (key,)


def test_build_declines_a_plan_without_expression_nodes(dialect):
    assert dialect.suggest_partition_build(_request("build", dialect)).operations is False
    bad = ["toYYYYMM(created_at)"]  # SQL text is not an expression node
    assert dialect.suggest_partition_build(_request("build", dialect, keys=bad)).operations is False


def test_table_drop_returns_real_drop_table_statement(dialect):
    suggestion = dialect.suggest_partition_table_drop(
        _request("table_drop", dialect, table="visits")
    )
    operations = suggestion.operations
    assert isinstance(operations, tuple) and len(operations) == 1
    drop = operations[0]
    assert isinstance(drop, DropTableStatement)
    assert isinstance(drop, BaseExpression)
    assert drop.table.name == "visits"


def test_drop_returns_real_partition_id_statement(dialect):
    suggestion = dialect.suggest_partition_drop(
        _request("drop", dialect, table="visits", names=["202601"])
    )
    operations = suggestion.operations
    assert isinstance(operations, tuple) and len(operations) == 1
    drop = operations[0]
    assert isinstance(drop, ClickHouseDropPartitionStatement)
    assert isinstance(drop, BaseExpression)
    assert drop.table == "visits"
    assert drop.partition_id == "202601"


def test_drop_declines_a_plan_without_a_partition_id(dialect):
    suggestion = dialect.suggest_partition_drop(_request("drop", dialect, table="visits"))
    assert suggestion.operations is False


def test_retention_returns_ordered_drop_chain_for_explicit_ids(dialect):
    suggestion = dialect.suggest_partition_retention(
        _request(
            "retention",
            dialect,
            table="visits",
            definitions=["202601", "202602"],
        )
    )
    operations = suggestion.operations
    assert isinstance(operations, tuple) and len(operations) == 2
    assert all(isinstance(op, ClickHouseDropPartitionStatement) for op in operations)
    assert [op.partition_id for op in operations] == ["202601", "202602"]


def test_retention_is_conservative_without_explicit_ids(dialect):
    assert (
        dialect.suggest_partition_retention(
            _request("retention", dialect, table="visits")
        ).operations
        is None
    )
    assert (
        dialect.suggest_partition_retention(
            _request("retention", dialect, definitions=["202601"])
        ).operations
        is False
    )


@pytest.mark.parametrize("name,method", TRISTATE_CASES, ids=[c[0] for c in CASES])
def test_reports_cover_exactly_the_requested_properties(dialect, name, method):
    request = _request(name, dialect)
    suggestion = getattr(dialect, method)(request)
    names = [report.name for report in suggestion.property_reports]
    assert names == list(REQUESTED_PROPERTIES[name])
    assert all(report.reason for report in suggestion.property_reports if not report.honoured)


@pytest.mark.parametrize("name,method", TRISTATE_CASES, ids=[c[0] for c in CASES])
def test_every_refusal_carries_a_reason(dialect, name, method):
    suggestion = getattr(dialect, method)(_request(name, dialect))
    if suggestion.operations is False:
        assert suggestion.reason
    else:
        # ADD is a semantic no-op (None) and retention has no id list to act on;
        # both still explain why there is nothing to emit.
        assert suggestion.reason
        if name == "add":
            assert suggestion.operations is None


def test_add_stays_a_no_op_and_explains_first_row_creation(dialect):
    suggestion = dialect.suggest_partition_add(_request("add", dialect, table="visits"))
    assert suggestion.operations is None
    assert "first row" in suggestion.reason


def test_supported_answers_honour_the_properties_they_consume(dialect):
    key = Column(dialect, "created_at")
    build = dialect.suggest_partition_build(_request("build", dialect, keys=[key]))
    honoured = {report.name for report in build.property_reports if report.honoured}
    assert honoured == {"strategy", "keys"}
    # A plan-supplied boundary definition is not invented as honoured.
    assert "definitions" not in honoured

    drop = dialect.suggest_partition_drop(
        _request("drop", dialect, table="visits", names=["202601"])
    )
    assert {report.name for report in drop.property_reports if report.honoured} == {
        "table",
        "names",
    }

    retention = dialect.suggest_partition_retention(
        _request("retention", dialect, table="visits", definitions=["202601"])
    )
    assert [report.name for report in retention.property_reports if report.honoured] == ["table"]

    table_drop = dialect.suggest_partition_table_drop(
        _request("table_drop", dialect, table="visits")
    )
    assert [report.name for report in table_drop.property_reports if report.honoured] == ["table"]


def test_a_declined_property_report_names_what_was_missing(dialect):
    drop = dialect.suggest_partition_drop(_request("drop", dialect, table="visits"))
    table, names = drop.property_reports
    assert table.name == "table" and names.name == "names"
    assert names.honoured is False
    assert "partition id" in names.reason
    assert drop.reason


def test_no_report_for_an_unrequested_property(dialect):
    merge = dialect.suggest_partition_merge(_request("merge", dialect, table="visits"))
    assert [report.name for report in merge.property_reports] == ["strategy"]
    assert "table" not in [report.name for report in merge.property_reports]


def test_reports_follow_the_requested_set_on_a_default_request(dialect):
    request = PartitionRequest.for_merge(STRATEGY, table="visits")
    suggestion = dialect.suggest_partition_merge(request)
    assert [report.name for report in suggestion.property_reports] == list(request.requested)
    assert request.requested == ("strategy", "table", "source", "target")

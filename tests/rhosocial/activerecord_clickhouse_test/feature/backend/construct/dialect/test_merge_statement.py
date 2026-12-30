# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/dialect/test_merge_statement.py
"""ClickHouse has no MERGE and no INSERT conflict clause.

The honest answer is a refusal, not an emulation: ClickHouse enforces no
uniqueness, so there is no conflict to resolve. ReplacingMergeTree is a table
engine with background deduplication, not a statement-level upsert. Pure
construction -- no database.
"""

import pytest

from rhosocial.activerecord.backend.dialect import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import (
    Column,
    ComparisonPredicate,
    MergeAction,
    MergeActionType,
    MergeStatement,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.sources import NamedRelationRef
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


@pytest.fixture
def dialect():
    return ClickHouseDialect()


def test_no_optional_merge_parts():
    dialect = ClickHouseDialect()
    assert dialect.supports_merge_statement() is False
    assert dialect.supports_merge_do_nothing() is False
    assert dialect.supports_merge_when_not_matched_by_source() is False


def test_a_merge_statement_is_refused(dialect):
    statement = MergeStatement(
        dialect,
        target_table=Table(dialect, "tgt"),
        source=NamedRelationRef(dialect, Table(dialect, "src")),
        on_condition=ComparisonPredicate(
            dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
        ),
        when_matched=[
            MergeAction(
                dialect,
                MergeActionType.UPDATE,
                assignments={"name": Column(dialect, "name", "src")},
            )
        ],
    )
    with pytest.raises(UnsupportedFeatureError, match="does not support MERGE"):
        statement.to_sql()

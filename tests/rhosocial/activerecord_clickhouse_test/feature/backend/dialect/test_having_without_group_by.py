# tests/rhosocial/activerecord_clickhouse_test/feature/backend/dialect/test_having_without_group_by.py
"""ClickHouse supports HAVING without GROUP BY from 25.11 onward.

The feature is also gated by the server setting
``allow_having_without_group_by`` (or PostgreSQL dialect mode). The dialect
answers by version; the setting remains a server-side prerequisite.
"""

import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import (
    Column,
    ComparisonPredicate,
    GroupByHavingClause,
    Parameter,
    count,
)
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


def _having(dialect):
    return ComparisonPredicate(dialect, ">", count(dialect, Column(dialect, "id")), Parameter(dialect, 1))


def test_clickhouse_rejects_having_without_group_by_before_25_11():
    dialect = ClickHouseDialect(version=(25, 10))

    assert dialect.supports_having_without_group_by() is False
    with pytest.raises(UnsupportedFeatureError, match="HAVING without GROUP BY"):
        GroupByHavingClause(dialect, group_by=[], having=_having(dialect))


def test_clickhouse_formats_having_without_group_by_from_25_11():
    dialect = ClickHouseDialect(version=(25, 11))

    assert dialect.supports_having_without_group_by() is True
    sql, params = GroupByHavingClause(dialect, group_by=[], having=_having(dialect)).to_sql()

    assert "GROUP BY" not in sql
    assert "HAVING" in sql
    assert "count(" in sql.lower()
    assert params == (1,)
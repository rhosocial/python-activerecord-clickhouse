# tests/rhosocial/activerecord_clickhouse_test/feature/backend/dialect/test_order_by_nulls.py
from rhosocial.activerecord.backend.expression import Column, OrderByItem
from rhosocial.activerecord.backend.expression.query_parts.query_parts import NullsOrder, SortDirection
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


def test_clickhouse_nulls_ordering_capability_and_default():
    d = ClickHouseDialect()
    assert d.supports_nulls_first_last() is True
    assert d.default_nulls_order(SortDirection.ASC) == NullsOrder.LAST
    assert d.default_nulls_order(SortDirection.DESC) == NullsOrder.LAST


def test_clickhouse_renders_nulls_first_last():
    d = ClickHouseDialect()
    sql, _ = OrderByItem(d, Column(d, "id"), "asc", "first").to_sql()
    assert "NULLS FIRST" in sql.upper()
    sql, _ = OrderByItem(d, Column(d, "id"), "desc", "last").to_sql()
    assert "NULLS LAST" in sql.upper()

# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/dialect/test_setop_and_lateral_contract.py
"""ClickHouse: one set-operation spelling for both node shapes, refused clauses.

The explicit ALL/DISTINCT modifier is a spelling, so it is answered once by
:meth:`set_operation_keyword` and read by the binary formatter and the compound
statement alike -- the statement formatter is no longer a bypass that writes a
bare ``UNION``. Clause placement stays at the conservative defaults: ClickHouse
orders and limits each query of a union, a result-level clause is written by
wrapping the compound in a subquery, and an arm carrying its own trailing clause
is refused by name rather than rendered as if it shaped the compound.

LATERAL is not part of ClickHouse's grammar, so the capability gate refuses it
instead of writing a keyword the server does not know.
"""
import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import (
    Column,
    LimitOffsetClause,
    OrderByClause,
    QueryStatement,
    SetOperationStatement,
    Subquery,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.query_parts import JoinClause
from rhosocial.activerecord.backend.expression.sources import NamedRelationRef
from rhosocial.activerecord.backend.expression.sources.query_sources import (
    LateralExpression,
    SetOperation,
)
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


@pytest.fixture
def dialect() -> ClickHouseDialect:
    return ClickHouseDialect(version=(24, 3, 0))


def _arm(dialect, table="a", **clauses):
    return QueryStatement(dialect, select=[Column(dialect, "id")], from_=table, **clauses)


@pytest.mark.parametrize(
    "op, expected",
    [
        ("union", "UNION DISTINCT"),
        ("union_all", "UNION ALL"),
        ("intersect", "INTERSECT DISTINCT"),
        ("except", "EXCEPT DISTINCT"),
    ],
)
def test_both_node_shapes_write_the_same_spelling(dialect, op, expected):
    left = _arm(dialect, "a")
    right = _arm(dialect, "b")

    binary_sql, _ = SetOperation(dialect, op=op, left=left, right=right).to_sql()
    statement_sql, _ = SetOperationStatement(dialect, op=op, parts=[left, right]).to_sql()

    assert f" {expected} " in binary_sql
    assert statement_sql == binary_sql


def test_bare_union_is_never_written(dialect):
    """A bare operator is invalid without ``union_default_mode`` (Code: 558)."""
    sql, _ = SetOperationStatement(
        dialect, op="union", parts=[_arm(dialect, "a"), _arm(dialect, "b")]
    ).to_sql()

    assert "UNION DISTINCT" in sql
    assert "UNION ALL" not in sql


def test_statement_formatter_consults_the_operation_probe(dialect, monkeypatch):
    monkeypatch.setattr(dialect, "supports_except", lambda: False)
    node = SetOperationStatement(
        dialect, op="except", parts=[_arm(dialect, "a"), _arm(dialect, "b")]
    )

    with pytest.raises(UnsupportedFeatureError, match="EXCEPT DISTINCT"):
        node.to_sql()


def test_trailing_clauses_are_not_advertised(dialect):
    """Result-level ORDER BY/LIMIT goes through a wrapping subquery instead."""
    assert dialect.supports_set_operation_order_by() is False
    assert dialect.supports_set_operation_limit_offset() is False
    assert dialect.supports_set_operation_parenthesized_arms() is False


def test_trailing_order_by_is_refused(dialect):
    node = SetOperationStatement(
        dialect,
        op="union_all",
        parts=[_arm(dialect, "a"), _arm(dialect, "b")],
        order_by=OrderByClause(dialect, [Column(dialect, "id")]),
    )

    with pytest.raises(UnsupportedFeatureError, match="ORDER BY"):
        node.to_sql()


def test_trailing_limit_offset_is_refused(dialect):
    node = SetOperationStatement(
        dialect,
        op="union_all",
        parts=[_arm(dialect, "a"), _arm(dialect, "b")],
        limit_offset=LimitOffsetClause(dialect, limit=5),
    )

    with pytest.raises(UnsupportedFeatureError, match="LIMIT/OFFSET"):
        node.to_sql()


def test_arm_order_by_is_refused_with_the_arm_named(dialect):
    left = _arm(dialect, "a", order_by=OrderByClause(dialect, [Column(dialect, "id")]))
    right = _arm(dialect, "b")

    with pytest.raises(ValueError, match=r"arm 0.*ORDER BY"):
        SetOperation(dialect, op="union_all", left=left, right=right).to_sql()


def test_result_level_clause_is_expressible_through_a_subquery(dialect):
    """The documented route: wrap the compound, then order it."""
    compound = SetOperationStatement(
        dialect, op="union_all", parts=[_arm(dialect, "a"), _arm(dialect, "b")]
    )
    wrapper = Subquery(dialect, compound, alias="u")

    sql, params = wrapper.to_sql()

    assert "UNION ALL" in sql
    assert sql.startswith("(")
    assert params == ()


def test_lateral_is_refused_by_the_capability_gate(dialect):
    lateral = LateralExpression(dialect, Subquery(dialect, "SELECT 1"), alias="w")

    assert dialect.supports_lateral_join() is False
    with pytest.raises(UnsupportedFeatureError, match="LATERAL"):
        lateral.to_sql()


def test_lateral_join_side_reaches_the_gate(dialect):
    """The flattening join formatter renders no LATERAL either."""
    lateral = LateralExpression(dialect, Subquery(dialect, "SELECT 1"), alias="w")
    join = JoinClause(
        dialect,
        left_table=NamedRelationRef(dialect, Table(dialect, "orders")),
        right_table=lateral,
        join_type="cross",
    )

    with pytest.raises(UnsupportedFeatureError, match="LATERAL"):
        join.to_sql()


def test_join_chain_consults_the_join_probes(dialect, monkeypatch):
    """Flattening the chain must not bypass the group's own probes."""
    monkeypatch.setattr(dialect, "supports_full_join", lambda: False)
    join = JoinClause(
        dialect,
        left_table=NamedRelationRef(dialect, Table(dialect, "a")),
        right_table=NamedRelationRef(dialect, Table(dialect, "b")),
        join_type="full",
        using=["id"],
    )

    with pytest.raises(UnsupportedFeatureError, match="FULL"):
        join.to_sql()

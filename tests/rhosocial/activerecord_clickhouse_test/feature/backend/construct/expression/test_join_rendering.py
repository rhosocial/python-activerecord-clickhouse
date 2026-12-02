# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/expression/test_join_rendering.py
"""The two spellings ClickHouse demands from a JOIN.

Both were measured on ClickHouse 26.7.38.18 and both are accepted by the
server with **no session settings**:

* a subquery in a JOIN must be named -- unnamed, it is refused with
  ``Code: 206 no alias for subquery or table function``;
* a chain must render **flat** -- written nested, ``(a JOIN b) JOIN c``, the
  outer ``ON`` cannot see the aliases inside the parentheses and fails with
  ``Code: 47 UNKNOWN_IDENTIFIER``.
"""
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect
from rhosocial.activerecord.backend.expression import (
    AllColumnsWildcard,
    Column,
    ComparisonPredicate,
    JoinClause,
    NamedRelationRef,
    QueryStatement,
)
from rhosocial.activerecord.backend.expression.objects import Table

DIALECT = ClickHouseDialect()


def _select(table: str) -> QueryStatement:
    return QueryStatement(
        DIALECT,
        select=[AllColumnsWildcard(DIALECT)],
        from_=NamedRelationRef(DIALECT, Table(DIALECT, table)),
    )


def _named(table: str, alias: str) -> NamedRelationRef:
    return NamedRelationRef(DIALECT, Table(DIALECT, table), alias=alias)


def _eq(left: str, left_alias: str, right: str, right_alias: str) -> ComparisonPredicate:
    return ComparisonPredicate(
        DIALECT, "=", Column(DIALECT, left, left_alias), Column(DIALECT, right, right_alias)
    )


def _render(source) -> tuple:
    statement = QueryStatement(DIALECT, select=[AllColumnsWildcard(DIALECT)], from_=source)
    return statement.to_sql()


def test_a_subquery_side_is_named():
    """Unnamed, the server refuses the whole statement."""
    join = JoinClause(
        DIALECT,
        left_table=_named("users", "u"),
        right_table=_select("orders"),
        join_type="INNER JOIN",
        condition=_eq("id", "u", "user_id", "_ch_join_sub_1"),
    )
    sql, params = _render(join)
    assert sql == (
        "SELECT * FROM `users` AS `u` INNER JOIN (SELECT * FROM `orders`) "
        "AS `_ch_join_sub_1` ON `u`.`id` = `_ch_join_sub_1`.`user_id`"
    )
    assert params == ()


def test_a_chain_renders_flat():
    """Nested, the outer ON cannot see the inner aliases."""
    first = JoinClause(
        DIALECT,
        left_table=_named("users", "u"),
        right_table=_select("orders"),
        join_type="INNER JOIN",
        condition=_eq("id", "u", "user_id", "_ch_join_sub_1"),
    )
    chained = first.join(
        _select("items"),
        "INNER JOIN",
        condition=_eq("user_id", "u", "order_id", "_ch_join_sub_2"),
    )
    sql, _ = _render(chained)
    assert sql == (
        "SELECT * FROM `users` AS `u` "
        "INNER JOIN (SELECT * FROM `orders`) AS `_ch_join_sub_1` ON `u`.`id` = `_ch_join_sub_1`.`user_id` "
        "INNER JOIN (SELECT * FROM `items`) AS `_ch_join_sub_2` ON `u`.`user_id` = `_ch_join_sub_2`.`order_id`"
    )
    # both ONs sit at one level: the aliases they name are in scope
    assert sql.count(" ON ") == 2
    assert "(" not in sql.replace("(SELECT", "")


def test_a_plain_table_join_is_untouched():
    """The renderer stays out of the way when nothing demands a spelling."""
    join = JoinClause(
        DIALECT,
        left_table=_named("users", "u"),
        right_table=_named("orders", "o"),
        join_type="INNER JOIN",
        condition=_eq("id", "u", "user_id", "o"),
    )
    sql, _ = _render(join)
    assert sql == "SELECT * FROM `users` AS `u` INNER JOIN `orders` AS `o` ON `u`.`id` = `o`.`user_id`"
    assert "_ch_join_sub_" not in sql


def test_the_alias_of_the_whole_relation_survives():
    join = JoinClause(
        DIALECT,
        left_table=_named("users", "u"),
        right_table=_select("orders"),
        join_type="INNER JOIN",
        condition=_eq("id", "u", "user_id", "_ch_join_sub_1"),
        alias="joined",
    )
    sql, _ = _render(join)
    assert sql.endswith(") AS `joined`")


def test_rendering_is_idempotent():
    """The caller's node is never mutated by naming it."""
    join = JoinClause(
        DIALECT,
        left_table=_named("users", "u"),
        right_table=_select("orders"),
        join_type="INNER JOIN",
        condition=_eq("id", "u", "user_id", "_ch_join_sub_1"),
    )
    first, _ = _render(join)
    second, _ = _render(join)
    assert first == second
    assert isinstance(join.right_table, QueryStatement), "the node the caller holds was mutated"
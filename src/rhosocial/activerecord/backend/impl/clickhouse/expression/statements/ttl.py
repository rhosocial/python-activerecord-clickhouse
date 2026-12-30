# src/rhosocial/activerecord/backend/impl/clickhouse/expression/statements/ttl.py
"""ClickHouse ALTER TABLE TTL statements.

ClickHouse manages table-level TTL with ALTER TABLE actions:

    ALTER TABLE [db.]table_name [ON CLUSTER cluster] MODIFY TTL ttl_expression;
    ALTER TABLE [db.]table_name [ON CLUSTER cluster] REMOVE TTL
    ALTER TABLE [db.]table_name [ON CLUSTER cluster] MATERIALIZE TTL
        [IN PARTITION partition_id]

``MODIFY TTL`` replaces the table TTL expression; ``REMOVE TTL`` clears it.
``MATERIALIZE TTL`` schedules TTL materialization (whole table or one partition).
Column-level TTL is changed through ``MODIFY COLUMN ... TTL`` (a different
production, not modeled here).

Official reference:
https://clickhouse.com/docs/sql-reference/statements/alter/ttl
"""

from __future__ import annotations

from typing import Any, Optional

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression

__all__ = [
    "ClickHouseModifyTTLStatement",
    "ClickHouseRemoveTTLStatement",
    "ClickHouseMaterializeTTLStatement",
]


class ClickHouseModifyTTLStatement(BaseExpression):
    """``ALTER TABLE <table> MODIFY TTL <ttl_expression>``.

    Args:
        dialect: Dialect instance (may be ``None``; formatted later via
            ``to_sql(dialect)``).
        table: Target table name.
        ttl_expression: TTL expression node (e.g. ``ClickHouseTTLExpression`` or
            any expression that formats the TTL clause payload). The node is
            formatted by its own ``to_sql()``; DDL has no bind-parameter slot.
        schema: Optional database name (ClickHouse catalog slot).
        on_cluster: Optional cluster name for ``ON CLUSTER``.
    """

    def __init__(
        self,
        dialect: Any,
        table: str,
        ttl_expression: Any,
        *,
        schema: Optional[str] = None,
        on_cluster: Optional[str] = None,
    ):
        super().__init__(dialect)
        self.table = table
        self.ttl_expression = ttl_expression
        self.schema = schema
        self.on_cluster = on_cluster

    @property
    def format_method(self) -> str:
        return "format_clickhouse_modify_ttl_statement"


class ClickHouseRemoveTTLStatement(BaseExpression):
    """``ALTER TABLE <table> REMOVE TTL``.

    Args:
        dialect: Dialect instance (may be ``None``; formatted later via
            ``to_sql(dialect)``).
        table: Target table name.
        schema: Optional database name (ClickHouse catalog slot).
        on_cluster: Optional cluster name for ``ON CLUSTER``.
    """

    def __init__(
        self,
        dialect: Any,
        table: str,
        *,
        schema: Optional[str] = None,
        on_cluster: Optional[str] = None,
    ):
        super().__init__(dialect)
        self.table = table
        self.schema = schema
        self.on_cluster = on_cluster

    @property
    def format_method(self) -> str:
        return "format_clickhouse_remove_ttl_statement"


class ClickHouseMaterializeTTLStatement(BaseExpression):
    """``ALTER TABLE <table> MATERIALIZE TTL [IN PARTITION ID '<id>']``.

    Args:
        dialect: Dialect instance (may be ``None``; formatted later via
            ``to_sql(dialect)``).
        table: Target table name.
        partition_id: Optional ``system.parts.partition_id`` to limit the
            mutation to one partition (formatted as ``PARTITION ID``).
        schema: Optional database name (ClickHouse catalog slot).
        on_cluster: Optional cluster name for ``ON CLUSTER``.
    """

    def __init__(
        self,
        dialect: Any,
        table: str,
        partition_id: Optional[str] = None,
        *,
        schema: Optional[str] = None,
        on_cluster: Optional[str] = None,
    ):
        super().__init__(dialect)
        self.table = table
        self.partition_id = partition_id
        self.schema = schema
        self.on_cluster = on_cluster

    @property
    def format_method(self) -> str:
        return "format_clickhouse_materialize_ttl_statement"

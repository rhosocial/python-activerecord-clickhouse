# src/rhosocial/activerecord/backend/impl/clickhouse/expression/statements/materialize.py
"""ClickHouse ALTER TABLE MATERIALIZE statements.

ClickHouse can materialize column or index data on demand:

    ALTER TABLE [db.]table [ON CLUSTER cluster] MATERIALIZE COLUMN col
        [IN PARTITION ID '<partition_id>']
    ALTER TABLE [db.]table_name [ON CLUSTER cluster] MATERIALIZE INDEX [IF EXISTS] name
        [IN PARTITION ID '<partition_id>']

Both are implemented as mutations on MergeTree-family tables.

Official references:
https://clickhouse.com/docs/sql-reference/statements/alter/column
https://clickhouse.com/docs/sql-reference/statements/alter/skipping-index
"""

from __future__ import annotations

from typing import Any, Optional

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression

__all__ = [
    "ClickHouseMaterializeColumnStatement",
    "ClickHouseMaterializeIndexStatement",
]


class ClickHouseMaterializeColumnStatement(BaseExpression):
    """``ALTER TABLE <table> MATERIALIZE COLUMN <column> [IN PARTITION ID '<id>']``.

    Args:
        dialect: Dialect instance (may be ``None``; formatted later via
            ``to_sql(dialect)``).
        table: Target table name.
        column: Column name to materialize.
        partition_id: Optional ``system.parts.partition_id`` to limit the
            mutation to one partition (formatted as ``PARTITION ID``).
        schema: Optional database name (ClickHouse catalog slot).
        on_cluster: Optional cluster name for ``ON CLUSTER``.
        if_exists: Accepted for round-trip carrying; the formatter refuses it
            because ClickHouse's MATERIALIZE COLUMN grammar has no IF EXISTS.
    """

    def __init__(
        self,
        dialect: Any,
        table: str,
        column: str,
        partition_id: Optional[str] = None,
        *,
        schema: Optional[str] = None,
        on_cluster: Optional[str] = None,
        if_exists: bool = False,
    ):
        super().__init__(dialect)
        self.table = table
        self.column = column
        self.partition_id = partition_id
        self.schema = schema
        self.on_cluster = on_cluster
        self.if_exists = if_exists

    @property
    def format_method(self) -> str:
        return "format_clickhouse_materialize_column_statement"


class ClickHouseMaterializeIndexStatement(BaseExpression):
    """``ALTER TABLE <table> MATERIALIZE INDEX [IF EXISTS] <name> [IN PARTITION ID '<id>']``.

    Args:
        dialect: Dialect instance (may be ``None``; formatted later via
            ``to_sql(dialect)``).
        table: Target table name.
        name: Index name to materialize.
        partition_id: Optional ``system.parts.partition_id`` to limit the
            mutation to one partition (formatted as ``PARTITION ID``).
        schema: Optional database name (ClickHouse catalog slot).
        on_cluster: Optional cluster name for ``ON CLUSTER``.
        if_exists: Format ``IF EXISTS`` after ``MATERIALIZE INDEX``.
    """

    def __init__(
        self,
        dialect: Any,
        table: str,
        name: str,
        partition_id: Optional[str] = None,
        *,
        schema: Optional[str] = None,
        on_cluster: Optional[str] = None,
        if_exists: bool = False,
    ):
        super().__init__(dialect)
        self.table = table
        self.name = name
        self.partition_id = partition_id
        self.schema = schema
        self.on_cluster = on_cluster
        self.if_exists = if_exists

    @property
    def format_method(self) -> str:
        return "format_clickhouse_materialize_index_statement"

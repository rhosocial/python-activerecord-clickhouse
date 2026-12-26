# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/ddl_materialize.py
"""ClickHouse ALTER TABLE MATERIALIZE support.

Renders:

    ALTER TABLE [db.]name [ON CLUSTER cluster] MATERIALIZE COLUMN col
        [IN PARTITION ID '<partition_id>']
    ALTER TABLE [db.]name [ON CLUSTER cluster] MATERIALIZE INDEX [IF EXISTS] name
        [IN PARTITION ID '<partition_id>']

Official references:
https://clickhouse.com/docs/sql-reference/statements/alter/column
https://clickhouse.com/docs/sql-reference/statements/alter/skipping-index
"""

from typing import Any, Optional, Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:  # pragma: no cover
    from ..expression.statements.materialize import (
        ClickHouseMaterializeColumnStatement,
        ClickHouseMaterializeIndexStatement,
    )


class ClickHouseMaterializeMixin:
    """Capability probe and MATERIALIZE formatters."""

    __capability_kind__ = "container"

    def supports_materialize_column(self) -> bool:
        """ClickHouse supports ALTER TABLE ... MATERIALIZE COLUMN."""
        return True

    def supports_materialize_index(self) -> bool:
        """ClickHouse supports ALTER TABLE ... MATERIALIZE INDEX."""
        return True

    def _materialize_table_sql(self, table: str, schema: Optional[str]) -> str:
        from rhosocial.activerecord.backend.expression.objects import Table

        table_sql, _params = self.format_table_object(Table(self, table, catalog_name=schema))
        return table_sql

    def _materialize_on_cluster(self, on_cluster: Any, feature: str) -> str:
        if on_cluster is None:
            return ""
        if not isinstance(on_cluster, str) or not on_cluster.strip():
            raise TypeError(
                f"{feature} requires on_cluster to be a non-empty string when provided"
            )
        return f" ON CLUSTER {self.format_identifier(on_cluster)}"

    def _materialize_partition(self, partition_id: Any, feature: str) -> str:
        if partition_id is None:
            return ""
        if not isinstance(partition_id, str) or not partition_id.strip():
            raise TypeError(f"{feature} requires partition_id to be a non-empty string when provided")
        return f" IN PARTITION ID {self.format_literal(partition_id)}"

    def format_clickhouse_materialize_column_statement(
        self, expr: "ClickHouseMaterializeColumnStatement"
    ) -> Tuple[str, tuple]:
        """Render ``ALTER TABLE ... MATERIALIZE COLUMN ...``."""
        if not self.supports_materialize_column():
            raise UnsupportedFeatureError(self.name, "ALTER TABLE MATERIALIZE COLUMN")
        if getattr(expr, "if_exists", False):
            raise UnsupportedFeatureError(
                self.name,
                "MATERIALIZE COLUMN IF EXISTS",
                "ClickHouse's MATERIALIZE COLUMN grammar does not include IF EXISTS.",
            )
        if not isinstance(expr.table, str) or not expr.table.strip():
            raise TypeError("MATERIALIZE COLUMN requires a non-empty table name")
        if not isinstance(expr.column, str) or not expr.column.strip():
            raise TypeError("MATERIALIZE COLUMN requires a non-empty column name")
        table_sql = self._materialize_table_sql(expr.table, expr.schema)
        cluster = self._materialize_on_cluster(expr.on_cluster, "MATERIALIZE COLUMN")
        column_sql = self.format_identifier(expr.column)
        partition = self._materialize_partition(expr.partition_id, "MATERIALIZE COLUMN")
        return f"ALTER TABLE {table_sql}{cluster} MATERIALIZE COLUMN {column_sql}{partition}", ()

    def format_clickhouse_materialize_index_statement(
        self, expr: "ClickHouseMaterializeIndexStatement"
    ) -> Tuple[str, tuple]:
        """Render ``ALTER TABLE ... MATERIALIZE INDEX [IF EXISTS] ...``."""
        if not self.supports_materialize_index():
            raise UnsupportedFeatureError(self.name, "ALTER TABLE MATERIALIZE INDEX")
        if not isinstance(expr.table, str) or not expr.table.strip():
            raise TypeError("MATERIALIZE INDEX requires a non-empty table name")
        if not isinstance(expr.name, str) or not expr.name.strip():
            raise TypeError("MATERIALIZE INDEX requires a non-empty index name")
        table_sql = self._materialize_table_sql(expr.table, expr.schema)
        cluster = self._materialize_on_cluster(expr.on_cluster, "MATERIALIZE INDEX")
        exists = " IF EXISTS" if expr.if_exists else ""
        name_sql = self.format_identifier(expr.name)
        partition = self._materialize_partition(expr.partition_id, "MATERIALIZE INDEX")
        return (
            f"ALTER TABLE {table_sql}{cluster} MATERIALIZE INDEX{exists} {name_sql}{partition}",
            (),
        )

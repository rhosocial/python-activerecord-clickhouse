# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/ddl_ttl.py
"""ClickHouse ALTER TABLE TTL support.

Renders the table-level TTL actions:

    ALTER TABLE [db.]name [ON CLUSTER cluster] MODIFY TTL <ttl_expression>
    ALTER TABLE [db.]name [ON CLUSTER cluster] REMOVE TTL
    ALTER TABLE [db.]name [ON CLUSTER cluster] MATERIALIZE TTL [IN PARTITION ID '<id>']

Official reference:
https://clickhouse.com/docs/sql-reference/statements/alter/ttl
"""

from typing import Any, Optional, Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression

if TYPE_CHECKING:  # pragma: no cover
    from ..expression.statements.ttl import (
        ClickHouseModifyTTLStatement,
        ClickHouseRemoveTTLStatement,
        ClickHouseMaterializeTTLStatement,
    )


class ClickHouseTTLMixin:
    """Capability probe and TTL formatters."""

    __capability_kind__ = "container"

    def supports_modify_ttl(self) -> bool:
        """ClickHouse supports ALTER TABLE ... MODIFY TTL."""
        return True

    def supports_remove_ttl(self) -> bool:
        """ClickHouse supports ALTER TABLE ... REMOVE TTL."""
        return True

    def supports_materialize_ttl(self) -> bool:
        """ClickHouse supports ALTER TABLE ... MATERIALIZE TTL."""
        return True

    def _ttl_table_sql(self, table: str, schema: Optional[str]) -> str:
        from rhosocial.activerecord.backend.expression.objects import Table

        table_sql, _params = self.format_table_object(Table(self, table, catalog_name=schema))
        return table_sql

    def _ttl_on_cluster(self, on_cluster: Any, feature: str) -> str:
        if on_cluster is None:
            return ""
        if not isinstance(on_cluster, str) or not on_cluster.strip():
            raise TypeError(f"{feature} requires on_cluster to be a non-empty string when provided")
        return f" ON CLUSTER {self.format_identifier(on_cluster)}"

    def format_clickhouse_modify_ttl_statement(
        self, expr: "ClickHouseModifyTTLStatement"
    ) -> Tuple[str, tuple]:
        """Render ``ALTER TABLE ... MODIFY TTL <expr>``."""
        if not self.supports_modify_ttl():
            raise UnsupportedFeatureError(self.name, "ALTER TABLE MODIFY TTL")
        if not isinstance(expr.table, str) or not expr.table.strip():
            raise TypeError("MODIFY TTL requires a non-empty table name")
        if not isinstance(expr.ttl_expression, BaseExpression):
            raise TypeError(
                "MODIFY TTL requires ttl_expression to be an expression node, got "
                f"{type(expr.ttl_expression).__name__}"
            )
        ttl_sql, ttl_params = expr.ttl_expression.to_sql()
        if ttl_params:
            raise TypeError(
                "MODIFY TTL takes no bind parameters: the TTL expression must render inline"
            )
        table_sql = self._ttl_table_sql(expr.table, expr.schema)
        cluster = self._ttl_on_cluster(expr.on_cluster, "MODIFY TTL")
        return f"ALTER TABLE {table_sql}{cluster} MODIFY TTL {ttl_sql}", ()

    def format_clickhouse_remove_ttl_statement(
        self, expr: "ClickHouseRemoveTTLStatement"
    ) -> Tuple[str, tuple]:
        """Render ``ALTER TABLE ... REMOVE TTL``."""
        if not self.supports_remove_ttl():
            raise UnsupportedFeatureError(self.name, "ALTER TABLE REMOVE TTL")
        if not isinstance(expr.table, str) or not expr.table.strip():
            raise TypeError("REMOVE TTL requires a non-empty table name")
        table_sql = self._ttl_table_sql(expr.table, expr.schema)
        cluster = self._ttl_on_cluster(expr.on_cluster, "REMOVE TTL")
        return f"ALTER TABLE {table_sql}{cluster} REMOVE TTL", ()

    def format_clickhouse_materialize_ttl_statement(
        self, expr: "ClickHouseMaterializeTTLStatement"
    ) -> Tuple[str, tuple]:
        """Render ``ALTER TABLE ... MATERIALIZE TTL [IN PARTITION ID '<id>']``."""
        if not self.supports_materialize_ttl():
            raise UnsupportedFeatureError(self.name, "ALTER TABLE MATERIALIZE TTL")
        if not isinstance(expr.table, str) or not expr.table.strip():
            raise TypeError("MATERIALIZE TTL requires a non-empty table name")
        partition_id = getattr(expr, "partition_id", None)
        if partition_id is not None and (
            not isinstance(partition_id, str) or not partition_id.strip()
        ):
            raise TypeError(
                "MATERIALIZE TTL requires partition_id to be a non-empty string when provided"
            )
        table_sql = self._ttl_table_sql(expr.table, expr.schema)
        cluster = self._ttl_on_cluster(expr.on_cluster, "MATERIALIZE TTL")
        partition = (
            f" IN PARTITION ID {self.format_literal(partition_id)}"
            if partition_id is not None
            else ""
        )
        return f"ALTER TABLE {table_sql}{cluster} MATERIALIZE TTL{partition}", ()

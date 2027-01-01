# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/dql.py
from typing import Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.column_types import Column


class ClickHouseDQLMixin:
    """ClickHouse DQL (Data Query Language) formatting."""

    def supports_having_without_group_by(self) -> bool:
        """ClickHouse supports HAVING without GROUP BY from 25.11 onward.

        The feature is also gated by the server setting
        ``allow_having_without_group_by`` (or PostgreSQL dialect mode). The
        dialect answers by version; the setting remains a server-side
        prerequisite.
        """
        return self.version_at_least((25, 11))
    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def supports_fetch_with_ties(self) -> bool:
        """ClickHouse does not support FETCH ... WITH TIES."""
        return False

    def supports_nulls_first_last(self) -> bool:
        """ClickHouse supports explicit NULLS FIRST/LAST ordering."""
        return True

    def default_nulls_order(self, direction):
        """ClickHouse places NULLs last for both ASC and DESC by default."""
        from rhosocial.activerecord.backend.expression.query_parts.query_parts import NullsOrder

        return NullsOrder.LAST

    def format_column(self, expr: "Column") -> Tuple[str, tuple]:
        """Format column reference for ClickHouse.

        ClickHouse uses database-qualified references (db.table.column) rather
        than schema-qualified ones, so schema_name is silently ignored
        here. Database qualification is handled separately through
        cross-database query support.
        """
        if expr.table:
            col_sql = (
                f"{self.format_identifier(expr.table, expr.table_need_quote)}."
                f"{self.format_identifier(expr.name, expr.name_need_quote)}"
            )
        else:
            col_sql = self.format_identifier(expr.name, expr.name_need_quote)

        if expr.alias:
            col_sql = f"{col_sql} AS {self.format_identifier(expr.alias, expr.alias_need_quote)}"

        return col_sql, ()


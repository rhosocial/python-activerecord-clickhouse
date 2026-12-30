# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/dml.py
from typing import TYPE_CHECKING, Any, List, Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.objects import Table

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.impl.clickhouse.expression.statements import (
        ClickHouseLoadDataStatement,
    )


if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.statements import (
        InsertStatement,
        OnConflictClause,
        UpdateStatement,
    )


class ClickHouseDMLOperationMixin:
    """ClickHouse DML operations mixin.

    ClickHouse does not support INSERT IGNORE, REPLACE INTO, LOAD DATA,
    or ON DUPLICATE KEY UPDATE. All supports_* methods return False and
    format functions raise UnsupportedFeatureError.
    """
    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def supports_insert_ignore(self) -> bool:
        return False

    def supports_replace_into(self) -> bool:
        return False

    def supports_load_data(self) -> bool:
        return False

    def format_load_data_statement(self, expr: "ClickHouseLoadDataStatement") -> Tuple[str, tuple]:
        raise UnsupportedFeatureError(
            self.name,
            "LOAD DATA",
            suggestion="ClickHouse does not support LOAD DATA INFILE; use INSERT or clickhouse-client --query.",
        )

    def format_on_conflict_clause(self, expr: "OnConflictClause") -> Tuple[str, tuple]:
        raise UnsupportedFeatureError(
            self.name,
            "ON DUPLICATE KEY UPDATE",
            suggestion=(
                "ClickHouse does not support ON DUPLICATE KEY UPDATE; "
                "use INSERT with ReplacingMergeTree or other merge mechanisms."
            ),
        )

    def format_insert_statement(self, expr: "InsertStatement") -> Tuple[str, tuple]:
        """Format a ClickHouse INSERT statement.

        ClickHouse does not support INSERT IGNORE / REPLACE INTO / ON CONFLICT;
        those dialect options raise UnsupportedFeatureError. INSERT ... RETURNING
        is supported.

        Raises:
            TypeError: ``expr.into`` is not a Table. A View or an Index would
                otherwise have its own name formatted as the inserted-into table's.
            UnsupportedFeatureError: ``REPLACE INTO``, ``INSERT IGNORE`` or a
                conflict clause, none of which ClickHouse has.
        """
        if not isinstance(expr.into, Table):
            raise TypeError(
                f"InsertStatement.into must be a Table, " f"got {type(expr.into).__name__}"
            )
        if self.strict_validation:
            expr.validate(strict=True)

        # The core node spells these ``or_replace`` / ``or_ignore``; reading
        # the names the contract declares makes the two refusals below real
        # (they used to probe ``replace`` / ``ignore``, fields no InsertStatement
        # carries, so an INSERT OR REPLACE silently formatted as a plain INSERT).
        if expr.or_replace:
            raise UnsupportedFeatureError(
                self.name, "REPLACE INTO", suggestion="ClickHouse does not support REPLACE INTO."
            )
        if expr.or_ignore:
            raise UnsupportedFeatureError(
                self.name, "INSERT IGNORE", suggestion="ClickHouse does not support INSERT IGNORE."
            )
        if expr.on_conflict:
            raise UnsupportedFeatureError(
                self.name,
                "ON CONFLICT / ON DUPLICATE KEY",
                suggestion="ClickHouse does not support upsert conflict clauses.",
            )

        all_params: List[Any] = []
        table_sql, table_params = expr.into.to_sql()
        all_params.extend(table_params)
        if expr.partition is not None:
            partition_sql, partition_params = self.format_insert_partition_selection(
                expr.partition
            )
            table_sql = f"{table_sql} {partition_sql}"
            all_params.extend(partition_params)

        parts = ["INSERT INTO", table_sql]

        if expr.columns:
            columns_sql = "(" + ", ".join([self.format_identifier(c) for c in expr.columns]) + ")"
            parts.append(columns_sql)

        from rhosocial.activerecord.backend.expression.statements import (
            DefaultValuesSource,
            SelectSource,
            ValuesSource,
        )

        if isinstance(expr.source, DefaultValuesSource):
            parts.append("DEFAULT VALUES")
        elif isinstance(expr.source, ValuesSource):
            # A cell is either an expression or a bare host value, and the
            # core owns that decision in one place -- re-formatting the rows
            # here (the old loop called ``val.to_sql()`` unconditionally, so
            # a bare scalar cell crashed) would fork it. ClickHouse's VALUES
            # spelling is the base's, so the whole branch is the delegation.
            source_sql, source_params = self.format_insert_values_source(expr.source)
            parts.append(source_sql)
            all_params.extend(source_params)
        elif isinstance(expr.source, SelectSource):
            s_sql, s_params = expr.source.select_query.to_sql()
            parts.append(s_sql)
            all_params.extend(s_params)

        sql = " ".join(parts)

        if expr.returning:
            # The engine has no RETURNING clause, so formatting one would emit
            # SQL it rejects. Probes answer False for the whole family; this
            # refuses by name instead of producing the invalid statement.
            self.check_feature_support(
                "supports_returning_insert",
                "RETURNING",
                "ClickHouse has no RETURNING clause; read the rows back with a "
                "SELECT (or with FINAL when they must be merged) instead.",
            )
            returning_sql, returning_params = self.format_returning_clause(expr.returning)
            sql += f" {returning_sql}"
            all_params.extend(returning_params)

        return sql, tuple(all_params)

    def format_update_statement(self, expr: "UpdateStatement") -> Tuple[str, tuple]:
        """Format UPDATE with the partition clause after the SET list.

        ClickHouse spells ``UPDATE t SET ... IN PARTITION ... WHERE ...``. The
        shared formatter takes the position as an argument; this override is the
        backend-specific answer to where.

        Args:
            expr: The UpdateStatement to format.

        Returns:
            A ``(sql, params)`` tuple of the statement text and its bind parameters.
        """
        return self._format_update_statement(expr, partition_after_set=True)

# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/partition_selection.py
"""ClickHouse's answers for explicit partition selection.

ClickHouse has no partition clause on SELECT or INSERT: a SELECT is narrowed
with a predicate on the partition key (or ``_partition_id``) and an INSERT is
routed by the row's own value. Lightweight UPDATE/DELETE take ``IN PARTITION``,
placed after the table (DELETE) or after the SET assignments (UPDATE), and they
address one partition by id.
"""

from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.dialect.mixins.partition_selection import (
    PartitionSelectionMixin,
)

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.query_parts.partition_selection import PartitionSelection


class ClickHousePartitionSelectionMixin(PartitionSelectionMixin):

    #: No group-level master gate: every member answers its own question.
    __capability_gate__ = False
    """ClickHouse scopes mutations with ``IN PARTITION ID '...'``."""

    def supports_partition_selection_update(self) -> bool:
        """ClickHouse accepts ``UPDATE t SET ... IN PARTITION ... WHERE ...``."""
        return True

    def supports_partition_selection_delete(self) -> bool:
        """ClickHouse accepts ``DELETE FROM t IN PARTITION ... WHERE ...``."""
        return True

    def validate_partition_selection_names(self, expr) -> bool:
        """One check: exactly one partition id is given.

        ``IN PARTITION`` takes one partition expression, not a list.
        """
        if len(expr.names) != 1:
            raise UnsupportedFeatureError(
                self.name,
                "multiple partitions in IN PARTITION",
                "ClickHouse IN PARTITION addresses exactly one partition id; "
                f"got {len(expr.names)}.",
            )
        return True

    def format_partition_selection(self, expr: "PartitionSelection") -> Tuple[str, tuple]:
        """Format ``IN PARTITION ID '<id>'``.

        Args:
            expr: The selection to format; its names are partition ids.

        Returns:
            A ``(sql, params)`` tuple; the id is an inline literal, so no bind
            parameters are produced.

        Raises:
            UnsupportedFeatureError: The selection uses a key value, a
                subpartition, or more than one id.
        """
        self.validate_partition_selection_for_supported(expr)
        self.validate_partition_selection_subpartition_supported(expr)
        self.validate_partition_selection_names(expr)
        escaped = self.escape_sql_string(expr.names[0])
        return f"IN PARTITION ID '{escaped}'", ()

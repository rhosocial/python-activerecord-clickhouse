# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_table_drop_suggestion.py
"""ClickHouse's partition table-drop suggestion.

ClickHouse has no ``REMOVE PARTITIONING`` verb, so the only way to do away with a
partition declaration is to drop the whole table. The answer is this backend's
DROP TABLE suggestion adapted to the partition operation value.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionOperation,
    PartitionTableDropRequest,
    PartitionTableDropSuggestion,
    SuggestionAnswerStatus,
)

__all__ = ["ClickHousePartitionTableDropSuggestionMixin"]


class ClickHousePartitionTableDropSuggestionMixin:
    """Adapt this backend's DROP TABLE answer to the partition operation value."""

    def suggest_partition_table_drop(
        self, request: PartitionTableDropRequest
    ) -> PartitionTableDropSuggestion:
        answer = self.suggest_drop_table(request)
        refused = answer.status is SuggestionAnswerStatus.REFUSED
        return PartitionTableDropSuggestion(
            status=answer.status,
            state=answer.state,
            operations=answer.statements,
            alternatives=(PartitionOperation.TABLE_DROP,) if refused else (),
            property_reports=answer.property_reports,
        )

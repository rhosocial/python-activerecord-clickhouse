# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_table_alter_suggestion.py
"""ClickHouse's partition table-alter suggestion.

There is no single ``ALTER`` verb to add, remove or reorganise a partition
declaration in ClickHouse, so the mechanism is declined unconditionally
(``False``).
"""

from ....suggestion import (
    PartitionFallback,
    PartitionProperty,
    PartitionRequest,
    PartitionTableAlterSuggestion,
    partition_property_reports,
)
from ._common import ClickHousePartitionSuggestionBase

__all__ = ["ClickHousePartitionTableAlterSuggestionMixin"]


class ClickHousePartitionTableAlterSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Answer that no ALTER verb can add/remove/reorganise partitioning."""

    def suggest_partition_table_alter(
        self, request: PartitionRequest
    ) -> PartitionTableAlterSuggestion:
        """There is no single ALTER verb to add/remove/reorganise partitioning."""
        reasons = {
            PartitionProperty.TABLE: (
                "no ALTER verb can change partitioning; the table must be rebuilt"
            ),
            PartitionProperty.STRATEGY: "ClickHouse has no per-strategy ALTER for partitioning",
        }
        return PartitionTableAlterSuggestion(
            False,
            alternatives=(PartitionFallback.REBUILD,),
            reason=(
                "ClickHouse has no single ALTER verb to add, remove or reorganise "
                "a partition declaration; rebuild the table instead"
            ),
            property_reports=partition_property_reports(request.requested, (), reasons),
        )

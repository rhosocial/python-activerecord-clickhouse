# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_merge_suggestion.py
"""ClickHouse's partition merge suggestion.

ClickHouse has no ``COALESCE`` / ``MERGE PARTITION`` verb, so partitions cannot be
merged. The mechanism is declined unconditionally (``False``).
"""

from ....suggestion import (
    PartitionMergeSuggestion,
    PartitionProperty,
    PartitionRequest,
    partition_property_reports,
)
from ._common import ClickHousePartitionSuggestionBase

__all__ = ["ClickHousePartitionMergeSuggestionMixin"]


class ClickHousePartitionMergeSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Answer that ClickHouse cannot merge partitions."""

    def suggest_partition_merge(self, request: PartitionRequest) -> PartitionMergeSuggestion:
        """ClickHouse has no COALESCE / MERGE PARTITION, so partitions cannot be merged."""
        reasons = {
            PartitionProperty.STRATEGY: (
                "ClickHouse has no COALESCE / MERGE PARTITION verb; "
                "the strategy word is not consulted"
            )
        }
        return PartitionMergeSuggestion(
            False,
            reason="ClickHouse has no COALESCE / MERGE PARTITION verb",
            property_reports=partition_property_reports(request.requested, (), reasons),
        )

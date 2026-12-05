# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_split_suggestion.py
"""ClickHouse's partition split suggestion.

ClickHouse has no ``REORGANIZE PARTITION`` verb, so a partition cannot be split.
The mechanism is declined unconditionally (``False``).
"""

from ....suggestion import (
    PartitionProperty,
    PartitionRequest,
    PartitionSplitSuggestion,
    partition_property_reports,
)
from ._common import ClickHousePartitionSuggestionBase

__all__ = ["ClickHousePartitionSplitSuggestionMixin"]


class ClickHousePartitionSplitSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Answer that ClickHouse cannot split a partition."""

    def suggest_partition_split(self, request: PartitionRequest) -> PartitionSplitSuggestion:
        """ClickHouse has no REORGANIZE PARTITION, so a partition cannot be split."""
        reasons = {
            PartitionProperty.TABLE: (
                "ClickHouse has no SPLIT PARTITION verb; the table cannot be split"
            ),
            PartitionProperty.SOURCE: (
                "ClickHouse has no SPLIT PARTITION verb; no source partition is read"
            ),
            PartitionProperty.TARGET: (
                "ClickHouse has no SPLIT PARTITION verb; no target partition is produced"
            ),
        }
        return PartitionSplitSuggestion(
            False,
            reason="ClickHouse has no REORGANIZE PARTITION / SPLIT PARTITION verb",
            property_reports=partition_property_reports(request.requested, (), reasons),
        )

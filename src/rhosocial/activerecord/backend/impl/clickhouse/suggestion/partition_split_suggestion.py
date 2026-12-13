# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_split_suggestion.py
"""ClickHouse's partition split suggestion.

ClickHouse has no ``REORGANIZE PARTITION`` verb, so a partition cannot be split
by DDL; rebuilding the table with the desired layout is the alternative.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionOperation,
    PartitionProperty,
    PartitionSplitRequest,
    PartitionSplitSuggestion,
)
from ._common import ClickHousePartitionSuggestionBase, _refused

__all__ = ["ClickHousePartitionSplitSuggestionMixin"]


class ClickHousePartitionSplitSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Answer that ClickHouse cannot split a partition."""

    def suggest_partition_split(self, request: PartitionSplitRequest) -> PartitionSplitSuggestion:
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
        return _refused(
            request,
            PartitionSplitSuggestion,
            alternatives=(PartitionOperation.BUILD,),
            reasons=reasons,
        )

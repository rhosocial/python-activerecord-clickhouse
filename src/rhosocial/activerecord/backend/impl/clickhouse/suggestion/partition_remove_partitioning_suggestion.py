# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_remove_partitioning_suggestion.py
"""ClickHouse's partition remove-partitioning suggestion.

There is no single ``ALTER`` verb to add, remove or reorganise a partition
declaration in ClickHouse, so the in-place removal is refused and the table
rebuild is named as the alternative.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionOperation,
    PartitionProperty,
    PartitionRemovePartitioningRequest,
    PartitionRemovePartitioningSuggestion,
)
from ._common import ClickHousePartitionSuggestionBase, _refused

__all__ = ["ClickHousePartitionRemovePartitioningSuggestionMixin"]


class ClickHousePartitionRemovePartitioningSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Answer that no ALTER verb can add/remove/reorganise partitioning."""

    def suggest_partition_remove_partitioning(
        self, request: PartitionRemovePartitioningRequest
    ) -> PartitionRemovePartitioningSuggestion:
        reasons = {
            PartitionProperty.TABLE: (
                "no ALTER verb can change partitioning; the table must be rebuilt"
            ),
            PartitionProperty.STRATEGY: (
                "ClickHouse has no per-strategy ALTER for partitioning"
            ),
        }
        return _refused(
            request,
            PartitionRemovePartitioningSuggestion,
            alternatives=(PartitionOperation.REBUILD,),
            reasons=reasons,
        )

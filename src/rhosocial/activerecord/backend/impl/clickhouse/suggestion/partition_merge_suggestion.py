# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_merge_suggestion.py
"""ClickHouse's partition merge suggestion.

ClickHouse has no ``COALESCE`` / ``MERGE PARTITION`` verb, so partitions cannot
be merged by DDL; rebuilding the table with the desired layout is the
alternative.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionMergeSuggestion,
    PartitionOperation,
    PartitionProperty,
    PartitionRequest,
)
from ._common import ClickHousePartitionSuggestionBase, _refused

__all__ = ["ClickHousePartitionMergeSuggestionMixin"]


class ClickHousePartitionMergeSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Answer that ClickHouse cannot merge partitions."""

    def suggest_partition_merge(self, request: PartitionRequest) -> PartitionMergeSuggestion:
        reasons = {
            PartitionProperty.STRATEGY: (
                "ClickHouse has no COALESCE / MERGE PARTITION verb; "
                "the strategy word is not consulted"
            )
        }
        return _refused(
            request,
            PartitionMergeSuggestion,
            alternatives=(PartitionOperation.BUILD,),
            reasons=reasons,
        )

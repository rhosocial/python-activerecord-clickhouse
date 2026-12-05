# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_add_suggestion.py
"""ClickHouse's partition add suggestion.

A partition comes into existence with its first row; there is no ``ADD
PARTITION`` verb. This lifecycle point is a genuine no-op, so the answer is
``None`` (no action) unconditionally.
"""

from ....suggestion import (
    PartitionAddSuggestion,
    PartitionProperty,
    PartitionRequest,
    partition_property_reports,
)
from ._common import ClickHousePartitionSuggestionBase

__all__ = ["ClickHousePartitionAddSuggestionMixin"]


class ClickHousePartitionAddSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Answer that a partition appears with its first row (no ADD verb)."""

    def suggest_partition_add(self, request: PartitionRequest) -> PartitionAddSuggestion:
        """A partition appears with its first row; there is no ADD PARTITION."""
        honoured = []
        reasons = {}
        if request.strategy is not None:
            honoured.append(PartitionProperty.STRATEGY)
        else:
            reasons[PartitionProperty.STRATEGY] = "no partition strategy was supplied"
        if self._suggestion_table_name(request) is not None:
            honoured.append(PartitionProperty.TABLE)
        else:
            reasons[PartitionProperty.TABLE] = "no table is named in the plan"
        return PartitionAddSuggestion(
            None,
            reason=(
                "ClickHouse has no ADD PARTITION verb; a partition appears "
                "with the first row inserted for it"
            ),
            property_reports=partition_property_reports(request.requested, honoured, reasons),
        )

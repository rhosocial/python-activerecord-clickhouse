# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_add_suggestion.py
"""ClickHouse's partition add suggestion.

A partition comes into existence with its first row; there is no ``ADD
PARTITION`` verb. This lifecycle point is a genuine no-op: the answer is
``absent`` and satisfied, and the property reports say why nothing is emitted.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionAddRequest,
    PartitionAddSuggestion,
    PartitionProperty,
)
from ._common import ClickHousePartitionSuggestionBase, _no_action

__all__ = ["ClickHousePartitionAddSuggestionMixin"]


class ClickHousePartitionAddSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Answer that a partition appears with its first row (no ADD verb)."""

    def suggest_partition_add(self, request: PartitionAddRequest) -> PartitionAddSuggestion:
        honoured = []
        reasons = {
            PartitionProperty.DEFINITIONS: (
                "ClickHouse has no ADD PARTITION verb; a partition appears "
                "with the first row inserted for it"
            ),
            PartitionProperty.SOURCE: (
                "there is no add statement to read a source partition"
            ),
            PartitionProperty.SUBPARTITION: (
                "ClickHouse does not declare subpartitions"
            ),
        }
        if request.strategy is not None:
            honoured.append(PartitionProperty.STRATEGY)
        if self._suggestion_table_name(request) is not None:
            honoured.append(PartitionProperty.TABLE)
        else:
            reasons[PartitionProperty.TABLE] = "no table is named in the plan"
        return _no_action(request, PartitionAddSuggestion, honoured=honoured, reasons=reasons)

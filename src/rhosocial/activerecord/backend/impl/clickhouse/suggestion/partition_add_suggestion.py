# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_add_suggestion.py
"""ClickHouse's partition add suggestion.

A partition comes into existence with its first row; there is no ``ADD
PARTITION`` verb. This lifecycle point is a genuine no-op, so the answer is
``None`` (no action) unconditionally.
"""

from typing import TYPE_CHECKING

from ....suggestion import PartitionAddSuggestion, partition_property_reports
from ._common import ClickHousePartitionSuggestionBase

if TYPE_CHECKING:  # pragma: no cover
    from ....expression.statements import PartitionByClause

__all__ = ["ClickHousePartitionAddSuggestionMixin"]


class ClickHousePartitionAddSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Answer that a partition appears with its first row (no ADD verb)."""

    def suggest_partition_add(
        self, strategy: "PartitionByClause", plan: object
    ) -> PartitionAddSuggestion:
        """A partition appears with its first row; there is no ADD PARTITION."""
        requested = ("strategy", "table")
        honoured = []
        reasons = {}
        if strategy is not None:
            honoured.append("strategy")
        else:
            reasons["strategy"] = "no partition strategy was supplied"
        if self._suggestion_table_name(plan) is not None:
            honoured.append("table")
        else:
            reasons["table"] = "no table is named in the plan"
        return PartitionAddSuggestion(
            None,
            reason=(
                "ClickHouse has no ADD PARTITION verb; a partition appears "
                "with the first row inserted for it"
            ),
            property_reports=partition_property_reports(requested, honoured, reasons),
        )

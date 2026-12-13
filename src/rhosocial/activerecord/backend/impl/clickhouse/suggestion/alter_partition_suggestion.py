# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/alter_partition_suggestion.py
"""ClickHouse's ALTER partition suggestion.

The partition family answers the individual partition operations, but this
backend models no ALTER TABLE partition expression: the partition declaration
is carried inline by CREATE TABLE.  The operation is therefore refused with
the migration route, whether or not the dialect understands partitioning.
"""

from __future__ import annotations

from ....suggestion import (
    AlterPartitionRequest,
    AlterPartitionSuggestion,
    ChangePointFallback,
)
from ._alter_common import ClickHouseAlterSuggestionBase

__all__ = ["ClickHouseAlterPartitionSuggestionMixin"]


class ClickHouseAlterPartitionSuggestionMixin(ClickHouseAlterSuggestionBase):
    """Refuse an ALTER of the table's partition declaration."""

    def suggest_alter_partition(self, request: AlterPartitionRequest) -> AlterPartitionSuggestion:
        if self._alter_table(request) is None:
            return self._alter_table_refusal(request, AlterPartitionSuggestion)
        if request.change is None:
            return self._alter_refused(
                request,
                AlterPartitionSuggestion,
                reason="ALTER PARTITION needs a partition change request",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if not self.supports_table_partitioning():
            return self._alter_refused(
                request,
                AlterPartitionSuggestion,
                reason="this ClickHouse dialect has no table partitioning",
            )
        return self._alter_refused(
            request,
            AlterPartitionSuggestion,
            reason=(
                "ClickHouse partition changes have no modelled ALTER expression "
                "payload; ask the partition suggestion family instead"
            ),
        )

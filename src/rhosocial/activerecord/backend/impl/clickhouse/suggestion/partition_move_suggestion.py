# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_move_suggestion.py
"""ClickHouse's partition move suggestion.

``ALTER TABLE ... MOVE PARTITION ID '<id>' TO {DISK|VOLUME|TABLE} <target>``
moves a partition between storage devices, or into another table. The request
carries the target name in ``destination`` and its kind in ``destination_kind``;
a missing kind means ``DISK``, the clause ClickHouse documents first.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionMoveRequest,
    PartitionMoveSuggestion,
    PartitionMoveTarget,
    PartitionProperty,
)
from ..expression import ClickHouseMovePartitionStatement
from ._common import ClickHousePartitionSuggestionBase, _refused, _valued

__all__ = ["ClickHousePartitionMoveSuggestionMixin"]

#: The destination kinds ClickHouse spells.
_DESTINATIONS = frozenset(
    {PartitionMoveTarget.DISK, PartitionMoveTarget.VOLUME, PartitionMoveTarget.TABLE}
)


class ClickHousePartitionMoveSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Suggest ``ALTER TABLE ... MOVE PARTITION ID ... TO ...``."""

    def suggest_partition_move(self, request: PartitionMoveRequest) -> PartitionMoveSuggestion:
        table = self._suggestion_table_name(request)
        partition_id = request.names[0] if len(request.names) == 1 else None
        kind = request.destination_kind or PartitionMoveTarget.DISK
        destination = request.destination
        usable = (
            bool(table)
            and isinstance(partition_id, str)
            and bool(partition_id.strip())
            and kind in _DESTINATIONS
            and isinstance(destination, str)
            and bool(destination.strip())
        )
        honoured = (
            [
                PartitionProperty.TABLE,
                PartitionProperty.NAMES,
                PartitionProperty.DESTINATION,
                PartitionProperty.DESTINATION_KIND,
            ]
            if usable
            else []
        )
        reasons = {}
        if not table:
            reasons[PartitionProperty.TABLE] = "no table is named in the plan"
        if partition_id is None:
            reasons[PartitionProperty.NAMES] = (
                "no partition id is supplied; ClickHouse addresses partitions "
                "by server-assigned id"
            )
        if kind not in _DESTINATIONS:
            reasons[PartitionProperty.DESTINATION_KIND] = (
                "ClickHouse moves partitions to DISK, VOLUME or TABLE only"
            )
        if not isinstance(destination, str) or not destination.strip():
            reasons[PartitionProperty.DESTINATION] = "no destination was supplied"
        if not usable:
            return _refused(request, PartitionMoveSuggestion, reasons=reasons)
        operation = ClickHouseMovePartitionStatement(
            self,
            table,
            partition_id,
            kind.value.upper(),
            destination,
        )
        return _valued(
            request,
            PartitionMoveSuggestion,
            (operation,),
            honoured=honoured,
            reasons=reasons,
        )

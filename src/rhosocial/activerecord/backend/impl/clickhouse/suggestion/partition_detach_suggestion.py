# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_detach_suggestion.py
"""ClickHouse's partition detach suggestion.

``ALTER TABLE ... DETACH PARTITION ID '<id>'`` moves a partition aside without
deleting its data; the server forgets it until it is attached again.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionDetachRequest,
    PartitionDetachSuggestion,
    PartitionProperty,
)
from ..expression import ClickHouseDetachPartitionStatement
from ._common import ClickHousePartitionSuggestionBase, _refused, _valued

__all__ = ["ClickHousePartitionDetachSuggestionMixin"]


class ClickHousePartitionDetachSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Suggest ``ALTER TABLE ... DETACH PARTITION ID``."""

    def suggest_partition_detach(
        self, request: PartitionDetachRequest
    ) -> PartitionDetachSuggestion:
        table = self._suggestion_table_name(request)
        partition_id = request.names[0] if len(request.names) == 1 else None
        usable = bool(table) and isinstance(partition_id, str) and bool(partition_id.strip())
        honoured = [PartitionProperty.TABLE, PartitionProperty.NAMES] if usable else []
        reasons = {}
        if not table:
            reasons[PartitionProperty.TABLE] = "no table is named in the plan"
        elif not usable:
            reasons[PartitionProperty.TABLE] = (
                "the table is not targeted; no usable partition id was supplied"
            )
        if partition_id is None:
            reasons[PartitionProperty.NAMES] = (
                "no partition id is supplied; ClickHouse addresses partitions "
                "by server-assigned id"
            )
        elif not usable:
            reasons[PartitionProperty.NAMES] = (
                "partition identifiers must be non-empty strings"
            )
        if not usable:
            return _refused(request, PartitionDetachSuggestion, reasons=reasons)
        return _valued(
            request,
            PartitionDetachSuggestion,
            (ClickHouseDetachPartitionStatement(self, table, partition_id),),
            honoured=honoured,
            reasons=reasons,
        )

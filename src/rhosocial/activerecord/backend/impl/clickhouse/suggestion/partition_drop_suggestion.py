# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_drop_suggestion.py
"""ClickHouse's partition drop suggestion.

ClickHouse drops a partition by its server-assigned id via ``ALTER TABLE ...
DROP PARTITION ID '<id>'``. When the plan names a table and carries a partition
id the answer is a real ``ClickHouseDropPartitionStatement``; otherwise it is
refused with the corrected request as the alternative. Never SQL text.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionDropRequest,
    PartitionDropSuggestion,
    PartitionProperty,
)
from ..expression import ClickHouseDropPartitionStatement
from ._common import ClickHousePartitionSuggestionBase, _refused, _valued

__all__ = ["ClickHousePartitionDropSuggestionMixin"]


class ClickHousePartitionDropSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Suggest ``ALTER TABLE ... DROP PARTITION ID '<id>'``."""

    def suggest_partition_drop(self, request: PartitionDropRequest) -> PartitionDropSuggestion:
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
            return _refused(request, PartitionDropSuggestion, reasons=reasons)
        return _valued(
            request,
            PartitionDropSuggestion,
            (ClickHouseDropPartitionStatement(self, table, partition_id),),
            honoured=honoured,
            reasons=reasons,
        )

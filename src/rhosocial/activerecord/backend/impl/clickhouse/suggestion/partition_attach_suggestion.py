# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_attach_suggestion.py
"""ClickHouse's partition attach suggestion.

``ALTER TABLE ... ATTACH PARTITION ID '<id>'`` reads a detached partition back
from the table's ``detached/`` directory; it is the inverse of detach.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionAttachRequest,
    PartitionAttachSuggestion,
    PartitionProperty,
)
from ..expression import ClickHouseAttachPartitionStatement
from ._common import ClickHousePartitionSuggestionBase, _refused, _valued

__all__ = ["ClickHousePartitionAttachSuggestionMixin"]


class ClickHousePartitionAttachSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Suggest ``ALTER TABLE ... ATTACH PARTITION ID``."""

    def suggest_partition_attach(
        self, request: PartitionAttachRequest
    ) -> PartitionAttachSuggestion:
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
            return _refused(request, PartitionAttachSuggestion, reasons=reasons)
        return _valued(
            request,
            PartitionAttachSuggestion,
            (ClickHouseAttachPartitionStatement(self, table, partition_id),),
            honoured=honoured,
            reasons=reasons,
        )

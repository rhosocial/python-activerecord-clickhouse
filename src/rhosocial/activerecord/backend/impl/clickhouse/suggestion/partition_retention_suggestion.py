# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_retention_suggestion.py
"""ClickHouse's partition retention suggestion.

Retire an explicit set of partition ids, one ``DROP PARTITION ID`` each.

ClickHouse has no cutoff-based retention semantics and the suggestion layer
never reads live state, so with no explicit id list there is nothing to do
(``absent`` and satisfied). An id list without a table is refused; a malformed
list is declined rather than turned into SQL text.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionProperty,
    PartitionRetentionRequest,
    PartitionRetentionSuggestion,
)
from ..expression import ClickHouseDropPartitionStatement
from ._common import ClickHousePartitionSuggestionBase, _no_action, _refused, _valued

__all__ = ["ClickHousePartitionRetentionSuggestionMixin"]


class ClickHousePartitionRetentionSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Retire an explicit set of partition ids, one ``DROP PARTITION ID`` each."""

    def suggest_partition_retention(
        self, request: PartitionRetentionRequest
    ) -> PartitionRetentionSuggestion:
        ids = request.definitions
        table = self._suggestion_table_name(request)
        if isinstance(ids, str):
            normalized = [ids]
        elif isinstance(ids, (list, tuple)):
            normalized = list(ids)
        else:
            normalized = None
        valid_ids = (
            normalized is not None
            and bool(normalized)
            and all(isinstance(pid, str) and bool(pid.strip()) for pid in normalized)
        )
        reasons = {
            PartitionProperty.STRATEGY: (
                "ClickHouse has no cutoff-based retention; the strategy word is not consulted"
            ),
            PartitionProperty.CUTOFF: (
                "the suggestion layer never reads live state; supply explicit partition_ids"
            ),
        }
        honoured = (
            [PartitionProperty.TABLE, PartitionProperty.DEFINITIONS]
            if (table and valid_ids)
            else []
        )
        if not table:
            reasons[PartitionProperty.TABLE] = "no table is named in the plan"
        elif not valid_ids:
            reasons[PartitionProperty.TABLE] = (
                "the table is not targeted; no usable partition id list was supplied"
            )
        if not valid_ids:
            reasons[PartitionProperty.DEFINITIONS] = (
                "no explicit partition id list was supplied"
            )
        if not ids:
            return _no_action(
                request, PartitionRetentionSuggestion, honoured=honoured, reasons=reasons
            )
        if not table:
            return _refused(request, PartitionRetentionSuggestion, reasons=reasons)
        if normalized is None or not normalized:
            reasons[PartitionProperty.DEFINITIONS] = (
                "the explicit partition id list is empty or malformed"
            )
            return _refused(request, PartitionRetentionSuggestion, reasons=reasons)
        if not all(isinstance(pid, str) and pid.strip() for pid in normalized):
            reasons[PartitionProperty.DEFINITIONS] = (
                "partition identifiers must be non-empty strings"
            )
            return _refused(request, PartitionRetentionSuggestion, reasons=reasons)
        drops = tuple(ClickHouseDropPartitionStatement(self, table, pid) for pid in normalized)
        return _valued(
            request,
            PartitionRetentionSuggestion,
            drops,
            honoured=honoured,
            reasons=reasons,
        )

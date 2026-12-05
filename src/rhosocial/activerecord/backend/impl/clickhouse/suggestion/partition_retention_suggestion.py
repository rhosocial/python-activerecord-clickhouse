# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_retention_suggestion.py
"""ClickHouse's partition retention suggestion.

Retire an explicit set of partition ids, one ``DROP PARTITION ID`` each.

ClickHouse has no cutoff-based retention semantics and the suggestion layer
never reads live state, so with no explicit id list there is no action to
suggest (``None``). An id list without a table is answered ``False``; a
malformed list is declined rather than turned into SQL text.
"""

from ....suggestion import (
    PartitionFallback,
    PartitionProperty,
    PartitionRequest,
    PartitionRetentionSuggestion,
    partition_property_reports,
)
from ..expression import ClickHouseDropPartitionStatement
from ._common import ClickHousePartitionSuggestionBase

__all__ = ["ClickHousePartitionRetentionSuggestionMixin"]


class ClickHousePartitionRetentionSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Retire an explicit set of partition ids, one ``DROP PARTITION ID`` each."""

    def suggest_partition_retention(
        self, request: PartitionRequest
    ) -> PartitionRetentionSuggestion:
        """Retire an explicit set of partition ids, one ``DROP PARTITION ID`` each.

        ClickHouse has no cutoff-based retention semantics and the suggestion
        layer never reads live state, so with no explicit id list there is no
        action to suggest (``None``). An id list without a table is answered
        ``False``; a malformed list is declined rather than turned into SQL text.
        """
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
        honoured = [PartitionProperty.TABLE] if (table and valid_ids) else []
        if not table:
            reasons[PartitionProperty.TABLE] = "no table is named in the plan"
        elif not valid_ids:
            reasons[PartitionProperty.TABLE] = (
                "the table is not targeted; no usable partition id list was supplied"
            )
        property_reports = partition_property_reports(request.requested, honoured, reasons)
        if not ids:
            return PartitionRetentionSuggestion(
                None,
                reason=(
                    "ClickHouse has no cutoff-based retention and the plan names "
                    "no explicit partition ids"
                ),
                alternatives=(PartitionFallback.TTL,),
                property_reports=property_reports,
            )
        if not table:
            return PartitionRetentionSuggestion(
                False,
                reason="an explicit id list needs a table to drop partitions from",
                property_reports=property_reports,
            )
        if normalized is None or not normalized:
            return PartitionRetentionSuggestion(
                False,
                reason="the explicit partition id list is empty or malformed",
                property_reports=property_reports,
            )
        if not all(isinstance(pid, str) and pid.strip() for pid in normalized):
            return PartitionRetentionSuggestion(
                False,
                reason="partition identifiers must be non-empty strings",
                property_reports=property_reports,
            )
        drops = tuple(ClickHouseDropPartitionStatement(self, table, pid) for pid in normalized)
        return PartitionRetentionSuggestion(drops, property_reports=property_reports)

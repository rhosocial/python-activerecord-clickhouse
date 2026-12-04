# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_retention_suggestion.py
"""ClickHouse's partition retention suggestion.

Retire an explicit set of partition ids, one ``DROP PARTITION ID`` each.

ClickHouse has no cutoff-based retention semantics and the suggestion layer
never reads live state, so with no explicit id list there is no action to
suggest (``None``). An id list without a table is answered ``False``; a
malformed list is declined rather than turned into SQL text.
"""

from typing import TYPE_CHECKING

from ....suggestion import PartitionRetentionSuggestion, partition_property_reports
from ..expression import ClickHouseDropPartitionStatement
from ._common import ClickHousePartitionSuggestionBase, _get

if TYPE_CHECKING:  # pragma: no cover
    from ....expression.statements import PartitionByClause

__all__ = ["ClickHousePartitionRetentionSuggestionMixin"]


class ClickHousePartitionRetentionSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Retire an explicit set of partition ids, one ``DROP PARTITION ID`` each."""

    def suggest_partition_retention(
        self, strategy: "PartitionByClause", plan: object
    ) -> PartitionRetentionSuggestion:
        """Retire an explicit set of partition ids, one ``DROP PARTITION ID`` each.

        ClickHouse has no cutoff-based retention semantics and the suggestion
        layer never reads live state, so with no explicit id list there is no
        action to suggest (``None``). An id list without a table is answered
        ``False``; a malformed list is declined rather than turned into SQL text.
        """
        ids = _get(plan, "partition_ids")
        table = self._suggestion_table_name(plan)
        requested = ("strategy", "cutoff", "table")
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
            "strategy": (
                "ClickHouse has no cutoff-based retention; the strategy word is not consulted"
            ),
            "cutoff": (
                "the suggestion layer never reads live state; supply explicit partition_ids"
            ),
        }
        honoured = ["table"] if (table and valid_ids) else []
        if not table:
            reasons["table"] = "no table is named in the plan"
        elif not valid_ids:
            reasons["table"] = "the table is not targeted; no usable partition id list was supplied"
        property_reports = partition_property_reports(requested, honoured, reasons)
        if ids is None:
            return PartitionRetentionSuggestion(
                None,
                reason=(
                    "ClickHouse has no cutoff-based retention and the plan names "
                    "no explicit partition ids"
                ),
                alternatives=("TTL",),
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

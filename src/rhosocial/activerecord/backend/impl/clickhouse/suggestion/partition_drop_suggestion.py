# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_drop_suggestion.py
"""ClickHouse's partition drop suggestion.

ClickHouse drops a partition by its server-assigned id via ``ALTER TABLE ...
DROP PARTITION ID '<id>'``. When the plan names a table and carries a partition
id the answer is a real ``ClickHouseDropPartitionStatement``; otherwise it is
declined (``False``). Never SQL text.
"""

from ....suggestion import (
    PartitionDropSuggestion,
    PartitionProperty,
    PartitionRequest,
    partition_property_reports,
)
from ..expression import ClickHouseDropPartitionStatement
from ._common import ClickHousePartitionSuggestionBase

__all__ = ["ClickHousePartitionDropSuggestionMixin"]


class ClickHousePartitionDropSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Suggest ``ALTER TABLE ... DROP PARTITION ID '<id>'``."""

    def suggest_partition_drop(self, request: PartitionRequest) -> PartitionDropSuggestion:
        """Suggest ``ALTER TABLE ... DROP PARTITION ID '<id>'``."""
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
            reasons[PartitionProperty.NAMES] = "partition identifiers must be non-empty strings"
        property_reports = partition_property_reports(request.requested, honoured, reasons)
        if not usable:
            return PartitionDropSuggestion(
                False,
                reason="ClickHouse drops partitions by table name and partition id",
                property_reports=property_reports,
            )
        return PartitionDropSuggestion(
            (ClickHouseDropPartitionStatement(self, table, partition_id),),
            property_reports=property_reports,
        )

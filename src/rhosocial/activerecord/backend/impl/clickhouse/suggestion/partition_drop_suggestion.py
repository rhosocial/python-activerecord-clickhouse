# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_drop_suggestion.py
"""ClickHouse's partition drop suggestion.

ClickHouse drops a partition by its server-assigned id via ``ALTER TABLE ...
DROP PARTITION ID '<id>'``. When the plan names a table and carries a partition
id the answer is a real ``ClickHouseDropPartitionStatement``; otherwise it is
declined (``False``). Never SQL text.
"""

from typing import TYPE_CHECKING

from ....suggestion import PartitionDropSuggestion, partition_property_reports
from ..expression import ClickHouseDropPartitionStatement
from ._common import ClickHousePartitionSuggestionBase, _get

if TYPE_CHECKING:  # pragma: no cover
    from ....expression.statements import PartitionByClause

__all__ = ["ClickHousePartitionDropSuggestionMixin"]


class ClickHousePartitionDropSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Suggest ``ALTER TABLE ... DROP PARTITION ID '<id>'``."""

    def suggest_partition_drop(
        self, strategy: "PartitionByClause", plan: object
    ) -> PartitionDropSuggestion:
        """Suggest ``ALTER TABLE ... DROP PARTITION ID '<id>'``."""
        table = self._suggestion_table_name(plan)
        partition_id = _get(plan, "partition_id")
        if partition_id is None:
            partition_id = _get(plan, "partition")
        usable = bool(table) and isinstance(partition_id, str) and bool(partition_id.strip())
        requested = ("table", "names")
        honoured = ["table", "names"] if usable else []
        reasons = {}
        if not table:
            reasons["table"] = "no table is named in the plan"
        elif not usable:
            reasons["table"] = "the table is not targeted; no usable partition id was supplied"
        if partition_id is None:
            reasons["names"] = (
                "no partition id is supplied; ClickHouse addresses partitions "
                "by server-assigned id"
            )
        elif not usable:
            reasons["names"] = "partition identifiers must be non-empty strings"
        property_reports = partition_property_reports(requested, honoured, reasons)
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

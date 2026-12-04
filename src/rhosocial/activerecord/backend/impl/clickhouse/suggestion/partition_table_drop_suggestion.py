# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_table_drop_suggestion.py
"""ClickHouse's partition table-drop suggestion.

ClickHouse has no ``REMOVE PARTITIONING`` verb, so the only way to do away with a
partition declaration is to drop the whole table. When the plan names a table
the answer is a real ``DropTableStatement``; otherwise it is declined
(``False``).
"""

from ....expression import DropTableStatement
from ....suggestion import (
    PartitionRequest,
    PartitionTableDropSuggestion,
    partition_property_reports,
)
from ._common import ClickHousePartitionSuggestionBase

__all__ = ["ClickHousePartitionTableDropSuggestionMixin"]


class ClickHousePartitionTableDropSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Suggest dropping the whole table (ClickHouse has no REMOVE PARTITIONING)."""

    def suggest_partition_table_drop(
        self, request: PartitionRequest
    ) -> PartitionTableDropSuggestion:
        """Suggest dropping the whole table (ClickHouse has no REMOVE PARTITIONING)."""
        table = self._suggestion_table(request)
        honoured = ["table"] if table is not None else []
        reasons = {"table": "no table is named in the plan"}
        property_reports = partition_property_reports(request.requested, honoured, reasons)
        if table is None:
            return PartitionTableDropSuggestion(
                False,
                reason=(
                    "ClickHouse has no REMOVE PARTITIONING verb; dropping the "
                    "declaration needs the whole table"
                ),
                property_reports=property_reports,
            )
        return PartitionTableDropSuggestion(
            (DropTableStatement(self, table),),
            property_reports=property_reports,
        )

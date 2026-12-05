# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_build_suggestion.py
"""ClickHouse's partition build suggestion.

A partition is declared inline on ``CREATE TABLE`` as a ``PARTITION BY <expr>``
storage clause. When the plan carries real ``BaseExpression`` nodes the answer
is a ``ClickHouseTableStorageOption``; otherwise the mechanism is declined
(``False``). Never SQL text.
"""

from ....suggestion import (
    PartitionBuildSuggestion,
    PartitionProperty,
    PartitionRequest,
    partition_property_reports,
)
from ..expression import ClickHouseStorageOptionKind, ClickHouseTableStorageOption
from ._common import ClickHousePartitionSuggestionBase

__all__ = ["ClickHousePartitionBuildSuggestionMixin"]


class ClickHousePartitionBuildSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Suggest the inline ``PARTITION BY <expr>`` storage clause for CREATE TABLE."""

    def suggest_partition_build(self, request: PartitionRequest) -> PartitionBuildSuggestion:
        """Suggest the inline ``PARTITION BY <expr>`` storage clause for CREATE TABLE."""
        expressions = self._suggestion_expressions(request)
        honoured = []
        reasons = {}
        if request.strategy is not None:
            honoured.append(PartitionProperty.STRATEGY)
        else:
            reasons[PartitionProperty.STRATEGY] = "no partition strategy was supplied"
        if expressions is not None:
            honoured.append(PartitionProperty.KEYS)
        else:
            reasons[PartitionProperty.KEYS] = "the plan carries no partition-key expression nodes"
        reasons[PartitionProperty.DEFINITIONS] = (
            "ClickHouse declares partitioning inline by expression; "
            "boundary definitions are not consumed"
        )
        property_reports = partition_property_reports(request.requested, honoured, reasons)
        if not expressions:
            return PartitionBuildSuggestion(
                False,
                reason="the plan carries no usable PARTITION BY expression nodes",
                property_reports=property_reports,
            )
        clause = ClickHouseTableStorageOption(
            self,
            ClickHouseStorageOptionKind.PARTITION_BY,
            value=expressions,
        )
        return PartitionBuildSuggestion((clause,), property_reports=property_reports)

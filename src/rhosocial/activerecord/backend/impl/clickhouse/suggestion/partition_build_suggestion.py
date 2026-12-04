# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_build_suggestion.py
"""ClickHouse's partition build suggestion.

A partition is declared inline on ``CREATE TABLE`` as a ``PARTITION BY <expr>``
storage clause. When the plan carries real ``BaseExpression`` nodes the answer
is a ``ClickHouseTableStorageOption``; otherwise the mechanism is declined
(``False``). Never SQL text.
"""

from typing import TYPE_CHECKING

from ....suggestion import PartitionBuildSuggestion, partition_property_reports
from ..expression import ClickHouseStorageOptionKind, ClickHouseTableStorageOption
from ._common import ClickHousePartitionSuggestionBase

if TYPE_CHECKING:  # pragma: no cover
    from ....expression.statements import PartitionByClause

__all__ = ["ClickHousePartitionBuildSuggestionMixin"]


class ClickHousePartitionBuildSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Suggest the inline ``PARTITION BY <expr>`` storage clause for CREATE TABLE."""

    def suggest_partition_build(
        self, strategy: "PartitionByClause", plan: object
    ) -> PartitionBuildSuggestion:
        """Suggest the inline ``PARTITION BY <expr>`` storage clause for CREATE TABLE."""
        expressions = self._suggestion_expressions(plan)
        requested = ("strategy", "keys", "definitions")
        honoured = []
        reasons = {}
        if strategy is not None:
            honoured.append("strategy")
        else:
            reasons["strategy"] = "no partition strategy was supplied"
        if expressions is not None:
            honoured.append("keys")
        else:
            reasons["keys"] = "the plan carries no partition-key expression nodes"
        reasons["definitions"] = (
            "ClickHouse declares partitioning inline by expression; "
            "boundary definitions are not consumed"
        )
        property_reports = partition_property_reports(requested, honoured, reasons)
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

# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/partition_build_suggestion.py
"""ClickHouse's partition build suggestion.

A partition is declared inline on ``CREATE TABLE`` as a ``PARTITION BY <expr>``
storage clause. When the request carries real ``BaseExpression`` nodes the
answer is a ``ClickHouseTableStorageOption``; otherwise the mechanism is
refused with the operation that can still serve the intent.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionBuildRequest,
    PartitionBuildSuggestion,
    PartitionOperation,
    PartitionProperty,
)
from ..expression import ClickHouseStorageOptionKind, ClickHouseTableStorageOption
from ._common import ClickHousePartitionSuggestionBase, _refused, _valued

__all__ = ["ClickHousePartitionBuildSuggestionMixin"]


class ClickHousePartitionBuildSuggestionMixin(ClickHousePartitionSuggestionBase):
    """Suggest the inline ``PARTITION BY <expr>`` storage clause for CREATE TABLE."""

    def suggest_partition_build(
        self, request: PartitionBuildRequest
    ) -> PartitionBuildSuggestion:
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
            reasons[PartitionProperty.KEYS] = (
                "the plan carries no partition-key expression nodes"
            )
        reasons[PartitionProperty.DEFINITIONS] = (
            "ClickHouse declares partitioning inline by expression; "
            "boundary definitions are not consumed"
        )
        if not expressions:
            return _refused(
                request,
                PartitionBuildSuggestion,
                alternatives=(PartitionOperation.ADD,),
                honoured=honoured,
                reasons=reasons,
            )
        clause = ClickHouseTableStorageOption(
            self,
            ClickHouseStorageOptionKind.PARTITION_BY,
            value=expressions,
        )
        return _valued(
            request,
            PartitionBuildSuggestion,
            (clause,),
            honoured=honoured,
            reasons=reasons,
        )

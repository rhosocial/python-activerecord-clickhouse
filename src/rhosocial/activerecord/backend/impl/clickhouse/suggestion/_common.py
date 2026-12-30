# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/_common.py
"""Shared helpers and the common base for ClickHouse's partition suggestions.

Each partition-operation suggestion mixin reads the typed request's own fields
and turns them into real expression nodes. The helpers that create a ``Table``
or a ``PARTITION BY`` expression tuple are used by more than one mixin, so they
live here on a single base class that every mixin inherits.
"""

from __future__ import annotations

from typing import Any, Optional, Tuple

from ....expression.bases.bases import BaseExpression
from ....expression.objects import Table
from ....suggestion import (
    PartitionBuildRequest,
    PartitionOperation,
    PartitionRequestBase,
    SuggestionAnswerStatus,
    SuggestionValueState,
    partition_property_reports,
)

__all__ = [
    "ClickHousePartitionSuggestionBase",
    "_no_action",
    "_refused",
    "_valued",
]


def _valued(
    request: PartitionRequestBase,
    suggestion_class: Any,
    operations: Any,
    honoured: Any = (),
    reasons: Any = None,
) -> Any:
    """Create one operation's satisfied, valued answer."""
    return suggestion_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.VALUED,
        operations=tuple(operations),
        property_reports=partition_property_reports(request.requested, honoured, reasons),
    )


def _no_action(
    request: PartitionRequestBase,
    suggestion_class: Any,
    honoured: Any = (),
    reasons: Any = None,
) -> Any:
    """Create a satisfied answer for which no statement is necessary."""
    return suggestion_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.ABSENT,
        property_reports=partition_property_reports(request.requested, honoured, reasons),
    )


def _refused(
    request: PartitionRequestBase,
    suggestion_class: Any,
    alternatives: Any = None,
    honoured: Any = (),
    reasons: Any = None,
) -> Any:
    """Create an absent refusal whose alternatives are partition operations.

    Omitting ``alternatives`` means "ask for this operation again with the
    missing or corrected input". A mixin passes an explicit tuple when
    ClickHouse has a different operation to offer for the same intent.
    """
    if alternatives is None:
        alternatives = (request.operation,)
    report_reasons = {
        name: "ClickHouse cannot honour this property for the requested operation"
        for name in request.requested
    }
    report_reasons.update(reasons or {})
    return suggestion_class(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        alternatives=tuple(PartitionOperation(item) for item in alternatives),
        property_reports=partition_property_reports(request.requested, honoured, report_reasons),
    )


class ClickHousePartitionSuggestionBase:
    """Typed-request helpers shared by ClickHouse's partition suggestion mixins."""

    def _suggestion_table(self, request: PartitionRequestBase) -> Optional[Table]:
        """Create a ``Table`` from ``request.table`` when it names one."""
        target = request.table
        if isinstance(target, Table):
            return target
        if isinstance(target, str) and target.strip():
            return Table(self, target)
        return None

    def _suggestion_table_name(self, request: PartitionRequestBase) -> Optional[str]:
        """Return a plain table name for the ``PARTITION ID`` statements."""
        target = request.table
        if isinstance(target, Table):
            name = target.name
            return name if name.strip() else None
        if isinstance(target, str) and target.strip():
            return target
        return None

    def _suggestion_expressions(
        self, request: PartitionBuildRequest
    ) -> Optional[Tuple[BaseExpression, ...]]:
        """Return the create's ``PARTITION BY`` expression nodes, if valid."""
        raw = request.keys
        if isinstance(raw, BaseExpression):
            return (raw,)
        if (
            isinstance(raw, (list, tuple))
            and raw
            and all(isinstance(item, BaseExpression) for item in raw)
        ):
            return tuple(raw)
        return None

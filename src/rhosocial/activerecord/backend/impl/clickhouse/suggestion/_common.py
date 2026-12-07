# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/_common.py
"""Shared helpers and the common base for ClickHouse's partition suggestions.

Each of the eight partition-lifecycle suggestion mixins reads a small,
documented set of fields from an opaque ``plan`` and turns them into real
expression nodes. The plan-reading helper (``_get``) and the helpers that build
a ``Table`` or a ``PARTITION BY`` expression tuple are used by more than one
mixin, so they live here on a single base class that all eight mixins inherit.
Splitting them out of the former single ``partition.py`` changes no behaviour.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Optional, Tuple

from ....expression.bases.bases import BaseExpression
from ....expression.objects import Table
from ....suggestion import (
    PartitionOperation,
    SuggestionAnswerStatus,
    SuggestionValueState,
    partition_property_reports,
)

__all__ = [
    "ClickHousePartitionSuggestionBase",
    "_get",
    "_no_action",
    "_refused",
    "_valued",
]


def _get(plan: Any, name: str, default: Any = None) -> Any:
    """Read one field from a mapping-shaped or attribute-shaped plan."""
    if plan is None:
        return default
    if isinstance(plan, Mapping):
        return plan.get(name, default)
    if isinstance(plan, (str, bytes, int, float, bool, list, tuple, set, frozenset)):
        return default
    return vars(plan).get(name, default)


def _valued(
    request: Any,
    suggestion_class: Any,
    operations: Any,
    honoured: Any = (),
    reasons: Any = None,
) -> Any:
    """Build one operation's satisfied, valued answer."""
    return suggestion_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.VALUED,
        operations=tuple(operations),
        property_reports=partition_property_reports(request.requested, honoured, reasons),
    )


def _no_action(
    request: Any,
    suggestion_class: Any,
    honoured: Any = (),
    reasons: Any = None,
) -> Any:
    """Build a satisfied answer for which no statement is necessary."""
    return suggestion_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.ABSENT,
        property_reports=partition_property_reports(request.requested, honoured, reasons),
    )


def _refused(
    request: Any,
    suggestion_class: Any,
    alternatives: Any = None,
    honoured: Any = (),
    reasons: Any = None,
) -> Any:
    """Build an absent refusal whose alternatives are partition operations.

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
    """Plan-reading helpers shared by ClickHouse's eight suggestion mixins."""

    def _suggestion_table(self, plan: Any) -> Optional[Table]:
        """Build a ``Table`` from ``plan.table`` when it names one."""
        target = _get(plan, "table")
        if isinstance(target, Table):
            return target
        if isinstance(target, str) and target.strip():
            return Table(self, target)
        return None

    def _suggestion_table_name(self, plan: Any) -> Optional[str]:
        """Return a plain table name for the ``PARTITION ID`` statements."""
        target = _get(plan, "table")
        if isinstance(target, Table):
            name = vars(target).get("name", None)
            return name if isinstance(name, str) and name.strip() else None
        if isinstance(target, str) and target.strip():
            return target
        return None

    def _suggestion_expressions(self, plan: Any) -> Optional[Tuple[BaseExpression, ...]]:
        """Return the build's ``PARTITION BY`` expression nodes, if valid."""
        raw = _get(plan, "expressions")
        if raw is None:
            raw = _get(plan, "keys")
        if isinstance(raw, BaseExpression):
            return (raw,)
        if (
            isinstance(raw, (list, tuple))
            and raw
            and all(isinstance(item, BaseExpression) for item in raw)
        ):
            return tuple(raw)
        return None

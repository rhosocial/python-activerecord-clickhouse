# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/column_reorder_suggestion.py
"""ClickHouse's answer for the column-reorder migration decision point.

The point carries only column names (``old_order`` / ``new_order`` /
``reordered_columns``), never column definitions. ClickHouse can position a
*new* column with ``ADD COLUMN ... [AFTER <name> | FIRST]``
(:class:`~..expression.operators.alter_column.ClickHouseAddColumnAction`, measured on
26.7.3.19), but it has no action that repositions an *existing* column from its
name alone. Its full-type ``MODIFY COLUMN name type ... AFTER ...`` production
is a different clause from the portable type-change action this backend
renders, and ``ClickHouseModifyColumnMixin.format_modify_column_action``
refuses ``first`` / ``after_column`` rather than guess at that spelling.

There is therefore no expression node this backend can return for the point,
and the honest tri-state answer is ``False`` (explicitly unaddressable), not
``None`` (no action needed). Never SQL text, never an invented node.
"""

from dataclasses import replace
from typing import Tuple

from ....suggestion.definitions import (
    ChangePointFallback,
    ColumnReorderSuggestion,
    suggestion_property_reports,
)

__all__ = ["ClickHouseColumnReorderSuggestionMixin"]

#: The point fields this refusal actually reads. A column name order alone is
#: not enough to rebuild the change; the live declarations are what a backend
#: would need to act on.
_REQUESTED = ("table_name", "old_fields", "new_fields")

_REASON = (
    "ClickHouse has no ALTER action that repositions an existing column by "
    "name; ADD COLUMN ... AFTER/FIRST positions only a new column. Re-create "
    "the table with the columns in the desired order and copy its rows."
)

#: The refusal names the route kind; the words stay in ``reason``.
_ALTERNATIVES: Tuple[ChangePointFallback, ...] = (ChangePointFallback.REBUILD,)


def _refusal(point: ColumnReorderSuggestion) -> ColumnReorderSuggestion:
    """Keep the point's context and explain why the change cannot be emitted."""
    honoured = []
    reasons = {}
    if isinstance(point.table_name, str) and point.table_name.strip():
        honoured.append("table_name")
    else:
        reasons["table_name"] = "no table name is supplied"
    if point.old_fields:
        honoured.append("old_fields")
    else:
        reasons["old_fields"] = "the point carries no live old column declarations"
    if point.new_fields:
        honoured.append("new_fields")
    else:
        reasons["new_fields"] = "the point carries no live new column declarations"
    reports = suggestion_property_reports(_REQUESTED, honoured, reasons)
    return replace(
        point,
        operations=False,
        alternatives=_ALTERNATIVES,
        reason=_REASON,
        property_reports=reports,
    )


class ClickHouseColumnReorderSuggestionMixin:
    """Decline column reordering: no node positions an existing column by name.

    A plain class on purpose, like the other backend suggestion mixins:
    inheriting the runtime-checkable protocol would insert ``Protocol.__init__``
    into the dialect's MRO and swallow constructor arguments. Structural
    presence of ``suggest_column_reorder`` is all the consumer checks.
    """

    def suggest_column_reorder(self, point: ColumnReorderSuggestion) -> ColumnReorderSuggestion:
        """Return ``False`` -- the point has no ClickHouse-addressable action."""
        return _refusal(point)

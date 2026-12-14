# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/column_reorder_suggestion.py
"""ClickHouse's answer for the column-reorder migration decision point.

The request carries column names (``old_order`` / ``new_order`` /
``reordered_columns``) and live typed declarations (``old_fields`` /
``new_fields``). ClickHouse can position a *new* column with ``ADD COLUMN ...
[AFTER <name> | FIRST]`` (:class:`~..expression.operators.alter_column.ClickHouseAddColumnAction`,
measured on 26.7.3.19), but it has no action that repositions an *existing*
column from its name alone. Its full-type ``MODIFY COLUMN name type ... AFTER
...`` production is a different clause from the portable type-change action
this backend renders, and ``ClickHouseModifyColumnMixin.format_modify_column_action``
refuses ``first`` / ``after_column`` rather than guess at that spelling.

There is therefore no expression node this backend can return for a real
reorder, and the honest answer is a refusal with the ``REBUILD`` fallback --
never SQL text and never an invented node. A request whose order and
declarations are unchanged is ``satisfied/absent``: there is nothing to do.
"""

from typing import Tuple

from ....suggestion.definitions.change_plan import (
    ChangePointFallback,
    ColumnReorderRequest,
    ColumnReorderSuggestion,
    change_point_reports,
)
from ....suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)

__all__ = ["ClickHouseColumnReorderSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_COLUMN_REORDER_REQUEST = ColumnReorderRequest()

_REASON = (
    "ClickHouse has no ALTER action that repositions an existing column by "
    "name; ADD COLUMN ... AFTER/FIRST positions only a new column. Re-create "
    "the table with the columns in the desired order and copy its rows."
)

#: The refusal names the route kind; the words stay in ``reason``.
_ALTERNATIVES: Tuple[ChangePointFallback, ...] = (ChangePointFallback.REBUILD,)


def _facts(request: ColumnReorderRequest) -> Tuple[list, dict]:
    """Which requested facts the refusal could read, and why it missed the rest."""
    honoured = []
    reasons = {}
    if isinstance(request.table_name, str) and request.table_name.strip():
        honoured.append("table_name")
    else:
        reasons["table_name"] = "no table name is supplied"
    if request.old_fields:
        honoured.append("old_fields")
    else:
        reasons["old_fields"] = "the request carries no live old column declarations"
    if request.new_fields:
        honoured.append("new_fields")
    else:
        reasons["new_fields"] = "the request carries no live new column declarations"
    return honoured, reasons


class ClickHouseColumnReorderSuggestionMixin:
    """Decline column reordering: no node positions an existing column by name.

    A plain class on purpose, like the other backend suggestion mixins:
    inheriting the runtime-checkable protocol would insert ``Protocol.__init__``
    into the dialect's MRO and swallow constructor arguments. Structural
    presence of ``suggest_column_reorder`` is all the consumer checks.
    """

    def suggest_column_reorder(
        self, request: ColumnReorderRequest = _DEFAULT_COLUMN_REORDER_REQUEST
    ) -> ColumnReorderSuggestion:
        """Return a refusal with ``REBUILD`` -- or ``absent`` when nothing changed."""
        if (
            request.old_order == request.new_order
            and request.old_fields == request.new_fields
            and not request.reordered_columns
        ):
            return ColumnReorderSuggestion(
                SuggestionAnswerStatus.SATISFIED,
                SuggestionValueState.ABSENT,
                property_reports=change_point_reports(request.requested, request.requested),
            )
        honoured, reasons = _facts(request)
        return ColumnReorderSuggestion(
            SuggestionAnswerStatus.REFUSED,
            SuggestionValueState.ABSENT,
            alternatives=_ALTERNATIVES,
            reason=_REASON,
            property_reports=change_point_reports(request.requested, honoured, reasons),
        )

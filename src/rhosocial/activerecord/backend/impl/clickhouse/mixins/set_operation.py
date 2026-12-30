# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/set_operation.py
"""ClickHouse set-operation spelling and clause placement.

ClickHouse's select grammar has no bare set operator: it rejects a bare
``UNION`` when ``union_default_mode`` is empty (the default) -- measured
26.7.3.19: ``Code: 558. Expected ALL or DISTINCT in SelectWithUnion query`` --
and a bare SQL-standard ``UNION`` would mean ``UNION DISTINCT`` anyway. Every
spelling therefore carries the explicit modifier.

That is a *spelling*, so it is answered by the one hook both node shapes call
(:meth:`set_operation_keyword`) rather than by an override of the binary
formatter: a ``SetOperation`` (``a UNION DISTINCT b``) and a
``SetOperationStatement`` (``a UNION DISTINCT b``) spell the same word, and
neither can drift from the other or skip the capability probes that the core
formatters apply.

Clause placement is left at the conservative defaults on purpose. ClickHouse
applies ``ORDER BY`` / ``LIMIT`` to *each* query of a union rather than to the
combined result; a result-level clause is written by wrapping the whole
compound in a subquery, which the expression layer already expresses with
``Subquery``. So this mixin advertises no trailing clause of its own
(``supports_set_operation_order_by`` / ``..._limit_offset`` stay ``False``),
and an arm carrying its own trailing clause is refused with the arm named
instead of being formatted as if the clause applied to the compound. Nothing
here guesses a server behaviour that has not been measured.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.expression.sources.query_sources import (
        SetOperationKind,
    )

#: The node's operation words mapped to the spelling ClickHouse needs. Every
#: entry carries the explicit ALL/DISTINCT modifier the grammar demands.
_OP_SPELLINGS = {
    "union": "UNION DISTINCT",
    "union_all": "UNION ALL",
    "intersect": "INTERSECT DISTINCT",
    "except": "EXCEPT DISTINCT",
}


class ClickHouseSetOperationMixin:
    """ClickHouse set operation support (UNION, INTERSECT, EXCEPT)."""

    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    def supports_union(self) -> bool:
        """UNION is supported."""
        return True

    def supports_union_all(self) -> bool:
        """UNION ALL is supported."""
        return True

    def supports_intersect(self) -> bool:
        """INTERSECT is supported."""
        return True

    def supports_except(self) -> bool:
        """EXCEPT is supported."""
        return True

    def set_operation_keyword(self, op: "SetOperationKind") -> str:
        """The spelling ClickHouse writes for *op*, modifier included.

        Every spelling carries an explicit ``ALL`` or ``DISTINCT``: ClickHouse
        has no bare form (``Code: 558`` above), and the modifier is what tells
        ``union`` from ``union_all`` -- the SQL-standard bare ``UNION`` is the
        distinct form, so writing it without the word would leave the reader
        and the server disagreeing about which one was meant.

        Args:
            op: The operation word the node carries.

        Returns:
            ClickHouse's spelling of the operator.
        """
        return _OP_SPELLINGS[str(op)]

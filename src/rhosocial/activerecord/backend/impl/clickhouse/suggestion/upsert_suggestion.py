# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/upsert_suggestion.py
"""ClickHouse's upsert answer.

ClickHouse is an analytical engine that enforces no unique constraint: no engine
rejects a duplicate row, and the portable ``UNIQUE`` declaration is dropped when
a table is formatted. Because a conflicting uniqueness cannot exist, an INSERT
conflict cannot be answered at all -- there is no violation for a clause to
react to, and no mechanism whose semantics would match what the caller asked
for.

Every request is therefore refused, and the refusal names no alternative: there
is no other statement form and no route worth pointing at. A view is refused
earlier still, because this dialect does not assume a view is writable.

A refusal is a value, not an exception: ``suggest_upsert`` always returns an
``UpsertSuggestion`` and never raises ``UnsupportedFeatureError``. The model
layer raises from the value it receives, so the caller decides what a refusal
means for the operation it was attempting.
"""

from __future__ import annotations

from ....suggestion import (
    ObjectKind,
    SuggestionAnswerStatus,
    UpsertFallback,
    UpsertRequest,
    UpsertSuggestion,
)

__all__ = ["ClickHouseUpsertSuggestionMixin"]

#: A view is not assumed writable, so a conflict clause has no table to act on.
_NOT_WRITABLE = UpsertSuggestion(
    status=SuggestionAnswerStatus.REFUSED,
    alternatives=(UpsertFallback.WRITABLE_OBJECT,),
    reason="a view is not assumed writable",
)

#: Every writable table gets the same refusal: there is no uniqueness to conflict with.
_NO_UNIQUE_CONSTRAINTS = UpsertSuggestion(
    status=SuggestionAnswerStatus.REFUSED,
    reason="ClickHouse enforces no unique constraints, so an INSERT conflict cannot be answered",
)


class ClickHouseUpsertSuggestionMixin:
    """Refuse the INSERT conflict clause: no unique constraint can be violated."""

    def suggest_upsert(self, request: UpsertRequest) -> UpsertSuggestion:
        """Answer the upsert question; a refusal is the answer.

        The request's action, target, columns and guard do not change the
        answer: with no enforced uniqueness there is no conflict to handle, so
        no request shape would make a mechanism satisfiable.
        """
        if request.object_kind is ObjectKind.VIEW:
            return _NOT_WRITABLE
        return _NO_UNIQUE_CONSTRAINTS

# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/dml_returning_suggestion.py
"""ClickHouse's DML-return suggestion.

ClickHouse has no ``RETURNING`` clause. A single integer primary key is a
client-generated snowflake id: the backend injects it into the INSERT payload
and reports the first value through ``QueryResult.last_insert_id``, so the
model can assign per-row ids. Every other table can only be read back with a
second query matching a key the caller already knows.

That key can be either a natural key declared by the model or a primary key
the caller supplied. When neither exists, the insert is still writable, but the
backend cannot hand the new record back at all.

The answer is operation-aware. An INSERT and an UPDATE read the row after the
write; a DELETE must read before the write, because once the row is removed a
later read cannot find it. The recipe's ``timing``, ``key_source`` and
``consistency`` travel in ``follow_up`` together with the suggestion.

There is one further caveat this suggestion cannot express: ClickHouse has no
general multi-statement transaction, so the follow-up read is a best effort. A
synchronous INSERT is visible to the next query on the same connection; with
``async_insert`` enabled the row may only appear once the buffered block is
flushed, so callers must set ``wait_for_async_insert=1`` (or accept the delay).
Every follow-up therefore reports ``consistency=NONE`` instead of
``SAME_TRANSACTION``, including the DELETE pre-read.
"""

from typing import Any, Dict, Optional, Tuple

from ....suggestion import (
    BatchKeyLayout,
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpTiming,
    ObjectKind,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
    follow_up_read,
)
from ....suggestion.definitions import suggestion_property_reports

__all__ = ["ClickHouseDMLReturningSuggestionMixin"]

#: The six attributes every request carries. A report names each one, so a
#: caller can tell which request fact an absent mechanism could not honour.
_REQUESTED = (
    "object_kind",
    "primary_key",
    "natural_key",
    "caller_key",
    "bulk",
    "operation",
)


def _request_reports(
    request: DMLReturningRequest,
    *,
    honoured: Tuple[str, ...] = _REQUESTED,
    reasons: Optional[Dict[str, str]] = None,
) -> Tuple[Any, ...]:
    """Build one report per request attribute, in request order."""
    return suggestion_property_reports(_REQUESTED, honoured, reasons)


def _not_writable(request: DMLReturningRequest) -> DMLReturningSuggestion:
    """A view is refused outright: ClickHouse has no writable views."""
    honoured = tuple(name for name in _REQUESTED if name != "object_kind")
    reports = _request_reports(
        request,
        honoured=honoured,
        reasons={"object_kind": "a view is not writable in ClickHouse"},
    )
    return DMLReturningSuggestion(
        writable=False,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        value_type=ReturningValueType.NONE,
        scope=ReturningScope.NONE,
        consistency=ReturningConsistency.NONE,
        alternatives=("write the row to a MergeTree table instead of a view",),
        reason="ClickHouse has no writable views; an INSERT must target a table.",
        property_reports=reports,
    )


def _no_mechanism(request: DMLReturningRequest) -> DMLReturningSuggestion:
    """A table without a usable key: writable, but no way to read the row back."""
    if request.primary_key is None:
        primary_key_reason = "the insert supplies no primary key"
    else:
        primary_key_reason = (
            "the primary key is not a single integer key the backend generates, "
            "so last_insert_id cannot stand for it"
        )
    reports = _request_reports(
        request,
        honoured=tuple(name for name in _REQUESTED if name != "primary_key"),
        reasons={"primary_key": primary_key_reason},
    )
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        value_type=ReturningValueType.NONE,
        scope=ReturningScope.NONE,
        consistency=ReturningConsistency.NONE,
        alternatives=(
            "declare a natural key or supply the primary key and read the row "
            "back with a follow-up query",
        ),
        reason=(
            "ClickHouse has no RETURNING clause and this insert supplies no key "
            "the row can be read back by."
        ),
        property_reports=reports,
    )


def _last_insert_id_plan(request: DMLReturningRequest) -> DMLReturningSuggestion:
    """The injected snowflake id, reported as ``last_insert_id``."""
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.LAST_INSERT_ID,
        result=ReturningResult.SCALAR,
        columns=ReturningColumns.PRIMARY_KEY_ONLY,
        value_type=ReturningValueType.INTEGER,
        scope=ReturningScope.FIRST_OF_BATCH if request.bulk else ReturningScope.SINGLE,
        consistency=ReturningConsistency.NONE,
        # The backend injects consecutive snowflake ids and reports the first.
        batch_keys=BatchKeyLayout.FROM_FIRST if request.bulk else BatchKeyLayout.NONE,
        property_reports=_request_reports(request),
    )


def _follow_up_plan(
    request: DMLReturningRequest,
    key_source: FollowUpKeySource,
    *,
    timing: FollowUpTiming,
) -> DMLReturningSuggestion:
    """A single-row re-read; best effort, since ClickHouse has no transaction."""
    honoured = list(_REQUESTED)
    reasons = {}
    if request.bulk:
        honoured.remove("bulk")
        reasons["bulk"] = (
            "a follow-up read fetches one row; a bulk write is read back one row at a time"
        )
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.FOLLOW_UP,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.SINGLE,
        consistency=ReturningConsistency.NONE,
        follow_up=follow_up_read(key_source, timing=timing, consistency=ReturningConsistency.NONE),
        property_reports=_request_reports(request, honoured=tuple(honoured), reasons=reasons),
    )


def _has_single_generated_integer_key(request: DMLReturningRequest) -> bool:
    """Whether the injected id can stand for the new row's key."""
    primary_key = request.primary_key
    if primary_key is None:
        return False
    return len(primary_key.columns) == 1 and primary_key.integer and primary_key.database_generated


class ClickHouseDMLReturningSuggestionMixin:
    """Answer the insert-return question for ClickHouse."""

    def suggest_dml_returning(self, request: DMLReturningRequest) -> DMLReturningSuggestion:
        """Choose between a generated identity, a follow-up read and no mechanism.

        ``RETURNING`` never appears. A single database-generated integer key is
        generated by the backend, injected into the INSERT payload and reported
        through ``last_insert_id``; a bulk write reports the first of a
        consecutive run. Every other write follows up by a key or a predicate,
        and an UPDATE reads after the write while a DELETE pre-reads before it.
        """
        if request.object_kind is ObjectKind.VIEW:
            return _not_writable(request)

        if request.operation is DMLOperation.INSERT:
            if _has_single_generated_integer_key(request):
                return _last_insert_id_plan(request)
            if request.caller_key:
                return _follow_up_plan(
                    request,
                    FollowUpKeySource.PRIMARY_KEY,
                    timing=FollowUpTiming.AFTER_WRITE,
                )
            if request.natural_key:
                return _follow_up_plan(
                    request,
                    FollowUpKeySource.NATURAL_KEY,
                    timing=FollowUpTiming.AFTER_WRITE,
                )
            return _no_mechanism(request)

        if request.operation is DMLOperation.UPDATE:
            key_source = (
                FollowUpKeySource.PRIMARY_KEY
                if request.caller_key
                else FollowUpKeySource.WRITE_PREDICATE
            )
            return _follow_up_plan(request, key_source, timing=FollowUpTiming.AFTER_WRITE)

        # DELETE: the row is gone once the mutation lands, so the read precedes it.
        key_source = (
            FollowUpKeySource.PRIMARY_KEY
            if request.caller_key
            else FollowUpKeySource.WRITE_PREDICATE
        )
        return _follow_up_plan(request, key_source, timing=FollowUpTiming.BEFORE_WRITE)

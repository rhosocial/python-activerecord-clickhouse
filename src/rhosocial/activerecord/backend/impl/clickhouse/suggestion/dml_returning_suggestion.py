# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/dml_returning_suggestion.py
"""ClickHouse's DML-return suggestion.

ClickHouse has no ``RETURNING`` clause. A single integer primary key is a
client-generated snowflake id: the backend injects it into the INSERT payload,
reports the first value through ``QueryResult.last_insert_id``, and continues
the run one id at a time, so the model can assign per-row ids.

Every other read-back would need a follow-up query matching a key the caller
already knows. This backend refuses to promise one. ClickHouse has no
multi-statement transaction (``transaction()`` is a no-op and ``START
TRANSACTION`` is not implemented) and no row lock (``FOR UPDATE`` is absent),
so a read after the write cannot be tied to the row the write produced: a
concurrent writer may change or remove that row first. A synchronous INSERT
being visible to the next statement is visibility, not a stable read; with
``async_insert`` enabled the row may not even appear until the buffered block
is flushed, and that is a delay rather than a consistency guarantee. A DELETE
is an asynchronous mutation (the library waits with ``mutations_sync=1``), and
a pre-read has no lock to hold the row until the mutation lands.

A write that does not carry the generated snowflake key is therefore writable
but answers ``NONE``: the suggestion states why and names the alternatives the
caller still has. Only the generated-key INSERT names a mechanism.
"""

from typing import Any, Dict, Optional, Tuple

from ....suggestion import (
    BatchKeyLayout,
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    ObjectKind,
    ReturningColumns,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
)
from ....suggestion.definitions import (
    DMLReturningFallback,
    suggestion_property_reports,
)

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
    """Create one report per request attribute, in request order."""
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
        scope=ReturningScope.NONE,
        alternatives=(DMLReturningFallback.WRITABLE_OBJECT,),
        reason=(
            "ClickHouse has no writable views; an INSERT must target a table. "
            "Write the row to a MergeTree table instead of a view."
        ),
        property_reports=reports,
    )


def _no_mechanism(request: DMLReturningRequest) -> DMLReturningSuggestion:
    """A table without a usable key: writable, but no way to read the row back."""
    if request.primary_key is None:
        primary_key_reason = "the insert supplies no primary key"
    else:
        primary_key_reason = (
            "the primary key is not a single integer key the backend generates, "
            "so a scalar identity answer cannot stand for it"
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
        scope=ReturningScope.NONE,
        alternatives=(
            DMLReturningFallback.SUPPLY_KEY,
            DMLReturningFallback.FOLLOW_UP_READ,
        ),
        reason=(
            "ClickHouse has no RETURNING clause and this insert supplies no key "
            "the row can be read back by: declare a natural key or supply the "
            "primary key, then read the row back in a separate statement, "
            "accepting that no transaction or lock keeps that read stable."
        ),
        property_reports=reports,
    )


def _scalar_key_plan(request: DMLReturningRequest) -> DMLReturningSuggestion:
    """The injected snowflake id, reported as ``last_insert_id``."""
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.IMMEDIATE,
        result=ReturningResult.SCALAR,
        columns=ReturningColumns.KEY_ONLY,
        scope=ReturningScope.BATCH_SCALAR if request.bulk else ReturningScope.SINGLE,
        # The backend injects consecutive snowflake ids and reports the first.
        batch_keys=BatchKeyLayout.FROM_FIRST if request.bulk else BatchKeyLayout.NONE,
        batch_key_step=1,
        property_reports=_request_reports(request),
    )


def _no_stable_read(
    request: DMLReturningRequest,
    *,
    reason: str,
    alternatives: Tuple[DMLReturningFallback, ...],
) -> DMLReturningSuggestion:
    """A writable write whose result cannot be read back safely."""
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        scope=ReturningScope.NONE,
        alternatives=alternatives,
        reason=reason,
        property_reports=_request_reports(request),
    )


_INSERT_WITHOUT_A_STABLE_READ = (
    "ClickHouse has no transaction and no row lock, so a read after the insert "
    "cannot be tied to the row the write produced; the backend will not promise "
    "a follow-up read. Read the row back in a later statement by the key you "
    "supplied or the natural key the model declares, accepting that no "
    "transaction or lock keeps it stable."
)

#: The refusal names the route kinds, never the words: supply the key, then
#: read the row back separately.
_INSERT_WITHOUT_A_STABLE_READ_ALTERNATIVES = (
    DMLReturningFallback.SUPPLY_KEY,
    DMLReturningFallback.FOLLOW_UP_READ,
)

_UPDATE_WITHOUT_A_STABLE_READ = (
    "ClickHouse has no transaction and no row lock, so a read after the update "
    "cannot be guaranteed to observe the row the write produced. Read the row "
    "with a separate SELECT by the key or the write predicate you already know, "
    "accepting that concurrent writes are not excluded."
)

_UPDATE_WITHOUT_A_STABLE_READ_ALTERNATIVES = (
    DMLReturningFallback.SUPPLY_KEY,
    DMLReturningFallback.FOLLOW_UP_READ,
)

_DELETE_WITHOUT_A_STABLE_READ = (
    "ClickHouse deletes are asynchronous mutations and the engine has no "
    "transaction or row lock, so a read before the delete cannot hold the row "
    "until the mutation lands. Read the row by key or by the delete predicate "
    "before issuing the DELETE, accepting that no lock or transaction keeps it "
    "stable."
)

_DELETE_WITHOUT_A_STABLE_READ_ALTERNATIVES = (
    DMLReturningFallback.SUPPLY_KEY,
    DMLReturningFallback.FOLLOW_UP_READ,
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
        """Choose between a generated identity and no read-back at all.

        Only the generated-key INSERT names a mechanism, and it is
        ``IMMEDIATE`` with a scalar, key-only answer: the identity arrives with
        the write statement itself. ``FOLLOW_UP`` never appears: without a
        transaction or a row lock the backend cannot tie a re-read to the row
        the write produced. A single database-generated integer key is injected
        into the INSERT payload and reported through ``last_insert_id``; a bulk
        write reports the first of a consecutive run. Every other INSERT,
        UPDATE and DELETE is writable but answers ``NONE`` with the reason and
        the alternatives the caller still has.
        """
        if request.object_kind is ObjectKind.VIEW:
            return _not_writable(request)

        if request.operation is DMLOperation.INSERT:
            if _has_single_generated_integer_key(request):
                return _scalar_key_plan(request)
            if request.caller_key or request.natural_key:
                return _no_stable_read(
                    request,
                    reason=_INSERT_WITHOUT_A_STABLE_READ,
                    alternatives=_INSERT_WITHOUT_A_STABLE_READ_ALTERNATIVES,
                )
            return _no_mechanism(request)

        if request.operation is DMLOperation.UPDATE:
            return _no_stable_read(
                request,
                reason=_UPDATE_WITHOUT_A_STABLE_READ,
                alternatives=_UPDATE_WITHOUT_A_STABLE_READ_ALTERNATIVES,
            )

        # DELETE: the mutation is asynchronous and there is no lock to hold the row.
        return _no_stable_read(
            request,
            reason=_DELETE_WITHOUT_A_STABLE_READ,
            alternatives=_DELETE_WITHOUT_A_STABLE_READ_ALTERNATIVES,
        )

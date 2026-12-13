# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/dialect/test_dml_returning_suggestion.py
"""ClickHouse's DML-return suggestion: a generated id or no mechanism.

ClickHouse has no RETURNING clause. An INSERT of a single, integer,
database-generated key reports the injected snowflake id as ``last_insert_id``
and states that the batch continues with step 1. Every other write cannot be
read back: there is no transaction and no row lock, so a follow-up read cannot
be tied to the row the write produced. Such a write is still writable, but the
suggestion answers ``NONE`` with a reason and the remaining alternatives. A
view is refused, and a keyless INSERT is writable with no mechanism as well.

No suggestion claims ``FOLLOW_UP``: statement-level visibility after a write is
not a stable read.
"""

import pytest
from rhosocial.activerecord.backend.suggestion import (
    BatchKeyLayout,
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    ObjectKind,
    PrimaryKeyShape,
    ReturningColumns,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
)
from rhosocial.activerecord.backend.suggestion.definitions import DMLReturningFallback
from rhosocial.activerecord.backend.suggestion.protocols import (
    DMLReturningSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect
from rhosocial.activerecord.backend.impl.clickhouse.suggestion import (
    ClickHouseDMLReturningSuggestionMixin,
)

SUGGESTION_MODULE = (
    "rhosocial.activerecord.backend.impl.clickhouse.suggestion" ".dml_returning_suggestion"
)

INTEGER_KEY = PrimaryKeyShape(columns=("id",), integer=True, database_generated=False)
GENERATED_KEY = PrimaryKeyShape(columns=("id",), integer=True, database_generated=True)
ALL_OPERATIONS = (DMLOperation.INSERT, DMLOperation.UPDATE, DMLOperation.DELETE)

REQUEST_ATTRIBUTES = (
    "object_kind",
    "primary_key",
    "natural_key",
    "caller_key",
    "bulk",
    "operation",
)


@pytest.fixture
def dialect():
    return ClickHouseDialect()


def _request(
    *,
    object_kind=ObjectKind.TABLE,
    primary_key=INTEGER_KEY,
    natural_key=False,
    caller_key=False,
    bulk=False,
    operation=DMLOperation.INSERT,
):
    return DMLReturningRequest(
        object_kind=object_kind,
        primary_key=primary_key,
        natural_key=natural_key,
        caller_key=caller_key,
        bulk=bulk,
        operation=operation,
    )


def _assert_no_mechanism(suggestion):
    """A writable write that names no mechanism and carries no recipe."""
    assert suggestion.writable is True
    assert suggestion.mechanism is ReturningMechanism.NONE
    assert suggestion.result is ReturningResult.NONE
    assert suggestion.columns is ReturningColumns.NONE
    assert suggestion.scope is ReturningScope.NONE
    assert suggestion.follow_up is None
    assert suggestion.reason
    # The route kinds, never the words: supply the key, read the row back
    # separately. The prose stays in ``reason``.
    assert suggestion.alternatives == (
        DMLReturningFallback.SUPPLY_KEY,
        DMLReturningFallback.FOLLOW_UP_READ,
    )


def test_dialect_implements_dml_returning_suggestion(dialect):
    assert isinstance(dialect, DMLReturningSuggestionSupport)
    assert isinstance(dialect, ClickHouseDMLReturningSuggestionMixin)


def test_suggestion_lives_in_the_backend_suggestion_namespace(dialect):
    assert type(dialect).suggest_dml_returning.__module__ == SUGGESTION_MODULE
    assert ClickHouseDMLReturningSuggestionMixin.__module__ == SUGGESTION_MODULE


def test_return_type_is_the_shared_value(dialect):
    suggestion = dialect.suggest_dml_returning(_request())
    assert isinstance(suggestion, DMLReturningSuggestion)


@pytest.mark.parametrize("operation", ALL_OPERATIONS)
@pytest.mark.parametrize("natural_key", [False, True])
@pytest.mark.parametrize("caller_key", [False, True])
@pytest.mark.parametrize("bulk", [False, True])
def test_view_is_never_writable(dialect, operation, natural_key, caller_key, bulk):
    suggestion = dialect.suggest_dml_returning(
        _request(
            object_kind=ObjectKind.VIEW,
            natural_key=natural_key,
            caller_key=caller_key,
            bulk=bulk,
            operation=operation,
        )
    )
    assert suggestion.writable is False
    assert suggestion.mechanism is ReturningMechanism.NONE
    assert suggestion.result is ReturningResult.NONE
    assert suggestion.columns is ReturningColumns.NONE
    assert suggestion.scope is ReturningScope.NONE
    assert suggestion.follow_up is None
    # A writable object is the only route kind; its words stay in the reason.
    assert suggestion.alternatives == (DMLReturningFallback.WRITABLE_OBJECT,)
    assert "Write the row to a MergeTree table instead of a view" in suggestion.reason


@pytest.mark.parametrize("bulk", [False, True])
@pytest.mark.parametrize("primary_key", [None, INTEGER_KEY])
def test_insert_without_a_key_has_no_mechanism(dialect, bulk, primary_key):
    suggestion = dialect.suggest_dml_returning(_request(primary_key=primary_key, bulk=bulk))
    assert suggestion.writable is True
    assert suggestion.mechanism is ReturningMechanism.NONE
    assert suggestion.result is ReturningResult.NONE
    assert suggestion.columns is ReturningColumns.NONE
    assert suggestion.scope is ReturningScope.NONE
    assert suggestion.follow_up is None
    _assert_no_mechanism(suggestion)
    # The two route kinds carry the wording only in the reason.
    assert "declare a natural key or supply the primary key" in suggestion.reason
    assert "read the row back in a separate statement" in suggestion.reason
    assert "no transaction or lock keeps that read stable" in suggestion.reason


@pytest.mark.parametrize("bulk", [False, True])
@pytest.mark.parametrize("natural_key", [False, True])
@pytest.mark.parametrize("caller_key", [False, True])
def test_insert_with_a_key_is_writable_but_returns_none(dialect, bulk, natural_key, caller_key):
    if not (natural_key or caller_key):
        pytest.skip("no key to follow up with")

    suggestion = dialect.suggest_dml_returning(
        _request(natural_key=natural_key, caller_key=caller_key, bulk=bulk)
    )
    _assert_no_mechanism(suggestion)
    # A key the caller knows is not enough: without a transaction or a lock the
    # re-read cannot be tied to this write, so no recipe is offered.
    assert suggestion.follow_up is None
    assert "Read the row back in a later statement by the key you supplied" in suggestion.reason
    assert "no transaction or lock keeps it stable" in suggestion.reason
    assert [report.name for report in suggestion.property_reports] == list(REQUEST_ATTRIBUTES)


@pytest.mark.parametrize("bulk", [False, True])
def test_insert_generated_key_answers_with_an_immediate_scalar(dialect, bulk):
    """ClickHouse generates the snowflake id and reports it as last_insert_id."""
    suggestion = dialect.suggest_dml_returning(_request(primary_key=GENERATED_KEY, bulk=bulk))
    assert suggestion.mechanism is ReturningMechanism.IMMEDIATE
    assert suggestion.mechanism.is_immediate is True
    assert suggestion.result is ReturningResult.SCALAR
    assert suggestion.columns is ReturningColumns.KEY_ONLY
    assert suggestion.scope is (ReturningScope.BATCH_SCALAR if bulk else ReturningScope.SINGLE)
    # The identity arrives with the write statement: no follow-up recipe may
    # ride along.
    assert suggestion.follow_up is None
    assert suggestion.batch_keys is (BatchKeyLayout.FROM_FIRST if bulk else BatchKeyLayout.NONE)
    # The reported id is the first of a run that continues one id at a time.
    assert suggestion.batch_key_step == 1


@pytest.mark.parametrize("bulk", [False, True])
@pytest.mark.parametrize("caller_key", [False, True])
@pytest.mark.parametrize("primary_key", [None, INTEGER_KEY, GENERATED_KEY])
def test_update_is_writable_but_returns_none(dialect, bulk, caller_key, primary_key):
    suggestion = dialect.suggest_dml_returning(
        _request(
            primary_key=primary_key,
            caller_key=caller_key,
            bulk=bulk,
            operation=DMLOperation.UPDATE,
        )
    )
    _assert_no_mechanism(suggestion)
    # A generated key does not grant last_insert_id on an UPDATE.
    assert suggestion.follow_up is None
    assert "Read the row with a separate SELECT by the key or the write predicate" in (
        suggestion.reason
    )
    assert "concurrent writes are not excluded" in suggestion.reason
    assert [report.name for report in suggestion.property_reports] == list(REQUEST_ATTRIBUTES)


@pytest.mark.parametrize("bulk", [False, True])
@pytest.mark.parametrize("caller_key", [False, True])
@pytest.mark.parametrize("primary_key", [None, INTEGER_KEY, GENERATED_KEY])
def test_delete_is_writable_but_returns_none(dialect, bulk, caller_key, primary_key):
    suggestion = dialect.suggest_dml_returning(
        _request(
            primary_key=primary_key,
            caller_key=caller_key,
            bulk=bulk,
            operation=DMLOperation.DELETE,
        )
    )
    _assert_no_mechanism(suggestion)
    # The delete is an asynchronous mutation; there is no lock for a pre-read.
    assert suggestion.follow_up is None
    assert "Read the row by key or by the delete predicate before issuing the DELETE" in (
        suggestion.reason
    )
    assert "no lock or transaction keeps it stable" in suggestion.reason
    assert [report.name for report in suggestion.property_reports] == list(REQUEST_ATTRIBUTES)


@pytest.mark.parametrize("operation", ALL_OPERATIONS)
@pytest.mark.parametrize("caller_key", [False, True])
@pytest.mark.parametrize("natural_key", [False, True])
def test_no_return_carries_a_follow_up_recipe(dialect, operation, caller_key, natural_key):
    suggestion = dialect.suggest_dml_returning(
        _request(operation=operation, caller_key=caller_key, natural_key=natural_key)
    )
    assert suggestion.follow_up is None


@pytest.mark.parametrize(
    "request_kwargs",
    [
        {"primary_key": GENERATED_KEY},
        {"caller_key": True},
        {"natural_key": True},
        {"operation": DMLOperation.UPDATE},
        {"operation": DMLOperation.DELETE},
    ],
    ids=["generated-key", "caller-key", "natural-key", "update", "delete"],
)
def test_every_return_reports_all_six_request_attributes(dialect, request_kwargs):
    suggestion = dialect.suggest_dml_returning(_request(**request_kwargs))
    assert [report.name for report in suggestion.property_reports] == list(REQUEST_ATTRIBUTES)
    expected_state = "valued" if request_kwargs.get("primary_key") is GENERATED_KEY else "absent"
    assert suggestion.state == expected_state


def test_an_absent_mechanism_explains_itself(dialect):
    suggestion = dialect.suggest_dml_returning(_request(primary_key=None))
    assert suggestion.mechanism is ReturningMechanism.NONE
    assert suggestion.state == "absent"
    assert suggestion.reason
    assert suggestion.alternatives == (
        DMLReturningFallback.SUPPLY_KEY,
        DMLReturningFallback.FOLLOW_UP_READ,
    )
    assert [report.name for report in suggestion.property_reports] == list(REQUEST_ATTRIBUTES)
    primary_key = next(
        report for report in suggestion.property_reports if report.name == "primary_key"
    )
    assert primary_key.honoured is False
    assert primary_key.reason


def test_a_view_refusal_explains_itself(dialect):
    suggestion = dialect.suggest_dml_returning(_request(object_kind=ObjectKind.VIEW))
    assert suggestion.mechanism is ReturningMechanism.NONE
    assert suggestion.state == "absent"
    assert suggestion.reason
    assert suggestion.alternatives == (DMLReturningFallback.WRITABLE_OBJECT,)
    assert [report.name for report in suggestion.property_reports] == list(REQUEST_ATTRIBUTES)
    object_kind = next(
        report for report in suggestion.property_reports if report.name == "object_kind"
    )
    assert object_kind.honoured is False
    assert object_kind.reason


def test_a_bulk_insert_with_a_key_also_answers_none(dialect):
    suggestion = dialect.suggest_dml_returning(_request(caller_key=True, bulk=True))
    _assert_no_mechanism(suggestion)
    assert [report.name for report in suggestion.property_reports] == list(REQUEST_ATTRIBUTES)

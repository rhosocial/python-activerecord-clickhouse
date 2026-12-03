# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/dialect/test_dml_returning_suggestion.py
"""ClickHouse's DML-return suggestion: operation-aware follow-up or nothing.

ClickHouse has no RETURNING clause. An INSERT of a single, integer,
database-generated key reports the injected snowflake id as ``last_insert_id``;
every other write re-reads the row with a follow-up SELECT. The answer is
operation-aware: INSERT and UPDATE read after the write, DELETE must read
before it because the row disappears. A view is refused, and a keyless INSERT
is writable but cannot hand the new row back.

No follow-up carries anything stronger than ``consistency=NONE``: ClickHouse
has no multi-statement transaction, so the read is a best effort.
"""

import pytest
from rhosocial.activerecord.backend.suggestion import (
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpTiming,
    ObjectKind,
    PrimaryKeyShape,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
)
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
    assert suggestion.value_type is ReturningValueType.NONE
    assert suggestion.scope is ReturningScope.NONE
    assert suggestion.consistency is ReturningConsistency.NONE
    assert suggestion.follow_up is None


@pytest.mark.parametrize("bulk", [False, True])
@pytest.mark.parametrize("primary_key", [None, INTEGER_KEY])
def test_insert_without_a_key_has_no_mechanism(dialect, bulk, primary_key):
    suggestion = dialect.suggest_dml_returning(_request(primary_key=primary_key, bulk=bulk))
    assert suggestion.writable is True
    assert suggestion.mechanism is ReturningMechanism.NONE
    assert suggestion.result is ReturningResult.NONE
    assert suggestion.columns is ReturningColumns.NONE
    assert suggestion.value_type is ReturningValueType.NONE
    assert suggestion.scope is ReturningScope.NONE
    assert suggestion.consistency is ReturningConsistency.NONE
    assert suggestion.follow_up is None


@pytest.mark.parametrize("bulk", [False, True])
@pytest.mark.parametrize("natural_key", [False, True])
@pytest.mark.parametrize("caller_key", [False, True])
def test_insert_follows_up_after_the_write(dialect, bulk, natural_key, caller_key):
    if not (natural_key or caller_key):
        pytest.skip("no key to follow up with")

    suggestion = dialect.suggest_dml_returning(
        _request(natural_key=natural_key, caller_key=caller_key, bulk=bulk)
    )
    assert suggestion.writable is True
    assert suggestion.mechanism is ReturningMechanism.FOLLOW_UP
    assert suggestion.result is ReturningResult.ROW
    assert suggestion.columns is ReturningColumns.ANY
    assert suggestion.value_type is ReturningValueType.ANY
    assert suggestion.scope is ReturningScope.SINGLE
    assert suggestion.consistency is ReturningConsistency.NONE
    # The caller-supplied key wins over the declared natural key.
    expected_key_source = (
        FollowUpKeySource.PRIMARY_KEY if caller_key else FollowUpKeySource.NATURAL_KEY
    )
    plan = suggestion.follow_up
    assert plan is not None
    assert plan.timing is FollowUpTiming.AFTER_WRITE
    assert plan.key_source is expected_key_source
    assert plan.columns is ReturningColumns.ANY
    assert plan.scope is ReturningScope.SINGLE
    assert plan.consistency is ReturningConsistency.NONE


@pytest.mark.parametrize("bulk", [False, True])
def test_insert_generated_key_answers_through_last_insert_id(dialect, bulk):
    """ClickHouse generates the snowflake id and reports it as last_insert_id."""
    suggestion = dialect.suggest_dml_returning(_request(primary_key=GENERATED_KEY, bulk=bulk))
    assert suggestion.mechanism is ReturningMechanism.LAST_INSERT_ID
    assert suggestion.result is ReturningResult.SCALAR
    assert suggestion.columns is ReturningColumns.PRIMARY_KEY_ONLY
    assert suggestion.value_type is ReturningValueType.INTEGER
    assert suggestion.scope is (ReturningScope.FIRST_OF_BATCH if bulk else ReturningScope.SINGLE)
    assert suggestion.consistency is ReturningConsistency.NONE
    # last_insert_id is immediate: no follow-up recipe may ride along.
    assert suggestion.follow_up is None


@pytest.mark.parametrize("bulk", [False, True])
@pytest.mark.parametrize("caller_key", [False, True])
@pytest.mark.parametrize("primary_key", [None, INTEGER_KEY, GENERATED_KEY])
def test_update_reads_after_the_write(dialect, bulk, caller_key, primary_key):
    suggestion = dialect.suggest_dml_returning(
        _request(
            primary_key=primary_key,
            caller_key=caller_key,
            bulk=bulk,
            operation=DMLOperation.UPDATE,
        )
    )
    assert suggestion.writable is True
    # A generated key does not grant last_insert_id on an UPDATE.
    assert suggestion.mechanism is ReturningMechanism.FOLLOW_UP
    assert suggestion.result is ReturningResult.ROW
    assert suggestion.scope is ReturningScope.SINGLE
    assert suggestion.consistency is ReturningConsistency.NONE
    plan = suggestion.follow_up
    assert plan is not None
    assert plan.timing is FollowUpTiming.AFTER_WRITE
    assert plan.key_source is (
        FollowUpKeySource.PRIMARY_KEY if caller_key else FollowUpKeySource.WRITE_PREDICATE
    )
    assert plan.scope is ReturningScope.SINGLE
    assert plan.consistency is ReturningConsistency.NONE


@pytest.mark.parametrize("bulk", [False, True])
@pytest.mark.parametrize("caller_key", [False, True])
@pytest.mark.parametrize("primary_key", [None, INTEGER_KEY, GENERATED_KEY])
def test_delete_reads_before_the_write(dialect, bulk, caller_key, primary_key):
    suggestion = dialect.suggest_dml_returning(
        _request(
            primary_key=primary_key,
            caller_key=caller_key,
            bulk=bulk,
            operation=DMLOperation.DELETE,
        )
    )
    assert suggestion.writable is True
    assert suggestion.mechanism is ReturningMechanism.FOLLOW_UP
    assert suggestion.result is ReturningResult.ROW
    assert suggestion.scope is ReturningScope.SINGLE
    assert suggestion.consistency is ReturningConsistency.NONE
    plan = suggestion.follow_up
    assert plan is not None
    # The row is gone after the mutation, so the read must precede it.
    assert plan.timing is FollowUpTiming.BEFORE_WRITE
    assert plan.key_source is (
        FollowUpKeySource.PRIMARY_KEY if caller_key else FollowUpKeySource.WRITE_PREDICATE
    )
    assert plan.scope is ReturningScope.SINGLE
    assert plan.consistency is ReturningConsistency.NONE


@pytest.mark.parametrize("operation", ALL_OPERATIONS)
@pytest.mark.parametrize("caller_key", [False, True])
@pytest.mark.parametrize("natural_key", [False, True])
def test_follow_up_recipe_is_present_exactly_for_follow_up(
    dialect, operation, caller_key, natural_key
):
    suggestion = dialect.suggest_dml_returning(
        _request(operation=operation, caller_key=caller_key, natural_key=natural_key)
    )
    has_recipe = suggestion.mechanism is ReturningMechanism.FOLLOW_UP
    assert (suggestion.follow_up is not None) is has_recipe

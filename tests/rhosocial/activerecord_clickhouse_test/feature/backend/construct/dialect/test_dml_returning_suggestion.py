# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/dialect/test_dml_returning_suggestion.py
"""ClickHouse's insert-return suggestion: follow-up SELECT or nothing.

ClickHouse has no RETURNING clause and no last_insert_id, so the only
mechanism it can offer is a second SELECT keyed by a natural key or a
caller-supplied primary key. A view is refused, and a keyless table is
writable but cannot hand the new row back.
"""

import pytest

from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect
from rhosocial.activerecord.backend.impl.clickhouse.suggestion import (
    ClickHouseDMLReturningSuggestionMixin,
)
from rhosocial.activerecord.backend.suggestion import (
    DMLReturningRequest,
    DMLReturningSuggestion,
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

SUGGESTION_MODULE = (
    "rhosocial.activerecord.backend.impl.clickhouse.suggestion"
    ".dml_returning_suggestion"
)

INTEGER_KEY = PrimaryKeyShape(columns=("id",), integer=True, database_generated=False)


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
):
    return DMLReturningRequest(
        object_kind=object_kind,
        primary_key=primary_key,
        natural_key=natural_key,
        caller_key=caller_key,
        bulk=bulk,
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


@pytest.mark.parametrize("natural_key", [False, True])
@pytest.mark.parametrize("caller_key", [False, True])
@pytest.mark.parametrize("bulk", [False, True])
def test_view_is_never_writable(dialect, natural_key, caller_key, bulk):
    suggestion = dialect.suggest_dml_returning(
        _request(
            object_kind=ObjectKind.VIEW,
            natural_key=natural_key,
            caller_key=caller_key,
            bulk=bulk,
        )
    )
    assert suggestion.writable is False
    assert suggestion.mechanism is ReturningMechanism.NONE
    assert suggestion.result is ReturningResult.NONE
    assert suggestion.columns is ReturningColumns.NONE
    assert suggestion.value_type is ReturningValueType.NONE
    assert suggestion.scope is ReturningScope.NONE
    assert suggestion.consistency is ReturningConsistency.NONE


@pytest.mark.parametrize("bulk", [False, True])
@pytest.mark.parametrize("primary_key", [None, INTEGER_KEY])
def test_table_without_a_key_has_no_mechanism(dialect, bulk, primary_key):
    suggestion = dialect.suggest_dml_returning(
        _request(primary_key=primary_key, bulk=bulk)
    )
    assert suggestion.writable is True
    assert suggestion.mechanism is ReturningMechanism.NONE
    assert suggestion.result is ReturningResult.NONE
    assert suggestion.columns is ReturningColumns.NONE
    assert suggestion.value_type is ReturningValueType.NONE
    assert suggestion.scope is ReturningScope.NONE
    assert suggestion.consistency is ReturningConsistency.NONE


@pytest.mark.parametrize("bulk", [False, True])
@pytest.mark.parametrize("key_kind", ["natural_key", "caller_key", "both"])
def test_keyed_table_follows_up_with_a_select(dialect, bulk, key_kind):
    suggestion = dialect.suggest_dml_returning(
        _request(
            natural_key=key_kind in ("natural_key", "both"),
            caller_key=key_kind in ("caller_key", "both"),
            bulk=bulk,
        )
    )
    assert suggestion.writable is True
    assert suggestion.mechanism is ReturningMechanism.FOLLOW_UP
    assert suggestion.result is ReturningResult.ROW
    assert suggestion.columns is ReturningColumns.ANY
    assert suggestion.value_type is ReturningValueType.ANY
    assert suggestion.scope is ReturningScope.SINGLE
    # No general multi-statement transaction; the read is best effort.
    assert suggestion.consistency is ReturningConsistency.NONE


@pytest.mark.parametrize("bulk", [False, True])
def test_generated_key_answers_through_last_insert_id(dialect, bulk):
    """ClickHouse generates the snowflake id and reports it as last_insert_id."""
    generated = PrimaryKeyShape(columns=("id",), integer=True, database_generated=True)
    suggestion = dialect.suggest_dml_returning(
        _request(primary_key=generated, bulk=bulk)
    )
    assert suggestion.mechanism is ReturningMechanism.LAST_INSERT_ID
    assert suggestion.result is ReturningResult.SCALAR
    assert suggestion.columns is ReturningColumns.PRIMARY_KEY_ONLY
    assert suggestion.value_type is ReturningValueType.INTEGER
    assert suggestion.scope is (
        ReturningScope.FIRST_OF_BATCH if bulk else ReturningScope.SINGLE
    )

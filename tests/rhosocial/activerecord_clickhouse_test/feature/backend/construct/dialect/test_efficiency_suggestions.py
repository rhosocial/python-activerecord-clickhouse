# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/dialect/test_efficiency_suggestions.py
"""ClickHouse's efficiency answers: index types, isolation levels, concatenation.

These are the backend's own facts: the skip-index catalogue it publishes, the
empty isolation collection (no ACID transactions) with its reason, and the
``concat`` function it renders for string concatenation.
"""

import pytest
from rhosocial.activerecord.backend.suggestion import (
    ConcatenationMechanism,
    IndexTypeRequest,
    IndexTypeSuggestion,
    IndexTypeVerdict,
    IsolationLevelsSuggestion,
    IsolationVerdict,
    SuggestionAnswerStatus,
    SuggestionValueState,
    StringConcatenationRequest,
    StringConcatenationSuggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    IndexTypeSuggestionSupport,
    IsolationLevelsSuggestionSupport,
    StringConcatenationSuggestionSupport,
)
from rhosocial.activerecord.backend.transaction import IsolationLevel

from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


@pytest.fixture
def dialect():
    return ClickHouseDialect((26, 7, 3))


def test_the_dialect_answers_the_three_efficiency_protocols(dialect):
    assert isinstance(dialect, IndexTypeSuggestionSupport)
    assert isinstance(dialect, IsolationLevelsSuggestionSupport)
    assert isinstance(dialect, StringConcatenationSuggestionSupport)


def test_index_catalogue_is_the_skip_index_families(dialect):
    from rhosocial.activerecord.backend.impl.clickhouse.suggestion.index_suggestion import (
        CLICKHOUSE_INDEX_TYPES,
    )

    answer = dialect.suggest_index_types()
    assert isinstance(answer, IndexTypeSuggestion)
    assert answer.types == CLICKHOUSE_INDEX_TYPES
    assert answer.state is SuggestionValueState.ABSENT


def test_an_available_index_preference_is_honoured(dialect):
    answer = dialect.suggest_index_types(
        IndexTypeRequest(preferred="minmax", strict=True)
    )
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.type == "MINMAX"
    assert answer.verdict("minmax") is IndexTypeVerdict.LISTED


def test_an_unavailable_index_preference_is_refused_under_strict(dialect):
    answer = dialect.suggest_index_types(
        IndexTypeRequest(preferred="rtree", strict=True)
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives == answer.types
    assert answer.reason


def test_isolation_levels_are_empty_and_explained(dialect):
    answer = dialect.suggest_isolation_levels()
    assert isinstance(answer, IsolationLevelsSuggestion)
    assert answer.levels == ()
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.reason
    assert answer.verdict(IsolationLevel.READ_COMMITTED) is IsolationVerdict.ABSENT


def test_string_concatenation_uses_concat(dialect):
    answer = dialect.suggest_string_concatenation()
    assert isinstance(answer, StringConcatenationSuggestion)
    assert answer.mechanism is ConcatenationMechanism.FUNCTION
    assert answer.function == "concat"
    assert answer.function in dialect.suggest_functions().functions


def test_the_operator_preference_is_refused_under_strict(dialect):
    answer = dialect.suggest_string_concatenation(
        StringConcatenationRequest(
            preferred=ConcatenationMechanism.OPERATOR, strict=True
        )
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.alternatives == (ConcatenationMechanism.FUNCTION,)
    assert answer.reason

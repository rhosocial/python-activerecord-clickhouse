# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/dialect/test_type_suggestion_entries.py
"""The type suggestions answer with the shared status/state vocabulary.

Every type answer is one of the core value objects with ``status`` and
``state``; the retired ``published`` flag no longer exists. A table's
``verdict`` reports an entry's status/state pair, and an unlisted key is an
absent answer rather than a third publication state.

The adapter half of the triad lives on the backend (it needs the adapter
registry); its shared contract is bridged under ``construct/suggestion``.
"""

import pytest
from rhosocial.activerecord.backend.suggestion.definitions import (
    ColumnTypeSuggestion,
    DataTypeSuggestion,
    SpecificColumnTypeSuggestion,
    SpecificDataTypeSuggestion,
    SubstituteTypeSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
)

from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


@pytest.fixture
def dialect():
    return ClickHouseDialect((26, 7, 3))


def test_every_dialect_type_answer_uses_the_shared_vocabulary(dialect):
    checks = (
        (dialect.suggest_column_types, ColumnTypeSuggestion),
        (dialect.suggest_specific_column_types, SpecificColumnTypeSuggestion),
        (dialect.suggest_data_types, DataTypeSuggestion),
        (dialect.suggest_specific_data_types, SpecificDataTypeSuggestion),
        (dialect.suggest_substitute_types, SubstituteTypeSuggestion),
    )
    for suggest, definition in checks:
        answer = suggest()
        assert isinstance(answer, definition), suggest.__name__
        assert isinstance(answer.status, SuggestionAnswerStatus), suggest.__name__
        assert isinstance(answer.state, SuggestionValueState), suggest.__name__
        assert not hasattr(answer, "published"), suggest.__name__


def test_the_specific_tables_are_empty_but_typed(dialect):
    for answer in (
        dialect.suggest_specific_column_types(),
        dialect.suggest_specific_data_types(),
    ):
        assert answer.table == {}
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.status is SuggestionAnswerStatus.SATISFIED


def test_a_data_type_table_lists_and_does_not_list(dialect):
    suggestion = dialect.suggest_data_types()
    entry = suggestion.table[int]
    assert entry.value is not None
    assert suggestion.verdict(int) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.VALUED,
    )

    class NotModelled:
        pass

    assert suggestion.verdict(NotModelled) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.ABSENT,
    )

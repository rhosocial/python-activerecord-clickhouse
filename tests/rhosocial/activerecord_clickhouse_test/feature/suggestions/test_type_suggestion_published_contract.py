# tests/rhosocial/activerecord_clickhouse_test/feature/suggestions/test_type_suggestion_published_contract.py
"""The collection suggestions distinguish listed, unlisted and unpublished.

A table can be a value in itself rather than a capability claim: an unpublished
answer is a third outcome, not a missing entry. The backend's own tables are
published; a table marked otherwise must say so through its verdict.
"""

import pytest
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.suggestion.definitions import (
    ColumnTypeSuggestion,
    DataAdapterSuggestion,
    DataTypeSuggestion,
    SpecificColumnTypeSuggestion,
    SpecificDataAdapterSuggestion,
    SpecificDataTypeSuggestion,
    SubstituteTypeSuggestion,
)

from rhosocial.activerecord.backend.impl.clickhouse.backend import ClickHouseBackend
from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


@pytest.fixture
def dialect():
    return ClickHouseDialect()


def test_every_collection_answer_is_published(dialect):
    backend = ClickHouseBackend()
    checks = (
        (dialect.suggest_column_types, ColumnTypeSuggestion),
        (dialect.suggest_specific_column_types, SpecificColumnTypeSuggestion),
        (dialect.suggest_data_types, DataTypeSuggestion),
        (dialect.suggest_specific_data_types, SpecificDataTypeSuggestion),
        (dialect.suggest_substitute_types, SubstituteTypeSuggestion),
        (backend.suggest_data_adapters, DataAdapterSuggestion),
        (backend.suggest_specific_data_adapters, SpecificDataAdapterSuggestion),
    )
    for suggest, definition in checks:
        answer = suggest()
        assert isinstance(answer, definition), suggest.__name__
        assert answer.published is True, suggest.__name__


def test_an_unpublished_data_type_table_has_a_third_verdict():
    suggestion = DataTypeSuggestion(table={int: IntegerType()}, published=False)
    assert suggestion.verdict(int) == "unpublished"
    assert suggestion.verdict(str) == "unpublished"


def test_an_unpublished_adapter_table_has_a_third_verdict():
    suggestion = DataAdapterSuggestion(table={int: (None, str)}, published=False)
    assert suggestion.verdict(int) == "unpublished"
    assert suggestion.verdict(str) == "unpublished"


def test_a_published_data_type_table_lists_and_does_not_list(dialect):
    suggestion = dialect.suggest_data_types()
    assert suggestion.verdict(int) == "listed"

    class NotModelled:
        pass

    assert suggestion.verdict(NotModelled) == "unlisted"

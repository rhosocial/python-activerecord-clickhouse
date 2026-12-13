# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/dialect/test_batch_limits_suggestion.py
"""ClickHouse states no static batch ceiling.

The engine has no per-statement bound-parameter limit; a statement is bounded
by runtime settings (``max_query_size``, ``max_ast_elements`` and
``max_expanded_ast_elements``) that an operator or a settings profile can
change. The suggestion must therefore answer ``None`` in every dimension and
let the caller keep its own batch size.
"""

import pytest
from rhosocial.activerecord.backend.suggestion import BatchLimitsSuggestion
from rhosocial.activerecord.backend.suggestion.protocols import (
    BatchLimitsSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.clickhouse.dialect import ClickHouseDialect


@pytest.fixture
def dialect():
    return ClickHouseDialect((26, 7, 3))


def test_dialect_answers_the_batch_limits_protocol(dialect):
    assert isinstance(dialect, BatchLimitsSuggestionSupport)


def test_every_batch_dimension_is_none(dialect):
    limits = dialect.suggest_batch_limits()
    assert isinstance(limits, BatchLimitsSuggestion)
    assert limits.max_rows is None
    assert limits.max_parameters is None
    assert limits.default_rows is None


@pytest.mark.parametrize("parameters_per_row", (0, 1, 7))
def test_rows_per_batch_answers_none(dialect, parameters_per_row):
    """No parameter count turns the runtime settings into a static row limit."""
    assert dialect.suggest_batch_limits().rows_per_batch(parameters_per_row) is None

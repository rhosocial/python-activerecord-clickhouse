# tests/rhosocial/activerecord_clickhouse_test/feature/rules/backend/conftest.py
from __future__ import annotations

import importlib

import pytest

from rhosocial.activerecord.testsuite.feature.rules.backend.support import impl_root_of
from rhosocial.activerecord.testsuite.feature.rules.contracts.subject import (
    ExpressionSubject,
    Root,
)
from rhosocial.activerecord.testsuite.feature.rules.contracts.suggestion import (
    SuggestionSubject,
)

IMPL = "rhosocial.activerecord.backend.impl.clickhouse"
PREFIX = "ClickHouse"


@pytest.fixture
def subject() -> ExpressionSubject:
    """clickhouse's namespace, described without spelling its root."""
    expression = importlib.import_module(f"{IMPL}.expression")
    root = impl_root_of(expression)
    return ExpressionSubject(
        label="clickhouse",
        roots=(Root("clickhouse", root, IMPL),),
        prefix=PREFIX,
        open_package_root=root,
        impl_module_prefix=IMPL,
    )


@pytest.fixture
def registry() -> object:
    """ClickHouse's published expression table: core's kinds plus its own."""
    module = importlib.import_module(f"{IMPL}.expression_registry")
    return module.CLICKHOUSE_EXPRESSION_REGISTRY


SUGGESTION_BASELINE = {
    "SUG-01": frozenset(
        {
            "general_suggestions.py::state=actions",
        }
    ),
    "SUG-03": frozenset(
        {
            "protocols/type.py::suggest_substitute_types",
        }
    ),
    "SUG-08": frozenset(
        {
            "suggestion/olap_common.py::suggest_olap->None",
        }
    ),
}


@pytest.fixture
def suggestion_subject() -> SuggestionSubject:
    """This backend's suggestion tree, described by its own package."""
    suggestion = importlib.import_module(f"{IMPL}.suggestion")
    backend = impl_root_of(suggestion)
    label = IMPL.rsplit(".", 1)[-1]
    return SuggestionSubject(label=label, roots=(Root(label, backend, IMPL),))


@pytest.fixture
def suggestion_baseline():
    """This backend's pinned suggestion-shape violations."""
    return SUGGESTION_BASELINE

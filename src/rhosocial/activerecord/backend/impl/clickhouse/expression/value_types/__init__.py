# rhosocial/activerecord/backend/impl/clickhouse/expression/value_types/__init__.py
"""Lazy re-exports of ClickHouse ``value_types`` expressions (PEP 562).

Leaf modules are imported on first attribute access, never at package import
time. Public names stay reachable from this package exactly as before."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'ClickHouseJSONArrayExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'ClickHouseJSONContainsExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'ClickHouseJSONExtractExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'ClickHouseJSONObjectExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'ClickHouseJSONRemoveExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'ClickHouseJSONSearchExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'ClickHouseJSONSetExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'ClickHouseJSONTypeExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'ClickHouseJSONUnquoteExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'ClickHouseJSONValidExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'ClickHouseRowCountDistinctWildcard': 'rhosocial.activerecord.backend.impl.clickhouse.expression.value_types.wildcard',
    'RowCountWildcard': 'rhosocial.activerecord.backend.impl.clickhouse.expression.value_types.wildcard',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.clickhouse.expression.value_types.wildcard',
}

__all__ = [
    'ClickHouseJSONArrayExpression',
    'ClickHouseJSONContainsExpression',
    'ClickHouseJSONExtractExpression',
    'ClickHouseJSONObjectExpression',
    'ClickHouseJSONRemoveExpression',
    'ClickHouseJSONSearchExpression',
    'ClickHouseJSONSetExpression',
    'ClickHouseJSONTypeExpression',
    'ClickHouseJSONUnquoteExpression',
    'ClickHouseJSONValidExpression',
    'ClickHouseRowCountDistinctWildcard',
]


def __getattr__(name):
    """Resolve a public name from this namespace lazily (no import cycles)."""
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = importlib.import_module(module_name)
    value = vars(module)[name]
    globals()[name] = value
    return value

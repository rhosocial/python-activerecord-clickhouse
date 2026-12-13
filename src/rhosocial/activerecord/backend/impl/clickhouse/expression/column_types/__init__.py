# rhosocial/activerecord/backend/impl/clickhouse/expression/column_types/__init__.py
"""Lazy re-exports of ClickHouse ``column_types`` expressions (PEP 562).

Leaf modules are imported on first attribute access, never at package import
time. Public names stay reachable from this package exactly as before."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'BaseExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.column_types.column',
    'ClickHouseColumnDefinition': 'rhosocial.activerecord.backend.impl.clickhouse.expression.column_types.column',
    'ClickHouseColumnOptions': 'rhosocial.activerecord.backend.impl.clickhouse.expression.column_types.column',
    'ClickHouseVectorColumn': 'rhosocial.activerecord.backend.impl.clickhouse.expression.column_types.column_types',
    'ColumnDefinition': 'rhosocial.activerecord.backend.impl.clickhouse.expression.column_types.column',
    'ColumnOptions': 'rhosocial.activerecord.backend.impl.clickhouse.expression.column_types.column',
    'Optional': 'rhosocial.activerecord.backend.impl.clickhouse.expression.column_types.column',
    'Sequence': 'rhosocial.activerecord.backend.impl.clickhouse.expression.column_types.column',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.clickhouse.expression.column_types.column',
    'VectorColumn': 'rhosocial.activerecord.backend.impl.clickhouse.expression.column_types.column_types',
}

__all__ = [
    'ClickHouseColumnDefinition',
    'ClickHouseColumnOptions',
    'ClickHouseVectorColumn',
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

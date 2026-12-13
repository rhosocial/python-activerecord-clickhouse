# rhosocial/activerecord/backend/impl/clickhouse/expression/sources/__init__.py
"""Lazy re-exports of ClickHouse ``sources`` expressions (PEP 562).

Leaf modules are imported on first attribute access, never at package import
time. Public names stay reachable from this package exactly as before."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'Any': 'rhosocial.activerecord.backend.impl.clickhouse.expression.sources.json_table',
    'BaseExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.sources.json_table',
    'ClickHouseBaseTableStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.table_statement',
    'ClickHouseJSONTableExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.sources.json_table',
    'ClickHouseTableStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.table_statement',
    'ClickHouseValuesStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.table_statement',
    'JSONTableColumn': 'rhosocial.activerecord.backend.impl.clickhouse.expression.sources.json_table',
    'List': 'rhosocial.activerecord.backend.impl.clickhouse.expression.sources.json_table',
    'NestedPath': 'rhosocial.activerecord.backend.impl.clickhouse.expression.sources.json_table',
    'Optional': 'rhosocial.activerecord.backend.impl.clickhouse.expression.sources.json_table',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.clickhouse.expression.sources.json_table',
    'Union': 'rhosocial.activerecord.backend.impl.clickhouse.expression.sources.json_table',
    'dataclass': 'rhosocial.activerecord.backend.impl.clickhouse.expression.sources.json_table',
}

__all__ = [
    'ClickHouseBaseTableStatement',
    'ClickHouseJSONTableExpression',
    'ClickHouseTableStatement',
    'ClickHouseValuesStatement',
    'JSONTableColumn',
    'NestedPath',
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

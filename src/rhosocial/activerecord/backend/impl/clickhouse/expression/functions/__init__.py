# rhosocial/activerecord/backend/impl/clickhouse/expression/functions/__init__.py
"""Lazy re-exports of ClickHouse ``functions`` expressions (PEP 562).

Leaf modules are imported on first attribute access, never at package import
time. Public names stay reachable from this package exactly as before."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'AliasableMixin': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.engine_function',
    'Any': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'ClickHouseCreateSpatialIndexStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.spatial',
    'ClickHouseEngineFunctionExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.engine_function',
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
    'ClickHouseMatchAgainstExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.match_against',
    'ClickHouseSTAsGeoJSONExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.spatial',
    'ClickHouseSTAsTextExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.spatial',
    'ClickHouseSTContainsExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.spatial',
    'ClickHouseSTDistanceExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.spatial',
    'ClickHouseSTGeomFromTextExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.spatial',
    'ClickHouseSTGeomFromWKBExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.spatial',
    'ClickHouseSTWithinExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.spatial',
    'ClickHouseSpatialLiteralExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.spatial',
    'ComparisonMixin': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'Dict': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'List': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.json',
    'MatchAgainstMode': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.match_against',
    'Optional': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.engine_function',
    'SQLValue': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.engine_function',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.engine_function',
    'Tuple': 'rhosocial.activerecord.backend.impl.clickhouse.expression.functions.engine_function',
}

__all__ = [
    'ClickHouseCreateSpatialIndexStatement',
    'ClickHouseEngineFunctionExpression',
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
    'ClickHouseMatchAgainstExpression',
    'ClickHouseSTAsGeoJSONExpression',
    'ClickHouseSTAsTextExpression',
    'ClickHouseSTContainsExpression',
    'ClickHouseSTDistanceExpression',
    'ClickHouseSTGeomFromTextExpression',
    'ClickHouseSTGeomFromWKBExpression',
    'ClickHouseSTWithinExpression',
    'ClickHouseSpatialLiteralExpression',
    'MatchAgainstMode',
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

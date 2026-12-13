# rhosocial/activerecord/backend/impl/clickhouse/expression/introspection/__init__.py
"""Lazy re-exports of ClickHouse ``introspection`` expressions (PEP 562).

Leaf modules are imported on first attribute access, never at package import
time. Public names stay reachable from this package exactly as before."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'BaseExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseAsynchronousMetricsQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseClusterListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseConnectionGaugesQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseConnectionProbeQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseConstraintStateListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseCurrentUserQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseDatabaseTotalSizeQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseDictionaryListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseDiskListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseEventsQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseFunctionListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseGrantListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseIndexStateListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseIntrospectionUserListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseMaterializedViewListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseMetricsQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseProcessListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseProjectionListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseQuotaListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseReplicaListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseRoleGrantListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseRoleListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseRowCountQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseSchemaListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseServerSettingQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseServerSettingsQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseSettingQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseSettingsQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseTableCountQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseTableEngineQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseTablePartitionsQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'ClickHouseUserListQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'ClickHouseVersionQuery': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'List': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'Optional': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
    'Sequence': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.status',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.clickhouse.expression.introspection.introspection',
}

__all__ = [
    'ClickHouseAsynchronousMetricsQuery',
    'ClickHouseClusterListQuery',
    'ClickHouseConnectionGaugesQuery',
    'ClickHouseConnectionProbeQuery',
    'ClickHouseConstraintStateListQuery',
    'ClickHouseCurrentUserQuery',
    'ClickHouseDatabaseTotalSizeQuery',
    'ClickHouseDictionaryListQuery',
    'ClickHouseDiskListQuery',
    'ClickHouseEventsQuery',
    'ClickHouseFunctionListQuery',
    'ClickHouseGrantListQuery',
    'ClickHouseIndexStateListQuery',
    'ClickHouseIntrospectionUserListQuery',
    'ClickHouseMaterializedViewListQuery',
    'ClickHouseMetricsQuery',
    'ClickHouseProcessListQuery',
    'ClickHouseProjectionListQuery',
    'ClickHouseQuotaListQuery',
    'ClickHouseReplicaListQuery',
    'ClickHouseRoleGrantListQuery',
    'ClickHouseRoleListQuery',
    'ClickHouseRowCountQuery',
    'ClickHouseSchemaListQuery',
    'ClickHouseServerSettingQuery',
    'ClickHouseServerSettingsQuery',
    'ClickHouseSettingQuery',
    'ClickHouseSettingsQuery',
    'ClickHouseTableCountQuery',
    'ClickHouseTableEngineQuery',
    'ClickHouseTablePartitionsQuery',
    'ClickHouseUserListQuery',
    'ClickHouseVersionQuery',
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

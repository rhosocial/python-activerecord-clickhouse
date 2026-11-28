# rhosocial/activerecord/backend/impl/clickhouse/expression/operators/__init__.py
"""Lazy re-exports of ClickHouse ``operators`` expressions (PEP 562).

Leaf modules are imported on first attribute access, never at package import
time. Public names stay reachable from this package exactly as before."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'AddColumnAction': 'rhosocial.activerecord.backend.impl.clickhouse.expression.operators.alter_column',
    'CheckTableOption': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.maintenance',
    'ChecksumTableOption': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.maintenance',
    'ClickHouseAddColumnAction': 'rhosocial.activerecord.backend.impl.clickhouse.expression.operators.alter_column',
    'ClickHouseAnalyzeTableExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.maintenance',
    'ClickHouseAttachPartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.partition_maintenance',
    'ClickHouseCheckTableExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.maintenance',
    'ClickHouseChecksumTableExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.maintenance',
    'ClickHouseClearInPartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.partition_maintenance',
    'ClickHouseDetachPartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.partition_maintenance',
    'ClickHouseDropPartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.partition_maintenance',
    'ClickHouseFreezePartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.partition_maintenance',
    'ClickHouseMovePartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.partition_maintenance',
    'ClickHouseOptimizePartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.partition_maintenance',
    'ClickHouseOptimizeTableExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.maintenance',
    'ClickHouseRepairTableExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.maintenance',
    'ClickHouseReplacePartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.partition_maintenance',
    'ClickHouseTableMaintenanceStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.maintenance',
    'ClickHouseUnfreezePartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.partition_maintenance',
    'ColumnDefinition': 'rhosocial.activerecord.backend.impl.clickhouse.expression.operators.alter_column',
    'NoWriteToBinlogOption': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.maintenance',
    'Optional': 'rhosocial.activerecord.backend.impl.clickhouse.expression.operators.alter_column',
    'RepairTableOption': 'rhosocial.activerecord.backend.impl.clickhouse.expression.statements.maintenance',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.clickhouse.expression.operators.alter_column',
}

__all__ = [
    'CheckTableOption',
    'ChecksumTableOption',
    'ClickHouseAddColumnAction',
    'ClickHouseAnalyzeTableExpression',
    'ClickHouseAttachPartitionStatement',
    'ClickHouseCheckTableExpression',
    'ClickHouseChecksumTableExpression',
    'ClickHouseClearInPartitionStatement',
    'ClickHouseDetachPartitionStatement',
    'ClickHouseDropPartitionStatement',
    'ClickHouseFreezePartitionStatement',
    'ClickHouseMovePartitionStatement',
    'ClickHouseOptimizePartitionStatement',
    'ClickHouseOptimizeTableExpression',
    'ClickHouseRepairTableExpression',
    'ClickHouseReplacePartitionStatement',
    'ClickHouseTableMaintenanceStatement',
    'ClickHouseUnfreezePartitionStatement',
    'NoWriteToBinlogOption',
    'RepairTableOption',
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

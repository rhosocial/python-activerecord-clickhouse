# rhosocial/activerecord/backend/impl/clickhouse/expression/query_parts/__init__.py
"""Lazy re-exports of ClickHouse ``query_parts`` expressions (PEP 562).

Leaf modules are imported on first attribute access, never at package import
time. Public names stay reachable from this package exactly as before."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'Any': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.storage_option',
    'BaseExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.optimizer_hint',
    'CLICKHOUSE_STORAGE_CLAUSE_ORDER': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.storage_option',
    'ClickHouseAttachPartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.partition',
    'ClickHouseClearInPartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.partition',
    'ClickHouseCreateTableOptions': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.create_table_options',
    'ClickHouseDetachPartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.partition',
    'ClickHouseDropPartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.partition',
    'ClickHouseEngineSpec': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.storage_option',
    'ClickHouseFreezePartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.partition',
    'ClickHouseMovePartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.partition',
    'ClickHouseOptimizePartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.partition',
    'ClickHouseOptimizerHintExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.optimizer_hint',
    'ClickHouseReplacePartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.partition',
    'ClickHouseSetting': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.storage_option',
    'ClickHouseStorageOptionKind': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.storage_option',
    'ClickHouseTableStorageOption': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.create_table_options',
    'ClickHouseTTLExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.storage_option',
    'ClickHouseUnfreezePartitionStatement': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.partition',
    'CreateTableOptions': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.create_table_options',
    'Enum': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.optimizer_hint',
    'List': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.optimizer_hint',
    'OptimizerHintType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.optimizer_hint',
    'Optional': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.create_table_options',
    'Sequence': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.create_table_options',
    'SetVarHint': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.optimizer_hint',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.create_table_options',
    'Tuple': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.storage_option',
    'Union': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.storage_option',
    'ClickHousePartitionIdExpression': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.partition',
    'annotations': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.create_table_options',
    'dataclass': 'rhosocial.activerecord.backend.impl.clickhouse.expression.query_parts.optimizer_hint',
}

__all__ = [
    'CLICKHOUSE_STORAGE_CLAUSE_ORDER',
    'ClickHouseAttachPartitionStatement',
    'ClickHouseClearInPartitionStatement',
    'ClickHouseCreateTableOptions',
    'ClickHouseDetachPartitionStatement',
    'ClickHouseDropPartitionStatement',
    'ClickHouseEngineSpec',
    'ClickHouseFreezePartitionStatement',
    'ClickHouseMovePartitionStatement',
    'ClickHouseOptimizePartitionStatement',
    'ClickHouseOptimizerHintExpression',
    'ClickHouseReplacePartitionStatement',
    'ClickHouseSetting',
    'ClickHouseStorageOptionKind',
    'ClickHouseTableStorageOption',
    'ClickHouseTTLExpression',
    'ClickHouseUnfreezePartitionStatement',
    'OptimizerHintType',
    'SetVarHint',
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

# rhosocial/activerecord/backend/impl/clickhouse/expression/types/__init__.py
"""Lazy re-exports of ClickHouse ``types`` expressions (PEP 562).

Leaf modules are imported on first attribute access, never at package import
time. Public names stay reachable from this package exactly as before."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'ArrayType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'BigIntType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'BinaryType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'BooleanType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseAggregateFunctionType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseArrayType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseBoolType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseDate32Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseDateTime64Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseDateTimeType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseDateType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseDecimal128Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseDecimal32Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseDecimal64Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseDecimalType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseEnum16Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseEnum8Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseFixedStringType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseFloat32Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseFloat64Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseGeometryCollectionType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseGeometryType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseIPv4Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseIPv6Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseInt16Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseInt32Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseInt64Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseInt8Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseJSONType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseLineStringType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseLowCardinalityType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseMapType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseMultiLineStringType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseMultiPointType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseMultiPolygonType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseNullableType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHousePointType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHousePolygonType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseSimpleAggregateFunctionType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseStringType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseTupleType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseUInt16Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseUInt32Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseUInt64Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseUInt8Type': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseUUIDType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'ClickHouseVectorType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'DataType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'DateType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'DecimalType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'DoubleType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'FloatType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'IntegerType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'JsonType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'LENGTH_PARAMETERS': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'List': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'Optional': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'PRECISION_PARAMETERS': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'SmallIntType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'TextType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'TimestampType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'TinyIntType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'TupleType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'UUIDType': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
    'annotations': 'rhosocial.activerecord.backend.impl.clickhouse.expression.types.types',
}

__all__ = [
    'ClickHouseAggregateFunctionType',
    'ClickHouseArrayType',
    'ClickHouseBoolType',
    'ClickHouseDate32Type',
    'ClickHouseDateTime64Type',
    'ClickHouseDateTimeType',
    'ClickHouseDateType',
    'ClickHouseDecimal128Type',
    'ClickHouseDecimal32Type',
    'ClickHouseDecimal64Type',
    'ClickHouseDecimalType',
    'ClickHouseEnum16Type',
    'ClickHouseEnum8Type',
    'ClickHouseFixedStringType',
    'ClickHouseFloat32Type',
    'ClickHouseFloat64Type',
    'ClickHouseGeometryCollectionType',
    'ClickHouseGeometryType',
    'ClickHouseIPv4Type',
    'ClickHouseIPv6Type',
    'ClickHouseInt16Type',
    'ClickHouseInt32Type',
    'ClickHouseInt64Type',
    'ClickHouseInt8Type',
    'ClickHouseJSONType',
    'ClickHouseLineStringType',
    'ClickHouseLowCardinalityType',
    'ClickHouseMapType',
    'ClickHouseMultiLineStringType',
    'ClickHouseMultiPointType',
    'ClickHouseMultiPolygonType',
    'ClickHouseNullableType',
    'ClickHousePointType',
    'ClickHousePolygonType',
    'ClickHouseSimpleAggregateFunctionType',
    'ClickHouseStringType',
    'ClickHouseTupleType',
    'ClickHouseUInt16Type',
    'ClickHouseUInt32Type',
    'ClickHouseUInt64Type',
    'ClickHouseUInt8Type',
    'ClickHouseUUIDType',
    'ClickHouseVectorType',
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

# rhosocial/activerecord/backend/impl/clickhouse/expression/objects/__init__.py
"""Lazy re-exports of ClickHouse ``objects`` expressions (PEP 562).

Leaf modules are imported on first attribute access, never at package import
time. Public names stay reachable from this package exactly as before."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'Any': 'rhosocial.activerecord.backend.impl.clickhouse.expression.objects.index',
    'ClickHouseIndexDefinition': 'rhosocial.activerecord.backend.impl.clickhouse.expression.objects.index',
    'IndexDefinition': 'rhosocial.activerecord.backend.impl.clickhouse.expression.objects.index',
    'List': 'rhosocial.activerecord.backend.impl.clickhouse.expression.objects.index',
    'Optional': 'rhosocial.activerecord.backend.impl.clickhouse.expression.objects.index',
    'annotations': 'rhosocial.activerecord.backend.impl.clickhouse.expression.objects.index',
}

__all__ = [
    'ClickHouseIndexDefinition',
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

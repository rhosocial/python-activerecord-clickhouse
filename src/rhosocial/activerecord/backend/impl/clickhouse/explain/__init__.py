# src/rhosocial/activerecord/backend/impl/clickhouse/explain/__init__.py
"""ClickHouse-specific EXPLAIN result types."""

from .types import ClickHouseExplainResult, ClickHouseExplainRow

__all__ = [
    "ClickHouseExplainResult",
    "ClickHouseExplainRow",
]

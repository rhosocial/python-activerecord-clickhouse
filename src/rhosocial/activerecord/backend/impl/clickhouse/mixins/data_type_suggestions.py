# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/data_type_suggestions.py
"""Backward-compatible re-export.

Moved to :mod:hosocial.activerecord.backend.impl.clickhouse.suggestion.data_type_suggestions
(fixed suggestion namespace). This shim is kept for one migration cycle only.
"""

from ..suggestion.data_type_suggestions import (
    CLICKHOUSE_DATA_TYPE_SUGGESTIONS,
    ClickHouseDataTypeSuggestionsMixin,
)

__all__ = ["CLICKHOUSE_DATA_TYPE_SUGGESTIONS", "ClickHouseDataTypeSuggestionsMixin"]

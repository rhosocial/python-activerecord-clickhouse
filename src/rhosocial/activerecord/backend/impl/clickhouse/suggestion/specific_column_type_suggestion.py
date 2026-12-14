# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/specific_column_type_suggestion.py
"""ClickHouse's backend-owned extra column-type suggestion answer.

The framework models the value classes it ships; a backend may add column
classes of its own. ClickHouse adds none, so this module answers with an empty
table. The answer lives in the fixed suggestion namespace; the column-type
mixin inherits it, and every import is kept local so this module never pulls
the backend or mixin package at import time (that would close an import cycle).
"""

from rhosocial.activerecord.backend.suggestion.definitions.column_types import (
    SpecificColumnTypeRequest,
    SpecificColumnTypeSuggestion,
)

__all__ = ["ClickHouseSpecificColumnTypeSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_SPECIFIC_COLUMN_TYPE_REQUEST = SpecificColumnTypeRequest()


class ClickHouseSpecificColumnTypeSuggestionMixin:
    """ClickHouse's own column classes, of which there are none."""

    def suggest_specific_column_types(
        self,
        request: SpecificColumnTypeRequest = _DEFAULT_SPECIFIC_COLUMN_TYPE_REQUEST,
    ) -> SpecificColumnTypeSuggestion:
        """No backend-owned specific column types."""
        return SpecificColumnTypeSuggestion.from_table({}, request)

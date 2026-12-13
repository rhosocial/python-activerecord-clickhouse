# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/specific_data_type_suggestion.py
"""ClickHouse's backend-owned extra data-type suggestion answer.

The framework models the value classes it ships; a backend may add types of its
own. ClickHouse adds none, so this module answers with an empty table. The
answer lives in the fixed suggestion namespace; the data-type mixin inherits it,
and every import is kept local so this module never pulls the backend or mixin
package at import time (that would close an import cycle).
"""
from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificDataTypeSuggestion,
)

__all__ = ["ClickHouseSpecificDataTypeSuggestionMixin"]


class ClickHouseSpecificDataTypeSuggestionMixin:
    """ClickHouse's own declarable types, of which there are none."""

    def suggest_specific_data_types(self) -> SpecificDataTypeSuggestion:
        """No backend-owned specific data types beyond the framework's value classes."""
        return SpecificDataTypeSuggestion(table={})

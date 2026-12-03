# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/extra_data_adapter_suggestion.py
"""ClickHouse's backend-owned extra data-adapter suggestion answer.

The framework models the value classes it ships; a backend may add types of its
own. ClickHouse adds none, so this module answers with an empty table. The
answer lives in the fixed suggestion namespace; the backend mixin inherits it,
and every import is kept local so this module never pulls the backend or mixin
package at import time (that would close an import cycle).
"""
from rhosocial.activerecord.backend.suggestion.definitions import (
    ExtraDataAdapterSuggestion,
)

__all__ = ["ClickHouseExtraDataAdapterSuggestionMixin"]


class ClickHouseExtraDataAdapterSuggestionMixin:
    """ClickHouse's own value types, of which there are none."""

    def suggest_extra_data_adapters(self) -> ExtraDataAdapterSuggestion:
        """No backend-owned adapter types beyond the framework's value classes."""
        return ExtraDataAdapterSuggestion(table={})

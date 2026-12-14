# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/specific_data_adapter_suggestion.py
"""ClickHouse's backend-owned extra data-adapter suggestion answer.

The framework models the value classes it ships; a backend may add types of its
own. ClickHouse adds none, so this module answers with an empty table. The
answer lives in the fixed suggestion namespace; the backend mixin inherits it,
and every import is kept local so this module never pulls the backend or mixin
package at import time (that would close an import cycle).
"""

from rhosocial.activerecord.backend.suggestion.definitions.data_adapters import (
    SpecificDataAdapterRequest,
    SpecificDataAdapterSuggestion,
    data_adapter_answer,
)

__all__ = ["ClickHouseSpecificDataAdapterSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_SPECIFIC_DATA_ADAPTER_REQUEST = SpecificDataAdapterRequest()


class ClickHouseSpecificDataAdapterSuggestionMixin:
    """ClickHouse's own value types, of which there are none."""

    def suggest_specific_data_adapters(
        self,
        request: SpecificDataAdapterRequest = _DEFAULT_SPECIFIC_DATA_ADAPTER_REQUEST,
    ) -> SpecificDataAdapterSuggestion:
        """No backend-owned adapter types beyond the framework's value classes."""
        return data_adapter_answer({}, request, SpecificDataAdapterSuggestion)

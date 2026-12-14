# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/specific_data_type_suggestion.py
"""ClickHouse's backend-owned extra data-type suggestion answer.

The framework models the value classes it ships; a backend may add types of its
own. ClickHouse adds none, so this module answers with an empty table. The
answer lives in the fixed suggestion namespace; the data-type mixin inherits it,
and every import is kept local so this module never pulls the backend or mixin
package at import time (that would close an import cycle).
"""

from rhosocial.activerecord.backend.suggestion.definitions.data_types import (
    SpecificDataTypeRequest,
    SpecificDataTypeSuggestion,
    data_type_answer,
)

__all__ = ["ClickHouseSpecificDataTypeSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_SPECIFIC_DATA_TYPE_REQUEST = SpecificDataTypeRequest()


class ClickHouseSpecificDataTypeSuggestionMixin:
    """ClickHouse's own declarable types, of which there are none."""

    def suggest_specific_data_types(
        self, request: SpecificDataTypeRequest = _DEFAULT_SPECIFIC_DATA_TYPE_REQUEST
    ) -> SpecificDataTypeSuggestion:
        """No backend-owned specific data types beyond the framework's value classes."""
        return data_type_answer({}, request, SpecificDataTypeSuggestion)

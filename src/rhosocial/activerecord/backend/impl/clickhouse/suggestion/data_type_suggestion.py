# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/data_type_suggestion.py
"""ClickHouse's suggested data-type answer: what a bare field is declared as.

The DDL half of the type answer, separate from ``.types`` (how a ``DataType``
is formatted) and ``.column_type_suggestion`` (what a column class can do). A
field that declares only a Python type gets one of these declarations.

The table itself is data and stays in :mod:`.data_type_suggestions` (its
original home); it is read lazily so this module can be imported without
waiting on the compatibility module's aggregate. The backend-owned extra table
has its own module, :mod:`.specific_data_type_suggestion`; this mixin inherits it
so an existing import reaches both methods.
"""

from rhosocial.activerecord.backend.suggestion.definitions.data_types import (
    DataTypeEntry,
    DataTypeRequest,
    DataTypeSuggestion,
    data_type_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)

from .specific_data_type_suggestion import (
    ClickHouseSpecificDataTypeSuggestionMixin,
)

__all__ = ["ClickHouseDataTypeSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_DATA_TYPE_REQUEST = DataTypeRequest()


class ClickHouseDataTypeSuggestionMixin(ClickHouseSpecificDataTypeSuggestionMixin):
    """ClickHouse's answer to "what declaration does a bare field get here"."""

    def suggest_data_types(
        self, request: DataTypeRequest = _DEFAULT_DATA_TYPE_REQUEST
    ) -> DataTypeSuggestion:
        """A fresh copy of :data:`CLICKHOUSE_DATA_TYPE_SUGGESTIONS`.

        Returning a copy is part of the protocol: a caller mutating the answer
        must not corrupt the table the next lookup reads. Every framework key
        is answered with a declaration the dialect formats.
        """
        from .data_type_suggestions import CLICKHOUSE_DATA_TYPE_SUGGESTIONS

        entries = {
            python_type: DataTypeEntry.valued(data_type)
            for python_type, data_type in CLICKHOUSE_DATA_TYPE_SUGGESTIONS.items()
            if data_type is not None
        }
        reports = type_property_reports(request.requested, request.requested)
        return data_type_answer(entries, request, DataTypeSuggestion, reports)

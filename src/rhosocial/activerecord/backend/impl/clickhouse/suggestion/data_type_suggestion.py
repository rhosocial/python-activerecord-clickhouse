# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/data_type_suggestion.py
"""ClickHouse's suggested data-type answer: what a bare field is declared as.

The DDL half of the type answer, separate from ``.types`` (how a ``DataType``
is rendered) and ``.column_type_suggestion`` (what a column class can do). A
field that declares only a Python type gets one of these declarations.

The table itself is data and stays in :mod:`.data_type_suggestions` (its
original home); it is read lazily so this module can be imported without
waiting on the compatibility module's aggregate. The backend-owned extra table
has its own module, :mod:`.specific_data_type_suggestion`; this mixin inherits it
so an existing import reaches both methods.
"""
from rhosocial.activerecord.backend.suggestion.definitions import (
    DataTypeSuggestion,
)

from .specific_data_type_suggestion import (
    ClickHouseSpecificDataTypeSuggestionMixin,
)

__all__ = ["ClickHouseDataTypeSuggestionMixin"]


class ClickHouseDataTypeSuggestionMixin(ClickHouseSpecificDataTypeSuggestionMixin):
    """ClickHouse's answer to "what declaration does a bare field get here"."""

    def suggest_data_types(self) -> DataTypeSuggestion:
        """A fresh copy of :data:`CLICKHOUSE_DATA_TYPE_SUGGESTIONS`.

        Returning a copy is part of the protocol: a caller mutating the answer
        must not corrupt the table the next lookup reads.
        """
        from .data_type_suggestions import CLICKHOUSE_DATA_TYPE_SUGGESTIONS

        return DataTypeSuggestion(table=dict(CLICKHOUSE_DATA_TYPE_SUGGESTIONS))

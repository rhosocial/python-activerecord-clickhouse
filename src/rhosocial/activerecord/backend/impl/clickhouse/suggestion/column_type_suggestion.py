# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/column_type_suggestion.py
"""ClickHouse's answer to "which column class does this annotation mean".

The Python-type -> column-class table itself is data and stays in
``rhosocial.activerecord.backend.impl.clickhouse.mixins.column_type``; it is
read lazily so this module never imports the mixin package at import time
(that would close an import cycle through ``clickhouse.mixins``).

The backend-owned extra table has its own module,
:mod:`.specific_column_type_suggestion`; this mixin inherits it, so an existing
import still reaches both methods.
"""

from rhosocial.activerecord.backend.suggestion.definitions.column_types import (
    ColumnTypeEntry,
    ColumnTypeRequest,
    ColumnTypeSuggestion,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    TypeFallback,
    type_property_reports,
)

from .specific_column_type_suggestion import (
    ClickHouseSpecificColumnTypeSuggestionMixin,
)

__all__ = ["ClickHouseColumnTypeSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_COLUMN_TYPE_REQUEST = ColumnTypeRequest()


class ClickHouseColumnTypeSuggestionMixin(ClickHouseSpecificColumnTypeSuggestionMixin):
    """ClickHouse's answer to "which column class does this annotation mean".

    Core deleted the old column-type mixin and offers no inherited table to
    fall back on, so this mixin stands alone as the answer for the full
    twenty-four-entry table. It inherits the backend-owned extra table from
    :class:`ClickHouseSpecificColumnTypeSuggestionMixin`.
    """

    def suggest_column_types(
        self, request: ColumnTypeRequest = _DEFAULT_COLUMN_TYPE_REQUEST
    ) -> ColumnTypeSuggestion:
        """A fresh copy of :data:`CLICKHOUSE_COLUMN_TYPES`, all twenty-four entries.

        Returning a copy is part of the protocol: a caller mutating the answer
        must not corrupt the table the next lookup reads. An entry with no
        column class is an explicit refusal with a typed fallback, never a
        bare ``None``.
        """
        from ..mixins.column_type import CLICKHOUSE_COLUMN_TYPES

        entries = {}
        for python_type, column_class in CLICKHOUSE_COLUMN_TYPES.items():
            if column_class is None:
                entries[python_type] = ColumnTypeEntry.refused(
                    (
                        TypeFallback.SUPPLY_DECLARATION,
                        TypeFallback.OTHER_COLUMN_CLASS,
                    ),
                    "ClickHouse has no column class for this annotation; "
                    "supply one with UseColumnType",
                )
            else:
                entries[python_type] = ColumnTypeEntry.valued(column_class)
        reports = type_property_reports(request.requested, request.requested)
        return ColumnTypeSuggestion.from_table(entries, request, reports)

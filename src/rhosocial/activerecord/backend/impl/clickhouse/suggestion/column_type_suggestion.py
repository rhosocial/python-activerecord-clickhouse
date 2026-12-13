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
from rhosocial.activerecord.backend.suggestion.definitions import (
    ColumnTypeSuggestion,
)

from .specific_column_type_suggestion import (
    ClickHouseSpecificColumnTypeSuggestionMixin,
)

__all__ = ["ClickHouseColumnTypeSuggestionMixin"]


class ClickHouseColumnTypeSuggestionMixin(ClickHouseSpecificColumnTypeSuggestionMixin):
    """ClickHouse's answer to "which column class does this annotation mean".

    Core deleted the old column-type mixin and offers no inherited table to
    fall back on, so this mixin stands alone as the answer for the full
    twenty-four-entry table. It inherits the backend-owned extra table from
    :class:`ClickHouseSpecificColumnTypeSuggestionMixin`.
    """

    def suggest_column_types(self) -> ColumnTypeSuggestion:
        """A fresh copy of :data:`CLICKHOUSE_COLUMN_TYPES`, all twenty-four entries.

        Returning a copy is part of the protocol: a caller mutating the answer
        must not corrupt the table the next lookup reads.
        """
        from ..mixins.column_type import CLICKHOUSE_COLUMN_TYPES

        return ColumnTypeSuggestion(table=dict(CLICKHOUSE_COLUMN_TYPES))

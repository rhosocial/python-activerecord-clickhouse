# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/column_type_suggestion.py
"""ClickHouse's answer to "which column class does this annotation mean".

The Python-type -> column-class table itself is data and stays in
``rhosocial.activerecord.backend.impl.clickhouse.mixins.column_type``; it is
read lazily so this module never imports the mixin package at import time
(that would close an import cycle through ``clickhouse.mixins``).
"""
from rhosocial.activerecord.backend.suggestion.definitions import (
    ColumnTypeSuggestion,
    ExtraColumnTypeSuggestion,
)

__all__ = ["ClickHouseColumnTypeSuggestionMixin"]


class ClickHouseColumnTypeSuggestionMixin:
    """ClickHouse's answer to "which column class does this annotation mean".

    Core deleted the old column-type mixin and offers no inherited table to
    fall back on, so this mixin stands alone. It owns both members of
    ``ColumnTypeSuggestionSupport``: the full twenty-four-entry table and an
    empty backend-owned table.
    """

    def suggest_column_types(self) -> ColumnTypeSuggestion:
        """A fresh copy of :data:`CLICKHOUSE_COLUMN_TYPES`, all twenty-four entries.

        Returning a copy is part of the protocol: a caller mutating the answer
        must not corrupt the table the next lookup reads.
        """
        from ..mixins.column_type import CLICKHOUSE_COLUMN_TYPES

        return ColumnTypeSuggestion(table=dict(CLICKHOUSE_COLUMN_TYPES))

    def suggest_extra_column_types(self) -> ExtraColumnTypeSuggestion:
        """No backend-owned extra column types."""
        return ExtraColumnTypeSuggestion(table={})
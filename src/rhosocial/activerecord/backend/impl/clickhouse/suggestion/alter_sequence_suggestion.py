# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/alter_sequence_suggestion.py
"""ClickHouse's per-operation ALTER sequence suggestions.

ClickHouse has no sequence object at all, so creating, dropping or altering
one is refused with the migration route rather than formatted as SQL the server
does not parse.
"""

from __future__ import annotations

from ....suggestion import (
    AlterAlterSequenceRequest,
    AlterAlterSequenceSuggestion,
    AlterCreateSequenceRequest,
    AlterCreateSequenceSuggestion,
    AlterDropSequenceRequest,
    AlterDropSequenceSuggestion,
)
from ._alter_common import ClickHouseAlterSuggestionBase

__all__ = ["ClickHouseAlterSequenceSuggestionMixin"]

#: The reason every sequence-family operation shares.
_NO_SEQUENCES = "ClickHouse has no sequence objects"


class ClickHouseAlterSequenceSuggestionMixin(ClickHouseAlterSuggestionBase):
    """Refuse ClickHouse's sequence-family ALTER operations."""

    def suggest_alter_create_sequence(
        self, request: AlterCreateSequenceRequest
    ) -> AlterCreateSequenceSuggestion:
        if self._alter_table(request) is None:
            return self._alter_table_refusal(request, AlterCreateSequenceSuggestion)
        return self._alter_refused(request, AlterCreateSequenceSuggestion, reason=_NO_SEQUENCES)

    def suggest_alter_drop_sequence(
        self, request: AlterDropSequenceRequest
    ) -> AlterDropSequenceSuggestion:
        if self._alter_table(request) is None:
            return self._alter_table_refusal(request, AlterDropSequenceSuggestion)
        return self._alter_refused(request, AlterDropSequenceSuggestion, reason=_NO_SEQUENCES)

    def suggest_alter_alter_sequence(
        self, request: AlterAlterSequenceRequest
    ) -> AlterAlterSequenceSuggestion:
        if self._alter_table(request) is None:
            return self._alter_table_refusal(request, AlterAlterSequenceSuggestion)
        return self._alter_refused(request, AlterAlterSequenceSuggestion, reason=_NO_SEQUENCES)

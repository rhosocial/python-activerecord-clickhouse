# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/alter_table_options_suggestion.py
"""ClickHouse's ALTER table-options suggestion.

The storage model (engine, sorting key, partition key, TTL) is declared on the
CREATE TABLE statement; ClickHouse has no portable ALTER expression for it, so
the operation is refused pointing at the other clause it would live in.
"""

from __future__ import annotations

from ....suggestion import (
    AlterTableOptionsRequest,
    AlterTableOptionsSuggestion,
    ChangePointFallback,
)
from ._alter_common import ClickHouseAlterSuggestionBase

__all__ = ["ClickHouseAlterTableOptionsSuggestionMixin"]


class ClickHouseAlterTableOptionsSuggestionMixin(ClickHouseAlterSuggestionBase):
    """Refuse an ALTER of ClickHouse's storage-model table options."""

    def suggest_alter_table_options(
        self, request: AlterTableOptionsRequest
    ) -> AlterTableOptionsSuggestion:
        if self._alter_table(request) is None:
            return self._alter_table_refusal(request, AlterTableOptionsSuggestion)
        return self._alter_refused(
            request,
            AlterTableOptionsSuggestion,
            reason=("ClickHouse engine/partition-key options have no portable ALTER " "expression"),
            fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
        )

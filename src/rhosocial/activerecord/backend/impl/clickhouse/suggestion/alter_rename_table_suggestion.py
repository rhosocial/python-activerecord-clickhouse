# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/alter_rename_table_suggestion.py
"""ClickHouse's ALTER rename-table suggestion.

``RENAME TABLE`` is native, and the request names the target table as a plain
string.  The dialect's ``supports_rename_table`` probe gates it.
"""

from __future__ import annotations

from ....expression.statements import AlterTableStatement, RenameTableAction
from ....suggestion import (
    AlterRenameTableRequest,
    AlterRenameTableSuggestion,
    AlterStep,
    AlterStepRole,
    AlterTableProperty,
)
from ._alter_common import ClickHouseAlterSuggestionBase

__all__ = ["ClickHouseAlterRenameTableSuggestionMixin"]


class ClickHouseAlterRenameTableSuggestionMixin(ClickHouseAlterSuggestionBase):
    """Answer ClickHouse's native table rename."""

    def suggest_alter_rename_table(
        self, request: AlterRenameTableRequest
    ) -> AlterRenameTableSuggestion:
        table = self._alter_table(request)
        if table is None:
            return self._alter_table_refusal(request, AlterRenameTableSuggestion)
        if not self.supports_rename_table():
            return self._alter_refused(
                request,
                AlterRenameTableSuggestion,
                reason="this dialect cannot rename a table",
            )
        statement = AlterTableStatement(
            self,
            table,
            RenameTableAction(self, table.name, request.new_name),
        )
        return self._alter_valued(
            request,
            AlterRenameTableSuggestion,
            (AlterStep(AlterStepRole.RENAME_TABLE, statement, target=request.new_name),),
            honoured=(AlterTableProperty.TABLE, AlterTableProperty.TRANSACTIONAL),
        )

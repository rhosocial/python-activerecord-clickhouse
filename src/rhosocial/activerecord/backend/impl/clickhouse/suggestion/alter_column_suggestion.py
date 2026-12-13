# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/alter_column_suggestion.py
"""ClickHouse's per-operation ALTER column suggestions.

ClickHouse adds, drops, renames and modifies a column in place.  A reorder has
no modelled expression payload here, so it is refused with the route it leaves
(a migration that rewrites the table).
"""

from __future__ import annotations

from ....expression.statements import (
    AddColumnAction,
    AlterTableStatement,
    DropColumnAction,
    ModifyColumnAction,
    RenameColumnAction,
)
from ....suggestion import (
    AlterAddColumnRequest,
    AlterAddColumnSuggestion,
    AlterDropColumnRequest,
    AlterDropColumnSuggestion,
    AlterModifyColumnRequest,
    AlterModifyColumnSuggestion,
    AlterRenameColumnRequest,
    AlterRenameColumnSuggestion,
    AlterReorderColumnRequest,
    AlterReorderColumnSuggestion,
    AlterStep,
    AlterStepRole,
    AlterTableProperty,
    ChangePointFallback,
)
from ._alter_common import ClickHouseAlterSuggestionBase

__all__ = ["ClickHouseAlterColumnSuggestionMixin"]


class ClickHouseAlterColumnSuggestionMixin(ClickHouseAlterSuggestionBase):
    """Answer ClickHouse's per-column ALTER operations."""

    def suggest_alter_add_column(self, request: AlterAddColumnRequest) -> AlterAddColumnSuggestion:
        table = self._alter_table(request)
        if table is None:
            return self._alter_table_refusal(request, AlterAddColumnSuggestion)
        if request.declaration is None:
            return self._alter_refused(
                request,
                AlterAddColumnSuggestion,
                reason="ADD COLUMN needs a column declaration",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if request.if_not_exists and not self.supports_add_column_if_not_exists():
            return self._alter_refused(
                request,
                AlterAddColumnSuggestion,
                reason="this dialect has no ADD COLUMN IF NOT EXISTS",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        statement = AlterTableStatement(
            self,
            table,
            AddColumnAction(
                self,
                request.declaration,
                if_not_exists=request.if_not_exists or None,
            ),
        )
        honoured = [AlterTableProperty.COLUMNS, AlterTableProperty.TRANSACTIONAL]
        reasons = {}
        if request.position is None:
            honoured.append(AlterTableProperty.ORDER)
        else:
            reasons[AlterTableProperty.ORDER] = (
                "ClickHouse ADD COLUMN positioning is not modelled by this suggestion"
            )
        return self._alter_valued(
            request,
            AlterAddColumnSuggestion,
            (AlterStep(AlterStepRole.ADD_COLUMN, statement),),
            honoured=honoured,
            reasons=reasons,
        )

    def suggest_alter_drop_column(
        self, request: AlterDropColumnRequest
    ) -> AlterDropColumnSuggestion:
        table = self._alter_table(request)
        if table is None:
            return self._alter_table_refusal(request, AlterDropColumnSuggestion)
        if not self.supports_drop_column():
            return self._alter_refused(
                request,
                AlterDropColumnSuggestion,
                reason="this dialect cannot drop a column",
            )
        if request.if_exists and not self.supports_drop_column_if_exists():
            return self._alter_refused(
                request,
                AlterDropColumnSuggestion,
                reason="this dialect has no DROP COLUMN IF EXISTS",
            )
        statement = AlterTableStatement(
            self,
            table,
            DropColumnAction(self, request.name, if_exists=request.if_exists or None),
        )
        return self._alter_valued(
            request,
            AlterDropColumnSuggestion,
            (AlterStep(AlterStepRole.DROP_COLUMN, statement, target=request.name),),
            honoured=(AlterTableProperty.COLUMNS, AlterTableProperty.TRANSACTIONAL),
        )

    def suggest_alter_rename_column(
        self, request: AlterRenameColumnRequest
    ) -> AlterRenameColumnSuggestion:
        table = self._alter_table(request)
        if table is None:
            return self._alter_table_refusal(request, AlterRenameColumnSuggestion)
        if not self.supports_rename_column():
            return self._alter_refused(
                request,
                AlterRenameColumnSuggestion,
                reason="ClickHouse RENAME COLUMN needs 21.1 or newer",
            )
        statement = AlterTableStatement(
            self,
            table,
            RenameColumnAction(self, old_name=request.name, new_name=request.new_name),
        )
        return self._alter_valued(
            request,
            AlterRenameColumnSuggestion,
            (AlterStep(AlterStepRole.RENAME_COLUMN, statement, target=request.new_name),),
            honoured=(AlterTableProperty.COLUMNS, AlterTableProperty.TRANSACTIONAL),
        )

    def suggest_alter_modify_column(
        self, request: AlterModifyColumnRequest
    ) -> AlterModifyColumnSuggestion:
        table = self._alter_table(request)
        if table is None:
            return self._alter_table_refusal(request, AlterModifyColumnSuggestion)
        if not self.supports_modify_column():
            return self._alter_refused(
                request,
                AlterModifyColumnSuggestion,
                reason="this dialect cannot modify a column in place",
            )
        if request.new_declaration is None:
            return self._alter_refused(
                request,
                AlterModifyColumnSuggestion,
                reason="MODIFY COLUMN needs the new column declaration",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        statement = AlterTableStatement(
            self,
            table,
            ModifyColumnAction(self, request.new_declaration),
        )
        return self._alter_valued(
            request,
            AlterModifyColumnSuggestion,
            (AlterStep(AlterStepRole.MODIFY_COLUMN, statement),),
            honoured=(AlterTableProperty.COLUMNS, AlterTableProperty.TRANSACTIONAL),
            requires_data=request.needs_backfill or request.data_change,
        )

    def suggest_alter_reorder_column(
        self, request: AlterReorderColumnRequest
    ) -> AlterReorderColumnSuggestion:
        table = self._alter_table(request)
        if table is None:
            return self._alter_table_refusal(request, AlterReorderColumnSuggestion)
        return self._alter_refused(
            request,
            AlterReorderColumnSuggestion,
            reason=(
                "ClickHouse column reordering has no modelled ALTER expression "
                "payload; rewrite the table in a migration"
            ),
        )

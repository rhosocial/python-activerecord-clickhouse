# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/alter_index_suggestion.py
"""ClickHouse's per-operation ALTER index suggestions.

ClickHouse adds and drops a data-skipping index by name.  It has no
``RENAME INDEX``: the same intent is served by dropping the old index and
adding the new one, so that answer names both operations instead of inventing
a statement.
"""

from __future__ import annotations

from ....expression.statements import IndexDefinition
from ....suggestion import (
    AlterAddIndexRequest,
    AlterAddIndexSuggestion,
    AlterDropIndexRequest,
    AlterDropIndexSuggestion,
    AlterRenameIndexRequest,
    AlterRenameIndexSuggestion,
    AlterStep,
    AlterStepRole,
    AlterTableOperation,
    AlterTableProperty,
    ChangePointFallback,
)
from ..expression.statements.index import ClickHouseAddIndexStatement, ClickHouseDropIndexStatement
from ._alter_common import ClickHouseAlterSuggestionBase

__all__ = ["ClickHouseAlterIndexSuggestionMixin"]


class ClickHouseAlterIndexSuggestionMixin(ClickHouseAlterSuggestionBase):
    """Answer ClickHouse's per-index ALTER operations."""

    def suggest_alter_add_index(self, request: AlterAddIndexRequest) -> AlterAddIndexSuggestion:
        table = self._alter_table(request)
        if table is None:
            return self._alter_table_refusal(request, AlterAddIndexSuggestion)
        if not self.supports_create_index():
            return self._alter_refused(
                request,
                AlterAddIndexSuggestion,
                reason="this dialect cannot create an index",
            )
        if request.declaration is None:
            return self._alter_refused(
                request,
                AlterAddIndexSuggestion,
                reason="ADD INDEX needs an index declaration",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        declaration = request.declaration
        if (
            isinstance(declaration, IndexDefinition)
            and declaration.if_not_exists
            and not self.supports_index_if_not_exists()
        ):
            return self._alter_refused(
                request,
                AlterAddIndexSuggestion,
                reason="this dialect has no ADD INDEX IF NOT EXISTS",
            )
        statement = ClickHouseAddIndexStatement.from_index_definition(self, table, declaration)
        if statement is None:
            return self._alter_refused(
                request,
                AlterAddIndexSuggestion,
                reason=(
                    "the declared index is not representable as a ClickHouse skip "
                    "index: ADD INDEX names one expression"
                ),
                fallbacks=(
                    ChangePointFallback.SUPPLY_DECLARATION,
                    ChangePointFallback.MIGRATION,
                ),
            )
        return self._alter_valued(
            request,
            AlterAddIndexSuggestion,
            (AlterStep(AlterStepRole.ADD_INDEX, statement),),
            honoured=(AlterTableProperty.INDEXES, AlterTableProperty.TRANSACTIONAL),
        )

    def suggest_alter_drop_index(self, request: AlterDropIndexRequest) -> AlterDropIndexSuggestion:
        table = self._alter_table(request)
        if table is None:
            return self._alter_table_refusal(request, AlterDropIndexSuggestion)
        if not self.supports_drop_index():
            return self._alter_refused(
                request,
                AlterDropIndexSuggestion,
                reason="this dialect cannot drop an index",
            )
        if request.if_exists and not self.supports_index_if_exists():
            return self._alter_refused(
                request,
                AlterDropIndexSuggestion,
                reason="this dialect has no DROP INDEX IF EXISTS",
            )
        statement = ClickHouseDropIndexStatement(
            self,
            table.name,
            request.name,
            schema=table.schema_name,
            if_exists=request.if_exists,
        )
        return self._alter_valued(
            request,
            AlterDropIndexSuggestion,
            (AlterStep(AlterStepRole.DROP_INDEX, statement, target=request.name),),
            honoured=(AlterTableProperty.INDEXES, AlterTableProperty.TRANSACTIONAL),
        )

    def suggest_alter_rename_index(
        self, request: AlterRenameIndexRequest
    ) -> AlterRenameIndexSuggestion:
        table = self._alter_table(request)
        if table is None:
            return self._alter_table_refusal(request, AlterRenameIndexSuggestion)
        return self._alter_refused(
            request,
            AlterRenameIndexSuggestion,
            alternatives=(
                AlterTableOperation.DROP_INDEX,
                AlterTableOperation.ADD_INDEX,
            ),
            reason=("ClickHouse has no RENAME INDEX; drop the old index and add the " "new one"),
        )

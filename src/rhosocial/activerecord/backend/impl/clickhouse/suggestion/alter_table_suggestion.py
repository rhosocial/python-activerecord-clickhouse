# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/alter_table_suggestion.py
"""ClickHouse's ALTER TABLE plan.

ClickHouse can add, drop and rename a column and rename the table.  It has no
table constraints, no standalone comments, no sequence objects and no
transactional DDL; those changes are refused with the routes it leaves instead.
Skip indexes and partition changes are kept as planned placeholders because
their expression family is not modelled here yet.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ....expression.objects import Table
from ....suggestion import (
    AlterStep,
    AlterStepRole,
    AlterTableSuggestion,
    ChangePointFallback,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableObjectOperation,
    chain_advisories,
    dialect_transactional_ddl,
    failure_policy,
    suggestion_property_reports,
)
from ..expression.statements.index import (
    ClickHouseAddIndexStatement,
    ClickHouseDropIndexStatement,
)

if TYPE_CHECKING:  # pragma: no cover
    from ....suggestion import AlterTableRequest

__all__ = ["ClickHouseAlterTableSuggestionMixin"]


class ClickHouseAlterTableSuggestionMixin:
    """Answer ClickHouse's in-place ALTER chain, or the route it needs instead."""

    def suggest_alter_table(self, request: "AlterTableRequest") -> AlterTableSuggestion:
        if not isinstance(request.table, Table):
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                reason="ALTER TABLE needs an expression Table reference",
            )
        if request.constraints or request.primary_key is not None:
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason="ClickHouse has no table constraints",
            )
        if request.comments:
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason="ClickHouse comments have no modelled ALTER expression",
            )
        if request.sequences:
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason="ClickHouse has no sequence objects",
            )
        if request.table_options is not None:
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.OTHER_CLAUSE,),
                reason="ClickHouse engine/partition-key options have no portable ALTER expression",
            )

        from ....expression.statements import (
            AddColumnAction,
            AlterTableStatement,
            DropColumnAction,
            ModifyColumnAction,
            RenameColumnAction,
            RenameTableAction,
        )

        table = request.table
        drops = []
        changes = []
        additions = []
        partition = []
        rename = []

        for column in request.columns:
            if column.operation is TableObjectOperation.DROP:
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_COLUMN,
                        AlterTableStatement(self, table, DropColumnAction(self, column.name)),
                        target=column.name,
                    )
                )
            elif column.operation is TableObjectOperation.RENAME:
                statement = None
                if self.supports_rename_column():
                    statement = AlterTableStatement(
                        self,
                        table,
                        RenameColumnAction(
                            self,
                            old_name=column.name,
                            new_name=column.new_name,
                        ),
                    )
                changes.append(
                    AlterStep(AlterStepRole.RENAME_COLUMN, statement, target=column.new_name)
                )
            elif column.operation is TableObjectOperation.CREATE:
                statement = None
                if column.new_declaration is not None:
                    statement = AlterTableStatement(
                        self,
                        table,
                        AddColumnAction(self, column.new_declaration),
                    )
                additions.append(AlterStep(AlterStepRole.ADD_COLUMN, statement, target=column.name))
            elif column.operation is TableObjectOperation.REORDER:
                changes.append(AlterStep(AlterStepRole.REORDER_COLUMN, target=column.name))
            else:
                statement = None
                if column.new_declaration is not None:
                    statement = AlterTableStatement(
                        self,
                        table,
                        ModifyColumnAction(self, column.new_declaration),
                    )
                changes.append(
                    AlterStep(AlterStepRole.MODIFY_COLUMN, statement, target=column.name)
                )

        for index in request.indexes:
            if index.operation is TableObjectOperation.DROP:
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_INDEX,
                        ClickHouseDropIndexStatement(
                            self,
                            table.name,
                            index.name,
                            schema=table.schema_name,
                            if_exists=(
                                bool(index.old_declaration.if_exists)
                                if index.old_declaration is not None
                                else False
                            ),
                        ),
                        target=index.name,
                    )
                )
            elif index.operation is TableObjectOperation.CREATE:
                additions.append(
                    AlterStep(
                        AlterStepRole.ADD_INDEX,
                        ClickHouseAddIndexStatement.from_index_definition(
                            self, table, index.declaration
                        ),
                        target=index.name,
                    )
                )
            else:
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_INDEX,
                        ClickHouseDropIndexStatement(
                            self,
                            table.name,
                            index.name,
                            schema=table.schema_name,
                            if_exists=(
                                bool(index.old_declaration.if_exists)
                                if index.old_declaration is not None
                                else False
                            ),
                        ),
                        target=index.name,
                    )
                )
                additions.append(
                    AlterStep(
                        AlterStepRole.ADD_INDEX,
                        ClickHouseAddIndexStatement.from_index_definition(
                            self, table, index.declaration
                        ),
                        target=index.new_name or index.name,
                    )
                )

        if request.partition is not None:
            if self.supports_table_partitioning():
                partition.append(AlterStep(AlterStepRole.PARTITION_CHANGE, target="partition"))
            else:
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.MIGRATION,),
                    reason="this ClickHouse dialect has no table partitioning",
                )
        if request.rename:
            rename.append(
                AlterStep(
                    AlterStepRole.RENAME_TABLE,
                    AlterTableStatement(
                        self,
                        table,
                        RenameTableAction(self, table.name, request.rename),
                    ),
                    target=request.rename,
                )
            )

        steps = tuple(drops + changes + additions + partition + rename)
        requires_data = any(
            column.needs_backfill or column.data_change for column in request.columns
        )
        transactional = dialect_transactional_ddl(self)
        honoured = tuple(item.value for item in request.requested)
        payload = tuple(step.statement for step in steps if step.statement is not None)
        if len(payload) != len(steps):
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason="some planned steps have no expression payload",
            )
        return AlterTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            steps=steps,
            statements=payload,
            ordered=True,
            failure_policy=failure_policy(transactional, len(steps) or 1),
            advisories=chain_advisories(transactional, len(steps) or 1),
            property_reports=suggestion_property_reports(honoured, honoured),
            requires_data=requires_data,
        )

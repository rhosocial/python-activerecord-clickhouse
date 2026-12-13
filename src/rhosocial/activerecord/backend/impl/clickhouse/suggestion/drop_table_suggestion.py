# src/rhosocial/activerecord/backend/impl/clickhouse/suggestion/drop_table_suggestion.py
"""ClickHouse's DROP TABLE suggestion.

The request is the typed ``DropTableRequest``: the table reference plus the
caller's modifiers and the dependent objects it knows about.  ``DROP TABLE``
removes every part of the table at once, so partitioning adds no step.  A
dependent object the caller names is planned before the table; ClickHouse has
no sequence object, so sequences are only reported by disposition, never turned
into a ``DROP SEQUENCE`` step.  The engine has no ACID DDL: a multi-step chain
still runs and carries the advisory that it cannot be rolled back.
"""

from __future__ import annotations

from ....expression.objects import Table
from ....expression.statements import DropTableStatement
from ....suggestion import (
    ChangePointFallback,
    DropTableFallback,
    DropTableRequest,
    DropTableSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableStepRole,
    chain_advisories,
    dependent_constraint_statements,
    dialect_transactional_ddl,
    drop_table_steps,
    failure_policy,
    has_plan_facts,
    sequence_dispositions,
    suggestion_property_reports,
    supplied_properties,
)

__all__ = ["ClickHouseDropTableSuggestionMixin"]


class ClickHouseDropTableSuggestionMixin:
    """Plan ClickHouse's DROP TABLE: the table, then whatever it can name."""

    def suggest_drop_table(self, request: DropTableRequest) -> DropTableSuggestion:
        table = request.table
        if not isinstance(table, Table):
            reason = "DROP TABLE needs an expression Table reference"
            return DropTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                reason=reason,
                property_reports=suggestion_property_reports(
                    request.requested,
                    (),
                    {item: reason for item in request.requested},
                ),
            )
        if request.cascade or request.restrict:
            reason = (
                "ClickHouse DROP TABLE has no CASCADE/RESTRICT spelling; drop the "
                "dependent objects first"
            )
            return DropTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(DropTableFallback.DROP_DEPENDENTS_FIRST,),
                reason=reason,
                property_reports=suggestion_property_reports(
                    request.requested,
                    (),
                    {item: reason for item in request.requested},
                ),
            )
        if request.purge and not self.supports_purge_on_drop_table():
            reason = "ClickHouse DROP TABLE has no PURGE spelling"
            return DropTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason=reason,
                property_reports=suggestion_property_reports(
                    request.requested,
                    (),
                    {item: reason for item in request.requested},
                ),
            )
        if request.if_exists and not self.supports_if_exists_table():
            reason = "this dialect has no DROP TABLE IF EXISTS"
            return DropTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason=reason,
                property_reports=suggestion_property_reports(
                    request.requested,
                    (),
                    {item: reason for item in request.requested},
                ),
            )
        statement = DropTableStatement(
            self,
            table,
            if_exists=request.if_exists,
            cascade=False,
            restrict=False,
            purge=request.purge,
        )
        supported = self.supports_drop_table()
        reports = suggestion_property_reports(
            request.requested,
            supplied_properties(request) if supported else (),
            {
                item: "the requested DROP TABLE property was not supplied"
                for item in request.requested
            },
        )
        transactional = dialect_transactional_ddl(self)
        dispositions = (
            sequence_dispositions(self, request.owned_sequences, request.external_sequences)
            if supported
            else ()
        )
        steps = ()
        if supported and has_plan_facts(request):
            steps = drop_table_steps(
                dependent_constraints=request.inbound_foreign_keys,
                dependent_statements=dependent_constraint_statements(
                    self, request.inbound_foreign_keys
                ),
                table_statement=statement,
            )
        step_count = len(steps) if steps else 1
        single_table_step = len(steps) == 1 and steps[0].role is TableStepRole.TABLE
        statements = (
            tuple(step.statement for step in steps if step.statement is not None)
            if steps
            else (statement,)
        )
        return DropTableSuggestion(
            status=(
                SuggestionAnswerStatus.SATISFIED if supported else SuggestionAnswerStatus.REFUSED
            ),
            state=(SuggestionValueState.VALUED if supported else SuggestionValueState.ABSENT),
            statements=statements if supported else (),
            inline=supported and (not steps or single_table_step),
            transactional_ddl=transactional,
            property_reports=reports,
            steps=steps,
            failure_policy=failure_policy(transactional, step_count),
            advisories=chain_advisories(transactional, step_count),
            alternatives=() if supported else (ChangePointFallback.MIGRATION,),
            reason="" if supported else "this dialect cannot drop a table",
            owned_sequences=request.owned_sequences,
            external_sequences=request.external_sequences,
            sequence_dispositions=dispositions,
        )
